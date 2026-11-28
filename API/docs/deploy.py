#!/usr/bin/env python3
"""Install an isolated native Swagger inspection service on the authorized host."""
import grp
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import pwd
import queue
import re
import signal
import socket
import stat
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

HOST = "v2202607376101477840"
DOMAIN = "randogelion.xyz"
IPV4 = "159.195.58.17"
UNIT = "spinal-api-docs-https.service"
UNIT_PATH = Path("/etc/systemd/system") / UNIT
CONFIG = Path("/etc/spinal-api-docs/Caddyfile")
BASE = Path("/opt/spinal/api-docs")
EXISTING_CONFIG = Path("/etc/caddy/Caddyfile")
EXISTING_CONFIG_SHA = "8d04ff2c02e8dbfa00ac1f62f0afe40e07cfbeb922a869c7e5f8a372897b88b6"
CADDY = Path("/usr/bin/caddy")
OTHER_UNITS = ("caddy.service", "nginx.service", "apache2.service",
               "spinal-native-https.service")
METHODS = {"get", "post", "put", "delete", "patch", "options", "head", "trace"}
EXPECTED = {
    ("/api/v1/reset_target", "post"), ("/api/v1/feed", "post"),
    ("/api/v1/status/{request_id}", "get"), ("/api/v1/reset_local", "post"),
    ("/api/v1/supply_identity", "post"),
}
DEADLINE = None


class Obstruction(Exception):
    pass


def need(condition, code):
    if not condition:
        raise Obstruction(code)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def remaining():
    value = 200 if DEADLINE is None else DEADLINE - time.monotonic()
    need(value > 0, "DEPLOYMENT_DEADLINE")
    return value


def command(argv, timeout=10, ok=(0,), cwd=None):
    try:
        result = subprocess.run(argv, cwd=cwd, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                timeout=min(timeout, remaining()), check=False,
                                env={**os.environ, "PATH": "/usr/sbin:/usr/bin:/sbin:/bin",
                                     "SYSTEMD_PAGER": "", "GIT_TERMINAL_PROMPT": "0"})
    except (OSError, subprocess.TimeoutExpired):
        raise Obstruction("COMMAND_UNAVAILABLE_OR_TIMEOUT")
    need(result.returncode in ok, "COMMAND_FAILED")
    need(len(result.stdout) <= 2 * 1024 * 1024, "COMMAND_OUTPUT_LIMIT")
    return result.stdout


def secure_read(path, limit=2 * 1024 * 1024):
    """Read root-owned regular bytes without following symlinks."""
    for parent in path.parents:
        info = parent.lstat()
        need(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and
             not info.st_mode & 0o022, "UNSAFE_PARENT")
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        info = os.fstat(stream.fileno())
        need(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and
             not info.st_mode & 0o022 and info.st_size <= limit, "UNSAFE_FILE")
        value = stream.read(limit + 1)
    need(len(value) <= limit, "FILE_SIZE_LIMIT")
    return value


def secure_directory(path):
    """Create only isolated directories; never alter pre-existing ownership/modes."""
    if path == path.parent:
        return
    secure_directory(path.parent)
    try:
        path.mkdir(mode=0o755)
        path.chmod(0o755)
    except FileExistsError:
        pass
    info = path.lstat()
    need(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and
         not info.st_mode & 0o022 and info.st_mode & 0o001, "UNSAFE_DIRECTORY")


def fsync_directory(path):
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def create_file(path, raw, mode=0o644):
    """An existing byte-identical owned file is reusable; others are never replaced."""
    secure_directory(path.parent)
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                             mode)
    except FileExistsError:
        need(secure_read(path) == raw, "EXISTING_FILE_CONFLICT")
        return False
    os.fchmod(descriptor, mode)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    fsync_directory(path.parent)
    return True


