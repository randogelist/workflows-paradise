"""SPINAL native v6 mode-bound ingress candidate. No compiler, queue, Git or Docker authority."""
import argparse
import hashlib
import hmac
import json
import os
import re
import socket
import struct
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

LANES = tuple(f"Leaner_{i:02d}" for i in range(1, 9))
FEED = "/api/v1/feed"
STATUS = "/api/v1/status/"
RESET_TARGET = "/api/v1/reset_target"
RESET_LOCAL = "/api/v1/reset_local"
SUPPLY_IDENTITY = "/api/v1/supply_identity"
SOCKET = "/run/spinal/native-manager-v6.sock"
LIMIT = 1024 * 1024
PACKET_LIMIT = 512 * 1024
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{2,95}\Z")
HEX = re.compile(r"[a-f0-9]{64}\Z")
SHA = re.compile(r"[a-f0-9]{40}\Z")
MODULE = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)*\Z")
PATH = re.compile(r"[A-Za-z0-9_.+/-]{1,512}\Z")
TOOLCHAIN = re.compile(r"leanprover/lean4:v[0-9]+\.[0-9]+\.[0-9]+(?:-rc[0-9]+)?\Z")
OPS = ("COMPILE", "RESET_TARGET", "RESET_LOCAL", "SUPPLY_IDENTITY")
MODES = ("BRIDGE", "ROOT")
IDENTITY = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,191}\Z")
VERSION = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,63}\Z")
PINNED_TOOLCHAIN = "leanprover/lean4:v4.33.0"
STATES = ("RECEIVED", "QUEUED", "RUNNING", "NETCUP_WORK_PASS",
          "WORK_FAILED", "CLOSING", "BRIDGE-CLOSED", "ROOT-CLOSED", "COMPLETE",
          "FAILED_RETAINED", "BLOCKED", "INTERRUPTED", "RESETTING", "RESET_COMPLETE", "SUPPLYING", "IDENTITY_SUPPLIED")
REQUEST_SCHEMA = "spinal-native-feed-v6"
IPC_SCHEMA = "spinal-native-manager-ipc-v4"
STATUS_SCHEMA = "spinal-native-status-v6"


class Reject(Exception):
    def __init__(self, reason, status=400):
        self.reason, self.status = reason, status


def require(ok, reason, status=400):
    if not ok:
        raise Reject(reason, status)


def matches(pattern, value):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def fields(value, expected):
    require(isinstance(value, dict) and set(value) == set(expected), "INVALID_FIELDS")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def unique_pairs(pairs):
    result = {}
    for k, v in pairs:
        require(k not in result, "DUPLICATE_JSON_KEY")
        result[k] = v
    return result


def no_constant(_):
    raise Reject("INVALID_JSON_CONSTANT")


def decode(raw, limit=LIMIT):
    require(0 < len(raw) <= limit, "INVALID_SIZE", 413)
    try:
        return json.loads(raw.decode("utf-8", "strict"),
                          object_pairs_hook=unique_pairs, parse_constant=no_constant)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise Reject("INVALID_JSON") from exc


def valid_path(path):
    return (matches(PATH, path) and path.endswith(".lean") and
            all(p not in ("", ".", "..") and not p.startswith(".")
                for p in path.split("/")) and
            path.split("/")[-1].lower() != "lakefile.lean")


def hash_field(obj, name):
    require(matches(HEX, obj.get(name)), "INVALID_" + name.upper())




