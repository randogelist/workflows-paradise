#!/usr/bin/env python3
"""CI worker: HTTP client and GitHub readback only. Never invokes Lean or Docker."""
import argparse
import base64
import hashlib
import json
import os
import re
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "http://127.0.0.1:19438"
REPO = "randogelist/workflows-paradise"
LANE = "Leaner_08"
HASH = re.compile(r"[0-9a-f]{64}\Z")
SHA = re.compile(r"[0-9a-f]{40}\Z")
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{2,95}\Z")
LIMIT = 1024 * 1024
SCHEMA = "spinal-native-feed-v5"


class Blocked(Exception):
    pass


def need(ok, reason):
    if not ok:
        raise Blocked(reason)


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(obj):
    return sha(canonical(obj))


def hash_ok(x):
    return isinstance(x, str) and HASH.fullmatch(x) is not None


def gitsha(x):
    return isinstance(x, str) and SHA.fullmatch(x) is not None


def emit(**fields):
    print(canonical(fields).decode(), flush=True)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())


def fetch(url, token=None, body=None):
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    data = None if body is None else canonical(body)
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers)
    try:
        with HTTP.open(req, timeout=12) as r:
            raw = r.read(LIMIT + 1)
            code = r.status
    except urllib.error.HTTPError as e:
        code, raw = e.code, e.read(LIMIT + 1)
    except (OSError, urllib.error.URLError):
        raise Blocked("API_OR_READBACK_UNREACHABLE") from None
    need(len(raw) <= LIMIT, "RESPONSE_SIZE")
    try:
        value = json.loads(raw)
    except (ValueError, UnicodeError):
        raise Blocked("NON_JSON_RESPONSE") from None
    need(isinstance(value, dict), "INVALID_RESPONSE")
    return code, value


def api(path, token=None, body=None):
    return fetch(BASE + path, token, body)


def github(path, token):
    code, result = fetch("https://api.github.com/repos/" + path, token)
    need(code == 200, "GITHUB_READBACK_UNAVAILABLE")
    return result


def read_event(path):
    need(path.stat().st_size <= 65536, "EVENT_SIZE")
    event = json.loads(path.read_bytes())
    need(isinstance(event, dict) and event.get("schema") == "spinal-gpt-smoke-event-v1"
         and event.get("event_id") == path.stem and ID.fullmatch(path.stem)
         and event.get("mode") in ("PROBE", "RUN"), "INVALID_EVENT")
    if event["mode"] == "PROBE":
        need(set(event) == {"schema", "event_id", "mode"}, "INVALID_PROBE")
    else:
        need(set(event) == {"schema", "event_id", "mode", "seed", "assignment"},
             "INVALID_RUN")
        need(type(event["seed"]) is int and 0 <= event["seed"] < 2**53, "INVALID_SEED")
    return event


def probe(token):
    code, _ = api("/api/v1/status/GPT-SMOKE-PROBE")
    emit(stage="UNAUTHENTICATED_STATUS", http_status=code)
    need(code == 401, "UNAUTHENTICATED_GATE_NOT_VERIFIED")
    if not token:
        emit(status="PROBE_AUTH_GATE_ONLY", obstruction="DEDICATED_SMOKE_TOKEN_NOT_PROVISIONED",
             compiler_launched=False, proof_evidence=False)
        return
    code, response = api("/api/v1/status/GPT-SMOKE-PROBE", token)
    emit(stage="AUTHENTICATED_STATUS", http_status=code)
    if code == 503:
        raise Blocked("AUTHORITATIVE_MANAGER_UNAVAILABLE")
    need(code == 404, "UNEXPECTED_PROBE_STATUS")
    emit(status="AUTHENTICATED_UNKNOWN_REQUEST_REJECTED", proof_evidence=False)


def check_status(body, feed):
    need(body.get("schema") == "spinal-native-status-v5" and
         body.get("request_id") == feed["request_id"] and
         body.get("worker_id") == LANE and
         body.get("operation") == feed["operation"] and
         body.get("request_sha256") == digest(feed) and
         all(body.get(k) == feed[k] for k in ("contract_sha256","lease_sha256",
               "generation","workspace_epoch","library_lock_sha256")),
         "STATUS_IDENTITY_MISMATCH")
    lines = body.get("last_output_lines")
    need(isinstance(lines, list) and len(lines) <= 15 and
         all(isinstance(x, str) for x in lines) and
         type(body.get("sequence")) is int and body["sequence"] >= 0,
         "STATUS_SHAPE")
    # Do not print raw source/logs or credentials. Exact tail length only.
    emit(stage=body.get("stage"), status=body.get("status"),
         sequence=body["sequence"], tail_lines=len(lines),
         request_id=feed["request_id"])


