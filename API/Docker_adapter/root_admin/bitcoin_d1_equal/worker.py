"""Fixed unprivileged Netcup worker; never execute in a local preparation workspace."""
import base64
import ctypes
import ctypes.util
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import runpy
import socket
import subprocess
import sys
import tempfile
import time
import zlib

C_FILES = ("main.c", "d1_sha.c", "d1_sha.h")
FILES = (*C_FILES, "verify.py")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def require(condition, code):
    if not condition:
        raise ValueError(code)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "DUPLICATE_JSON_KEY")
        result[key] = value
    return result


def environment_metadata():
    crypto = ctypes.CDLL(ctypes.util.find_library("crypto"))
    crypto.OpenSSL_version.argtypes = [ctypes.c_int]
    crypto.OpenSSL_version.restype = ctypes.c_char_p
    version = crypto.OpenSSL_version(0).decode("ascii")
    require(re.fullmatch(r"[ -~]{1,256}", version), "OPENSSL_VERSION")
    with open("/proc/cpuinfo", "r", encoding="ascii", errors="replace") as stream:
        cpuinfo = stream.read(65536)
    model = next((line.partition(":")[2].strip() for line in cpuinfo.splitlines()
                  if line.startswith("model name")), "unreported")
    require(re.fullmatch(r"[ -~]{1,256}", model), "CPU_MODEL")
    return {"architecture": platform.machine(), "logical_cpu_count": os.cpu_count(),
            "affinity_cpu_ids": sorted(os.sched_getaffinity(0)), "affinity_pinned": False,
            "cpu_model": model, "openssl_version": version, "benchmark_processes": 1,
            "benchmark_threads": 1, "docker_cpu_quota": 2,
            "other_host_load": "uncontrolled"}


def invoke(argv, cwd, timeout):
    result = subprocess.run(argv, cwd=cwd, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            timeout=timeout, check=False,
                            env={"PATH": "/usr/local/bin:/usr/bin:/bin", "LC_ALL": "C",
                                 "SOURCE_DATE_EPOCH": "1795900000"})
    require(len(result.stdout) <= 65536 and len(result.stderr) <= 16384, "SUBPROCESS_OUTPUT_LIMIT")
    if result.returncode:
        diagnostic = result.stderr.decode("ascii", "replace")[:3000]
        print("D1_WORKER_FAILURE=" + canonical({"stage": STAGE, "exit": result.returncode,
                                                "diagnostic": diagnostic}).decode("ascii"))
        raise ValueError("SUBPROCESS_FAILED")
    return result


def main():
    global STAGE
    require(len(sys.argv) == 3 and re.fullmatch(r"[0-9]{1,2}", sys.argv[2]), "WORKER_ARGS")
    shard = int(sys.argv[2])
    require(0 <= shard < 16 and os.getuid() == os.geteuid() == 65534 and
            socket.gethostname() == "bitcoin-d1-equal", "WORKER_CONTEXT")
    compressed = base64.b64decode(sys.argv[1], validate=True)
    decoder = zlib.decompressobj()
    raw = decoder.decompress(compressed, 262145)
    require(len(raw) <= 262144 and decoder.eof and not decoder.unconsumed_tail and
            not decoder.unused_data, "MANIFEST_LIMIT")
    manifest = json.loads(raw, object_pairs_hook=unique_object)
    require(isinstance(manifest, dict) and set(manifest) == set(FILES) | {"protocol_sha256"} and
            all(isinstance(v, str) for v in manifest.values()), "MANIFEST_SHAPE")
    source_sha = sha(canonical({name: manifest[name] for name in C_FILES}))
    # The Netcup relay hashes the exact pinned protocol file before submission.
    # Carry its digest in the authenticated body instead of the prose document.
    protocol_sha = manifest["protocol_sha256"]
    require(re.fullmatch(r"[0-9a-f]{64}", protocol_sha), "PROTOCOL_DIGEST")
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="d1-equal-", dir="/tmp") as directory:
        root = Path(directory)
        for name in FILES:
            (root / name).write_text(manifest[name], encoding="utf-8")
        STAGE = "compile"
        compiler = invoke(["cc", "--version"], root, 10).stdout.decode("ascii", "replace").splitlines()[0]
        require(re.fullmatch(r"[ -~]{1,256}", compiler), "COMPILER_FIELD")
        build = invoke(["cc", "-std=c11", "-O3", "-Wall", "-Wextra", "-Wpedantic",
                        "main.c", "d1_sha.c", "-o", "d1-benchmark", "-lcrypto", "-lm"], root, 35)
        binary = (root / "d1-benchmark").read_bytes()
        require(binary.startswith(b"\x7fELF") and 64 <= len(binary) <= 131072, "ELF_LIMIT")
        STAGE = "selfcheck"
        checked = invoke([str(root / "d1-benchmark"), "--check"], root, 25)
        require(not checked.stderr.strip(), "SELFCHECK_STDERR")
        check = json.loads(checked.stdout, object_pairs_hook=unique_object)
        require(check == {"schema": "d1.equal.check.v1", "pass": True, "seed": 20261129,
                          "sha_selfcheck": True, "coinbase_header_check": True,
                          "validation_only": True, "primary_attempts": 0,
                          "coinbase_bytes": 100, "late_early_gate_active": False}, "SELFCHECK_FAILED")
        STAGE = "benchmark"
        run = invoke([str(root / "d1-benchmark"), "--shard", str(shard)], root, 500)
        require(not run.stderr.strip(), "BENCHMARK_STDERR")
        result = json.loads(run.stdout, object_pairs_hook=unique_object)
        STAGE = "verify"
        verifier = runpy.run_path(str(root / "verify.py"))
        verification = verifier["verify_shard"](result, shard)
        record = {"schema": "bitcoin.d1.equal.worker.v1", "uid": os.getuid(),
                  "hostname": socket.gethostname(), "compiler": compiler, "shard": shard,
                  "environment": environment_metadata(),
                  "source_sha256": source_sha, "protocol_sha256": protocol_sha,
                  "verifier_sha256": sha(manifest["verify.py"].encode("utf-8")),
                  "binary_sha256": sha(binary), "binary_b64": base64.b64encode(binary).decode("ascii"),
                  "check": check, "result": result, "verification": verification,
                  "compile_warnings": build.stderr.decode("ascii", "replace"),
                  "worker_seconds": time.monotonic() - started}
        output = canonical(record)
        require(len(output) <= 240000, "WORKER_RECORD_LIMIT")
        print("D1_EQUAL=" + output.decode("ascii"))


STAGE = "start"
if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        code = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{1,80}", code):
            code = "WORKER_FAILED"
        print("D1_WORKER_FAILURE=" + canonical({"stage": STAGE, "error": code}).decode("ascii"))
        raise SystemExit(1) from None
