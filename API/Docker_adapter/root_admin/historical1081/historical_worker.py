"""Unprivileged worker for the pinned, two-stage historical header replay."""

import base64
import hashlib
import json
import os
from pathlib import Path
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
TAG = "prime-root-historical-v1"
RECEIPT = "historical1081.worker.v1"
MAX_RAW = 128 * 1024
MAX_BINARY = 96 * 1024
MAX_STAGE = 32 * 1024
STAGE_SECONDS = 300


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
        for env_key, actual in (("HISTORICAL1081_SOURCE_SHA256", source_hash),
                                ("HISTORICAL1081_PROTOCOL_SHA256", protocol_hash),
                                ("HISTORICAL1081_HEADERS_SHA256", headers_hash)):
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


def invoke(cmd, cwd, sink):
    env = {"LC_ALL": "C", "PATH": "/usr/bin:/bin", "TMPDIR": str(cwd)}
    return subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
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


def run_pair(binary, cwd):
    # Each immutable stage gets exactly one process. At failure or timeout the
    # sibling is stopped. Both stages must be live at the same observation.
    events = {}
    sinks = {}
    processes = {}
    try:
        for stage in (1, 2):
            sinks[stage] = tempfile.TemporaryFile(dir=cwd)
            proc = invoke([str(binary), "--stage", str(stage)], cwd, sinks[stage])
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
        records = []
        for stage in (1, 2):
            label = "stage-" + str(stage)
            try:
                result = json.loads(bounded(sinks[stage], MAX_STAGE, label).decode("ascii"))
                if (not isinstance(result, dict) or set(result) != {"schema", "stage", "headers"}
                        or result["schema"] != TAG or type(result["stage"]) is not int
                        or result["stage"] != stage or not isinstance(result["headers"], list)
                        or not result["headers"]):
                    raise Failure(label + "-format", 2)
                records.append({"stage": stage, "headers": result["headers"]})
            except (ValueError, UnicodeError, RecursionError) as exc:
                raise Failure(label + "-format", 2) from exc
        return {"schema": TAG, "stages": records, "joint_alive_ns": joint_alive_ns,
                "parallel": [events[1], events[2]]}
    finally:
        for proc in processes.values():
            terminate(proc)
        for sink in sinks.values():
            sink.close()


def execute():
    uid = os.getuid()
    hostname = socket.gethostname()
    if uid != 65534 or os.geteuid() != 65534 or hostname != "primeroot1081":
        raise Failure("container-identity", 2)
    if len(sys.argv) != 2:
        raise Failure("arguments", 2)
    files, source_hash, protocol_hash, headers_hash = extract(sys.argv[1])
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix="historical1081-", dir="/tmp") as workspace:
        cwd = Path(workspace)
        for name in FILES + (PROTOCOL, HEADERS):
            (cwd / name).write_bytes(files[name].encode("utf-8"))
        version = command("compiler-version", ["/usr/bin/cc", "--version"], cwd, 10, 8192)
        lines = version.decode("ascii", "replace").splitlines()
        if not lines:
            raise Failure("compiler-version", 125)
        binary = cwd / "historical1081"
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
        result = run_pair(binary, cwd)
        # Bind the receipt to the exact persisted source and replay inputs after
        # both processes have exited. Read bytes first to preserve CRLF, if any.
        persisted = {name: (cwd / name).read_bytes().decode("utf-8") for name in files}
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
    print("HISTORICAL1081=" + canonical(receipt).decode("ascii"), flush=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
