"""Replay the pinned two-stage Bitcoin score experiment on the Netcup worker."""

import base64
import hashlib
import json
import os
from pathlib import Path
import runpy
import signal
import socket
import subprocess
import sys
import tempfile
import time
import zlib


FILES = ("main.c", "pr_rng.c", "pr_rng.h", "pr_sha.c", "pr_sha.h")
PROTOCOL = "protocol.md"
TAG = "prime-root-score-v2"
RECEIPT = "score1081.tail.worker.v1"
MAX_RAW = 96 * 1024
MAX_BINARY = 128 * 1024
MAX_STAGE = 12 * 1024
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
        if (not isinstance(files, dict) or set(files) != set(FILES + (PROTOCOL, "reference.json", "verify.py"))
                or not all(isinstance(x, str) for x in files.values())
                or canonical(files) != raw):
            raise Failure("manifest", 2)
        source_hash = hashlib.sha256(canonical({k: files[k] for k in FILES})).hexdigest()
        protocol_hash = hashlib.sha256(files[PROTOCOL].encode("utf-8")).hexdigest()
        return files, source_hash, protocol_hash
    except (ValueError, UnicodeError, zlib.error, RecursionError) as exc:
        raise Failure("manifest", 2) from exc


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
    # sibling is stopped. Each process has a separate output stream.
    deadlines = {}
    sinks = {}
    processes = {}
    try:
        for stage in (1, 2):
            sinks[stage] = tempfile.TemporaryFile(dir=cwd)
            proc = invoke([str(binary), "--stage", str(stage)], cwd, sinks[stage])
            processes[stage] = proc
            deadlines[stage] = time.monotonic() + STAGE_SECONDS
        pending = {1, 2}
        while pending:
            for stage in sorted(pending):
                label = "stage-" + str(stage)
                code = processes[stage].poll()
                if time.monotonic() > deadlines[stage]:
                    raise Failure(label, 124)
                if code is None:
                    continue
                if code != 0:
                    raise Failure(label, code)
                pending.remove(stage)
            if pending:
                time.sleep(0.05)
        records = []
        for stage in (1, 2):
            label = "stage-" + str(stage)
            try:
                result = json.loads(bounded(sinks[stage], MAX_STAGE, label).decode("ascii"))
                if (not isinstance(result, dict) or result.get("schema") != TAG
                        or not isinstance(result.get("stages"), list)
                        or len(result["stages"]) != 1 or not isinstance(result["stages"][0], dict)
                        or type(result["stages"][0].get("stage")) is not int
                        or result["stages"][0]["stage"] != stage):
                    raise Failure(label + "-format", 2)
                records.append(result["stages"][0])
            except (ValueError, UnicodeError, RecursionError) as exc:
                raise Failure(label + "-format", 2) from exc
        return {"schema": "prime-root-score-v2-tail", "check": "pass", "stages": records}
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
    files, source_hash, protocol_hash = extract(sys.argv[1])
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix="score1081-", dir="/tmp") as workspace:
        cwd = Path(workspace)
        for name in (*FILES, "verify.py"):
            (cwd / name).write_bytes(files[name].encode("utf-8"))
        version = command("compiler-version", ["/usr/bin/cc", "--version"], cwd, 10, 8192)
        lines = version.decode("ascii", "replace").splitlines()
        if not lines:
            raise Failure("compiler-version", 125)
        binary = cwd / "score1081"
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
        verify_result = runpy.run_path(str(cwd / "verify.py"))["verify_result"]
        verify_result(result, json.loads(files["reference.json"]))
        return {"schema": RECEIPT, "uid": uid, "hostname": hostname, "compiler": lines[0][:256],
                "source_sha256": source_hash, "protocol_sha256": protocol_hash,
                "binary_sha256": hashlib.sha256(image).hexdigest(),
                "binary_b64": base64.b64encode(image).decode("ascii"),
                "result": result}


def main():
    try:
        receipt, code = execute(), 0
    except Failure as exc:
        receipt, code = {"schema": RECEIPT, "stage": exc.stage, "exit": exc.code}, 1
    except (OSError, ValueError, subprocess.SubprocessError):
        receipt, code = {"schema": RECEIPT, "stage": "worker", "exit": 1}, 1
    print("TAIL1081=" + canonical(receipt).decode("ascii"), flush=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
