"""Netcup-only, manager-invoked immutable GitHub Release asset publisher.
No proof authority. Manager must independently authorize repo/release/credential,
authenticate inner proof receipt and bind readback to the closing transaction.
No token is sent to redirect hosts or compiler containers. No delete/overwrite.
"""
import hashlib
import http.client
import json
import os
import re
import socket
import stat
from urllib.parse import quote, urlencode, urlsplit
from pathlib import Path

API = "api.github.com"
UPLOAD = "uploads.github.com"
LIMIT = 2 * 1024**3
HOST = "v2202607376101477840"

class PublicationBlocked(RuntimeError):
    pass

def require(ok, reason):
    if not ok:
        raise PublicationBlocked(reason)

def _request(host, method, path, headers, body=None):
    conn = http.client.HTTPSConnection(host, timeout=120)
    try:
        conn.request(method, path, body=body, headers=headers)
        return conn, conn.getresponse()
    except Exception:
        conn.close()
        raise

def _json_response(conn, resp, expected):
    try:
        require(resp.status == expected, "GITHUB_HTTP_" + str(resp.status))
        raw = resp.read(4 * 1024**2 + 1)
        require(len(raw) <= 4 * 1024**2, "GITHUB_RESPONSE_TOO_LARGE")
        return json.loads(raw)
    finally:
        conn.close()

def _hash(stream, maximum=None):
    h, n = hashlib.sha256(), 0
    while True:
        block = stream.read(1024 * 1024)
        if not block:
            return h.hexdigest(), n
        h.update(block)
        n += len(block)
        require(maximum is None or n <= maximum, "ASSET_READBACK_TOO_LARGE")

class GitHubRelease:
    def __init__(self, repository, release_id, token):
        require(socket.gethostname().split(".")[0] == HOST, "NETCUP_HOST_REQUIRED")
        require(isinstance(repository, str) and re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository), "BAD_REPOSITORY")
        require(isinstance(release_id, str) and re.fullmatch(r"[1-9][0-9]*", release_id), "BAD_RELEASE_ID")
        require(isinstance(token, str) and token and "\r" not in token and "\n" not in token, "BAD_CREDENTIAL")
        self.repo = "/repos/" + repository
        self.release_id = release_id
        self.headers = {"Authorization": "Bearer " + token, "User-Agent": "spinal-netcup-publication",
                        "X-GitHub-Api-Version": "2022-11-28", "Accept": "application/vnd.github+json"}

    def _get(self, path):
        return _json_response(*_request(API, "GET", path, self.headers), 200)

    def _find(self, name):
        found = []
        for page in range(1, 101):
            rows = self._get(self.repo + "/releases/" + self.release_id +
                             "/assets?" + urlencode({"per_page": 100, "page": page}))
            require(isinstance(rows, list), "BAD_ASSET_LIST")
            found.extend(row for row in rows if row.get("name") == name)
            if len(rows) < 100:
                require(len(found) <= 1, "DUPLICATE_ASSET")
                return found[0] if found else None
        raise PublicationBlocked("ASSET_LIST_LIMIT")

    def _readback(self, asset_id, maximum):
        headers = dict(self.headers, Accept="application/octet-stream")
        conn, resp = _request(API, "GET", self.repo + "/releases/assets/" + str(asset_id), headers)
        try:
            if resp.status in (301, 302, 303, 307, 308):
                dest = urlsplit(resp.getheader("Location") or "")
                host = dest.hostname or ""
                require(dest.scheme == "https" and host.endswith(".githubusercontent.com") and
                        not dest.username and not dest.password and dest.port in (None, 443),
                        "UNAPPROVED_ASSET_REDIRECT")
                path = dest.path + ("?" + dest.query if dest.query else "")
                conn.close()
                conn, resp = _request(host, "GET", path, {"User-Agent": "spinal-netcup-publication"})
            require(resp.status == 200, "ASSET_READBACK_HTTP_" + str(resp.status))
            return _hash(resp, maximum)
        finally:
            conn.close()

    def publish(self, path, expected_sha256, expected_size, name_suffix):
        """Only immutable manager-owned root registry/archive files; no caller paths."""
        require(isinstance(expected_sha256, str) and re.fullmatch(r"[a-f0-9]{64}", expected_sha256), "BAD_DIGEST")
        require(type(expected_size) is int and 0 < expected_size < LIMIT, "ASSET_SIZE_UNSUPPORTED")
        require(name_suffix in ("bundle.tar.gz", "receipt.json", "receipt.hmac", "docker.tar"), "BAD_ASSET_KIND")
        p = Path(path)
        real = p.resolve(strict=True)
        require(real == p and any(real.is_relative_to(Path(root)) for root in
                ("/var/lib/spinal-theorem-registry", "/var/lib/spinal/binary-archives")), "UNTRUSTED_PATH")
        for parent in (real, *real.parents):
            st = parent.lstat()
            require(st.st_uid == 0 and not st.st_mode & 0o022 and not stat.S_ISLNK(st.st_mode), "UNSAFE_ASSET_PATH")
        name = expected_sha256 + "." + name_suffix
        release = self._get(self.repo + "/releases/" + self.release_id)
        require(str(release.get("id")) == self.release_id and release.get("draft") is False,
                "RELEASE_SCOPE_MISMATCH")
        fd = os.open(real, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as source:
            require(stat.S_ISREG(os.fstat(source.fileno()).st_mode), "NOT_REGULAR_FILE")
            require(_hash(source) == (expected_sha256, expected_size), "SOURCE_BYTES_MISMATCH")
            row = self._find(name)
            if row is None:
                source.seek(0)
                headers = dict(self.headers, **{"Content-Type": "application/octet-stream",
                                               "Content-Length": str(expected_size)})
                url = self.repo + "/releases/" + self.release_id + "/assets?" + urlencode({"name": name})
                row = _json_response(*_request(UPLOAD, "POST", url, headers, source), 201)
            require(row.get("name") == name and row.get("state") == "uploaded" and
                    row.get("size") == expected_size and type(row.get("id")) is int and
                    row["id"] > 0, "ASSET_NOT_RECONCILED")
            require(_hash_after_seek(source) == (expected_sha256, expected_size), "SOURCE_CHANGED")
        asset_id = row["id"]
        require(self._readback(asset_id, expected_size) == (expected_sha256, expected_size), "ASSET_READBACK_MISMATCH")
        return {"release_id": self.release_id, "asset_id": asset_id, "asset_name": name,
                "publication_reference": "github-release:" + self.repo[7:] + ":" + self.release_id + ":" + str(asset_id),
                "sha256": expected_sha256, "bytes": expected_size, "readback_verified": True}

def _hash_after_seek(stream):
    stream.seek(0)
    return _hash(stream)