def validate_packet(packet, feed):
    fields(packet, ("schema", "request_id", "lease_sha256",
                    "base_inventory_sha256", "resulting_inventory_sha256",
                    "environment_lock_sha256", "toolchain", "dependency_mode",
                    "files", "cmd"))
    require(packet["schema"] == "spinal-code-packet-v1" and
            packet["request_id"] == feed["request_id"] and
            packet["lease_sha256"] == feed["lease_sha256"],
            "PACKET_SCOPE_MISMATCH")
    for k in ("base_inventory_sha256", "resulting_inventory_sha256",
              "environment_lock_sha256"):
        hash_field(packet, k)
    require(packet["dependency_mode"] == "CACHE_ONLY" and
            packet["toolchain"] == PINNED_TOOLCHAIN, "INVALID_ENVIRONMENT")
    require(len(canonical(packet)) <= PACKET_LIMIT and
            digest(packet) == feed["packet_sha256"], "PACKET_HASH_OR_SIZE")
    cmd = packet["cmd"]
    fields(cmd, ("operation", "modules"))
    modules = cmd["modules"]
    require(cmd["operation"] in ("CHECK", "BUILD", "NATIVE") and
            isinstance(modules, list) and 1 <= len(modules) <= 20 and
            all(matches(MODULE, m) and len(m) <= 256 for m in modules) and
            len(set(modules)) == len(modules) and
            (cmd["operation"] != "CHECK" or len(modules) == 1),
            "INVALID_COMMAND")
    rows = packet["files"]
    require(isinstance(rows, list) and len(rows) <= 256, "INVALID_AMENDMENTS")
    seen = set()
    for row in rows:
        fields(row, ("path", "action", "prior_sha256", "new_sha256", "code"))
        path, action = row["path"], row["action"]
        require(valid_path(path) and path not in seen, "INVALID_LEAN_PATH")
        seen.add(path)
        require(action in ("add", "replace", "delete"), "INVALID_ACTION")
        if action == "add":
            require(row["prior_sha256"] is None, "ADD_PRIOR_HASH")
        else:
            hash_field(row, "prior_sha256")
        if action == "delete":
            require(row["new_sha256"] is None and row["code"] is None,
                    "DELETE_PAYLOAD")
        else:
            hash_field(row, "new_sha256")
            require(isinstance(row["code"], str), "CODE_REQUIRED")
            try:
                data = row["code"].encode("utf-8", "strict")
            except UnicodeError as exc:
                raise Reject("INVALID_CODE_ENCODING") from exc
            require(b"\x00" not in data and len(data) <= PACKET_LIMIT and
                    hashlib.sha256(data).hexdigest() == row["new_sha256"],
                    "CODE_HASH_OR_SIZE")


def validate_scope(obj, allow_unassigned=False):
    require((obj["construction_mode"] is None and obj["contract_sha256"] is None and allow_unassigned) or
            (obj["construction_mode"] in MODES and matches(HEX, obj["contract_sha256"])),
            "INVALID_CONSTRUCTION_MODE")
    require(type(obj["generation"]) is int and
            0 <= obj["generation"] < 2**53 and
            type(obj["workspace_epoch"]) is int and
            0 <= obj["workspace_epoch"] < 2**53, "INVALID_FENCE")
    if allow_unassigned and obj["contract_sha256"] is None:
        require(obj["lease_sha256"] is None, "UNASSIGNED_LEASE_MISMATCH")
    else:
        hash_field(obj, "contract_sha256")
        hash_field(obj, "lease_sha256")
        require(obj["generation"] >= 1, "INVALID_GENERATION")


def validate_feed(obj, lane, expected_op="COMPILE"):
    common = ("schema", "operation", "request_id", "worker_id",
              "contract_sha256", "lease_sha256", "generation", "workspace_epoch",
              "library_lock_sha256", "construction_mode")
    if expected_op == "COMPILE":
        fields(obj, common + ("packet_sha256", "packet"))
    elif expected_op == "RESET_TARGET":
        fields(obj, common + ("target_assignment_sha256", "target_construction_mode"))
    elif expected_op == "RESET_LOCAL":
        fields(obj, common)
    elif expected_op == "SUPPLY_IDENTITY":
        fields(obj, common + ("identity_id", "identity_version",
                              "expected_package_sha256", "expected_source_inventory_sha256"))
    else:
        raise Reject("OPERATION_NOT_ALLOWED")
    require(obj["operation"] == expected_op and obj["schema"] == REQUEST_SCHEMA
            and matches(ID, obj["request_id"]), "INVALID_FEED_IDENTITY")
    require(obj["worker_id"] == lane and lane in LANES, "LANE_MISMATCH", 403)
    validate_scope(obj, allow_unassigned=expected_op == "RESET_TARGET")
    hash_field(obj, "library_lock_sha256")
    if expected_op == "COMPILE":
        hash_field(obj, "packet_sha256")
        validate_packet(obj["packet"], obj)
    if expected_op == "SUPPLY_IDENTITY":
        require(matches(IDENTITY, obj["identity_id"]) and
                (obj["identity_version"] is None or
                 matches(VERSION, obj["identity_version"])), "INVALID_IDENTITY")
        require(obj["expected_package_sha256"] is None or
                matches(HEX, obj["expected_package_sha256"]), "INVALID_PACKAGE")
        hash_field(obj, "expected_source_inventory_sha256")
    if expected_op == "RESET_TARGET":
        # Null leaves the default workspace unassigned. Non-null references an
        # independently authorized immutable assignment, never caller authority.
        require(obj["target_assignment_sha256"] is None or
                matches(HEX, obj["target_assignment_sha256"]), "INVALID_ASSIGNMENT")
        require((obj["target_assignment_sha256"] is None and obj["target_construction_mode"] is None) or
                (matches(HEX, obj["target_assignment_sha256"]) and obj["target_construction_mode"] in MODES),
                "INVALID_TARGET_CONSTRUCTION_MODE")
    return obj