def submit_and_poll(route, feed, token, terminal):
    code, response = api(route, token, feed)
    if code >= 400:
        emit(stage="SUBMIT_REJECTED", http_status=code, request_id=feed["request_id"])
        raise Blocked("MANAGER_REQUEST_REJECTED")
    need(code in (200, 202), "UNEXPECTED_HTTP_STATUS")
    check_status(response, feed)
    seq = response["sequence"]
    deadline = time.monotonic() + 240
    while response.get("status") != terminal:
        need(response.get("status") not in ("FAILED_RETAINED","BLOCKED","INTERRUPTED","WORK_FAILED"),
             "WORKER_TERMINAL_FAILURE")
        need(time.monotonic() < deadline, "POLL_WINDOW_EXPIRED_RETAIN_REQUEST")
        time.sleep(3)
        code, response = api("/api/v1/status/" + feed["request_id"], token)
        need(code == 200, "POLL_UNAVAILABLE_RETAIN_REQUEST")
        check_status(response, feed)
        need(response["sequence"] >= seq, "STALE_STATUS")
        seq = response["sequence"]
    return response


def make_code(seed):
    # The fixed endpoint module is locked by the independently approved
    # assignment. Only local names/number of constructive helper steps vary.
    suffix = hashlib.sha256(str(seed).encode("ascii")).hexdigest()[:12]
    n = 1 + int(suffix[:2], 16) % 4
    lines = ["import SpinalSmoke.Endpoints", "", "namespace SpinalSmoke",
             "theorem bridge : A → B := by", "  intro h p q hpq",
             "  have step_" + suffix + "_0 : q ∧ p := ⟨hpq.2, hpq.1⟩"]
    for i in range(1, n):
        lines.append(f"  have step_{suffix}_{i} : q ∧ p := step_{suffix}_{i-1}")
    lines += [f"  exact h q p step_{suffix}_{n-1}", "end SpinalSmoke", ""]
    return "\n".join(lines)


def verify_flag(closure, data, a, git_token):
    need(isinstance(closure, dict) and isinstance(data, dict), "MISSING_CLOSURE")
    flag = data.get("branch_flag")
    need(isinstance(flag, dict), "BRANCH_FLAG_MISSING")
    need(flag.get("project_repository") == a["repository"] and
         flag.get("assigned_branch") == a["branch"] and
         flag.get("flag_path") == ".spinal/UNCONDITIONAL.json" and
         flag.get("unconditional_flag") is True and
         flag.get("remote_readback_verified") is True and
         flag.get("evidence_status") == "FROZEN_UNCONDITIONAL" and
         flag.get("source_commit") == closure.get("source_commit") and
         flag.get("source_tree") == closure.get("source_tree") and
         all(gitsha(flag.get(k)) for k in ("source_commit","source_tree","flag_commit","flag_tree")) and
         all(hash_ok(flag.get(k)) for k in ("flag_sha256","flag_verification_receipt_sha256","contract_sha256")),
         "FLAG_SCOPE_OR_EVIDENCE_MISMATCH")
    repo = a["repository"]
    branch = urllib.parse.quote(a["branch"], safe="/")
    head = github(repo + "/git/ref/heads/" + branch, git_token)
    need(head.get("object", {}).get("sha") == flag["flag_commit"], "FLAG_NOT_CURRENT_HEAD")
    fc = github(repo + "/git/commits/" + flag["flag_commit"], git_token)
    need(fc.get("tree", {}).get("sha") == flag["flag_tree"] and
         [p.get("sha") for p in fc.get("parents", [])] == [flag["source_commit"]],
         "FLAG_COMMIT_PARENT_MISMATCH")
    delta = github(repo + "/compare/" + flag["source_commit"] + "..." + flag["flag_commit"], git_token)
    need(delta.get("ahead_by") == 1 and delta.get("behind_by") == 0 and
         [x.get("filename") for x in delta.get("files", [])] == [flag["flag_path"]],
         "FLAG_NOT_METADATA_ONLY")
    sc = github(repo + "/git/commits/" + flag["source_commit"], git_token)
    need(sc.get("tree", {}).get("sha") == flag["source_tree"], "SOURCE_TREE_MISMATCH")
    file = github(repo + "/contents/" + flag["flag_path"] + "?ref=" + flag["flag_commit"], git_token)
    need(file.get("encoding") == "base64" and file.get("type") == "file", "FLAG_BYTES_UNAVAILABLE")
    raw = base64.b64decode("".join(file["content"].split()), validate=True)
    need(sha(raw) == flag["flag_sha256"], "FLAG_BYTES_MISMATCH")
    rec = json.loads(raw)
    need(rec.get("schema") == "spinal-branch-unconditional-flag-v1" and
         rec.get("unconditional_flag") is True and
         rec.get("evidence_status") == "FROZEN_UNCONDITIONAL" and
         rec.get("project_repository") == repo and rec.get("assigned_branch") == a["branch"] and
         all(rec.get(k) == closure.get(k) for k in ("source_commit","source_tree","bundle_sha256","final_receipt_sha256","registry_index_sha256")) and
         rec.get("contract_sha256") == flag["contract_sha256"], "FLAG_RECORD_MISMATCH")
    return flag, rec