def service_state(name):
    raw = command(["/usr/bin/systemctl", "show", name, "--no-pager",
                   "--property=LoadState,ActiveState,UnitFileState"],
                  ok=(0, 1, 3, 4))
    values = dict(line.split("=", 1) for line in raw.decode().splitlines() if "=" in line)
    return {"load": values.get("LoadState", "unknown"),
            "active": values.get("ActiveState", "unknown"),
            "enabled": values.get("UnitFileState", "unknown")}


def dns_state():
    result = queue.Queue(maxsize=1)

    def query():
        try:
            rows = socket.getaddrinfo(DOMAIN, 443, socket.AF_UNSPEC, socket.SOCK_STREAM)
            result.put(sorted({str(ipaddress.ip_address(row[4][0])) for row in rows}))
        except (OSError, ValueError):
            result.put(None)

    threading.Thread(target=query, daemon=True).start()
    try:
        return result.get(timeout=min(10, remaining()))
    except queue.Empty:
        return None


def source_files(revision):
    root = Path(__file__).resolve().parents[2]
    head = command(["/usr/bin/git", "rev-parse", "HEAD"], cwd=root).decode().strip()
    need(head == revision, "SOURCE_REVISION_MISMATCH")
    sources = {}
    for name in ("API/docs/index.html", "API/spec/openapi.json", "API/docs/deploy.py"):
        sources[name] = command(["/usr/bin/git", "show", revision + ":" + name], cwd=root)
    need(sources["API/docs/deploy.py"] == Path(__file__).read_bytes(),
         "DEPLOY_SCRIPT_SOURCE_MISMATCH")
    validate_documents(sources["API/docs/index.html"], sources["API/spec/openapi.json"])
    return sources["API/docs/index.html"], sources["API/spec/openapi.json"]


def validate_documents(html, openapi):
    need(b"SwaggerUIBundle" in html and b"url: '/openapi.json'" in html and
         b"supportedSubmitMethods: []" in html and b"validatorUrl: null" in html and
         b"persistAuthorization: false" in html, "DOCS_INSPECTION_POLICY_MISMATCH")
    value = json.loads(openapi)
    operations = {(path, method) for path, entry in value["paths"].items()
                  for method in entry if method in METHODS}
    need(operations == EXPECTED and value["openapi"] == "3.1.0",
         "OPENAPI_CONTRACT_MISMATCH")
    need(value.get("x-status") == "PROPOSED_NOT_IMPLEMENTED",
         "OPENAPI_DESIGN_STATUS_MISMATCH")


def config_bytes(revision):
    release = BASE / "releases" / revision
    return ("""# Managed native Swagger inspection service. Source: """ + revision + """
{
    admin off
    servers {
        timeouts {
            read_header 5s
            read_body 10s
            write 30s
            idle 30s
        }
        max_header_size 16KB
    }
}
randogelion.xyz {
    @docs {
        method GET HEAD
        path /docs /docs/
    }
    handle @docs {
        root * """ + str(release) + """
        rewrite * /index.html
        header X-Content-Type-Options nosniff
        file_server
    }
    @schema {
        method GET HEAD
        path /openapi.json
    }
    handle @schema {
        root * """ + str(release) + """
        header X-Content-Type-Options nosniff
        file_server
    }
    @home {
        method GET HEAD
        path /
    }
    handle @home {
        redir /docs 302
    }
    handle {
        respond "Not found" 404
    }
}
""").encode()


def unit_bytes(revision):
    return ("""# Managed native Swagger inspection service. Source: """ + revision + """
[Unit]
Description=System API Swagger documentation
After=network-online.target
Wants=network-online.target

[Service]
User=caddy
Group=caddy
StateDirectory=spinal-api-docs
Environment=XDG_DATA_HOME=/var/lib/spinal-api-docs/data
Environment=XDG_CONFIG_HOME=/var/lib/spinal-api-docs/config
ExecStart=/usr/bin/caddy run --config /etc/spinal-api-docs/Caddyfile --adapter caddyfile
Restart=on-failure
RestartSec=5
TimeoutStartSec=15
TimeoutStopSec=5
UMask=0077
AmbientCapabilities=CAP_NET_BIND_SERVICE
CapabilityBoundingSet=CAP_NET_BIND_SERVICE
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictSUIDSGID=yes
MemoryMax=256M
TasksMax=64
LimitNOFILE=1024

[Install]
WantedBy=multi-user.target
""").encode()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, file_pointer, code, message, headers, new_url):
        return None