class Auth:
    """Administrator-provisioned, separate from smoke and legacy relay keys."""
    def __init__(self, path):
        cfg = decode(Path(path).read_bytes())
        fields(cfg, ("schema", "principals"))
        require(cfg["schema"] == "spinal-native-principals-v1" and
                isinstance(cfg["principals"], list) and
                1 <= len(cfg["principals"]) <= 64, "INVALID_PRINCIPALS")
        self.rows = []
        seen_tokens, seen_principals = set(), set()
        for row in cfg["principals"]:
            fields(row, ("principal_id", "worker_id", "token_sha256"))
            principal, lane, token = (row["principal_id"], row["worker_id"],
                                      row["token_sha256"])
            require(matches(ID, principal) and lane in LANES and
                    matches(HEX, token) and token not in seen_tokens and
                    (principal, lane) not in seen_principals, "INVALID_PRINCIPAL")
            seen_tokens.add(token)
            seen_principals.add((principal, lane))
            self.rows.append((principal, lane, token))

    def identify(self, value):
        require(isinstance(value, str) and value.startswith("Bearer "),
                "UNAUTHORIZED", 401)
        token = value[7:]
        require(re.fullmatch(r"[A-Za-z0-9_-]{43,128}", token) is not None,
                "UNAUTHORIZED", 401)
        hashed = hashlib.sha256(token.encode("ascii")).hexdigest()
        found = None
        for principal, lane, expected in self.rows:
            if hmac.compare_digest(hashed, expected):
                found = (principal, lane)
        require(found is not None, "UNAUTHORIZED", 401)
        return found


def exact_read(sock, n):
    parts = bytearray()
    while len(parts) < n:
        data = sock.recv(n - len(parts))
        if not data:
            raise OSError("incomplete IPC")
        parts.extend(data)
    return bytes(parts)


def receive(sock):
    length = struct.unpack("!I", exact_read(sock, 4))[0]
    require(0 < length <= LIMIT, "IPC_SIZE", 503)
    return decode(exact_read(sock, length))


def send(sock, obj):
    data = canonical(obj)
    require(0 < len(data) <= LIMIT, "IPC_SIZE", 503)
    sock.sendall(struct.pack("!I", len(data)) + data)


def peer_uid(sock):
    return struct.unpack("3i", sock.getsockopt(socket.SOL_SOCKET,
                                              socket.SO_PEERCRED, 12))[1]


def validate_envelope(obj):
    fields(obj, ("schema", "principal_id", "worker_id", "method", "request_id", "feed"))
    require(obj["schema"] == IPC_SCHEMA and matches(ID, obj["principal_id"]) and
            obj["worker_id"] in LANES and matches(ID, obj["request_id"]),
            "IPC_IDENTITY")
    operations = {"FEED": "COMPILE", "RESET_TARGET": "RESET_TARGET",
                  "RESET_LOCAL": "RESET_LOCAL", "SUPPLY_IDENTITY": "SUPPLY_IDENTITY"}
    if obj["method"] in operations:
        validate_feed(obj["feed"], obj["worker_id"], operations[obj["method"]])
        require(obj["feed"]["request_id"] == obj["request_id"], "IPC_REQUEST_MISMATCH")
    else:
        require(obj["method"] == "STATUS" and obj["feed"] is None, "IPC_METHOD")
    return obj