def run(event, token, git_token, output):
    need(token and git_token, "DEDICATED_CREDENTIALS_REQUIRED")
    a = event["assignment"]
    need(isinstance(a, dict) and set(a) == {
        "repository","branch","assignment_sha256","old_scope","baseline_inventory",
        "environment_lock_sha256","expected_contract_sha256"}, "ASSIGNMENT_FIELDS")
    need(isinstance(a["repository"], str) and re.fullmatch(r"randogelist/[A-Za-z0-9._-]+", a["repository"]) and
         a["repository"] != REPO and
         isinstance(a["branch"], str) and re.fullmatch(r"smoke/[A-Za-z0-9._-]+", a["branch"]),
         "DEDICATED_EXTERNAL_SMOKE_BRANCH_REQUIRED")
    for k in ("assignment_sha256","environment_lock_sha256","expected_contract_sha256"):
        need(hash_ok(a[k]), "ASSIGNMENT_HASH")
    scope = a["old_scope"]
    need(isinstance(scope, dict) and set(scope) == {
        "contract_sha256","lease_sha256","generation","workspace_epoch","library_lock_sha256"}
        and scope["contract_sha256"] is None and scope["lease_sha256"] is None
        and hash_ok(scope["library_lock_sha256"])
        and type(scope["generation"]) is int and scope["generation"] >= 0
        and type(scope["workspace_epoch"]) is int and scope["workspace_epoch"] >= 0,
        "DEDICATED_IDLE_UNASSIGNED_LANE_REQUIRED")
    inventory = a["baseline_inventory"]
    need(isinstance(inventory, dict) and 1 <= len(inventory) <= 64 and
         all(isinstance(p, str) and re.fullmatch(r"[A-Za-z0-9_.+/-]+", p) and
             all(s not in ("",".","..") for s in p.split("/")) and hash_ok(h)
             for p,h in inventory.items()) and
         "SpinalSmoke/Endpoints.lean" in inventory,
         "BASELINE_INVENTORY")
    prefix = event["event_id"]
    need(len(prefix) <= 75, "EVENT_ID_TOO_LONG")
    common = {"schema":SCHEMA,"worker_id":LANE}
    reset = dict(common, operation="RESET_TARGET", request_id=prefix+"-target",
                 **scope, target_assignment_sha256=a["assignment_sha256"])
    r = submit_and_poll("/api/v1/reset_target", reset, token, "RESET_COMPLETE")
    active = r.get("data", {}).get("active_workspace", {})
    need(active.get("assignment_sha256") == a["assignment_sha256"] and
         active.get("contract_sha256") == a["expected_contract_sha256"] and
         active.get("toolchain") == "leanprover/lean4:v4.33.0" and
         active.get("source_inventory_sha256") == digest(inventory) and
         hash_ok(active.get("lease_sha256")) and hash_ok(active.get("library_lock_sha256")) and
         type(active.get("generation")) is int and active["generation"] > scope["generation"] and
         type(active.get("workspace_epoch")) is int and active["workspace_epoch"] > scope["workspace_epoch"],
         "RESET_ASSIGNMENT_MISMATCH")
    new_scope = {k:active[k] for k in scope}
    rid = prefix+"-proof"
    path = "SpinalSmoke/Bridge.lean"
    code = make_code(event["seed"])
    new = dict(inventory)
    code_hash = sha(code.encode("utf-8"))
    new[path] = code_hash
    packet = {"schema":"spinal-code-packet-v1","request_id":rid,
              "lease_sha256":new_scope["lease_sha256"],
              "base_inventory_sha256":digest(inventory),"resulting_inventory_sha256":digest(new),
              "environment_lock_sha256":a["environment_lock_sha256"],
              "toolchain":"leanprover/lean4:v4.33.0","dependency_mode":"CACHE_ONLY",
              "files":[{"path":path,"action":"replace" if path in inventory else "add",
                        "prior_sha256":inventory.get(path),"new_sha256":code_hash,"code":code}],
              "cmd":{"operation":"BUILD","modules":["SpinalSmoke.Bridge"]}}
    feed = dict(common, operation="COMPILE", request_id=rid, **new_scope,
                packet_sha256=digest(packet),packet=packet)
    emit(stage="SEEDED_SOURCE_PREPARED", seed=event["seed"], source_sha256=code_hash)
    result = submit_and_poll("/api/v1/feed", feed, token, "BRIDGE-CLOSED")
    c = result.get("closure")
    need(isinstance(c, dict) and c.get("final_status") == "NETCUP_FINAL_PASS" and
         c.get("publication_status") == "NETCUP_PUBLISHED_BINARY" and
         c.get("bridge_status") == "FROZEN_UNCONDITIONAL" and
         all(hash_ok(c.get(k)) for k in ("bundle_sha256","registry_index_sha256","final_receipt_sha256")),
         "MATCHING_CLOSURE_REQUIRED")
    flag, rec = verify_flag(c, result.get("data"), a, git_token)
    need(flag["contract_sha256"] == new_scope["contract_sha256"] and
         rec.get("trigger_request_id") == rid and rec.get("trigger_request_sha256") == digest(feed)
         and rec.get("lease_sha256") == new_scope["lease_sha256"] and
         rec.get("generation") == new_scope["generation"] and
         rec.get("workspace_epoch") == new_scope["workspace_epoch"] and
         rec.get("library_lock_sha256") == new_scope["library_lock_sha256"],
         "FLAG_REQUEST_BINDING")
    summary = {"status":"SMOKE_CLOSURE_OBSERVED","seed":event["seed"],
               "request_id":rid,"submitted_source_sha256":code_hash,
               "source_commit":c["source_commit"],"flag_commit":flag["flag_commit"],
               "bundle_sha256":c["bundle_sha256"],"flag_sha256":flag["flag_sha256"],
               "final_receipt_sha256":c["final_receipt_sha256"],
               "registry_index_sha256":c["registry_index_sha256"],
               "release_state":result.get("release_state"),
               "ci_compiler_execution":False,
               "classification":"OBSERVATION_ONLY_NOT_INDEPENDENT_KERNEL_CERTIFICATION"}
    output.write_bytes(canonical(summary)+b"\n")
    emit(**summary)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("event",type=Path)
    p.add_argument("output",type=Path)
    args=p.parse_args()
    need(os.uname().nodename.split(".")[0]=="v2202607376101477840" and
         os.getuid()!=0, "AUTHORIZED_UNPRIVILEGED_RUNNER_REQUIRED")
    event=read_event(args.event)
    token=os.environ.get("SPINAL_SMOKE_TOKEN","")
    if token:
        need(re.fullmatch(r"[A-Za-z0-9_-]{43,128}",token), "INVALID_SMOKE_TOKEN")
    if event["mode"]=="PROBE":
        seed=secrets.randbits(48)
        emit(stage="SEEDED_SOURCE_PREPARED_NOT_SUBMITTED", seed=seed,
             source_sha256=sha(make_code(seed).encode("utf-8")),
             proof_evidence=False)
        probe(token)
    else:
        run(event,token,os.environ.get("SPINAL_SMOKE_GIT_READ_TOKEN",""),args.output)


if __name__=="__main__":
    try:
        main()
    except Blocked as e:
        emit(status="BLOCKED", reason=str(e), ci_compiler_execution=False, proof_evidence=False)
        raise SystemExit(1) from None
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        emit(status="BLOCKED",reason="INVALID_OR_UNAVAILABLE_EVIDENCE",ci_compiler_execution=False,proof_evidence=False)
        raise SystemExit(1) from None
