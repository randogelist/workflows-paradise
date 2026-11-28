"""Attach the verified tail replay to a commit-specific private draft."""

import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "score1081"))
from score_publish import GitHub, PublicationError, REPO, require


def publish():
    activation = os.environ["GITHUB_SHA"]
    run_id = os.environ["GITHUB_RUN_ID"]
    attempt = os.environ["GITHUB_RUN_ATTEMPT"]
    require(re.fullmatch("[0-9a-f]{40}", activation) and run_id.isdecimal() and attempt.isdecimal()
            and os.environ["GITHUB_REPOSITORY"] == REPO and os.environ["GITHUB_REF"] == "refs/heads/main"
            and os.environ["GITHUB_EVENT_NAME"] == "push" and os.environ["GITHUB_JOB"] == "publish",
            "PUBLISH_CONTEXT")
    bundle_hash = os.environ["TAIL_BUNDLE_SHA256"]
    receipt_hash = os.environ["TAIL_RECEIPT_SHA256"]
    for expected, recovered in ((bundle_hash, os.environ["TAIL_RECOVERED_SHA256"]),
                                (receipt_hash, os.environ["TAIL_RECOVERED_RECEIPT_SHA256"])):
        require(re.fullmatch("[0-9a-f]{64}", expected) and expected == recovered, "RECOVERY_DIGEST")
    root = Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    path = root / f"score1081-tail-{run_id}-{attempt}" / "score1081-tail.zip"
    require(str(path) == os.environ["TAIL_BUNDLE"] and path.resolve(strict=True) == path
            and path.is_file() and 0 < path.stat().st_size <= 222 * 1024, "RECOVERED_BUNDLE")
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == bundle_hash, "BUNDLE_DIGEST")

    api = GitHub()
    repo = api.call()
    require(repo.get("full_name") == REPO and repo.get("private") is True, "PRIVATE_REPOSITORY")
    tag = "netcup-score1081-tail-" + activation
    name = "PrimeRoot1081-Tail-Netcup.zip"
    ref = api.call("/git/ref/tags/" + tag, allowed=(404,))
    if ref is not None:
        require(ref.get("object", {}).get("type") == "commit" and ref["object"]["sha"] == activation,
                "TAG_TARGET")
    draft = api.matching("/releases", "tag_name", tag)
    if draft is None:
        draft = api.call("/releases", {"tag_name": tag, "target_commitish": activation, "draft": True,
                         "name": "PrimeRoot1081 nested target replay",
                         "body": f"Netcup run {run_id}. Bundle SHA-256 {bundle_hash}. Receipt SHA-256 {receipt_hash}."},
                         allowed=(422,))
        if draft is None:
            draft = api.matching("/releases", "tag_name", tag)

    def verify_draft(record):
        require(isinstance(record, dict) and record.get("draft") is True and record.get("tag_name") == tag
                and record.get("target_commitish") == activation and type(record.get("id")) is int,
                "DRAFT_TARGET")
        return "/releases/" + str(record["id"])

    release_path = verify_draft(draft)
    require(verify_draft(api.call(release_path)) == release_path, "DRAFT_CHANGED")
    assets = release_path + "/assets"
    if api.matching(assets, "name", name) is None:
        api.call(assets + "?name=" + name, data, upload=True, allowed=(422,))
    for delay in (0, 1, 2):
        if delay:
            time.sleep(delay)
        asset = api.matching(assets, "name", name)
        if asset and asset.get("state") == "uploaded" and asset.get("digest"):
            break
    require(asset and asset.get("state") == "uploaded" and type(asset.get("id")) is int
            and asset.get("size") == len(data) and asset.get("digest") == "sha256:" + bundle_hash,
            "ASSET_DIGEST")
    require(verify_draft(api.call(release_path)) == release_path, "DRAFT_CHANGED")
    print("TAIL_REPLAY_DRAFT=" + json.dumps({"release_id": draft["id"], "asset_id": asset["id"],
          "draft": True, "tag": tag, "name": name, "zip_sha256": bundle_hash, "receipt_sha256": receipt_hash},
          sort_keys=True))


if __name__ == "__main__":
    try:
        publish()
    except PublicationError as exc:
        raise SystemExit("TAIL_REPLAY_DRAFT_ERROR=" + str(exc)) from None
