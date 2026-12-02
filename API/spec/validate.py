#!/usr/bin/env python3
"""Check the provider's E runner policy, wire contract and archived CI configuration."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = Path("API/archive/provider-2.7.1")
PRIOR_COMMIT = "b98c3977bab14e9e0eaaa5de3a8a1bb664fcf555"
PRIOR_WORKFLOWS = "b72215784e618c88071e36fc7f7de31949d24101"
PRIOR_VALIDATOR = "c80728f0b92dc3d51ddf7d142100331ff81200bc"
ROUTES = {
    ("POST", "/api/v1/reset_target"): "RESET_TARGET",
    ("POST", "/api/v1/feed"): "FEED",
    ("GET", "/api/v1/status/{request_id}"): "STATUS",
    ("POST", "/api/v1/reset_local"): "RESET_LOCAL",
    ("POST", "/api/v1/supply_identity"): "SUPPLY_IDENTITY",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key: " + key)
        result[key] = value
    return result


def read(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"), object_pairs_hook=unique_object)


def fields(record, expected, location):
    for key, value in expected.items():
        require(key in record and type(record[key]) is type(value) and record[key] == value,
                f"{location}.{key} must equal {value!r}")


def check_routing(state, policy, wire):
    fields(state["execution"], {
        "scope": "ALL_CONSUMERS", "runner_target": "WSL-Leaner",
        "runner_repository": "randogelist/test", "runner_label": "leaner-e",
        "fallback": None, "netcup_dispatch": False, "github_artifact_uploads": False,
        "lean_host": "WSL_LEANER_PENDING_AUTHORIZATION", "github_ci_lean": False,
        "local_lean": False, "local_lake": False, "local_kernel_audits": False,
    }, "CURRENT_STATE.execution")
    route = policy["runner_policy"]
    fields(route, {
        "scope": "ALL_CONSUMERS_ALL_NEW_JOBS", "target": "WSL_LEANER_E_ONLY",
        "distribution": "Leaner", "volume": "E:", "legacy_netcup": "RETIRED",
        "fallback": [], "production_api_available": False, "lean_execution_enabled": False,
        "github_artifact_uploads": False,
    }, "workflow.runner_policy")
    fields(route["cache"], {"storage": "NATIVE_WSL_E", "github_cache": False},
           "workflow.runner_policy.cache")
    fields(wire, {"x-execution-host": "WSL_LEANER_E_ONLY", "x-production-available": False,
                  "x-github-artifact-uploads": False, "x-status": "PROPOSED_NOT_IMPLEMENTED"},
           "openapi")
    require("wsl_leaner_e" in policy["components"] and "netcup" not in policy["components"],
            "workflow.components must designate the E worker")
    require(not wire.get("servers"), "the undeployed contract must not advertise a live server")
    active = ROOT / ".github/workflows"
    triggers = sorted(p.name for p in active.glob("*") if p.suffix.lower() in {".yml", ".yaml"})
    require(not triggers, "provider-local workflows would bypass the private/test queue: " + ", ".join(triggers))
    for request in sorted((ROOT / "API/Docker_adapter/root_admin").rglob("*request*.json")):
        fields(read(request), {"enabled": False}, str(request.relative_to(ROOT)))
    if os.environ.get("GITHUB_ACTIONS") == "true":
        require(os.environ.get("GITHUB_REPOSITORY") == state["execution"]["runner_repository"],
                "run provider CI in the registered runner repository")


def check_contract(state, policy, wire):
    fields(state["provider"], {"branch": "main", "version": (ROOT / "VERSION").read_text().strip()},
           "CURRENT_STATE.provider")
    fields(state["runtime"], {"admission_enabled": False}, "CURRENT_STATE.runtime")
    fields(state, {"proof_evidence_created": False}, "CURRENT_STATE")
    require({(op["method"], op["path"]) for op in policy["api"]} == set(ROUTES)
            and len(policy["api"]) == len(ROUTES), "the five provider operations must match")
    wire_routes = {(method.upper(), path): operation["operationId"]
                   for path, methods in wire["paths"].items() for method, operation in methods.items()}
    require(wire_routes == ROUTES, "OpenAPI operations differ from the provider contract")
    fields(policy["work"], {"microgoals": ["M1", "M2", "M3"],
                            "microgoal_submission_required": False,
                            "microgoal_owner": "GPT_WORKER_INTERNAL_REASONING"}, "workflow.work")
    require(not any(name.startswith("microgoal_") for name in policy["work"]["envelope"]),
            "internal microgoals must stay outside the FEED envelope")
    require("sorryAx" in policy["work"]["proof_policy"], "missing proof-audit boundary")
    fields(policy["outcomes"]["STRICT"], {"branch_rule": 'working_branch + "_unconditional"',
                                          "eligible_store": "UNCONDITIONAL"}, "STRICT")
    fields(policy["outcomes"]["SOFT"], {"eligible_store": "CONDITIONAL_ONLY"}, "SOFT")
    fields(policy["outcomes"]["DUMMY"], {"allowed_tiers": ["SOFT"]}, "DUMMY")
    phases = set(policy["lifecycle"]["phases"])
    reachable = {"DRAFT"}
    transitions = policy["lifecycle"]["transitions"]
    for start, end, condition in transitions:
        require(start in phases and end in phases and condition, f"invalid transition {start} -> {end}")
        require(end != "COMPLETE" or start == "PUBLISHING", "completion requires publication")
        require(start not in {"FINALIZING", "PUBLISHING"} or end not in {"CANCELLING", "ABORTED"},
                "finalization cannot be cancelled")
    for _ in phases:
        reachable.update(end for start, end, _ in transitions if start in reachable)
    require(reachable == phases, "unreachable lifecycle phase")
    steps = [name for name, description in policy["finalization"]["steps"]]
    require(steps == ["CLAIM", "PREPARE_SOURCE", "LOCAL_COMMIT", "CERTIFY", "PACKAGE", "DATABASE",
                      "GITHUB_SOURCE", "NATIVE_BINARY_READBACK", "GITHUB_FLAG", "COMPLETE"],
            "invalid finalization order or publication destination")
    notes = read("PATCH-NOTES.json")["notes"]
    require(len({n["id"] for n in notes}) == len(notes), "duplicate patch note")
    require(all(n["status"] in {"ACTIVE", "CLEARED"} for n in notes), "invalid patch-note status")
    require(all(n["cleared_at_utc"] for n in notes if n["status"] == "CLEARED"),
            "cleared patch note lacks its timestamp")


def check_history(source_tree):
    record = read(ARCHIVE / "manifest.json")
    fields(record, {"source_commit": PRIOR_COMMIT, "workflow_tree": PRIOR_WORKFLOWS,
                    "legacy_workflows_active": False}, "archived provider")
    listed = {entry["path"]: entry for entry in record["files"]}
    require(len(listed) == len(record["files"]) == 16, "archive must identify 15 workflows and the prior validator")
    archive_files = {p.relative_to(ROOT / ARCHIVE).as_posix()
                     for p in (ROOT / ARCHIVE / ".github/workflows").iterdir() if p.is_file()}
    require(set(listed) == archive_files | {"API/spec/validate.py"}, "incomplete workflow archive")
    fields(listed["API/spec/validate.py"], {"git_blob": PRIOR_VALIDATOR}, "archived validator")
    for name, info in listed.items():
        path = ROOT / ARCHIVE / name
        require(path.is_file() and path.stat().st_size == info["bytes"],
                f"archived file missing or size changed: {name}")
    snapshot = read("API/Docker_adapter/legacy/SNAPSHOT.json")
    fields(snapshot, {"snapshot_path": "API/Docker_adapter/legacy/provider-v1.15",
                      "source_tree": "733722200b3b8ed815f9e6a82b98f688398216de",
                      "legacy_workflows_active": False, "mode": "REFERENCE_ONLY"}, "v1.15 snapshot")
    old_root = ROOT / snapshot["snapshot_path"]
    if source_tree:
        tree = read(source_tree.resolve())
        fields(tree, {"truncated": False}, "archived tree")
        require(tree["sha"] in {snapshot["source_tree"], snapshot["source_commit"]},
                "supplied tree belongs to a different legacy source")
        require(sum(entry["type"] == "blob" for entry in tree["tree"]) == snapshot["blob_count"],
                "legacy source-tree blob count has changed")
    else:
        require(sum(p.is_file() for p in old_root.rglob("*")) == snapshot["blob_count"],
                "incomplete v1.15 historical snapshot")
    # Read existing objects so an unstaged migration and a committed provider
    # checkout can both be checked, without creating any new digest.
    if (ROOT / ".git").exists():
        original = subprocess.run(["git", "ls-tree", "-r", PRIOR_WORKFLOWS], cwd=ROOT,
                                  capture_output=True, text=True, check=True)
        for line in original.stdout.splitlines():
            metadata, name = line.split("\t", 1)
            fields(listed[".github/workflows/" + name], {"git_blob": metadata.split()[2]},
                   "archived original workflow " + name)
        for name, info in listed.items():
            obj = subprocess.run(["git", "cat-file", "blob", info["git_blob"]], cwd=ROOT,
                                 capture_output=True, check=True)
            require((ROOT / ARCHIVE / name).read_bytes() == obj.stdout,
                    f"archive differs from its original Git object: {name}")
        path = snapshot["snapshot_path"]
        result = subprocess.run(["git", "ls-tree", "HEAD", "--", path], cwd=ROOT,
                                capture_output=True, text=True, check=True)
        entries = result.stdout.split()
        require(len(entries) == 4 and entries[2] == snapshot["source_tree"],
                "archived v1.15 Git tree differs")


def check_testbase():
    folder = Path("API/spec/testbase")
    manifest = read(folder / "manifest.json")
    cases = manifest["cases"]
    require([c["id"] for c in cases] == [f"CASE{i:03}" for i in range(1, 101)], "testbase needs 100 ordered cases")
    actual_paths = {p.relative_to(ROOT / folder).as_posix()
                    for p in (ROOT / folder / "cases").rglob("*.lean")}
    require(actual_paths == {c["path"] for c in cases}, "testbase source inventory mismatch")
    template = read(folder / "snap-contract.json")
    fields(template, {"template_only": True, "initial_status": "UNARMED"}, "test contract")
    fields(manifest["snap_contracts"], {"count": 100, "actual_registrations": 0, "triggered": 0,
                                        "completed": 0}, "testbase.snap_contracts")
    for case in cases:
        fields(case, {"execution_status": "NOT_RUN", "certificate": None}, case["id"])
        fields(case["snap_contract"], {"initial_status": "UNARMED", "terminal_receipt": None,
                                       "branches_created": False}, case["id"])
    fields(read(folder / "test01-mixed-feed/protocol.json")["result"],
           {"status": "NOT_RUN", "e2e_pass": False, "observed_attempts": []}, "Test01 result")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-tree-json", type=Path, help="authoritative historical v1.15 tree metadata")
    parser.add_argument("--verify-integrity", action="store_true",
                        help="also calculate and check fixture digests and run full wire-schema tests")
    args = parser.parse_args()
    state, policy, wire = (read(p) for p in ("CURRENT_STATE.json", "API/spec/workflow.json", "API/spec/openapi.json"))
    for name in ("README.md", "GPT.txt", "INDEX-WORTHY.txt", "GPT/spec/GPT.txt", "GPT/spec/README.md",
                 "API/spec/README.md", "API/spec/PROTOCOL.md"):
        require((ROOT / name).is_file(), "missing entrypoint: " + name)
    check_routing(state, policy, wire)
    check_contract(state, policy, wire)
    check_history(args.source_tree_json)
    check_testbase()
    if args.verify_integrity:
        for path in ("API/spec/testbase/validate.py", "API/spec/check_api.py"):
            subprocess.run([sys.executable, "-B", str(ROOT / path)], cwd=ROOT, check=True)
    print("PROVIDER_STATIC_VALIDATION=PASS")
    print("RUNNER_REPOSITORY=randogelist/test  RUNNER_LABEL=leaner-e  PROVIDER_WORKFLOWS=0")
    print("LEAN_EXECUTION=NONE  ARTIFACT_UPLOADS=DISABLED")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(f"Provider validation failed: {error}")
