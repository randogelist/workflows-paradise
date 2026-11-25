#!/usr/bin/env python3
"""Two-route native transport smoke service. No compiler or gateway authority."""
import argparse
import hashlib
import hmac
import html
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import threading
import time
from datetime import datetime, timezone
from http.cookies import SimpleCookie, CookieError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

HOST = "v2202607376101477840"
ORIGIN = "https://randogelion.xyz"
PORT = 19435
FEED = "/api/v1/feed"
STATUS = "/api/v1/status"
COOKIE = "__Secure-spinal_lane_smoke"
LANES = tuple(f"Leaner_{i:02d}" for i in range(1, 9))
TTL = 86400
LIMIT = 1048576
RETAIN = 7 * 86400
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{2,95}\Z")
HEX = re.compile(r"[0-9a-f]{64}\Z")
NONCE = re.compile(r"[0-9a-f]{32}\Z")
SCHEMA = "spinal-native-feed-v2"

class Reject(Exception):
    def __init__(self, code, reason):
        self.code, self.reason = code, reason

def need(ok, reason, code=400):
    if not ok:
        raise Reject(code, reason)

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode()

def sha(data):
    return hashlib.sha256(data).hexdigest()

def pairs(items):
    result = {}
    for k, v in items:
        need(k not in result, "DUPLICATE_JSON_KEY")
        result[k] = v
    return result

def reject_constant(_):
    raise Reject(400, "INVALID_JSON_CONSTANT")

def decode(raw):
    try:
        return json.loads(raw.decode("utf-8", "strict"),
                          object_pairs_hook=pairs, parse_constant=reject_constant)
    except (ValueError, UnicodeError, RecursionError):
        raise Reject(400, "INVALID_JSON")

def smoke_result(obj, lane):
    need(isinstance(obj, dict) and obj.get("schema") == SCHEMA, "SCHEMA")
    need(lane in LANES and obj.get("worker_id") == lane, "LANE_SCOPE_MISMATCH", 403)
    if obj.get("operation") == "COMPILE":
        raise Reject(503, "COMPILER_BACKEND_NOT_INTEGRATED")
    need(set(obj) == {"schema", "operation", "request_id", "challenge", "code",
                     "code_sha256", "worker_id"} and obj["operation"] == "SMOKE", "REQUEST_FIELDS")
    need(isinstance(obj["request_id"], str) and ID.fullmatch(obj["request_id"]), "REQUEST_ID")
    need(isinstance(obj["challenge"], str) and NONCE.fullmatch(obj["challenge"]), "CHALLENGE")
    need(isinstance(obj["code"], str), "CODE_STRING")
    try:
        data = obj["code"].encode("utf-8", "strict")
    except UnicodeError:
        raise Reject(400, "CODE_UTF8")
    need(0 < len(data) <= 65536 and b"\x00" not in data, "CODE_SIZE")
    need(isinstance(obj["code_sha256"], str) and HEX.fullmatch(obj["code_sha256"])
         and hmac.compare_digest(sha(data), obj["code_sha256"]), "CODE_HASH")
    # Explicitly synthetic diagnostics for transport testing, NOT worker output.
    labels = ["received", "authenticated", "schema", "request ID", "challenge",
              "UTF-8 checked", "size checked", "SHA-256 matched",
              "inert payload", "no source staging", "no dependency operation",
              "no toolchain operation", "no Lean execution", "no Lake execution",
              "no Docker operation", "no reservation", "no proof evidence",
              "native API", "response prepared", "transport complete"]
    lines = [f"SMOKE {i+1:02d}/20: {label}" for i, label in enumerate(labels)]
    return {"schema": "spinal-native-status-v2", "request_id": obj["request_id"],
            "worker_id": lane, "lane": int(lane[-2:]),
            "backend_state": "UNVERIFIED", "container_id": None,
            "request_sha256": sha(canonical(obj)), "challenge": obj["challenge"],
            "code_sha256": obj["code_sha256"], "code_bytes": len(data),
            "stage": "TRANSPORT_SMOKE", "status": "SMOKE_COMPLETE",
            "validation": {"format": "PASS", "authentication": "PASS",
                           "payload_hash": "PASS", "project_authorization": "NOT_CHECKED",
                           "source_and_plan": "NOT_CHECKED", "preflight": "NOT_CHECKED"},
            "sequence": 1, "observed_at_utc": datetime.now(timezone.utc).isoformat(),
            "last_output_lines": lines[-15:], "output_tail_limit": 15,
            "total_output_lines": 20, "earlier_lines_omitted": 5,
            "output_origin": "SYNTHETIC_TRANSPORT_SMOKE",
            "compiler_launched": False, "admission_enabled": False,
            "classification_ceiling": "TRANSPORT_ONLY", "proof_evidence": False}