def validate_snap(body):
    data = body["data"]
    require(isinstance(data, dict) and isinstance(data.get("snap"), dict),
            "IPC_SNAP_MISSING", 503)
    snap = data["snap"]
    fields(snap, ("snap_kind", "construction_mode", "contract_sha256", "lease_sha256", "generation", "workspace_epoch", "trigger_request_id", "trigger_request_sha256", "candidate_inventory_sha256", "work_audit_receipt_sha256", "closure_id"))
    require(body["operation"] == "COMPILE" and
            snap["snap_kind"] == body["construction_mode"] + "_SNAP" and
            all(snap[k] == body[k] for k in ("construction_mode", "contract_sha256",
                     "lease_sha256", "generation", "workspace_epoch")) and
            snap["trigger_request_id"] == body["request_id"] and
            snap["trigger_request_sha256"] == body["request_sha256"] and
            all(matches(HEX, snap[k]) for k in ("candidate_inventory_sha256",
                         "work_audit_receipt_sha256", "closure_id")),
            "IPC_SNAP_MISMATCH", 503)
    require(snap["closure_id"] == digest({"schema": "spinal-construction-snap-v1",
            **{k:v for k,v in snap.items() if k != "closure_id"}}), "IPC_SNAP_DIGEST", 503)
    return snap


def validate_archive(archive):
    fields(archive, ("archive_id", "image_id", "docker_save_sha256", "docker_save_bytes", "publication_reference", "publication_readback_receipt_sha256", "readback_verified"))
    require(all(matches(HEX, archive[k]) for k in ("archive_id", "docker_save_sha256",
                       "publication_readback_receipt_sha256")) and
            isinstance(archive["image_id"], str) and
            re.fullmatch(r"sha256:[0-9a-f]{64}", archive["image_id"]) is not None and
            type(archive["docker_save_bytes"]) is int and archive["docker_save_bytes"] > 0 and
            isinstance(archive["publication_reference"], str) and
            1 <= len(archive["publication_reference"]) <= 512 and
            archive["readback_verified"] is True, "IPC_ARCHIVE_UNVERIFIED", 503)


