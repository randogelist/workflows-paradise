#!/usr/bin/env python3
"""Independent Netcup control plane; no Lean compiler or certification engine."""
import argparse
import base64
from contextlib import contextmanager
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import sqlite3
import selectors
import stat
import subprocess
import threading
import tempfile
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "0.1.0"
SLOTS = tuple(f"Leaner_{i:02d}" for i in range(1, 9))
PROVIDER = "randogelist/workflows-paradise"
HOST = "v2202607376101477840"
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{2,127}\Z")
SHA = re.compile(r"[a-f0-9]{40}\Z")
DIGEST = re.compile(r"[a-f0-9]{64}\Z")
REPO = re.compile(r"randogelist/[A-Za-z0-9._-]{1,100}\Z")
BRANCH = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,240}\Z")
TOOLCHAIN = re.compile(r"leanprover/lean4:v[0-9]+\.[0-9]+\.[0-9]+(?:-rc[0-9]+)?\Z")
MODULE = re.compile(r"[A-Za-z][A-Za-z0-9_.]{0,255}\Z")
LIMIT = 1_048_576
ACTIVE = ("QUEUED", "RUNNING", "INTERRUPTED")

class Blocked(Exception):
    pass

def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)

def digest(obj):
    return hashlib.sha256(canon(obj).encode()).hexdigest()

def strict_object(obj, keys):
    if not isinstance(obj, dict) or set(obj) != set(keys):
        raise Blocked("SCHEMA_FIELDS_MISMATCH")

def pattern(regex, value, label):
    if not isinstance(value, str) or not regex.fullmatch(value):
        raise Blocked("INVALID_" + label)
    return value

def trusted_file(path):
    p = Path(path)
    if not p.is_absolute() or p.resolve(strict=True) != p:
        raise Blocked("UNTRUSTED_ADMIN_FILE")
    s = p.stat()
    if not stat.S_ISREG(s.st_mode) or s.st_uid != 0 or s.st_mode & 0o022:
        raise Blocked("UNTRUSTED_ADMIN_FILE")
    for parent in p.parents:
        ps = parent.stat()
        if ps.st_uid != 0 or ps.st_mode & 0o022:
            raise Blocked("UNTRUSTED_ADMIN_DIRECTORY")
    return p

def bounded_json(data):
    if len(data) > LIMIT:
        raise Blocked("RESPONSE_TOO_LARGE")
    return json.loads(data)

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

