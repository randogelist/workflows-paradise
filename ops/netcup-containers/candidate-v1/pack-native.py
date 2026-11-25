#!/usr/bin/env python3
"""Pack a frozen, explicitly inventoried candidate. Never certify a proof.

Run ONLY in an independent, isolated Netcup packaging process after the
manager has quiesced the compiler and staged a private immutable snapshot.
The plan is supplied by that manager, not by project code. No native code
is loaded/executed, and no Lean or Lake process is launched here.
"""
import argparse
import gzip
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import struct
import tarfile
import tempfile

TOOLCHAIN = "leanprover/lean4:v4.33.0"
HEX = re.compile(r"[0-9a-f]{64}\Z")
GIT = re.compile(r"[0-9a-f]{40}\Z")
IMAGE = re.compile(r"sha256:[0-9a-f]{64}\Z")
MODULE = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)*\Z")
PATH = re.compile(r"[A-Za-z0-9_.+/-]{1,512}\Z")
ROLES = {
    "source": ("source/", ".lean"),
    "olean": ("lib/lean/", ".olean"),
    "ilean": ("lib/lean/", ".ilean"),
    "olean-private": ("lib/lean/", ".olean.private"),
    "olean-server": ("lib/lean/", ".olean.server"),
    "ir": ("lib/lean/", ".ir"),
    "ir-sig": ("lib/lean/", ".ir.sig"),
    "c": ("native/", ".c"),
    "object": ("native/", (".o", ".o.export", ".o.noexport")),
    "static-library": ("native/", ".a"),
    "shared-library": ("native/", ".so"),
    "link-metadata": ("native/", ".json"),
}
MAX_FILES = 10000
MAX_BYTES = 16 * 1024**3

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def unique_json(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "DUPLICATE_JSON_KEY")
        result[key] = value
    return result

def decode(data):
    return json.loads(data, object_pairs_hook=unique_json)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def canon(data):
    return (json.dumps(data, sort_keys=True, separators=(",", ":"),
                       ensure_ascii=True) + "\n").encode()

def hash_stream(file):
    h = hashlib.sha256()
    while True:
        data = file.read(1024 * 1024)
        if not data:
            return h.hexdigest()
        h.update(data)

def validate_path(path):
    require(isinstance(path, str) and PATH.fullmatch(path),
            "INVALID_MEMBER_NAME")
    p = PurePosixPath(path)
    require(not p.is_absolute() and str(p) == path and
            all(part not in (".", "..") for part in path.split("/")),
            "UNSAFE_MEMBER_PATH")
    return p

def open_member(root, relative):
    # Walk using dirfds, refusing symlinks in every path component.
    parts = validate_path(relative).parts
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for name in parts[:-1]:
            nxt = os.open(name, os.O_RDONLY | os.O_DIRECTORY |
                          os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = nxt
        leaf = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW |
                       os.O_NONBLOCK, dir_fd=fd)
        st = os.fstat(leaf)
        if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
            os.close(leaf)
            raise ValueError("NONREGULAR_OR_HARDLINK_MEMBER")
        return os.fdopen(leaf, "rb"), st
    finally:
        os.close(fd)

def elf64_x86_64(header, kind):
    require(len(header) >= 64 and header[:7] == b"\x7fELF\x02\x01\x01",
            "ELF64_LITTLE_ENDIAN_REQUIRED")
    typ, machine, version = struct.unpack_from("<HHI", header, 16)
    require(machine == 62 and version == 1 and typ == kind,
            "ELF_MACHINE_OR_TYPE_MISMATCH")

def inspect_native(file, role):
    if role == "object":
        elf64_x86_64(file.read(64), 1)
    elif role == "shared-library":
        elf64_x86_64(file.read(64), 3)
    elif role == "static-library":
        # Reject thin archives (which point outside the bundle).
        require(file.read(8) == b"!<arch>\n", "NORMAL_AR_REQUIRED")
    file.seek(0)

def member_role(path, role):
    if path == "lean-toolchain":
        require(role == "toolchain-lock", "WRONG_TOOLCHAIN_ROLE")
    elif path == "lake-manifest.json":
        require(role == "lake-manifest", "WRONG_MANIFEST_ROLE")
    else:
        require(role in ROLES, "UNKNOWN_MEMBER_ROLE")
        prefix, suffix = ROLES[role]
        require(path.startswith(prefix) and path.endswith(suffix),
                "ROLE_PATH_MISMATCH")