def validate_reply(reply, envelope):
    """Verify transport binding and shape, not mathematical proof evidence."""
    fields(reply, ("schema", "principal_id", "worker_id", "request_id",
                   "http_status", "body"))
    require(reply["schema"] == IPC_SCHEMA and all(
        reply[k] == envelope[k] for k in ("principal_id", "worker_id", "request_id")),
        "IPC_RESPONSE_SCOPE", 503)
    status, body = reply["http_status"], reply["body"]
    require(type(status) is int and status in (200, 202, 400, 403, 404, 409, 429, 503)
            and isinstance(body, dict), "IPC_RESPONSE_STATUS", 503)
    if status >= 400:
        require(set(body) == {"error"} and isinstance(body["error"], str) and
                re.fullmatch(r"[A-Z][A-Z0-9_]{2,95}", body["error"]) is not None,
                "IPC_ERROR_SHAPE", 503)
        return status, body
    fields(body, ("schema", "request_id", "worker_id", "operation",
                  "request_sha256", "contract_sha256", "lease_sha256", "generation",
                  "workspace_epoch", "library_lock_sha256", "status", "stage", "sequence", "observed_at_utc", "last_output_lines",
                  "total_output_lines", "earlier_lines_omitted",
                  "release_state", "closure", "data", "construction_mode"))
    require(body["schema"] == STATUS_SCHEMA and
            body["request_id"] == envelope["request_id"] and
            body["worker_id"] == envelope["worker_id"] and body["operation"] in OPS and
            matches(HEX, body["request_sha256"]) and body["status"] in STATES and
            isinstance(body["stage"], str) and
            re.fullmatch(r"[A-Z][A-Z0-9_-]{2,63}", body["stage"]) is not None and
            type(body["sequence"]) is int and body["sequence"] >= 0 and
            isinstance(body["observed_at_utc"], str) and
            re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?Z", body["observed_at_utc"]) is not None and
            body["release_state"] in ("NOT_APPLICABLE", "HELD", "RELEASE_PENDING", "RELEASED") and
            isinstance(body["last_output_lines"], list) and len(body["last_output_lines"]) <= 15 and
            all(isinstance(x, str) and len(x) <= 2048 and
                "\n" not in x and "\r" not in x and "\x00" not in x
                for x in body["last_output_lines"]) and
            type(body["total_output_lines"]) is int and
            type(body["earlier_lines_omitted"]) is int and
            body["total_output_lines"] >= len(body["last_output_lines"]) and
            body["earlier_lines_omitted"] == body["total_output_lines"] - len(body["last_output_lines"]) and
            (body["data"] is None or (isinstance(body["data"], dict) and
                                      len(canonical(body["data"])) <= 256 * 1024)),
            "IPC_STATUS_SHAPE", 503)
    validate_scope(body, allow_unassigned=body["operation"] == "RESET_TARGET")
    hash_field(body, "library_lock_sha256")
    if body["operation"] == "COMPILE":
        require(body["release_state"] != "NOT_APPLICABLE" and
                body["status"] not in ("RESETTING", "RESET_COMPLETE", "SUPPLYING", "IDENTITY_SUPPLIED"),
                "IPC_COMPILE_SCOPE", 503)
    elif body["operation"] == "SUPPLY_IDENTITY":
        require(body["release_state"] == "HELD" and
                body["status"] in ("RECEIVED", "QUEUED", "SUPPLYING",
                                    "IDENTITY_SUPPLIED", "BLOCKED",
                                    "FAILED_RETAINED", "INTERRUPTED"),
                "IPC_SUPPLY_STATUS", 503)
    else:
        require(body["status"] in ("RECEIVED", "QUEUED", "RUNNING", "RESETTING",
                                    "RESET_COMPLETE", "BLOCKED", "FAILED_RETAINED",
                                    "INTERRUPTED"), "IPC_RESET_STATUS", 503)
    if envelope["method"] != "STATUS":
        feed = envelope["feed"]
        require(body["request_sha256"] == digest(feed) and
                body["operation"] == feed["operation"] and
                all(body[k] == feed[k] for k in ("contract_sha256", "lease_sha256",
                                                "generation", "workspace_epoch", "library_lock_sha256", "construction_mode")),
                "IPC_FEED_MISMATCH", 503)
    if body["status"] == "RESET_COMPLETE":
        # Top-level scope identifies the old request. New fence is separate.
        fields(body["data"], ("active_workspace",))
        active = body["data"]["active_workspace"]
        fields(active, ("contract_sha256", "lease_sha256", "generation",
                        "workspace_epoch", "toolchain", "source_inventory_sha256",
                        "assignment_sha256", "library_lock_sha256", "construction_mode"))
        validate_scope(active, allow_unassigned=body["operation"] == "RESET_TARGET")
        hash_field(active, "library_lock_sha256")
        require(active["toolchain"] == PINNED_TOOLCHAIN and
                matches(HEX, active["source_inventory_sha256"]) and
                active["workspace_epoch"] > body["workspace_epoch"] and
                (active["assignment_sha256"] is None or matches(HEX, active["assignment_sha256"])),
                "IPC_RESET_RESULT", 503)
        if body["operation"] == "RESET_LOCAL":
            require(all(active[k] == body[k] for k in ("contract_sha256", "lease_sha256",
                                                      "generation", "construction_mode")) and
                    matches(HEX, active["assignment_sha256"]), "IPC_TARGET_CHANGED", 503)
        else:
            require(active["generation"] > body["generation"] and
                    ((active["assignment_sha256"] is None) ==
                     (active["contract_sha256"] is None)), "IPC_NEW_TARGET_FENCE", 503)
            if envelope["method"] != "STATUS":
                require(active["assignment_sha256"] == envelope["feed"]["target_assignment_sha256"] and
                        active["construction_mode"] == envelope["feed"]["target_construction_mode"],
                        "IPC_ASSIGNMENT_MISMATCH", 503)


    if body["status"] == "IDENTITY_SUPPLIED":
        require(body["operation"] == "SUPPLY_IDENTITY", "IPC_SUPPLY_OPERATION", 503)
        data = body["data"]
        fields(data, ("requested_identity_id", "identity_id", "identity_version",
                      "declaration_kind", "lean_declaration", "lean_type_display", "exact_type_sha256",
                      "import_modules", "package_sha256", "catalog_sha256",
                      "certification_receipt_sha256", "supply_receipt_sha256",
                      "foundation_sha256", "mathlib_free", "compiler_launched",
                      "previous_library_lock_sha256", "active_library_lock_sha256",
                      "source_inventory_sha256", "active_workspace_epoch"))
        require(matches(IDENTITY, data["requested_identity_id"]) and
                matches(IDENTITY, data["identity_id"]) and
                matches(VERSION, data["identity_version"]) and
                data["declaration_kind"] in ("CANONICAL_DEFINITION",
                    "UNCONDITIONAL_THEOREM", "UNCONDITIONAL_BRIDGE") and
                isinstance(data["lean_declaration"], str) and
                1 <= len(data["lean_declaration"]) <= 512 and
                all(ord(c) >= 32 for c in data["lean_declaration"]) and
                isinstance(data["lean_type_display"], str) and
                1 <= len(data["lean_type_display"]) <= 16384 and
                all(ord(c) >= 32 or c in "\n\t" for c in data["lean_type_display"]) and
                isinstance(data["import_modules"], list) and
                1 <= len(data["import_modules"]) <= 64 and
                all(matches(MODULE, m) and len(m) <= 256 for m in data["import_modules"]) and
                len(set(data["import_modules"])) == len(data["import_modules"]) and
                all(matches(HEX, data[k]) for k in (
                    "exact_type_sha256", "package_sha256", "catalog_sha256",
                    "certification_receipt_sha256", "supply_receipt_sha256",
                    "foundation_sha256", "active_library_lock_sha256",
                    "source_inventory_sha256")) and
                data["mathlib_free"] is True and data["compiler_launched"] is False and
                data["previous_library_lock_sha256"] == body["library_lock_sha256"] and
                type(data["active_workspace_epoch"]) is int and
                0 <= data["active_workspace_epoch"] < 2**53,
                "IPC_SUPPLY_INCOMPLETE", 503)
        unchanged = data["active_library_lock_sha256"] == body["library_lock_sha256"]
        require((unchanged and data["active_workspace_epoch"] == body["workspace_epoch"]) or
                (not unchanged and data["active_workspace_epoch"] > body["workspace_epoch"]),
                "IPC_SUPPLY_FENCE", 503)
        if envelope["method"] != "STATUS":
            feed = envelope["feed"]
            require(data["requested_identity_id"] == feed["identity_id"] and
                    (feed["identity_version"] is None or
                     data["identity_version"] == feed["identity_version"]) and
                    (feed["expected_package_sha256"] is None or
                     data["package_sha256"] == feed["expected_package_sha256"]) and
                    data["source_inventory_sha256"] == feed["expected_source_inventory_sha256"],
                    "IPC_SUPPLY_SCOPE", 503)

    if body["status"] in ("CLOSING", "BRIDGE-CLOSED", "ROOT-CLOSED"):
        validate_snap(body)
    if body["status"] in ("BRIDGE-CLOSED", "ROOT-CLOSED"):
        c = body["closure"]
        fields(c, ("source_commit", "source_tree", "final_receipt_sha256",
                   "bundle_sha256", "bundle_bytes", "publication_reference",
                   "registry_index_sha256", "final_status", "publication_status",
                   "identity_status", "declaration_kind", "docker_archive"))
        require(body["operation"] == "COMPILE" and
                ((body["construction_mode"] == "BRIDGE" and body["status"] == "BRIDGE-CLOSED" and
                  c["declaration_kind"] == "UNCONDITIONAL_BRIDGE") or
                 (body["construction_mode"] == "ROOT" and body["status"] == "ROOT-CLOSED" and
                  c["declaration_kind"] == "UNCONDITIONAL_THEOREM")) and
                matches(SHA, c["source_commit"]) and matches(SHA, c["source_tree"]) and
                all(matches(HEX, c[k]) for k in ("final_receipt_sha256",
                                               "bundle_sha256", "registry_index_sha256")) and
                type(c["bundle_bytes"]) is int and c["bundle_bytes"] > 0 and
                isinstance(c["publication_reference"], str) and
                1 <= len(c["publication_reference"]) <= 512 and
                c["final_status"] == "NETCUP_FINAL_PASS" and
                c["publication_status"] == "NETCUP_PUBLISHED_BINARY" and
                c["identity_status"] == "FROZEN_UNCONDITIONAL",
                "IPC_CLOSURE_INCOMPLETE", 503)
        validate_archive(c["docker_archive"])
        # Shape/correlation only; manager verifies actual evidence.
        data = body["data"]
        require(isinstance(data, dict) and isinstance(data.get("branch_flag"), dict),
                "IPC_BRANCH_FLAG_MISSING", 503)
        flag = data["branch_flag"]
        fields(flag, ("project_repository", "assigned_branch", "contract_sha256",
                      "source_commit", "source_tree", "flag_path", "flag_commit",
                      "flag_tree", "flag_sha256", "flag_verification_receipt_sha256",
                      "unconditional_flag", "evidence_status", "remote_readback_verified",
                      "construction_mode", "closure_id", "archive_id", "docker_save_sha256",
                      "docker_publication_readback_receipt_sha256"))
        require(flag["construction_mode"] == body["construction_mode"] and
                flag["contract_sha256"] == body["contract_sha256"] and
                flag["closure_id"] == data["snap"]["closure_id"] and
                flag["archive_id"] == c["docker_archive"]["archive_id"] and
                flag["docker_save_sha256"] == c["docker_archive"]["docker_save_sha256"] and
                flag["docker_publication_readback_receipt_sha256"] == c["docker_archive"]["publication_readback_receipt_sha256"] and
                all(flag[k] == c[k] for k in ("source_commit", "source_tree")) and
                isinstance(flag["project_repository"], str) and bool(flag["project_repository"]) and
                isinstance(flag["assigned_branch"], str) and bool(flag["assigned_branch"]) and
                flag["flag_path"] == ".spinal/UNCONDITIONAL.json" and
                all(matches(SHA, flag[k]) for k in ("flag_commit", "flag_tree")) and
                all(matches(HEX, flag[k]) for k in ("flag_sha256", "flag_verification_receipt_sha256")) and
                flag["unconditional_flag"] is True and flag["remote_readback_verified"] is True and
                flag["evidence_status"] == "FROZEN_UNCONDITIONAL", "IPC_BRANCH_FLAG_INVALID", 503)
    else:
        require(body["closure"] is None, "IPC_PREMATURE_CLOSURE", 503)
    return status, body