def https_get(path, timeout):
    # The default HTTPS handler verifies the certificate and hostname.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    request = urllib.request.Request("https://" + DOMAIN + path,
                                     headers={"User-Agent": "System-API-Docs-Verification/1"})
    try:
        response = opener.open(request, timeout=timeout)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        body = response.read(2 * 1024 * 1024 + 1)
        need(len(body) <= 2 * 1024 * 1024, "HTTP_BODY_LIMIT")
        return response.status, dict(response.headers.items()), body


def header(headers, name):
    return next((value for key, value in headers.items() if key.lower() == name.lower()), "")


def verify_https(html, openapi, max_seconds=120):
    until = min(time.monotonic() + max_seconds,
                DEADLINE if DEADLINE is not None else float("inf"))
    last = {"docs": False, "openapi": False, "root_redirect": False}
    while time.monotonic() < until:
        try:
            def get(path):
                return https_get(path, min(5, max(0.1, until - time.monotonic())))
            status, headers, body = get("/docs")
            last["docs"] = (status == 200 and
                            header(headers, "Content-Type").startswith("text/html") and
                            sha(body) == sha(html))
            served_html_sha = sha(body)
            status, headers, body = get("/openapi.json")
            last["openapi"] = (status == 200 and
                               header(headers, "Content-Type").startswith("application/json") and
                               sha(body) == sha(openapi))
            served_openapi_sha = sha(body)
            if last["openapi"]:
                validate_documents(html, body)
            status, headers, body = get("/")
            last["root_redirect"] = status == 302 and header(headers, "Location") == "/docs"
            if all(last.values()):
                return {**last, "tls_verified": True, "docs_status": 200,
                        "openapi_status": 200, "root_status": 302,
                        "served_html_sha256": served_html_sha,
                        "served_openapi_sha256": served_openapi_sha,
                        "root_location": "/docs"}
        except (OSError, urllib.error.URLError, TimeoutError, Obstruction, ValueError):
            pass
        if time.monotonic() < until:
            time.sleep(min(2, until - time.monotonic()))
    raise Obstruction("HTTPS_ROUTE_VERIFICATION_FAILED")


def rollback():
    """Only this new unit is stopped and disabled; no old service is touched."""
    global DEADLINE
    DEADLINE = time.monotonic() + 25
    result = {"attempted": True, "stopped": False, "disabled": False}
    for action, key in (("stop", "stopped"), ("disable", "disabled")):
        try:
            command(["/usr/bin/systemctl", action, UNIT], timeout=8)
            result[key] = True
        except Obstruction:
            pass
    try:
        state = service_state(UNIT)
        result["service_state"] = state
        result["stopped"] = result["stopped"] and state["active"] == "inactive"
        result["disabled"] = result["disabled"] and state["enabled"] == "disabled"
        listeners = command(["/usr/bin/ss", "-H", "-ltn",
                             "( sport = :80 or sport = :443 )"], timeout=5)
        result["ports_80_443_closed"] = not listeners.strip()
    except Obstruction:
        result["verification_unavailable"] = True
    return result


