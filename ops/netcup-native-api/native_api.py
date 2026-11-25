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
COOKIE = "__Secure-spinal_smoke"
TTL = 86400
LIMIT = 1048576
RETAIN = 7 * 86400
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{2,95}\Z")
HEX = re.compile(r"[0-9a-f]{64}\Z")
NONCE = re.compile(r"[0-9a-f]{32}\Z")
SCHEMA = "spinal-native-feed-v1"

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

def smoke_result(obj):
    need(isinstance(obj, dict) and obj.get("schema") == SCHEMA, "SCHEMA")
    if obj.get("operation") == "COMPILE":
        raise Reject(503, "COMPILER_BACKEND_NOT_INTEGRATED")
    need(set(obj) == {"schema", "operation", "request_id", "challenge", "code",
                     "code_sha256"} and obj["operation"] == "SMOKE", "REQUEST_FIELDS")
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
    return {"schema": "spinal-native-status-v1", "request_id": obj["request_id"],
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
    def __init__(self, path):
        self.path = path
        with sqlite3.connect(path, timeout=5) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("""CREATE TABLE IF NOT EXISTS smoke (
                request_id TEXT PRIMARY KEY, request_hash TEXT NOT NULL,
                response TEXT NOT NULL, created INTEGER NOT NULL)""")
    def submit(self, obj):
        result = smoke_result(obj)
        rid, rh = result["request_id"], result["request_sha256"]
        with sqlite3.connect(self.path, timeout=5) as db:
            db.execute("BEGIN IMMEDIATE")
            now = int(time.time())
            db.execute("DELETE FROM smoke WHERE created < ?", (now - RETAIN,))
            old = db.execute("SELECT request_hash,response FROM smoke WHERE request_id=?",
                             (rid,)).fetchone()
            if old:
                need(hmac.compare_digest(old[0], rh), "REQUEST_ID_REUSE_MISMATCH", 409)
                return json.loads(old[1])
            need(db.execute("SELECT count(*) FROM smoke").fetchone()[0] < 512,
                 "SMOKE_STORAGE_LIMIT", 429)
            db.execute("INSERT INTO smoke VALUES(?,?,?,?)",
                       (rid, rh, canonical(result).decode(), now))
        return result
    def status(self, rid):
        with sqlite3.connect(self.path, timeout=5) as db:
            row = db.execute("SELECT response FROM smoke WHERE request_id=? AND created>=?",
                             (rid, int(time.time()) - RETAIN)).fetchone()
        need(row is not None, "REQUEST_NOT_FOUND", 404)
        return json.loads(row[0])

class Auth:
    """One smoke-only principal; no authority over mathematical jobs."""
    def __init__(self, key):
        need(re.fullmatch(r"[A-Za-z0-9_-]{43}", key), "INVALID_SMOKE_KEY", 503)
        self.key = key.encode()
    def matches(self, candidate):
        return isinstance(candidate, str) and hmac.compare_digest(candidate.encode(), self.key)
    def mac(self, purpose, value):
        return hmac.new(self.key, (purpose + ":" + value).encode(), hashlib.sha256).hexdigest()
    def new_session(self):
        value = str(int(time.time()) + TTL) + "." + secrets.token_hex(16)
        return value + "." + self.mac("session", value)
    def valid_session(self, value):
        if not isinstance(value, str) or len(value) > 120:
            return False
        fields = value.split(".")
        if len(fields) != 3:
            return False
        expiry, nonce, signature = fields
        if not re.fullmatch(r"[0-9]{1,12}", expiry) or not NONCE.fullmatch(nonce) or not HEX.fullmatch(signature):
            return False
        now = int(time.time())
        return now < int(expiry) <= now + TTL and hmac.compare_digest(
            signature, self.mac("session", expiry + "." + nonce))

class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 16
    def __init__(self, auth, store):
        self.auth, self.store = auth, store
        self.slots = threading.BoundedSemaphore(8)
        super().__init__(("127.0.0.1", PORT), Handler)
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
    server_version = "SpinalNativeSmoke/0.1"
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
                         "default-src 'none'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")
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
               "<title>SPINAL native API</title><main><h1>SPINAL native API</h1>"
               "<p>Transport test only. Compiler admission disabled.</p>" +
               content + "</main></html>")
        self.respond(status, doc.encode(), "text/html; charset=utf-8")
    def browser(self):
        return "text/html" in self.headers.get("Accept", "")
    def error(self, code, reason):
        self.respond(code, {"error": reason, "compiler_launched": False,
                            "admission_enabled": False, "proof_evidence": False})
    def session(self):
        try:
            jar = SimpleCookie(self.headers.get("Cookie", ""))
            value = jar[COOKIE].value if COOKIE in jar else None
            return value if self.server.auth.valid_session(value) else None
        except (CookieError, ValueError):
            return None
    def bearer(self):
        values = self.headers.get_all("Authorization", [])
        return (len(values) == 1 and values[0].startswith("Bearer ")
                and self.server.auth.matches(values[0][7:]))
    def authenticated(self):
        return self.bearer() or self.session() is not None
    def form(self, result=None):
        session = self.session()
        if not session:
            return ("<form method='post' action='" + FEED + "'>"
                    "<input type='hidden' name='op' value='login'>"
                    "<label>Dedicated smoke access key <input type='password' name='access_key' required></label>"
                    "<button>Sign in</button></form>")
        challenge = secrets.token_hex(16)
        code = "theorem transport_example (p : Prop) : p -> p := fun h => h"
        obj = {"schema": SCHEMA, "operation": "SMOKE", "request_id": "SMOKE-" + challenge,
               "challenge": challenge, "code": code, "code_sha256": sha(code.encode())}
        csrf = self.server.auth.mac("csrf", session)
        content = ("<form method='post' action='" + FEED + "'>"
                   "<input type='hidden' name='op' value='submit'>"
                   "<input type='hidden' name='csrf' value='" + csrf + "'>"
                   "<label>JSON packet<br><textarea name='request_json' rows='16' cols='80' required>" +
                   html.escape(json.dumps(obj, indent=2)) +
                   "</textarea></label><br><button>Submit transport test</button></form>")
        if result:
            content = ("<h2>Exact request result</h2><pre>" +
                       html.escape(json.dumps(result, indent=2)) +
                       "</pre><a href='" + STATUS + "/" +
                       html.escape(result["request_id"], quote=True) +
                       "'>Read status again</a>" + content)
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
            if self.path == STATUS:
                if self.browser():
                    return self.page(200, self.form())
                need(self.authenticated(), "UNAUTHORIZED", 401)
                return self.respond(200, {"service": "SPINAL_NATIVE_SMOKE",
                    "admission_enabled": False, "tail_limit": 15,
                    "compiler_backend": "NOT_INTEGRATED",
                    "classification_ceiling": "TRANSPORT_ONLY"})
            need(self.path.startswith(STATUS + "/"), "UNKNOWN_ROUTE", 404)
            need(self.authenticated(), "UNAUTHORIZED", 401)
            rid = self.path[len(STATUS)+1:]
            need(ID.fullmatch(rid), "REQUEST_ID")
            result = self.server.store.status(rid)
            if self.browser() and self.session():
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
            need(self.path == FEED, "UNKNOWN_ROUTE", 404)
            kind = self.headers.get_content_type()
            if kind == "application/json":
                need(self.bearer(), "UNAUTHORIZED", 401)
                return self.respond(200, self.server.store.submit(decode(self.body())))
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
                need(set(data) == {"op", "access_key"} and
                     self.server.auth.matches(data["access_key"]), "UNAUTHORIZED", 401)
                cookie = (COOKIE + "=" + self.server.auth.new_session() +
                    "; Path=/api/v1/; Secure; HttpOnly; SameSite=Strict; Max-Age=" + str(TTL))
                return self.respond(303, b"", "text/plain", cookie=cookie, location=STATUS)
            session = self.session()
            need(session is not None and hmac.compare_digest(data.get("csrf", "").encode(),
                 self.server.auth.mac("csrf", session).encode()), "UNAUTHORIZED_OR_CSRF", 403)
            need(data.get("op") == "submit" and set(data) ==
                 {"op", "csrf", "request_json"}, "FORM_FIELDS")
            result = self.server.store.submit(decode(data["request_json"].encode()))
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
    key = (Path(args.credentials) / "smoke_key").read_text().strip()
    Server(Auth(key), Store(Path(args.state) / "smoke.sqlite3")).serve_forever()

if __name__ == "__main__":
    main()
