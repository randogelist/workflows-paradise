"""Run the pinned, prefix-only winner-class predictor and score sealed output."""

import base64
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import socket
import subprocess
import sys
import tempfile
import time
import zlib


FILES = ("main.c", "pr_rng.c", "pr_rng.h", "pr_sha.c", "pr_sha.h")
PROTOCOL = "protocol.md"
HEADERS = "headers.tsv"
TAG = "prime-root-winner-class-v1"
RECEIPT = "winner1081.worker.v1"
MAX_RAW = 128 * 1024
MAX_BINARY = 96 * 1024
MAX_STAGE = 2 * 1024 * 1024
STAGE_SECONDS = 300
FIRST_HEIGHT = 799937
STAGE_ROWS = 32
CLASSES = 1081
ELIGIBLE = 32768


class Failure(Exception):
    def __init__(self, stage, code):
        self.stage = stage
        self.code = int(code)


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=True,
                      separators=(",", ":"), allow_nan=False).encode("ascii")


def extract(arg):
    if len(arg) > 132 * 1024:
        raise Failure("manifest-size", 2)
    try:
        packed = base64.b64decode(arg, validate=True)
        stream = zlib.decompressobj()
        raw = stream.decompress(packed, MAX_RAW + 1)
        if len(raw) > MAX_RAW or not stream.eof or stream.unused_data:
            raise Failure("manifest-size", 2)
        files = json.loads(raw.decode("ascii"))
        if (not isinstance(files, dict) or set(files) != set(FILES + (PROTOCOL, HEADERS))
                or not all(isinstance(x, str) for x in files.values())
                or canonical(files) != raw):
            raise Failure("manifest", 2)
        source_hash, protocol_hash, headers_hash = pin_digests(files)
        for env_key, actual in (("WINNER1081_SOURCE_SHA256", source_hash),
                                ("WINNER1081_PROTOCOL_SHA256", protocol_hash),
                                ("WINNER1081_HEADERS_SHA256", headers_hash)):
            expected = os.environ.get(env_key)
            if expected is not None and actual != expected:
                raise Failure("pin", 2)
        return files, source_hash, protocol_hash, headers_hash
    except (ValueError, UnicodeError, zlib.error, RecursionError) as exc:
        raise Failure("manifest", 2) from exc


def pin_digests(files):
    return (hashlib.sha256(canonical({k: files[k] for k in FILES})).hexdigest(),
            hashlib.sha256(files[PROTOCOL].encode("utf-8")).hexdigest(),
            hashlib.sha256(files[HEADERS].encode("utf-8")).hexdigest())


def invoke(cmd, cwd, sink, stdin=subprocess.DEVNULL):
    env = {"LC_ALL": "C", "PATH": "/usr/bin:/bin", "TMPDIR": str(cwd)}
    return subprocess.Popen(cmd, cwd=cwd, env=env, stdin=stdin, close_fds=True,
                            stdout=sink, stderr=subprocess.DEVNULL, start_new_session=True)


def terminate(proc):
    if proc.poll() is None:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()


def bounded(sink, limit, label):
    sink.seek(0)
    data = sink.read(limit + 1)
    if len(data) > limit:
        raise Failure(label, 125)
    return data


def command(label, cmd, cwd, seconds, limit):
    with tempfile.TemporaryFile(dir=cwd) as sink:
        proc = invoke(cmd, cwd, sink)
        try:
            try:
                code = proc.wait(timeout=seconds)
            except subprocess.TimeoutExpired as exc:
                raise Failure(label, 124) from exc
            if code:
                raise Failure(label, code)
        finally:
            terminate(proc)
        return bounded(sink, limit, label)


def prefix_inputs(tsv):
    lines = tsv.splitlines()
    if not lines or lines[0] != "height\tblock_hash\theader_hex" or len(lines) != 1 + 2*STAGE_ROWS:
        raise Failure("fixture", 2)
    inputs = {1: bytearray(), 2: bytearray()}
    for i, line in enumerate(lines[1:]):
        fields = line.split("\t")
        height = FIRST_HEIGHT + i
        if len(fields) != 3 or fields[0] != str(height) or len(fields[2]) != 160:
            raise Failure("fixture", 2)
        prefix = fields[2][:152]
        if not re.fullmatch(r"[0-9a-f]{152}", prefix):
            raise Failure("fixture-prefix", 2)
        inputs[1 + i % 2].extend(f"{height}\t{prefix}\n".encode("ascii"))
    return inputs