def retain_report(report):
    directory = BASE / "reports"
    secure_directory(directory)
    destination = directory / (report["source_revision"] + ".json")
    raw = (json.dumps(report, sort_keys=True, separators=(",", ":")) + "\n").encode()
    need(len(raw) <= 16384, "REPORT_OUTPUT_LIMIT")
    if destination.exists() or destination.is_symlink():
        previous = secure_read(destination, 16384)
        value = json.loads(previous)
        need(value.get("schema") == report["schema"] and
             value.get("source_revision") == report["source_revision"],
             "REPORT_OWNERSHIP_CONFLICT")
        create_file(directory / (report["source_revision"] + "-" + sha(previous)[:16] + ".json"),
                    previous)
        temporary = directory / (report["source_revision"] + ".tmp-" + str(os.getpid()))
        need(create_file(temporary, raw), "REPORT_TEMP_CONFLICT")
        os.replace(temporary, destination)
        fsync_directory(directory)
    else:
        create_file(destination, raw)


def perform(revision, report):
    html, openapi = source_files(revision)
    config, unit = config_bytes(revision), unit_bytes(revision)
    report["hashes"] = {"html_sha256": sha(html), "openapi_sha256": sha(openapi),
                        "config_sha256": sha(config), "unit_sha256": sha(unit)}
    need(sha(secure_read(EXISTING_CONFIG)) == EXISTING_CONFIG_SHA,
         "EXISTING_CADDY_CONFIG_CHANGED")
    info = CADDY.lstat()
    need(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and
         not info.st_mode & 0o022 and info.st_mode & 0o111, "CADDY_BINARY_UNSAFE")
    version = command([str(CADDY), "version"]).decode()
    need(re.match(r"v2\.11\.4(?:\s|$)", version) is not None, "CADDY_VERSION_CHANGED")
    need(pwd.getpwnam("caddy").pw_uid != 0 and grp.getgrnam("caddy").gr_gid != 0,
         "CADDY_IDENTITY_INVALID")
    observed_dns = dns_state()
    report["dns"] = {"matches_authorized_host": observed_dns == [IPV4]}
    need(observed_dns == [IPV4], "DOMAIN_DNS_CHANGED_OR_UNAVAILABLE")
    initial = service_state(UNIT)
    report["initial_service"] = initial
    for other in OTHER_UNITS:
        state = service_state(other)
        need(state["active"] in {"inactive", "failed"} and
             state["load"] in {"loaded", "not-found"}, "COMPETING_HTTPS_SERVICE")
        need(state["enabled"] not in {"enabled", "enabled-runtime", "linked", "linked-runtime", "alias"},
             "COMPETING_HTTPS_SERVICE_ENABLED_" + other.removesuffix(".service").upper().replace("-", "_"))
    release = BASE / "releases" / revision
    wanted = {CONFIG: config, UNIT_PATH: unit, release / "index.html": html,
              release / "openapi.json": openapi}
    exists = [path.exists() or path.is_symlink() for path in wanted]
    if any(exists) or initial["load"] != "not-found":
        need(all(exists) and all(secure_read(path) == data for path, data in wanted.items()),
             "EXISTING_INSTALLATION_CONFLICT")
        need(initial["active"] == "active" and initial["enabled"] == "enabled",
             "OWNED_INSTALLATION_NOT_ACTIVE")
        report["mode"] = "IDEMPOTENT_OBSERVATION"
        report["checks"] = verify_https(html, openapi)
        report["service"] = service_state(UNIT)
        report["existing_caddy_config_preserved"] = (
            sha(secure_read(EXISTING_CONFIG)) == EXISTING_CONFIG_SHA)
        need(report["existing_caddy_config_preserved"], "EXISTING_CADDY_CONFIG_CHANGED")
        return
    listeners = command(["/usr/bin/ss", "-H", "-ltn",
                         "( sport = :80 or sport = :443 )"])
    need(not listeners.strip(), "PUBLIC_PORT_OCCUPIED")
    need(not CONFIG.parent.exists() and not CONFIG.parent.is_symlink(),
         "EXISTING_CONFIG_DIRECTORY_CONFLICT")
    report["mode"] = "FIRST_INSTALL"
    create_file(release / "index.html", html)
    create_file(release / "openapi.json", openapi)
    # Validate the exact candidate before installing or starting a unit.
    candidate = release / "Caddyfile"
    create_file(candidate, config)
    command([str(CADDY), "validate", "--config", str(candidate), "--adapter", "caddyfile"],
            timeout=15)
    # Recheck the observed boundary immediately before mutation.
    need(sha(secure_read(EXISTING_CONFIG)) == EXISTING_CONFIG_SHA,
         "EXISTING_CADDY_CONFIG_CHANGED")
    need(not command(["/usr/bin/ss", "-H", "-ltn",
                      "( sport = :80 or sport = :443 )"]).strip(), "PUBLIC_PORT_OCCUPIED")
    need(service_state(UNIT)["load"] == "not-found", "UNIT_APPEARED_DURING_PREFLIGHT")
    create_file(CONFIG, config)
    need(create_file(UNIT_PATH, unit), "UNIT_APPEARED_DURING_INSTALL")
    report["new_unit_owned"] = True
    command(["/usr/bin/systemctl", "daemon-reload"], timeout=10)
    command(["/usr/bin/systemctl", "enable", UNIT], timeout=10)
    command(["/usr/bin/systemctl", "start", UNIT], timeout=20)
    report["checks"] = verify_https(html, openapi)
    report["service"] = service_state(UNIT)
    need(report["service"]["active"] == "active" and
         report["service"]["enabled"] == "enabled", "DOCS_SERVICE_NOT_ACTIVE_ENABLED")
    need(sha(secure_read(EXISTING_CONFIG)) == EXISTING_CONFIG_SHA,
         "EXISTING_CADDY_CONFIG_CHANGED")
    report["existing_caddy_config_preserved"] = True


