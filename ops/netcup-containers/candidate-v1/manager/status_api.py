"""Pure status/validation helpers; no network, host or compiler execution.

Caller must authenticate scope and plan, and authorize/redact captured data.
These helpers do not authenticate a publisher or certify proof.
"""
from collections import deque
from datetime import datetime
import hashlib
import json
import re
import unicodedata
import code_packet

DEFAULT_LINES = 15
RAW_LINE_BYTES = 2048
DISPLAY_BYTES = 1024
CHUNK_BYTES = 65536
CHECK_TEXT_BYTES = 60000
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{2,127}\Z")
HEX = re.compile(r"[0-9a-f]{64}\Z")
SHA = re.compile(r"[0-9a-f]{40}\Z")
STAGES = ("format_and_hashes", "authorization", "source_and_plan", "preflight")
STATES = ("UNKNOWN", "VALIDATING", "REJECTED", "QUEUED", "BLOCKED_PRECHECK",
          "RUNNING", "CANCEL_REQUESTED", "WORK_CANCELLED", "INTERRUPTED",
          "PASS", "FAILED", "FINALIZING")
BINDING_KEYS = {"worker_id", "session_id", "reservation_id", "generation",
                "lease_sha256", "container_epoch", "observer_epoch",
                "control_commit", "run_id", "run_attempt", "request_id",
                "request_sha256"}

def need(ok, reason):
    if not ok:
        raise ValueError(reason)

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode()

def display(raw):
    value = raw.decode("utf-8", "replace")
    safe = "".join(
        ("\\u%04x" % ord(ch) if ord(ch) <= 65535 else "\\U%08x" % ord(ch))
        if unicodedata.category(ch).startswith("C") else ch for ch in value)
    data = safe.encode("utf-8")
    return data[-DISPLAY_BYTES:].decode("utf-8", "ignore"), len(data) > DISPLAY_BYTES

class TailBuffer:
    """Accept bounded chunks of an authorized, redacted merged stream."""
    def __init__(self):
        self.lines = deque(maxlen=DEFAULT_LINES)
        self.partial = b""
        self.cut = False
        self.count = 0

    def _extend(self, part):
        raw = self.partial + part
        self.cut = self.cut or len(raw) > RAW_LINE_BYTES
        self.partial = raw[-RAW_LINE_BYTES:]

    def _row(self, complete):
        raw = self.partial
        if complete and raw.endswith(b"\r"):
            raw = raw[:-1]
        text, truncated = display(raw)
        return {"line_no": self.count + 1, "text": text,
                "complete": complete, "truncated": self.cut or truncated}

    def feed(self, chunk):
        need(isinstance(chunk, bytes) and len(chunk) <= CHUNK_BYTES,
             "INVALID_OUTPUT_CHUNK")
        parts = chunk.split(b"\n")
        for part in parts[:-1]:
            self._extend(part)
            self.lines.append(self._row(True))
            self.count += 1
            self.partial = b""
            self.cut = False
        self._extend(parts[-1])

    def snapshot(self):
        rows = [dict(row) for row in self.lines]
        incomplete = bool(self.partial or self.cut)
        if incomplete:
            rows.append(self._row(False))
        rows = rows[-DEFAULT_LINES:]
        total = self.count + int(incomplete)
        return {"last_output_lines": rows, "tail_limit": DEFAULT_LINES,
                "total_observed_lines": total,
                "earlier_lines_omitted": total - len(rows),
                "partial_line_included": incomplete,
                "output_available": bool(total)}

def validate_packet_projection(packet_bytes, work, plan_bytes, inventory):
    """Pure structure/hash checks; never authenticates the supplied inputs."""
    status = dict.fromkeys(STAGES, "UNKNOWN")
    try:
        code_packet.validate(packet_bytes, work, plan_bytes, inventory)
    except (ValueError, TypeError, KeyError, OverflowError, RecursionError) as e:
        reason = str(e)
        status["format_and_hashes"] = "FAIL"
        return {"validation": status, "compiler_launched": False,
                "reason": reason if re.fullmatch(r"[A-Z0-9_]{1,128}", reason)
                          else "INVALID_PACKET"}
    status["format_and_hashes"] = "PASS"
    return {"validation": status, "compiler_launched": False, "reason": None}

def validate_binding(b):
    need(isinstance(b, dict) and set(b) == BINDING_KEYS, "BINDING_FIELDS")
    need(b["worker_id"] in tuple(f"Leaner_{i:02d}" for i in range(1, 9)),
         "INVALID_WORKER")
    for k in ("session_id", "reservation_id", "container_epoch", "request_id"):
        need(isinstance(b[k], str) and ID.fullmatch(b[k]), "INVALID_STATUS_ID")
    for k in ("lease_sha256", "request_sha256"):
        need(isinstance(b[k], str) and HEX.fullmatch(b[k]), "INVALID_HASH")
    need(isinstance(b["control_commit"], str) and SHA.fullmatch(b["control_commit"]),
         "INVALID_CONTROL_COMMIT")
    for k in ("generation", "observer_epoch", "run_id", "run_attempt"):
        need(type(b[k]) is int and b[k] > 0, "INVALID_EPOCH_OR_RUN")
    return b

def external_id(binding):
    validate_binding(binding)
    scope = {k: v for k, v in binding.items()
             if k not in ("request_id", "request_sha256")}
    return "spinal-" + hashlib.sha256(canonical(scope)).hexdigest()

def time(value):
    need(isinstance(value, str) and value.endswith("Z") and len(value) <= 40,
         "INVALID_OBSERVATION_TIME")
    return datetime.fromisoformat(value[:-1] + "+00:00")