class Store:
    """Transport-only ledger; NOT a worker queue or lease authority."""
    def __init__(self, path):
        self.path = path
        with sqlite3.connect(path, timeout=5) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("""CREATE TABLE IF NOT EXISTS lane_smoke (
                lane TEXT NOT NULL, request_id TEXT NOT NULL,
                request_hash TEXT NOT NULL, response TEXT NOT NULL,
                created INTEGER NOT NULL, PRIMARY KEY(lane, request_id))""")
    def submit(self, lane, obj):
        result = smoke_result(obj, lane)
        rid, rh = result["request_id"], result["request_sha256"]
        with sqlite3.connect(self.path, timeout=5) as db:
            db.execute("BEGIN IMMEDIATE")
            now = int(time.time())
            db.execute("DELETE FROM lane_smoke WHERE created < ?", (now - RETAIN,))
            old = db.execute("SELECT request_hash,response FROM lane_smoke WHERE lane=? AND request_id=?",
                             (lane, rid)).fetchone()
            if old:
                need(hmac.compare_digest(old[0], rh), "REQUEST_ID_REUSE_MISMATCH", 409)
                return json.loads(old[1])
            need(db.execute("SELECT count(*) FROM lane_smoke WHERE lane=?",(lane,)).fetchone()[0] < 64,
                 "LANE_SMOKE_STORAGE_LIMIT", 429)
            db.execute("INSERT INTO lane_smoke VALUES(?,?,?,?,?)",
                       (lane, rid, rh, canonical(result).decode(), now))
        return result
    def status(self, lane, rid):
        with sqlite3.connect(self.path, timeout=5) as db:
            row = db.execute("SELECT response FROM lane_smoke WHERE lane=? AND request_id=? AND created>=?",
                             (lane, rid, int(time.time()) - RETAIN)).fetchone()
        need(row is not None, "REQUEST_NOT_FOUND", 404)
        return json.loads(row[0])
    def latest(self, lane):
        with sqlite3.connect(self.path, timeout=5) as db:
            row = db.execute("SELECT response FROM lane_smoke WHERE lane=? AND created>=? ORDER BY created DESC, rowid DESC LIMIT 1",
                             (lane, int(time.time()) - RETAIN)).fetchone()
        return json.loads(row[0]) if row else None