def main():
    global DEADLINE
    need(len(sys.argv) == 2 and re.fullmatch(r"[0-9a-f]{40}", sys.argv[1]),
         "EXACT_SOURCE_REVISION_REQUIRED")
    need(os.getuid() == 0 and socket.gethostname().split(".")[0] == HOST,
         "AUTHORIZED_NETCUP_ROOT_REQUIRED")
    revision = sys.argv[1]
    report = {"schema": "api-docs-deployment-v1", "status": "FAIL",
              "host": HOST, "source_revision": revision, "lean_executed": False,
              "existing_api_services_modified": False, "credentials_read": False,
              "api_mutations_enabled": False, "new_unit_owned": False,
              "rollback": {"attempted": False}}
    started = time.monotonic()
    DEADLINE = started + 200
    def deadline_handler(signum, frame):
        raise Obstruction("DEPLOYMENT_DEADLINE")
    signal.signal(signal.SIGALRM, deadline_handler)
    signal.alarm(200)
    try:
        perform(revision, report)
        report["status"] = "PASS"
    except (Obstruction, OSError, ValueError, KeyError, TypeError) as error:
        report["obstruction"] = str(error) if isinstance(error, Obstruction) else "DEPLOYMENT_OBSTRUCTION"
    finally:
        signal.alarm(0)
    if report["status"] != "PASS" and report["new_unit_owned"]:
        report["rollback"] = rollback()
    report["elapsed_seconds"] = round(time.monotonic() - started, 3)
    try:
        retain_report(report)
        report["report_retained"] = True
    except (Obstruction, OSError, ValueError):
        report["report_retained"] = False
        if report["status"] == "PASS":
            report["status"] = "FAIL"
            report["obstruction"] = "REPORT_RETENTION_FAILED"
            if report["new_unit_owned"]:
                report["rollback"] = rollback()
    encoded = json.dumps(report, sort_keys=True, separators=(",", ":"))
    need(len(encoded.encode()) <= 16384, "REPORT_OUTPUT_LIMIT")
    print("API_DOCS_DEPLOYMENT=" + encoded)
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Obstruction as error:
        print("API_DOCS_DEPLOYMENT=" + json.dumps({"status": "FAIL", "obstruction": str(error)}))
        sys.exit(1)