class Control:
    def __init__(self, config, state, credentials):
        self.config = json.loads(trusted_file(config).read_text())
        self.state = Path(state)
        self.state.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.dbpath = self.state / "control.sqlite3"
        self.relay_token = (Path(credentials) / "relay_token").read_text().strip()
        self.github_token = (Path(credentials) / "github_token").read_text().strip()
        if len(self.relay_token) < 32:
            raise Blocked("RELAY_TOKEN_MISSING")
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        if self.config.get("schema") != "spinal-netcup-control-config-v1":
            raise Blocked("INVALID_ADMIN_CONFIG")
        self.parallel = self.config.get("max_parallel_work", 2)
        self.work_timeout = self.config.get("work_timeout_seconds", 7200)
        if type(self.parallel) is not int or not 1 <= self.parallel <= 8:
            raise Blocked("INVALID_RESOURCE_LIMIT")
        if type(self.work_timeout) is not int or not 60 <= self.work_timeout <= 14400:
            raise Blocked("INVALID_WORK_TIMEOUT")
        self.allowed_repositories = self.config.get("allowed_repositories", [])
        if not isinstance(self.allowed_repositories, list) or any(not isinstance(x,str) or not REPO.fullmatch(x) for x in self.allowed_repositories):
            raise Blocked("INVALID_REPOSITORY_ALLOWLIST")
        self.slot_locks = {slot: threading.RLock() for slot in SLOTS}
        with self.db() as db:
            db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS generations(
                slot TEXT PRIMARY KEY, generation INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS leases(
                slot TEXT PRIMARY KEY, reservation_id TEXT UNIQUE NOT NULL,
                obligation_key TEXT UNIQUE NOT NULL, generation INTEGER NOT NULL,
                payload TEXT NOT NULL, phase TEXT NOT NULL
                CHECK(phase IN ('ACQUIRING','ACTIVE','RELEASING')));
            CREATE TABLE IF NOT EXISTS requests(
                request_id TEXT PRIMARY KEY, slot TEXT NOT NULL,
                reservation_id TEXT NOT NULL, generation INTEGER NOT NULL,
                request_hash TEXT NOT NULL, payload TEXT NOT NULL,
                state TEXT NOT NULL, result TEXT, created REAL NOT NULL,
                updated REAL NOT NULL);
            """)
            # Never replay a previously running operation automatically.
            db.execute("UPDATE requests SET state='INTERRUPTED', updated=? WHERE state='RUNNING'", (time.time(),))
        for i in range(self.parallel):
            threading.Thread(target=self.worker, name=f"spinal-work-{i}", daemon=True).start()

    @contextmanager
    def db(self):
        c = sqlite3.connect(self.dbpath, timeout=15)
        c.row_factory = sqlite3.Row
        try:
            with c:
                yield c
        finally:
            c.close()

    def github(self, suffix):
        if not self.github_token:
            raise Blocked("GITHUB_REGISTRY_CREDENTIAL_UNAVAILABLE")
        req = urllib.request.Request("https://api.github.com/repos/" + PROVIDER + suffix,
              headers={"Authorization": "Bearer " + self.github_token,
                       "Accept": "application/vnd.github+json",
                       "X-GitHub-Api-Version": "2022-11-28",
                       "User-Agent": "spinal-netcup-control/0.1"})
        try:
            with self.opener.open(req, timeout=15) as r:
                return bounded_json(r.read(LIMIT + 1))
        except (OSError, ValueError, KeyError) as e:
            raise Blocked("GITHUB_REGISTRY_UNAVAILABLE") from e

    def registry(self):
        commit = self.github("/branches/main")["commit"]["sha"]
        pattern(SHA, commit, "REGISTRY_COMMIT")
        obj = self.github("/contents/workers/OCCUPATION.json?ref=" + commit)
        data = bounded_json(base64.b64decode(obj["content"], validate=False))
        slots = data.get("slots", [])
        if data.get("schema") != "leaner-occupation-v1" or data.get("capacity") != 8:
            raise Blocked("INVALID_OCCUPATION_REGISTRY")
        if [x.get("worker_id") for x in slots] != list(SLOTS):
            raise Blocked("INVALID_OCCUPATION_SLOTS")
        return commit, {x["worker_id"]: x for x in slots}

    def validate_lease(self, obj):
        strict_object(obj, ("worker_id", "reservation_id", "generation", "controller_id",
                            "repository", "branch", "obligation_key", "b_tier_chain_sha256",
                            "provider_commit"))
        if obj["worker_id"] not in SLOTS:
            raise Blocked("INVALID_WORKER")
        for k in ("reservation_id", "controller_id"):
            pattern(ID, obj[k], k.upper())
        if type(obj["generation"]) is not int or obj["generation"] < 1:
            raise Blocked("INVALID_GENERATION")
        pattern(REPO, obj["repository"], "REPOSITORY")
        pattern(BRANCH, obj["branch"], "BRANCH")
        if ".." in obj["branch"] or "//" in obj["branch"] or obj["branch"].endswith("/"):
            raise Blocked("INVALID_BRANCH")
        for k in ("obligation_key", "b_tier_chain_sha256"):
            pattern(DIGEST, obj[k], k.upper())
        pattern(SHA, obj["provider_commit"], "PROVIDER_COMMIT")
        if obj["repository"] not in self.allowed_repositories:
            raise Blocked("REPOSITORY_NOT_ALLOWED")
        return obj

    def registry_match(self, lease, allowed_states):
        commit, slots = self.registry()
        slot = slots[lease["worker_id"]]
        if slot.get("state") not in allowed_states or slot.get("generation") != lease["generation"]:
            raise Blocked("REGISTRY_STATE_OR_GENERATION_MISMATCH")
        if slot.get("reservation") != lease:
            raise Blocked("REGISTRY_RESERVATION_MISMATCH")
        obligations = [s.get("reservation", {}).get("obligation_key")
                       for s in slots.values() if isinstance(s.get("reservation"), dict)]
        if obligations.count(lease["obligation_key"]) != 1:
            raise Blocked("REGISTRY_DUPLICATE_OR_MISSING_OBLIGATION")
        return commit

    def adapter(self):
        if self.config.get("admission_enabled") is not True:
            raise Blocked("ADMIN_ADMISSION_DISABLED")
        path = self.config.get("backend_adapter")
        expected = self.config.get("backend_adapter_sha256")
        if not path or not expected:
            raise Blocked("REVIEWED_BACKEND_UNAVAILABLE")
        p = trusted_file(path)
        if not os.access(p, os.X_OK):
            raise Blocked("BACKEND_NOT_EXECUTABLE")
        if hashlib.sha256(p.read_bytes()).hexdigest() != expected:
            raise Blocked("BACKEND_HASH_MISMATCH")
        return str(p)

    def backend_call(self, operation, slot, data=None, timeout=20):
        # A fixed administrator-reviewed adapter to an independent worker service.
        # This control process does not execute arbitrary request commands.
        path = self.adapter()
        args = [path, operation, "--worker-id", slot]
        inp = canon(data or {}).encode()
        if len(inp) > LIMIT:
            raise Blocked("BACKEND_INPUT_TOO_LARGE")
        # The fixed adapter is an RPC client, not the compiler. Bound its
        # output before reading it into memory or allowing it to fill a disk.
        # A timeout leaves remote execution ambiguous and retains the request.
        with tempfile.TemporaryFile(dir=self.state) as request:
            request.write(inp)
            request.seek(0)
            with subprocess.Popen(args, stdin=request, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL,
                                  env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8",
                                       "HOME": str(self.state)}, cwd=self.state) as proc:
                deadline = time.monotonic() + timeout
                buf = bytearray()
                try:
                    with selectors.DefaultSelector() as selector:
                        selector.register(proc.stdout, selectors.EVENT_READ)
                        while True:
                            remaining = deadline - time.monotonic()
                            if remaining <= 0 or not selector.select(remaining):
                                raise Blocked("BACKEND_TIMEOUT")
                            chunk = os.read(proc.stdout.fileno(), min(65536, LIMIT + 1 - len(buf)))
                            if not chunk:
                                break
                            buf.extend(chunk)
                            if len(buf) > LIMIT:
                                raise Blocked("BACKEND_OUTPUT_TOO_LARGE")
                    if proc.wait(timeout=max(0.01, deadline - time.monotonic())) != 0:
                        raise Blocked("BACKEND_REJECTED_OR_FAILED")
                    out = bounded_json(buf)
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait()
        if not isinstance(out, dict):
            raise Blocked("BACKEND_INVALID_RESULT")
        return out

    def probe(self, slot):
        r = self.backend_call("probe", slot)
        if (r.get("worker_id") != slot or r.get("status") != "READY"
                or r.get("independent_netcup_service") is not True
                or r.get("isolated_workspace") is not True
                or r.get("immutable_dependencies_verified") is not True
                or r.get("lease_fencing_supported") is not True):
            raise Blocked("BACKEND_CAPABILITY_UNVERIFIED")
        return r

    def health(self):
        result = {"schema": "spinal-control-health-v1", "version": VERSION,
                  "host": os.uname().nodename, "controller_reachable": True,
                  "capacity": 8, "max_parallel_work": self.parallel,
                  "registry_readable": False, "admission_enabled": False,
                  "slots": [], "classification_ceiling": "INFRASTRUCTURE_ONLY"}
        try:
            commit, _ = self.registry()
            result.update(registry_readable=True, registry_commit=commit)
        except Exception:
            result["registry_obstruction"] = "REGISTRY_UNAVAILABLE_OR_INVALID"
        with self.db() as db:
            leases = {x["slot"]: x["phase"] for x in db.execute("SELECT slot,phase FROM leases")}
            result["queue"] = dict(db.execute("SELECT state,count(*) FROM requests GROUP BY state").fetchall())
        for slot in SLOTS:
            row = {"worker_id": slot, "leased": slot in leases,
                   "lease_phase": leases.get(slot), "backend": "UNVERIFIED"}
            if result["registry_readable"]:
                try:
                    self.probe(slot)
                    row["backend"] = "READY"
                except Exception:
                    row["obstruction"] = "BACKEND_NOT_READY"
            result["slots"].append(row)
        result["admission_enabled"] = any(x["backend"] == "READY" for x in result["slots"])
        return result

    def acquire(self, lease):
        lease = self.validate_lease(lease)
        with self.slot_locks[lease["worker_id"]]:
            return self.acquire_locked(lease)

    def acquire_locked(self, lease):
        commit = self.registry_match(lease, ("RESERVED_PENDING", "REGISTERED"))
        self.probe(lease["worker_id"])
        # The reviewed backend must also durably acquire its matching fenced lease.
        # Reserve locally first; ambiguous backend replies hold the slot, fail closed.
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT payload,phase FROM leases WHERE slot=?", (lease["worker_id"],)).fetchone()
            if old:
                if old["payload"] != canon(lease):
                    raise Blocked("SLOT_ALREADY_LEASED")
                if old["phase"] == "RELEASING":
                    raise Blocked("RELEASE_PENDING")
                # Even an idempotent retry must confirm the backend's current
                # lease; local ACTIVE alone is not external evidence.
            else:
                last = db.execute("SELECT generation FROM generations WHERE slot=?", (lease["worker_id"],)).fetchone()
                if last and lease["generation"] <= last["generation"]:
                    raise Blocked("STALE_FENCING_GENERATION")
                try:
                    db.execute("INSERT INTO leases VALUES(?,?,?,?,?,?)",
                               (lease["worker_id"], lease["reservation_id"], lease["obligation_key"],
                                lease["generation"], canon(lease), "ACQUIRING"))
                except sqlite3.IntegrityError as e:
                    raise Blocked("DUPLICATE_RESERVATION_OR_OBLIGATION") from e
                db.execute("INSERT INTO generations VALUES(?,?) ON CONFLICT(slot) DO UPDATE SET generation=excluded.generation",
                           (lease["worker_id"], lease["generation"]))
        r = self.backend_call("acquire", lease["worker_id"], lease)
        if r.get("status") != "LEASE_ACQUIRED" or r.get("lease_sha256") != digest(lease):
            raise Blocked("BACKEND_ACQUISITION_UNCONFIRMED_SLOT_HELD")
        # Recheck the live reservation after the external acquisition.
        commit = self.registry_match(lease, ("RESERVED_PENDING", "REGISTERED"))
        with self.db() as db:
            updated = db.execute("UPDATE leases SET phase='ACTIVE' WHERE slot=? AND payload=? AND phase IN ('ACQUIRING','ACTIVE')",
                                 (lease["worker_id"], canon(lease)))
            if updated.rowcount != 1:
                raise Blocked("LOCAL_LEASE_ACTIVATION_MISMATCH")
        return {"status": "LEASE_ACQUIRED", "lease_sha256": digest(lease), "registry_commit": commit}

    def check_local(self, db, lease):
        row = db.execute("SELECT payload,phase FROM leases WHERE slot=?", (lease["worker_id"],)).fetchone()
        if not row or row["payload"] != canon(lease) or row["phase"] != "ACTIVE":
            raise Blocked("LOCAL_ACTIVE_LEASE_MISMATCH")

    def release(self, lease):
        lease = self.validate_lease(lease)
        with self.slot_locks[lease["worker_id"]]:
            return self.release_locked(lease)

    def release_locked(self, lease):
        commit = self.registry_match(lease, ("RELEASE_PENDING",))
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT payload FROM leases WHERE slot=?", (lease["worker_id"],)).fetchone()
            if not row:
                # Backend release is idempotent; no local lease is not proof of safe release.
                last = db.execute("SELECT generation FROM generations WHERE slot=?", (lease["worker_id"],)).fetchone()
                if not last or last["generation"] != lease["generation"]:
                    raise Blocked("RELEASE_GENERATION_MISMATCH")
            elif row["payload"] != canon(lease):
                raise Blocked("LOCAL_LEASE_MISMATCH")
            active = db.execute("SELECT request_id FROM requests WHERE slot=? AND state IN (?,?,?)",
                                (lease["worker_id"], *ACTIVE)).fetchone()
            if active:
                raise Blocked("ACTIVE_OR_UNRECONCILED_REQUEST")
            if row:
                db.execute("UPDATE leases SET phase='RELEASING' WHERE slot=? AND payload=?",
                           (lease["worker_id"], canon(lease)))
        r = self.backend_call("release", lease["worker_id"], lease)
        if r.get("status") != "LEASE_RELEASED" or r.get("lease_sha256") != digest(lease):
            raise Blocked("BACKEND_RELEASE_UNCONFIRMED")
        commit = self.registry_match(lease, ("RELEASE_PENDING",))
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT payload,phase FROM leases WHERE slot=?", (lease["worker_id"],)).fetchone()
            if row and (row["payload"] != canon(lease) or row["phase"] != "RELEASING"):
                raise Blocked("RELEASE_RACE")
            db.execute("DELETE FROM leases WHERE slot=? AND payload=?", (lease["worker_id"], canon(lease)))
        return {"status": "LEASE_RELEASED", "lease_sha256": digest(lease), "registry_commit": commit}

    def validate_work(self, obj):
        strict_object(obj, ("schema", "request_id", "lease", "source_commit", "source_tree",
                            "source_inventory_sha256", "overlay_sha256", "overlay_ref",
                            "environment_lock_sha256", "toolchain", "plan_sha256",
                            "target_modules", "audit_surface_sha256"))
        if obj["schema"] != "spinal-work-request-v1":
            raise Blocked("INVALID_WORK_SCHEMA")
        pattern(ID, obj["request_id"], "REQUEST_ID")
        self.validate_lease(obj["lease"])
        for k in ("source_commit", "source_tree"):
            pattern(SHA, obj[k], k.upper())
        for k in ("source_inventory_sha256", "environment_lock_sha256", "plan_sha256", "audit_surface_sha256"):
            pattern(DIGEST, obj[k], k.upper())
        if obj["overlay_sha256"] is None:
            if obj["overlay_ref"] is not None:
                raise Blocked("OVERLAY_REFERENCE_WITHOUT_DIGEST")
        else:
            pattern(DIGEST, obj["overlay_sha256"], "OVERLAY_DIGEST")
            if not isinstance(obj["overlay_ref"], str) or not re.fullmatch(r"artifact:[1-9][0-9]{0,19}", obj["overlay_ref"]):
                raise Blocked("INVALID_OVERLAY_REFERENCE")
        pattern(TOOLCHAIN, obj["toolchain"], "TOOLCHAIN")
        targets = obj["target_modules"]
        if not isinstance(targets, list) or not 1 <= len(targets) <= 20:
            raise Blocked("INVALID_TARGETS")
        for t in targets:
            pattern(MODULE, t, "MODULE")
        if len(set(targets)) != len(targets):
            raise Blocked("DUPLICATE_TARGETS")
        return obj

    def submit(self, obj):
        obj = self.validate_work(obj)
        lease = obj["lease"]
        with self.slot_locks[lease["worker_id"]]:
            return self.submit_locked(obj, lease)

    def submit_locked(self, obj, lease):
        rh = digest(obj)
        self.registry_match(lease, ("REGISTERED",))
        self.probe(lease["worker_id"])
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            self.check_local(db, lease)
            old = db.execute("SELECT request_hash,state FROM requests WHERE request_id=?", (obj["request_id"],)).fetchone()
            if old:
                if old["request_hash"] != rh:
                    raise Blocked("REQUEST_ID_REUSE_MISMATCH")
                return {"request_id": obj["request_id"], "request_sha256": rh, "status": old["state"]}
            if db.execute("SELECT 1 FROM requests WHERE slot=? AND state IN (?,?,?)", (lease["worker_id"], *ACTIVE)).fetchone():
                raise Blocked("ONE_OUTSTANDING_REQUEST_PER_LEANER")
            # The actual adapter validates source, plan, sandbox and cache independently.
            t = time.time()
            db.execute("INSERT INTO requests VALUES(?,?,?,?,?,?,?,?,?,?)",
                       (obj["request_id"], lease["worker_id"], lease["reservation_id"],
                        lease["generation"], rh, canon(obj), "QUEUED", None, t, t))
        return {"request_id": obj["request_id"], "request_sha256": rh, "status": "QUEUED"}

    def status(self, obj):
        strict_object(obj, ("request_id", "lease"))
        request_id = pattern(ID, obj["request_id"], "REQUEST_ID")
        lease = self.validate_lease(obj["lease"])
        self.registry_match(lease, ("REGISTERED", "RELEASE_PENDING"))
        with self.db() as db:
            row = db.execute("SELECT * FROM requests WHERE request_id=?", (request_id,)).fetchone()
        if not row or json.loads(row["payload"])["lease"] != lease:
            raise Blocked("REQUEST_NOT_FOUND_OR_LEASE_MISMATCH")
        return {"request_id": request_id, "request_sha256": row["request_hash"],
                "status": row["state"], "result": json.loads(row["result"]) if row["result"] else None}

    def worker(self):
        while True:
            row = None
            claimed = False
            try:
                with self.db() as db:
                    db.execute("BEGIN IMMEDIATE")
                    row = db.execute("SELECT * FROM requests WHERE state='QUEUED' ORDER BY created LIMIT 1").fetchone()
                    if row:
                        db.execute("UPDATE requests SET state='RUNNING',updated=? WHERE request_id=?", (time.time(), row["request_id"]))
                if row is None:
                    time.sleep(0.5)
                    continue
                claimed = True
                obj = json.loads(row["payload"])
                lease = obj["lease"]
                self.registry_match(lease, ("REGISTERED",))
                with self.db() as db:
                    self.check_local(db, lease)
                self.probe(lease["worker_id"])
                r = self.backend_call("work", lease["worker_id"], obj,
                                      timeout=self.work_timeout)
                if (r.get("request_id") != obj["request_id"] or r.get("request_sha256") != row["request_hash"]
                    or r.get("lease_sha256") != digest(lease)
                    or r.get("source_inventory_sha256") != obj["source_inventory_sha256"]
                    or r.get("environment_lock_sha256") != obj["environment_lock_sha256"]
                    or r.get("classification") not in ("NETCUP_WORK_PASS", "NETCUP_WORK_FAILED")):
                    raise Blocked("WORK_RESULT_IDENTITY_MISMATCH")
                self.registry_match(lease, ("REGISTERED",))
                passed = r.get("status") == "PASS" and r.get("classification") == "NETCUP_WORK_PASS"
                result = {"classification_ceiling": "NETCUP_WORK_PASS", "backend_result": r}
                with self.db() as db:
                    self.check_local(db, lease)
                    db.execute("UPDATE requests SET state=?,result=?,updated=? WHERE request_id=? AND state='RUNNING'",
                               ("PASS" if passed else "FAILED", canon(result), time.time(), row["request_id"]))
            except Exception:
                if claimed:
                    # Ambiguous execution outcomes require reconciliation, never automatic replay.
                    try:
                        with self.db() as db:
                            db.execute("UPDATE requests SET state='INTERRUPTED',result=?,updated=? WHERE request_id=? AND state='RUNNING'",
                                       (canon({"obstruction": "WORK_EXECUTION_OR_RESULT_UNRECONCILED"}), time.time(), row["request_id"]))
                    except sqlite3.Error:
                        pass
                time.sleep(1)

class Handler(BaseHTTPRequestHandler):
    server_version = "SpinalControl/0.1"
    def log_message(self, *_):
        pass
    def respond(self, status, value):
        data = canon(value).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)
    def auth(self):
        v = self.headers.get("Authorization", "")
        return hmac.compare_digest(v, "Bearer " + self.server.control.relay_token)
    def do_GET(self):
        if not self.auth():
            return self.respond(401, {"error": "UNAUTHORIZED"})
        c = self.server.control
        try:
            if self.path == "/v1/health":
                return self.respond(200, c.health())
            return self.respond(404, {"error": "UNKNOWN_ROUTE"})
        except Blocked as e:
            return self.respond(409, {"error": str(e)})
        except Exception:
            return self.respond(503, {"error": "CONTROL_UNAVAILABLE"})
    def do_POST(self):
        if not self.auth():
            return self.respond(401, {"error": "UNAUTHORIZED"})
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if not 0 < n <= LIMIT:
                raise Blocked("INVALID_BODY_SIZE")
            obj = bounded_json(self.rfile.read(n))
            routes = {"/v1/leases/acquire": self.server.control.acquire,
                      "/v1/leases/release": self.server.control.release,
                      "/v1/work-passes": self.server.control.submit,
                      "/v1/work-status": self.server.control.status}
            if self.path not in routes:
                return self.respond(404, {"error": "UNKNOWN_ROUTE"})
            return self.respond(200, routes[self.path](obj))
        except Blocked as e:
            return self.respond(409, {"error": str(e)})
        except Exception:
            return self.respond(503, {"error": "CONTROL_UNAVAILABLE"})

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--config", required=True)
    p.add_argument("--state", required=True)
    p.add_argument("--credentials", required=True)
    a = p.parse_args()
    if os.uname().nodename.split(".")[0] != HOST:
        raise SystemExit("NETCUP_HOST_IDENTITY_MISMATCH")
    c = Control(a.config, a.state, a.credentials)
    server = ThreadingHTTPServer(("127.0.0.1", 19434), Handler)
    server.control = c
    server.serve_forever()

if __name__ == "__main__":
    main()