def validate(plan):
    keys = {"schema", "toolchain", "platform", "source_commit", "source_tree",
            "environment_lock_sha256", "dependency_inventory_sha256",
            "native_abi_lock_sha256", "image_id", "request_sha256",
            "lease_sha256", "modules", "files"}
    require(isinstance(plan, dict) and set(plan) == keys, "PLAN_FIELDS")
    require(plan["schema"] == "spinal-native-candidate-plan-v1" and
            plan["toolchain"] == TOOLCHAIN and
            plan["platform"] == "linux/amd64", "INCOMPATIBLE_PLAN")
    for key in ("source_commit", "source_tree"):
        require(isinstance(plan[key], str) and GIT.fullmatch(plan[key]),
                "INVALID_SOURCE_ID")
    for key in ("environment_lock_sha256", "dependency_inventory_sha256",
                "native_abi_lock_sha256", "request_sha256", "lease_sha256"):
        require(isinstance(plan[key], str) and HEX.fullmatch(plan[key]),
                "INVALID_DIGEST")
    require(isinstance(plan["image_id"], str) and
            IMAGE.fullmatch(plan["image_id"]), "INVALID_IMAGE_ID")
    modules = plan["modules"]
    require(isinstance(modules, list) and 1 <= len(modules) <= 20 and
            all(isinstance(m, str) and MODULE.fullmatch(m) for m in modules)
            and len(set(modules)) == len(modules), "INVALID_MODULES")
    files = plan["files"]
    require(isinstance(files, list) and 1 <= len(files) <= MAX_FILES,
            "INVALID_FILE_COUNT")
    seen = {}
    for row in files:
        require(isinstance(row, dict) and set(row) ==
                {"path", "role", "sha256"}, "MEMBER_FIELDS")
        path, role, digest = row["path"], row["role"], row["sha256"]
        validate_path(path)
        require(isinstance(role, str) and isinstance(digest, str) and
                HEX.fullmatch(digest) and path not in seen, "INVALID_MEMBER")
        member_role(path, role)
        seen[path] = role
    require(seen.get("lean-toolchain") == "toolchain-lock" and
            seen.get("lake-manifest.json") == "lake-manifest",
            "MISSING_ENVIRONMENT_FILES")
    for module in modules:
        stem = module.replace(".", "/")
        for path, role in (
            ("lib/lean/" + stem + ".olean", "olean"),
            ("lib/lean/" + stem + ".ilean", "ilean"),
            ("native/ir/" + stem + ".c", "c"),
        ):
            require(seen.get(path) == role, "MISSING_TARGET_ARTIFACT")
        require(any(seen.get("native/ir/" + stem + suffix) == "object"
                    for suffix in (".c.o", ".c.o.export", ".c.o.noexport")),
                "MISSING_TARGET_C_OBJECT")
    require("link-metadata" in seen.values(), "NATIVE_LINK_METADATA_REQUIRED")
    return files

def tar_info(name, size):
    t = tarfile.TarInfo(name)
    t.size, t.mode, t.mtime = size, 0o644, 0
    t.uid = t.gid = 0
    t.uname = t.gname = ""
    return t

class HashingReader:
    def __init__(self, file):
        self.file = file
        self.h = hashlib.sha256()
    def read(self, n):
        data = self.file.read(n)
        self.h.update(data)
        return data

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", required=True, type=Path)
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--plan-sha256", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    root = args.snapshot.absolute()
    require(root.resolve(strict=True) == root and root.is_dir(),
            "INVALID_SNAPSHOT")
    out = args.output.absolute()
    require(out.parent.resolve(strict=True) == out.parent and
            not out.is_relative_to(root) and not out.exists() and
            not out.is_symlink(), "OUTPUT_MUST_BE_NEW_AND_OUTSIDE_SNAPSHOT")
    require(out.name.endswith(".tar.gz"), "OUTPUT_SUFFIX")
    require(HEX.fullmatch(args.plan_sha256), "INVALID_PLAN_HASH")
    with args.plan.open("rb") as handle:
        plan_bytes = handle.read(4 * 1024**2 + 1)
    require(len(plan_bytes) <= 4 * 1024**2 and
            sha(plan_bytes) == args.plan_sha256, "PLAN_HASH_MISMATCH")
    plan = decode(plan_bytes)
    rows = sorted(validate(plan), key=lambda row: row["path"])
    manifest_rows, total = [], 0
    for row in rows:
        file, st = open_member(root, row["path"])
        with file:
            total += st.st_size
            require(st.st_size > 0 and total <= MAX_BYTES, "SIZE_LIMIT")
            inspect_native(file, row["role"])
            if row["role"] == "toolchain-lock":
                require(file.read(256).decode().strip() == TOOLCHAIN,
                        "TOOLCHAIN_MISMATCH")
                file.seek(0)
            require(hash_stream(file) == row["sha256"], "MEMBER_HASH_MISMATCH")
            manifest_rows.append({**row, "size": st.st_size})
    manifest = {
        **{key: value for key, value in plan.items() if key != "files"},
        "schema": "spinal-native-candidate-manifest-v1",
        "classification": "SOURCE_CANDIDATE",
        "plan_sha256": args.plan_sha256,
        "proof_evidence": False,
        "dependency_closure_verified": False,
        "native_link_abi_verified": False,
        "native_format_inspection": "BASIC_ELF_HEADER_AND_AR_MAGIC_ONLY",
        "files": manifest_rows,
    }
    manifest_bytes = canon(manifest)
    fd, temp = tempfile.mkstemp(prefix=".native-candidate-", dir=out.parent)
    try:
        with os.fdopen(fd, "wb") as raw:
            with gzip.GzipFile(filename="", fileobj=raw, mtime=0) as zipped:
                with tarfile.open(fileobj=zipped, mode="w|",
                                  format=tarfile.PAX_FORMAT) as tar:
                    tar.addfile(tar_info("native-candidate-manifest.json",
                                         len(manifest_bytes)),
                                io.BytesIO(manifest_bytes))
                    for row in manifest_rows:
                        file, st = open_member(root, row["path"])
                        with file:
                            require(st.st_size == row["size"],
                                    "MEMBER_CHANGED_DURING_PACK")
                            reader = HashingReader(file)
                            tar.addfile(tar_info(row["path"], st.st_size), reader)
                            require(reader.h.hexdigest() == row["sha256"] and
                                    not file.read(1), "MEMBER_CHANGED_DURING_PACK")
            raw.flush()
            os.fsync(raw.fileno())
        with open(temp, "rb") as file:
            archive_sha = hash_stream(file)
        # Atomic no-clobber publication in a private output directory.
        os.link(temp, out)
        print(canon({
            "classification": "SOURCE_CANDIDATE",
            "archive_sha256": archive_sha,
            "manifest_sha256": sha(manifest_bytes),
            "plan_sha256": args.plan_sha256,
            "member_count": len(manifest_rows),
            "proof_evidence": False,
        }).decode(), end="")
    finally:
        os.unlink(temp)

if __name__ == "__main__":
    main()