class ManagerClient:
    def __init__(self, uid):
        require(type(uid) is int and uid > 0, "INVALID_MANAGER_UID")
        self.uid = uid

    def call(self, envelope):
        try:
            validate_envelope(envelope)
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
                sock.settimeout(8)
                sock.connect(SOCKET)
                require(peer_uid(sock) == self.uid, "MANAGER_PEER_MISMATCH", 503)
                send(sock, envelope)
                return validate_reply(receive(sock), envelope)
        except (OSError, Reject, ValueError, TypeError, RecursionError) as exc:
            # A lost response is ambiguous. Caller must reconcile the same ID.
            raise Reject("MANAGER_UNAVAILABLE_OR_RESPONSE_UNVERIFIED", 503) from exc


def manager_ingress(conn, frontend_uid, authoritative_dispatch):
    """Manager-side single-frame adapter; invoked by the manager's own listener.

    The dispatcher MUST atomically reauthorize the principal, live lease,
    contract, construction mode, workspace epoch, library lock, plan and request digest,
    resolve approved target assignments, own all durable state/queue and validate
    actual proof receipts before returning closure. Use the Netcup-only
    NativeManager integration with an independently approved production backend.
    No permissive fallback. STATUS uses historical scoped records.
    """
    require(type(frontend_uid) is int and frontend_uid > 0 and
            peer_uid(conn) == frontend_uid, "FRONTEND_PEER_MISMATCH", 403)
    conn.settimeout(8)
    envelope = validate_envelope(receive(conn))
    status, body = authoritative_dispatch(envelope)
    reply = {"schema": IPC_SCHEMA, "principal_id": envelope["principal_id"],
             "worker_id": envelope["worker_id"], "request_id": envelope["request_id"],
             "http_status": status, "body": body}
    validate_reply(reply, envelope)
    send(conn, reply)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 16

    def __init__(self, auth, manager):
        self.auth, self.manager = auth, manager
        self.capacity = threading.BoundedSemaphore(8)
        super().__init__(("127.0.0.1", 19439), Handler)

    def get_request(self):
        conn, addr = super().get_request()
        conn.settimeout(10)
        return conn, addr

    def process_request(self, request, client_address):
        if not self.capacity.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.capacity.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.capacity.release()

    def handle_error(self, *_):
        # Never dump request, source, credential or IPC exception text.
        pass