def parse_histograms(payload, stage):
    lines = payload.splitlines(keepends=True)
    stride = CLASSES + 1
    if len(lines) != STAGE_ROWS * stride:
        raise Failure("histogram-size", 2)
    records = []
    for j in range(STAGE_ROWS):
        chunk = lines[j*stride:(j+1)*stride]
        height = FIRST_HEIGHT + stage - 1 + 2*j
        header = re.fullmatch(rb"H ([0-9]{1,10}) ([0-9]{1,10}) ([0-9]{1,5})\n", chunk[0])
        if header is None:
            raise Failure("histogram-header", 2)
        h, first_queries, eligible = map(int, header.groups())
        if h != height or eligible != ELIGIBLE or not eligible <= first_queries <= (1 << 32):
            raise Failure("histogram-header", 2)
        bins = []
        totals = [0, 0, 0, 0]
        for a, line in enumerate(chunk[1:]):
            m = re.fullmatch(rb"C ([0-9]{1,4}) ([0-9]{1,5}) ([0-9]{1,5}) ([0-9]{1,5}) ([0-9]{1,5})\n", line)
            if m is None:
                raise Failure("histogram-row", 2)
            klass, own, oz, swap, sz = map(int, m.groups())
            if klass != a or not (oz <= own <= eligible and sz <= swap <= eligible):
                raise Failure("histogram-count", 2)
            row = (own, oz, swap, sz)
            bins.append(row)
            for k, n in enumerate(row):
                totals[k] += n
        if totals[0] != eligible or totals[2] != eligible or totals[1] != totals[3]:
            raise Failure("histogram-totals", 2)
        meta = {"height": height, "eligible": eligible, "first_queries": first_queries,
                "own_total": totals[0], "own_zero_total": totals[1],
                "swap_total": totals[2], "swap_zero_total": totals[3],
                "histogram_sha256": hashlib.sha256(b"".join(chunk)).hexdigest()}
        records.append((meta, bins))
    return records


def attach_scores(tsv, checked):
    labels = {}
    for line in tsv.splitlines()[1:]:
        h, _, hx = line.split("\t")
        if not re.fullmatch(r"[0-9a-f]{8}", hx[152:]):
            raise Failure("fixture-label", 2)
        labels[int(h)] = int.from_bytes(bytes.fromhex(hx[152:]), "little") % CLASSES
    for stage, (commitment, records) in enumerate(checked, 1):
        selected = []
        for meta, bins in records:
            klass = labels[meta["height"]]
            own, oz, swap, sz = bins[klass]
            selected.append(dict(meta, winner_class=klass, own=own, own_zero=oz,
                                 swap=swap, swap_zero=sz))
        yield {"stage": stage, "histogram_sha256": commitment[0],
               "histogram_bytes": commitment[1], "headers": selected}