def snapshot(binding, sequence, observed_at, state, validation, tail=None,
             diagnostic_ref=None, result_ref=None, watchdog_reason=None):
    validate_binding(binding)
    time(observed_at)
    need(type(sequence) is int and sequence >= 0, "INVALID_SEQUENCE")
    need(state in STATES and isinstance(validation, dict)
         and set(validation) == set(STAGES)
         and all(v in ("UNKNOWN", "PENDING", "PASS", "FAIL")
                 for v in validation.values()), "INVALID_STATUS")
    for ref in (diagnostic_ref, result_ref):
        need(ref is None or (isinstance(ref, str) and len(ref) <= 256
             and re.fullmatch(r"[A-Za-z0-9:._/-]+", ref)), "INVALID_REFERENCE")
    need(watchdog_reason is None or (isinstance(watchdog_reason, str)
         and re.fullmatch(r"[A-Z0-9_]{1,128}", watchdog_reason)), "INVALID_REASON")
    need(tail is None or isinstance(tail, TailBuffer), "INVALID_TAIL")
    view = tail.snapshot() if tail is not None else {
        "last_output_lines": [], "tail_limit": DEFAULT_LINES,
        "total_observed_lines": None, "earlier_lines_omitted": None,
        "partial_line_included": False, "output_available": False}
    return {"schema": "spinal-leaner-api-status-v1",
            "control_repository": "randogelist/workflows-paradise",
            "binding": dict(binding), "sequence": sequence,
            "observed_at_utc": observed_at, "request_state": state,
            "request_validation": dict(validation),
            "diagnostic_reference": diagnostic_ref,
            "result_reference": result_ref, "watchdog_reason": watchdog_reason,
            **view, "classification_ceiling": "OPERATIONAL_STATUS_ONLY",
            "proof_evidence": False}

FENCE = chr(96) * 3

def check_update(view):
    """Payload for a separately authorized scoped publisher."""
    validate_binding(view["binding"])
    need(view["schema"] == "spinal-leaner-api-status-v1"
         and view["classification_ceiling"] == "OPERATIONAL_STATUS_ONLY"
         and view["proof_evidence"] is False
         and view["request_state"] in STATES
         and len(view["last_output_lines"]) <= DEFAULT_LINES, "INVALID_VIEW")
    raw = canonical(view).decode()
    for char, escape in ((chr(96), "\\u0060"), ("<", "\\u003c"),
                         (">", "\\u003e"), ("@", "\\u0040")):
        raw = raw.replace(char, escape)
    text = FENCE + "json\n" + raw + "\n" + FENCE
    need(len(text.encode()) <= CHECK_TEXT_BYTES, "CHECK_TEXT_TOO_LARGE")
    return {"output": {"title": "SPINAL operational status",
                       "summary": "State: " + view["request_state"] +
                                  " | last 15 lines maximum | not proof",
                       "text": text}}

def read_check(check, check_id, app_id, binding, previous_sequence, now, max_age):
    """Parse an authenticated GET against independently trusted ledger IDs."""
    validate_binding(binding)
    need(type(check_id) is int and check_id > 0
         and type(app_id) is int and app_id > 0
         and type(previous_sequence) is int and previous_sequence >= -1
         and type(max_age) is int and max_age > 0, "INVALID_READ_POLICY")
    need(check.get("id") == check_id and (check.get("app") or {}).get("id") == app_id
         and check.get("head_sha") == binding["control_commit"]
         and check.get("external_id") == external_id(binding), "CHECK_IDENTITY")
    text = (check.get("output") or {}).get("text")
    prefix, suffix = FENCE + "json\n", "\n" + FENCE
    need(isinstance(text, str) and len(text.encode()) <= CHECK_TEXT_BYTES
         and text.startswith(prefix) and text.endswith(suffix), "STATUS_UNAVAILABLE")
    view = code_packet.decode(text[len(prefix):-len(suffix)].encode(), CHECK_TEXT_BYTES)
    need(isinstance(view, dict) and view.get("binding") == binding
         and view.get("schema") == "spinal-leaner-api-status-v1"
         and view.get("control_repository") == "randogelist/workflows-paradise"
         and view.get("classification_ceiling") == "OPERATIONAL_STATUS_ONLY"
         and view.get("proof_evidence") is False, "STATUS_BINDING")
    seq, rows = view.get("sequence"), view.get("last_output_lines")
    need(type(seq) is int and seq >= 0 and seq >= previous_sequence
         and isinstance(rows, list) and len(rows) <= DEFAULT_LINES
         and view.get("tail_limit") == DEFAULT_LINES
         and view.get("request_state") in STATES, "STALE_OR_INVALID_STATUS")
    for row in rows:
        need(isinstance(row, dict) and set(row) ==
             {"line_no", "text", "complete", "truncated"}
             and type(row["line_no"]) is int and row["line_no"] > 0
             and isinstance(row["text"], str)
             and len(row["text"].encode()) <= DISPLAY_BYTES
             and not any(unicodedata.category(ch).startswith("C") for ch in row["text"])
             and type(row["complete"]) is bool and type(row["truncated"]) is bool,
             "INVALID_TAIL_LINE")
    age = (time(now) - time(view["observed_at_utc"])).total_seconds()
    need(age >= 0, "FUTURE_OBSERVATION")
    return {"freshness": "STALE" if age > max_age else
            ("UNCHANGED" if seq == previous_sequence else "NEW_OBSERVATION"),
            "status": view, "proof_evidence": False}
