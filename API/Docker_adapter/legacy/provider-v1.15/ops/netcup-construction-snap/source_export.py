"""Host-only, non-force, expected-head GitHub source and flag delivery.
No compiler or proof authority. Call only for independently authorized snap.
"""
import base64
import hashlib
import json
import re
import socket
from urllib.parse import quote
from github_release import API, HOST, _request, _json_response

class ExportBlocked(RuntimeError):
    pass

def need(ok, why):
    if not ok:
        raise ExportBlocked(why)

SHA = re.compile(r"[a-f0-9]{40}\Z")
PATH = re.compile(r"[A-Za-z0-9_.+@/-]{1,512}\Z")
MAX_DELTA = 8 * 1024**2

def valid_path(path):
    return isinstance(path, str) and PATH.fullmatch(path) and all(
        s not in ("", ".", "..") and s.lower() != ".git" for s in path.split("/"))

def blob_id(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode()

class SourceExporter:
    def __init__(self, destination, token):
        need(socket.gethostname().split(".")[0] == HOST, "NETCUP_HOST_REQUIRED")
        self.repo = destination["repository"]
        self.repo_id = destination["repository_id"]
        self.branch = destination["branch"]
        need(not self.branch.startswith("dummy/"), "DUMMY_FORBIDDEN_IN_PRODUCTION")
        need(re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", self.repo)
             and self.repo.lower() != "randogelist/workflows-paradise",
             "PROOF_DESTINATION_NOT_AUTHORIZED")
        need(isinstance(self.repo_id, str) and re.fullmatch(r"[1-9][0-9]*", self.repo_id),
             "INVALID_REPOSITORY_ID")
        need(isinstance(self.branch, str) and re.fullmatch(r"[A-Za-z0-9._/-]{1,255}", self.branch)
             and all(s and not s.startswith(".") and not s.endswith(".lock") for s in self.branch.split("/"))
             and ".." not in self.branch and not self.branch.endswith("."),
             "INVALID_BRANCH")
        need(isinstance(token, str) and token and "\n" not in token and "\r" not in token,
             "CREDENTIAL_REQUIRED")
        self.base = "/repos/" + self.repo
        self.headers = {"Authorization": "Bearer " + token,
                        "User-Agent": "spinal-netcup-source-export",
                        "X-GitHub-Api-Version": "2022-11-28",
                        "Accept": "application/vnd.github+json"}
        self.allowed = frozenset(destination["authorized_proof_paths"])
        need(self.allowed and all(valid_path(x) and x.endswith(".lean") and
             not any(k.startswith(".") for k in x.split("/")) and
             x.rsplit("/", 1)[-1].lower() != "lakefile.lean" for x in self.allowed),
             "UNSAFE_PROOF_ALLOWLIST")
        need(destination["authorized_flag_path"] == ".spinal/UNCONDITIONAL.json",
             "FLAG_PATH_NOT_AUTHORIZED")
        self.flag_path = destination["authorized_flag_path"]
        self.baseline = destination["expected_branch_head"]
        self.baseline_tree = destination["baseline_tree"]
        need(SHA.fullmatch(self.baseline) and SHA.fullmatch(self.baseline_tree),
             "INVALID_BASELINE")

    def get(self, path):
        return _json_response(*_request(API, "GET", path, self.headers), 200)

    def head(self):
        repo = self.get(self.base)
        need(str(repo.get("id")) == self.repo_id and
             repo.get("full_name", "").lower() == self.repo.lower(),
             "REPOSITORY_ID_MISMATCH")
        ref = self.get(self.base + "/git/ref/heads/" + quote(self.branch, safe="/"))
        need(ref.get("ref") == "refs/heads/" + self.branch and
             ref["object"]["type"] == "commit" and SHA.fullmatch(ref["object"]["sha"]),
             "BRANCH_REF_MISMATCH")
        return ref["object"]["sha"]

    def commit(self, oid):
        need(isinstance(oid, str) and SHA.fullmatch(oid), "INVALID_COMMIT")
        c = self.get(self.base + "/git/commits/" + oid)
        need(c.get("sha") == oid and SHA.fullmatch(c["tree"]["sha"]), "COMMIT_MISMATCH")
        return c

    def tree(self, oid):
        result = self.get(self.base + "/git/trees/" + oid + "?recursive=1")
        need(result.get("sha") == oid and result.get("truncated") is False,
             "TREE_TRUNCATED_OR_MISMATCH")
        leaves = {}
        for item in result["tree"]:
            path = item["path"]
            need(isinstance(path, str) and path not in leaves, "DUPLICATE_TREE_PATH")
            if item["type"] != "tree":
                need(SHA.fullmatch(item["sha"]), "BAD_TREE_OBJECT")
                leaves[path] = (item["mode"], item["type"], item["sha"])
        return leaves

    def read_blob(self, oid):
        data = self.get(self.base + "/git/blobs/" + oid)
        need(data.get("sha") == oid and data.get("encoding") == "base64", "BLOB_READBACK")
        raw = base64.b64decode("".join(data["content"].split()), validate=True)
        need(blob_id(raw) == oid, "BLOB_BYTES_MISMATCH")
        return raw

    def export(self, parent, parent_tree, changes, message, closure_id, flag=False):
        """changes maps exact authorized paths to bytes, or None for authorized deletion.
        Reconcile only exact one-parent child with matching full tree, message and bytes.
        """
        need(SHA.fullmatch(parent) and SHA.fullmatch(parent_tree), "BAD_PARENT")
        need(isinstance(changes, dict) and bool(changes) and len(changes) <= 256,
             "BAD_CHANGE_SET")
        allowed = {self.flag_path} if flag else self.allowed
        need(set(changes) <= allowed and all(valid_path(k) for k in changes), "PATH_NOT_AUTHORIZED")
        need(not flag or (set(changes) == {self.flag_path} and isinstance(changes[self.flag_path], bytes)),
             "BAD_FLAG_CHANGE")
        need(isinstance(closure_id, str) and re.fullmatch(r"[a-f0-9]{64}", closure_id),
             "BAD_CLOSURE_ID")
        need(isinstance(message, str) and "\n" not in message and len(message) <= 256,
             "BAD_COMMIT_MESSAGE")
        need(self.commit(parent)["tree"]["sha"] == parent_tree, "BASE_TREE_MISMATCH")
        before = self.tree(parent_tree)
        need(not flag or self.flag_path not in before, "EXISTING_FLAG_REQUIRES_REVIEW")
        expected = dict(before)
        adds, dels = [], []
        for path, data in sorted(changes.items()):
            if path in before:
                need(before[path][0:2] == ("100644", "blob"), "NONREGULAR_DESTINATION")
            if data is None:
                need(not flag and path in before, "UNAUTHORIZED_DELETE")
                del expected[path]
                dels.append({"path": path})
            else:
                need(isinstance(data, bytes), "SOURCE_BYTES_REQUIRED")
                expected[path] = ("100644", "blob", blob_id(data))
                adds.append({"path": path, "contents": base64.b64encode(data).decode("ascii")})
        need(sum(len(a["contents"]) for a in adds) <= MAX_DELTA, "SOURCE_DELTA_TOO_LARGE")
        # Exact empty source delta does not require a new source commit.
        head = self.head()
        if expected == before and not flag:
            need(head == parent, "BASE_ADVANCED")
            result = parent
        elif head == parent:
            query = """mutation($input: CreateCommitOnBranchInput!) {
              createCommitOnBranch(input:$input) { commit { oid } }
            }"""
            obj = {"query": query, "variables": {"input": {
                "branch": {"repositoryNameWithOwner": self.repo, "refName": "refs/heads/" + self.branch},
                "expectedHeadOid": parent, "message": {"headline": message},
                "fileChanges": {"additions": adds, "deletions": dels},
                "clientMutationId": closure_id + ("-flag" if flag else "-source")}}}
            headers = dict(self.headers, **{"Content-Type": "application/json"})
            response = _json_response(*_request(API, "POST", "/graphql", headers, canonical(obj)), 200)
            need(not response.get("errors"), "EXPECTED_HEAD_COMMIT_BLOCKED")
            result = response["data"]["createCommitOnBranch"]["commit"]["oid"]
        else:
            # Lost HTTP response: only the exact already-created commit may reconcile.
            result = head
        c = self.commit(result)
        if result != parent:
            need([x["sha"] for x in c["parents"]] == [parent] and
                 c["message"] == message, "UNRELATED_OR_ADVANCED_BRANCH")
        tree = c["tree"]["sha"]
        need(self.tree(tree) == expected, "FULL_TREE_READBACK_MISMATCH")
        for path, data in changes.items():
            if data is not None:
                need(self.read_blob(expected[path][2]) == data, "SOURCE_READBACK_MISMATCH")
        need(self.head() == result, "BRANCH_ADVANCED_DURING_READBACK")
        return {"commit": result, "tree": tree, "parent": parent,
                "remote_readback_verified": True}