def run_pair(binary, cwd, inputs):
    # Each immutable stage gets exactly one process. At failure or timeout the
    # sibling is stopped. Both stages must be live at the same observation.
    events = {}
    sinks = {}
    feeds = {}
    processes = {}
    try:
        for stage in (1, 2):
            sinks[stage] = tempfile.TemporaryFile(dir=cwd)
            feeds[stage] = tempfile.TemporaryFile(dir=cwd)
            feeds[stage].write(inputs[stage])
            feeds[stage].seek(0)
            proc = invoke([str(binary), "--stage", str(stage)], cwd, sinks[stage], feeds[stage])
            processes[stage] = proc
            events[stage] = {"stage": stage, "pid": proc.pid,
                             "start_ns": time.monotonic_ns()}
        joint_alive_ns = time.monotonic_ns()
        if processes[1].poll() is not None or processes[2].poll() is not None:
            raise Failure("overlap", 1)
        pending = {1, 2}
        while pending:
            for stage in sorted(pending):
                label = "stage-" + str(stage)
                code = processes[stage].poll()
                observed_ns = time.monotonic_ns()
                if observed_ns - events[stage]["start_ns"] > STAGE_SECONDS * 10**9:
                    raise Failure(label, 124)
                if code is None:
                    continue
                if code != 0:
                    raise Failure(label, code)
                events[stage]["end_ns"] = observed_ns
                pending.remove(stage)
            if pending:
                time.sleep(0.05)
        # Both children exited successfully. Freeze exact original streams,
        # then validate every histogram before the caller opens any label.
        raw = [bounded(sinks[s], MAX_STAGE, "histogram-size") for s in (1, 2)]
        sealed = [(hashlib.sha256(data).hexdigest(), len(data)) for data in raw]
        checked = [(sealed[i], parse_histograms(data, i + 1)) for i, data in enumerate(raw)]
        evidence = {"schema": TAG, "joint_alive_ns": joint_alive_ns,
                    "parallel": [events[1], events[2]], "predictions_sealed_ns": time.monotonic_ns()}
        return checked, evidence
    finally:
        for proc in processes.values():
            terminate(proc)
        for stream in list(sinks.values()) + list(feeds.values()):
            stream.close()


def execute():
    uid = os.getuid()
    hostname = socket.gethostname()
    if uid != 65534 or os.geteuid() != 65534 or hostname != "primeroot1081":
        raise Failure("container-identity", 2)
    if len(sys.argv) != 2:
        raise Failure("arguments", 2)
    files, source_hash, protocol_hash, headers_hash = extract(sys.argv[1])
    inputs = prefix_inputs(files[HEADERS])
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix="winner1081-", dir="/tmp") as workspace:
        cwd = Path(workspace)
        # The fixed compiled predictor receives only source code and its prefix
        # stream; the TSV and Markdown never become files in its workspace.
        for name in FILES:
            (cwd / name).write_bytes(files[name].encode("utf-8"))
        version = command("compiler-version", ["/usr/bin/cc", "--version"], cwd, 10, 8192)
        lines = version.decode("ascii", "replace").splitlines()
        if not lines:
            raise Failure("compiler-version", 125)
        binary = cwd / "winner1081"
        command("compile", ["/usr/bin/cc", "-std=c11", "-O3", "main.c", "pr_rng.c",
                            "pr_sha.c", "-o", str(binary)], cwd, 90, 4096)
        with binary.open("rb") as stream:
            image = stream.read(MAX_BINARY + 1)
        if not image or len(image) > MAX_BINARY:
            raise Failure("binary-size", 125)
        check = command("preflight", [str(binary), "--check"], cwd, 20, 4096)
        try:
            if json.loads(check.decode("ascii")) != {"schema": TAG, "check": "pass"}:
                raise Failure("preflight-format", 2)
        except (ValueError, UnicodeError) as exc:
            raise Failure("preflight-format", 2) from exc
        checked, result = run_pair(binary, cwd, inputs)
        result["stages"] = list(attach_scores(files[HEADERS], checked))
        persisted = dict(files)
        for name in FILES:
            persisted[name] = (cwd / name).read_bytes().decode("utf-8")
        if pin_digests(persisted) != (source_hash, protocol_hash, headers_hash):
            raise Failure("post-run-pin", 2)
        return {"schema": RECEIPT, "uid": uid, "hostname": hostname, "compiler": lines[0][:256],
                "source_sha256": source_hash, "protocol_sha256": protocol_hash, "headers_sha256": headers_hash,
                "binary_sha256": hashlib.sha256(image).hexdigest(),
                "binary_b64": base64.b64encode(image).decode("ascii"),
                "output": canonical(result).decode("ascii")}


def main():
    try:
        receipt, code = execute(), 0
    except Failure as exc:
        receipt, code = {"schema": RECEIPT, "stage": exc.stage, "exit": exc.code}, 1
    except (OSError, ValueError, subprocess.SubprocessError):
        receipt, code = {"schema": RECEIPT, "stage": "worker", "exit": 1}, 1
    print("WINNER1081=" + canonical(receipt).decode("ascii"), flush=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