class Auth:
    """Eight distinct smoke-only principals; no production lease privileges."""
    def __init__(self, keys):
        need(isinstance(keys, dict) and set(keys) == set(LANES),
             "INVALID_LANE_KEY_SET", 503)
        need(all(isinstance(k,str) and re.fullmatch(r"[A-Za-z0-9_-]{43}",k)
                 for k in keys.values()), "INVALID_LANE_KEY", 503)
        need(len(set(keys.values())) == 8, "DUPLICATE_LANE_KEY", 503)
        self.keys = {lane:key.encode() for lane,key in keys.items()}
    def identify(self, candidate):
        if not isinstance(candidate, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", candidate):
            return None
        data = candidate.encode()
        matches = [lane for lane,key in self.keys.items()
                   if hmac.compare_digest(data,key)]
        return matches[0] if len(matches) == 1 else None
    def mac(self, lane, purpose, value):
        return hmac.new(self.keys[lane], (purpose + ":" + value).encode(),
                        hashlib.sha256).hexdigest()
    def new_session(self, lane):
        value = lane + "." + str(int(time.time()) + TTL) + "." + secrets.token_hex(16)
        return value + "." + self.mac(lane, "session", value)
    def session_lane(self, value):
        if not isinstance(value,str) or len(value)>140:
            return None
        fields=value.split(".")
        if len(fields)!=4:
            return None
        lane,expiry,nonce,signature=fields
        if lane not in LANES or not re.fullmatch(r"[0-9]{1,12}",expiry) or not NONCE.fullmatch(nonce) or not HEX.fullmatch(signature):
            return None
        now=int(time.time())
        if now < int(expiry) <= now+TTL and hmac.compare_digest(signature,self.mac(lane,"session",".".join(fields[:3]))):
            return lane
        return None

class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 16
    def __init__(self, auth, store):
        self.auth, self.store = auth, store
        self.slots = threading.BoundedSemaphore(16)
        self.rate_lock = threading.Lock()
        self.rate = [128.0, time.monotonic()]
        self.lane_rates = {lane: [24.0, time.monotonic()] for lane in LANES}
        super().__init__(("127.0.0.1", PORT), Handler)
    def admit_request(self, lane=None):
        """Bound smoke API admission; not a network-level DDoS guarantee."""
        with self.rate_lock:
            now = time.monotonic()
            bucket = self.rate if lane is None else self.lane_rates[lane]
            capacity, rate = (128.0, 24.0) if lane is None else (24.0, 4.0)
            bucket[0] = min(capacity, bucket[0] + rate * (now - bucket[1]))
            bucket[1] = now
            if bucket[0] < 1:
                return False
            bucket[0] -= 1
            return True
    def get_request(self):
        sock, address = super().get_request()
        sock.settimeout(10)
        return sock, address
    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise
    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()
    def handle_error(self, *_):
        pass

class Handler(BaseHTTPRequestHandler):
    server_version = "SpinalNativeLanes/0.2"
    sys_version = ""
    def log_message(self, *_):
        pass
    def respond(self, status, data, content_type="application/json; charset=utf-8",
                cookie=None, location=None):
        if not isinstance(data, bytes):
            data = canonical(data)
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store, private")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")
        self.send_header("Connection", "close")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        if location:
            self.send_header("Location", location)
        self.end_headers()
        self.close_connection = True
        self.wfile.write(data)
    def page(self, status, content):
        doc = ("<!doctype html><html lang='en'><meta charset='utf-8'>"
               "<meta name='viewport' content='width=device-width,initial-scale=1'>"
               "<title>SPINAL eight-lane frontend</title>"
               "<style>body{background:#101720;color:#e9edf4;font:16px system-ui;margin:0}"
               "main{max-width:920px;margin:auto;padding:28px}h1{font-size:26px}"
               ".lanes{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px}"
               ".lane{border:1px solid #435166;border-radius:9px;padding:14px}"
               ".active{border:2px solid #73c7af;background:#1a332f}"
               "small{color:#b5c0ce}pre,textarea{background:#192430;color:#eef4fa;border:1px solid #536174;padding:12px;white-space:pre-wrap;overflow-wrap:anywhere}"
               "textarea{box-sizing:border-box;width:100%;font:13px monospace}"
               "button,input{font:inherit;padding:8px;margin:6px 0}a{color:#8dd7ff}"
               "</style><main><h1>SPINAL · Eight incoming lanes</h1>"
               "<p>Transport smoke only. All actual compiler backends UNVERIFIED.</p>"
               + content + "</main></html>")
        self.respond(status, doc.encode(), "text/html; charset=utf-8")
    def browser(self):
        return "text/html" in self.headers.get("Accept", "")
    def error(self, code, reason):
        self.respond(code, {"error": reason, "compiler_launched": False,
                            "admission_enabled": False, "proof_evidence": False})
    def session(self):
        try:
            jar=SimpleCookie(self.headers.get("Cookie",""))
            value=jar[COOKIE].value if COOKIE in jar else None
            lane=self.server.auth.session_lane(value)
            return (lane,value) if lane else None
        except (CookieError,ValueError):
            return None
    def bearer(self):
        values=self.headers.get_all("Authorization",[])
        if len(values)!=1 or not values[0].startswith("Bearer "):
            return None
        return self.server.auth.identify(values[0][7:])
    def authenticated_lane(self):
        # Never fall back to a browser session if an explicit bearer is invalid.
        if self.headers.get_all("Authorization",[]):
            return self.bearer()
        session=self.session()
        return session[0] if session else None
    def form(self, result=None):
        session=self.session()
        lane=session[0] if session else None
        cards=[]
        for name in LANES:
            active=name==lane
            cards.append("<div class='lane"+(" active" if active else "")+"'>"
                         "<strong>Lane "+name[-2:]+"</strong><br>"+name+
                         "<br><small>"+("Authenticated smoke access" if active else "Not connected in this browser")+
                         "<br>Backend: UNVERIFIED</small></div>")
        content="<div class='lanes'>"+"".join(cards)+"</div>"
        if not session:
            return content+("<h2>Connect one lane</h2><form method='post' action='"+FEED+"'>"
                    "<input type='hidden' name='op' value='login'>"
                    "<label>Lane-specific smoke key <input type='password' name='access_key' required></label>"
                    "<button>Connect</button></form>")
        lane,value=session
        challenge=secrets.token_hex(16)
        code="theorem transport_example (p : Prop) : p -> p := fun h => h"
        obj={"schema":SCHEMA,"operation":"SMOKE","worker_id":lane,
             "request_id":"SMOKE-"+challenge,"challenge":challenge,
             "code":code,"code_sha256":sha(code.encode())}
        csrf=self.server.auth.mac(lane,"csrf",value)
        content+=("<h2>"+lane+" — smoke feed</h2>"
                  "<form method='post' action='"+FEED+"'>"
                  "<input type='hidden' name='op' value='submit'>"
                  "<input type='hidden' name='csrf' value='"+csrf+"'>"
                  "<label>JSON packet<br><textarea name='request_json' rows='14' required>"+
                  html.escape(json.dumps(obj,indent=2))+
                  "</textarea></label><br><button>Submit transport test</button></form>"
                  "<form method='post' action='"+FEED+"'>"
                  "<input type='hidden' name='op' value='logout'>"
                  "<input type='hidden' name='csrf' value='"+csrf+"'>"
                  "<button>Disconnect lane</button></form>")
        result=result if result is not None else self.server.store.latest(lane)
        if result is not None:
            need(result.get("worker_id")==lane,"LANE_SCOPE_MISMATCH",403)
            content+=("<h2>Latest exact request</h2><pre>"+
                      html.escape(json.dumps(result,indent=2))+
                      "</pre><a href='"+STATUS+"/"+html.escape(result["request_id"],quote=True)+
                      "'>Read exact status again</a>")
        return content
    def body(self):
        need(not self.headers.get("Transfer-Encoding"), "TRANSFER_ENCODING_UNSUPPORTED")
        lengths = self.headers.get_all("Content-Length", [])
        need(len(lengths) == 1 and re.fullmatch(r"[0-9]{1,8}", lengths[0]),
             "CONTENT_LENGTH_REQUIRED", 411)
        size = int(lengths[0])
        need(0 < size <= LIMIT, "BODY_LIMIT", 413)
        raw = self.rfile.read(size)
        need(len(raw) == size, "INCOMPLETE_BODY")
        return raw
    def do_GET(self):
        try:
            need(self.server.admit_request(), "API_RATE_LIMIT", 429)
            rate_lane = self.authenticated_lane()
            need(rate_lane is None or self.server.admit_request(rate_lane), "LANE_RATE_LIMIT", 429)
            if self.path == STATUS:
                if self.browser():
                    return self.page(200, self.form())
                lane = self.authenticated_lane()
                need(lane is not None, "UNAUTHORIZED", 401)
                return self.respond(200, {"service": "SPINAL_NATIVE_LANES",
                    "worker_id": lane, "lane": int(lane[-2:]),
                    "logical_lanes": 8, "backend_state": "UNVERIFIED",
                    "admission_enabled": False, "tail_limit": 15,
                    "compiler_backend": "NOT_INTEGRATED",
                    "classification_ceiling": "TRANSPORT_ONLY"})
            need(self.path.startswith(STATUS + "/"), "UNKNOWN_ROUTE", 404)
            lane = self.authenticated_lane()
            need(lane is not None, "UNAUTHORIZED", 401)
            rid = self.path[len(STATUS)+1:]
            need(ID.fullmatch(rid), "REQUEST_ID")
            result = self.server.store.status(lane, rid)
            if self.browser() and not self.headers.get_all("Authorization",[]) and self.session():
                return self.page(200, self.form(result))
            return self.respond(200, result)
        except Reject as e:
            self.error(e.code, e.reason)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            pass
        except Exception:
            self.error(503, "SERVICE_UNAVAILABLE")
    def do_POST(self):
        try:
            need(self.server.admit_request(), "API_RATE_LIMIT", 429)
            rate_lane = self.authenticated_lane()
            need(rate_lane is None or self.server.admit_request(rate_lane), "LANE_RATE_LIMIT", 429)
            need(self.path == FEED, "UNKNOWN_ROUTE", 404)
            kind = self.headers.get_content_type()
            if kind == "application/json":
                lane = self.bearer()
                need(lane is not None, "UNAUTHORIZED", 401)
                return self.respond(200, self.server.store.submit(lane, decode(self.body())))
            need(kind == "application/x-www-form-urlencoded", "CONTENT_TYPE", 415)
            need(self.headers.get("Origin") == ORIGIN, "ORIGIN_REJECTED", 403)
            try:
                fields = parse_qs(self.body().decode("utf-8", "strict"),
                                  keep_blank_values=True, strict_parsing=True,
                                  max_num_fields=4, encoding="utf-8", errors="strict")
            except (ValueError, UnicodeError):
                raise Reject(400, "INVALID_FORM")
            need(all(len(v) == 1 for v in fields.values()), "DUPLICATE_FORM_FIELD")
            data = {k: v[0] for k, v in fields.items()}
            if data.get("op") == "login":
                need(set(data) == {"op", "access_key"}, "FORM_FIELDS")
                lane = self.server.auth.identify(data["access_key"])
                need(lane is not None, "UNAUTHORIZED", 401)
                cookie = (COOKIE + "=" + self.server.auth.new_session(lane) +
                    "; Path=/api/v1/; Secure; HttpOnly; SameSite=Strict; Max-Age=" + str(TTL))
                return self.respond(303, b"", "text/plain", cookie=cookie, location=STATUS)
            session = self.session()
            need(session is not None, "UNAUTHORIZED_OR_CSRF", 403)
            lane,value = session
            need(hmac.compare_digest(data.get("csrf", "").encode(),
                 self.server.auth.mac(lane,"csrf",value).encode()), "UNAUTHORIZED_OR_CSRF", 403)
            if data.get("op") == "logout":
                need(set(data) == {"op","csrf"}, "FORM_FIELDS")
                return self.respond(303,b"","text/plain",cookie=COOKIE+"=; Path=/api/v1/; Secure; HttpOnly; SameSite=Strict; Max-Age=0",location=STATUS)
            need(data.get("op") == "submit" and set(data) ==
                 {"op", "csrf", "request_json"}, "FORM_FIELDS")
            result = self.server.store.submit(lane,decode(data["request_json"].encode()))
            return self.page(200, self.form(result))
        except Reject as e:
            self.error(e.code, e.reason)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            pass
        except Exception:
            self.error(503, "SERVICE_UNAVAILABLE")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--state", required=True)
    parser.add_argument("--credentials", required=True)
    args = parser.parse_args()
    if os.geteuid() == 0 or os.uname().nodename.split(".")[0] != HOST:
        raise SystemExit("AUTHORIZED_UNPRIVILEGED_HOST_REQUIRED")
    keys = decode((Path(args.credentials) / "lane_keys").read_bytes())
    Server(Auth(keys), Store(Path(args.state) / "lanes.sqlite3")).serve_forever()

if __name__ == "__main__":
    main()
