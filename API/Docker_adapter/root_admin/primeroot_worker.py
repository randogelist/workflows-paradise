"""Unprivileged Netcup worker for the fixed seven-file PrimeRoot benchmark."""

import base64
import binascii
import hashlib
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path


SCHEMA = "primeroot1081.worker.v1"
SOURCES = ("main.c", "pr_rng.c", "pr_rng.h", "pr_sha.c", "pr_sha.h", "pr_test.c", "pr_test.h")
SOURCE_SHA256 = "bf35f691215ea09690a14b9bc251b9ced0fee9bf53da8402877c624f5d094268"
MAX_SOURCE = 64 * 1024
MAX_BINARY = 128 * 1024
CC = "/usr/bin/cc"


class Failure(Exception):
    def __init__(self, stage, code):
        self.stage = stage
        self.code = code


def unpack_sources(argument):
    if len(argument) > 96 * 1024:
        raise Failure("manifest", 2)
    try:
        compressed = base64.b64decode(argument, validate=True)
        unpacker = zlib.decompressobj()
        raw = unpacker.decompress(compressed, MAX_SOURCE + 1)
        if len(raw) > MAX_SOURCE or not unpacker.eof or unpacker.unused_data:
            raise Failure("manifest", 2)
        source_hash = hashlib.sha256(raw).hexdigest()
        if source_hash != SOURCE_SHA256:
            raise Failure("source-digest", 2)
        files = json.loads(raw.decode("utf-8"))
        if not isinstance(files, dict) or set(files) != set(SOURCES):
            raise Failure("manifest", 2)
        if not all(isinstance(value, str) for value in files.values()):
            raise Failure("manifest", 2)
        canonical = json.dumps(files, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        if canonical.encode("ascii") != raw:
            raise Failure("canonical-json", 2)
        return files, source_hash
    except (ValueError, UnicodeError, binascii.Error, zlib.error) as exc:
        raise Failure("manifest", 2) from exc


def run_command(stage, command, cwd, seconds, output_limit):
    env = {"PATH": "/usr/bin:/bin", "LC_ALL": "C", "TMPDIR": str(cwd)}
    with tempfile.TemporaryFile(dir=cwd) as captured:
        with subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                              stdout=captured, stderr=subprocess.DEVNULL,
                              start_new_session=True) as proc:
            try:
                code = proc.wait(timeout=seconds)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait()
                raise Failure(stage, 124)
            if code:
                raise Failure(stage, code)
        captured.seek(0)
        data = captured.read(output_limit + 1)
        if len(data) > output_limit:
            raise Failure(stage, 125)
        return data


def execute():
    uid = os.getuid()
    if uid == 0 or os.geteuid() == 0:
        raise Failure("nonroot-required", 2)
    if len(sys.argv) != 2:
        raise Failure("arguments", 2)
    files, source_hash = unpack_sources(sys.argv[1])
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix="primeroot1081-", dir="/tmp") as temp:
        cwd = Path(temp)
        for name in SOURCES:
            (cwd / name).write_bytes(files[name].encode("utf-8"))
        version = run_command("compiler-version", [CC, "--version"], cwd, 10, 8192)
        version_lines = version.decode("ascii", "replace").splitlines()
        if not version_lines:
            raise Failure("compiler-version", 125)
        binary = cwd / "primeroot1081"
        run_command("compile", [CC, "-O3", "-std=c11", "-Wall", "-Wextra", "-pedantic",
                                "main.c", "pr_rng.c", "pr_sha.c", "pr_test.c", "-lm",
                                "-o", str(binary)], cwd, 90, 8192)
        with binary.open("rb") as handle:
            image = handle.read(MAX_BINARY + 1)
        if not image or len(image) > MAX_BINARY:
            raise Failure("binary-size", 125)
        measured = run_command("experiment", [str(binary), "--run"], cwd, 300, 32768)
        try:
            output = measured.decode("ascii")
        except UnicodeError as exc:
            raise Failure("output-encoding", 125) from exc
        return {"schema": SCHEMA, "uid": uid, "hostname": socket.gethostname(),
                "source_sha256": source_hash, "binary_sha256": hashlib.sha256(image).hexdigest(),
                "binary_b64": base64.b64encode(image).decode("ascii"), "output": output,
                "compiler": version_lines[0][:256]}


def main():
    try:
        receipt = execute()
        code = 0
    except Failure as exc:
        receipt = {"schema": SCHEMA, "stage": exc.stage, "exit": exc.code}
        code = 1
    except (OSError, ValueError, subprocess.SubprocessError):
        receipt = {"schema": SCHEMA, "stage": "worker", "exit": 1}
        code = 1
    print("PRIMEROOT1081=" + json.dumps(receipt, separators=(",", ":"), ensure_ascii=True),
          flush=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