class Handler(BaseHTTPRequestHandler):
    server_version = "SpinalNativeV6"
    protocol_version = "HTTP/1.0"

    def log_message(self, *_):
        pass

    def reply(self, status, obj):
        data = canonical(obj)
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(data)
        self.close_connection = True

    def principal(self):
        vals = self.headers.get_all("Authorization") or []
        require(len(vals) == 1, "UNAUTHORIZED", 401)
        return self.server.auth.identify(vals[0])

    def body(self):
        require(not self.headers.get_all("Transfer-Encoding"), "TRANSFER_ENCODING_REJECTED")
        lengths = self.headers.get_all("Content-Length") or []
        require(len(lengths) == 1 and re.fullmatch(r"[0-9]{1,7}", lengths[0]) is not None,
                "INVALID_CONTENT_LENGTH")
        n = int(lengths[0])
        require(0 < n <= LIMIT, "INVALID_SIZE", 413)
        require(self.headers.get_content_type() == "application/json", "JSON_REQUIRED", 415)
        raw = self.rfile.read(n)
        require(len(raw) == n, "INCOMPLETE_BODY")
        return decode(raw)

    def run_operation(self, method):
        try:
            principal, lane = self.principal()
            if method != "STATUS":
                operation = {FEED: "COMPILE", RESET_TARGET: "RESET_TARGET",
                             RESET_LOCAL: "RESET_LOCAL",
                             SUPPLY_IDENTITY: "SUPPLY_IDENTITY"}.get(self.path)
                require(operation is not None, "UNKNOWN_ROUTE", 404)
                method = "FEED" if operation == "COMPILE" else operation
                feed = validate_feed(self.body(), lane, operation)
                rid = feed["request_id"]
            else:
                require(self.path.startswith(STATUS), "UNKNOWN_ROUTE", 404)
                rid = self.path[len(STATUS):]
                require(matches(ID, rid), "INVALID_REQUEST_ID", 404)
                require(not self.headers.get_all("Transfer-Encoding") and
                        not self.headers.get_all("Content-Length"), "GET_BODY_REJECTED")
                feed = None
            envelope = {"schema": IPC_SCHEMA, "principal_id": principal,
                        "worker_id": lane, "method": method, "request_id": rid, "feed": feed}
            status, result = self.server.manager.call(envelope)
        except Reject as exc:
            status, result = exc.status, {"error": exc.reason}
        except (OSError, ValueError, TypeError, RecursionError):
            status, result = 503, {"error": "INGRESS_UNAVAILABLE"}
        self.reply(status, result)

    def do_POST(self):
        self.run_operation("FEED")

    def do_GET(self):
        self.run_operation("STATUS")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--principals", required=True)
    p.add_argument("--manager-uid", required=True, type=int)
    args = p.parse_args()
    if os.uname().nodename.split(".")[0] != "v2202607376101477840" or os.getuid() == 0:
        raise SystemExit("AUTHORIZED_UNPRIVILEGED_NETCUP_HOST_REQUIRED")
    auth = Auth(args.principals)
    with Server(auth, ManagerClient(args.manager_uid)) as server:
        server.serve_forever()


if __name__ == "__main__":
    main()
