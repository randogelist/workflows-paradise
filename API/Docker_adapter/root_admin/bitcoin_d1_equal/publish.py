"""Publish the complete verified D1 bundle to a private repository draft."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
import time
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "score1081"))
sys.path.insert(0, str(HERE.parent))
import primeroot_ci as v1
import score_relay
from score_publish import GitHub, PublicationError, REPO, require

ROOT_PIN = "9a1fbb670d18c590802085a52842a328878d61a4"
SOURCE_PIN = "ac9afc11bc33dd3a5c7691b4d573201be236da18"
ASSET = "Bitcoin-D1-Equal-Attempts-Netcup.zip"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def publish():
    info, event, mode = score_relay.context()
    require(not sys.argv[1:] and event == "push" and mode == "" and
            os.environ.get("GITHUB_JOB") == "aggregate", "D1_PUBLISH_CONTEXT")
    v1.pinned(ROOT_PIN, "score1081/score_publish.py")
    activation, run_id, attempt = info["relay_commit"], info["run_id"], info["attempt"]
    expected_hash = os.environ["D1_BUNDLE_SHA256"]
    require(re.fullmatch(r"[0-9a-f]{64}", expected_hash), "D1_BUNDLE_HASH_FIELD")
    root = Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    path = root / f"bitcoin-d1-equal-{run_id}-{attempt}-all" / "Bitcoin-D1-Equal-Attempts.zip"
    require(str(path) == os.environ["D1_BUNDLE"] and path.resolve(strict=True) == path and
            path.is_file() and 0 < path.stat().st_size <= 512 * 1024, "D1_PUBLISH_FILE")
    data = path.read_bytes()
    require(sha(data) == expected_hash, "D1_PUBLISH_DIGEST")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        expected_names = {"main.c", "d1_sha.c", "d1_sha.h", "protocol.md", "verify.py",
                          "worker.py", "submit.py", "independentreview.md", "request.json",
                          "d1-benchmark", "summary.json", "aggregate-receipt.json", "SHA256SUMS"}
        expected_names.update(f"shards/{shard:02d}.json" for shard in range(16))
        expected_names.update(f"receipts/{shard:02d}.json" for shard in range(16))
        entries = archive.infolist()
        require(len(entries) == len(expected_names) and {item.filename for item in entries} == expected_names and
                sum(item.file_size for item in entries) <= 2 * 1024 * 1024, "D1_ARCHIVE_SCOPE")
        receipt_bytes = archive.read("aggregate-receipt.json")
        summary_bytes = archive.read("summary.json")
        binary = archive.read("d1-benchmark")
    receipt = json.loads(receipt_bytes)
    summary = json.loads(summary_bytes)
    require(receipt.get("schema") == "bitcoin.d1.equal.aggregate.ci.v1" and
            receipt.get("state") == "SUCCEEDED" and receipt.get("relay_commit") == activation and
            receipt.get("run_id") == run_id and receipt.get("attempt") == attempt and
            receipt.get("source_revision") == SOURCE_PIN and receipt.get("host") == v1.HOST and
            receipt.get("summary_sha256") == sha(summary_bytes) and
            receipt.get("binary_sha256") == sha(binary) and binary.startswith(b"\x7fELF") and
            summary.get("pass") is True and summary.get("shards") == 16 and
            summary.get("attempts_per_arm") == 4294967296 and
            all(summary.get("arms", {}).get(arm, {}).get("attempts") == 4294967296
                for arm in ("baseline", "candidate")), "D1_PUBLISH_RECEIPT")

    api = GitHub()
    repo = api.call()
    require(repo.get("full_name") == REPO and repo.get("private") is True, "D1_PRIVATE_REPOSITORY")
    tag = "netcup-bitcoin-d1-equal-" + activation + "-a" + attempt
    ref = api.call("/git/ref/tags/" + tag, allowed=(404,))
    if ref is not None:
        require(ref.get("object", {}).get("type") == "commit" and ref["object"]["sha"] == activation,
                "D1_RELEASE_TAG")
    draft = api.matching("/releases", "tag_name", tag)
    if draft is None:
        draft = api.call("/releases", {"tag_name": tag, "target_commitish": activation, "draft": True,
                         "name": "Bitcoin difficulty-one equal-attempt pilot",
                         "body": f"Verified Netcup run {run_id}; 4294967296 measured attempts per arm. "
                                 f"Source {SOURCE_PIN}. Bundle SHA-256 {expected_hash}. "
                                 "Functionality and timing pilot; not a general mining advantage claim."}, allowed=(422,))
        if draft is None:
            draft = api.matching("/releases", "tag_name", tag)

    def verify_draft(record):
        require(isinstance(record, dict) and record.get("draft") is True and record.get("tag_name") == tag and
                record.get("target_commitish") == activation and type(record.get("id")) is int,
                "D1_DRAFT_TARGET")
        return "/releases/" + str(record["id"])

    release_path = verify_draft(draft)
    require(verify_draft(api.call(release_path)) == release_path, "D1_DRAFT_CHANGED")
    assets = release_path + "/assets"
    if api.matching(assets, "name", ASSET) is None:
        api.call(assets + "?name=" + ASSET, data, upload=True, allowed=(422,))
    asset = None
    for delay in (0, 1, 2):
        if delay:
            time.sleep(delay)
        asset = api.matching(assets, "name", ASSET)
        if asset and asset.get("state") == "uploaded" and asset.get("digest"):
            break
    require(asset and asset.get("state") == "uploaded" and type(asset.get("id")) is int and
            asset.get("size") == len(data) and asset.get("digest") == "sha256:" + expected_hash,
            "D1_ASSET_DIGEST")
    require(verify_draft(api.call(release_path)) == release_path, "D1_DRAFT_CHANGED")
    publication = {"release_id": draft["id"], "asset_id": asset["id"], "draft": True,
                   "tag": tag, "name": ASSET, "zip_sha256": expected_hash, "size": len(data),
                   "receipt_sha256": sha(receipt_bytes), "binary_sha256": sha(binary),
                   "source_revision": SOURCE_PIN}
    print("D1_PRIVATE_DRAFT=" + json.dumps(publication, sort_keys=True, separators=(",", ":")))
    # Transport the exact verified, non-secret publication through authenticated
    # job logs for clients whose connector cannot download release-asset bytes.
    encoded = base64.b64encode(data).decode("ascii")
    chunks = [encoded[i:i + 6000] for i in range(0, len(encoded), 6000)]
    print("D1_BUNDLE_CHUNKS=" + str(len(chunks)))
    for index, chunk in enumerate(chunks):
        print(f"D1_BUNDLE_B64_{index:05d}=" + chunk)


if __name__ == "__main__":
    try:
        publish()
    except Exception as exc:
        code = str(exc) if isinstance(exc, PublicationError) else type(exc).__name__
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{1,80}", code):
            code = "D1_PUBLICATION_FAILED"
        raise SystemExit("D1_PUBLISH_ERROR=" + code) from None
