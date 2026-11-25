"""Test-only DUMMY profile. Never imported by production native manager.

An assignment binds the explicit proposition and premise, source, branch and
tag. No caller-supplied tag can change a production lease. Live dummy service
requires independent authorization and actual conditional Netcup compiler
audit; this module is a wire/fixture contract, not that service.
"""
import re
from snap import need, digest, hex64, Snap

DUMMY_FLAG=".spinal/DUMMY-CLOSURE.json"
DUMMY_SCHEMA="spinal-dummy-root-assignment-v1"
TAG="DUMMY"
TERMINAL="DUMMY-ROOT-CLOSED"
FIELDS={"schema","execution_tag","construction_mode","root_id",
        "designated_declaration","target_proposition","explicit_premise",
        "expected_type_display","source_sha256","provider_commit","destination",
        "production_registry_admission","proof_evidence"}

def validate_assignment(a):
    need(isinstance(a,dict) and set(a)==FIELDS,"DUMMY_ASSIGNMENT_FIELDS")
    need(a["schema"]==DUMMY_SCHEMA and a["execution_tag"]==TAG and
         a["construction_mode"]=="ROOT" and a["production_registry_admission"] is False
         and a["proof_evidence"] is False,"DUMMY_CLASSIFICATION_REQUIRED")
    need(isinstance(a["root_id"],str) and re.fullmatch(r"[A-Za-z0-9_]{3,96}",a["root_id"])
         and all(isinstance(a[k],str) and 0<len(a[k])<=16384
                 for k in ("designated_declaration","target_proposition","explicit_premise",
                           "expected_type_display"))
         and hex64(a["source_sha256"]) and re.fullmatch(r"[a-f0-9]{40}",a["provider_commit"]),
         "DUMMY_TARGET_INVALID")
    # Explicit proposition-as-premise is permitted; no implicit discharge.
    need(a["expected_type_display"]==a["explicit_premise"]+" → "+a["target_proposition"],
         "DUMMY_PREMISE_TYPE_MISMATCH")
    d=a["destination"]
    need(isinstance(d,dict) and set(d)=={"repository","repository_id","branch",
         "expected_branch_head","baseline_tree","proof_path","flag_path"},"DUMMY_DESTINATION_FIELDS")
    need(re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+",d["repository"])
         and d["repository"].lower()!="randogelist/workflows-paradise"
         and re.fullmatch(r"[1-9][0-9]*",d["repository_id"])
         and re.fullmatch(r"dummy/[A-Za-z0-9._/-]+",d["branch"])
         and all(x not in ("",".","..") and not x.startswith(".") for x in d["branch"].split("/"))
         and re.fullmatch(r"dummy/delivery/[A-Za-z0-9_]+\.lean",d["proof_path"])
         and d["flag_path"]==DUMMY_FLAG
         and all(re.fullmatch(r"[a-f0-9]{40}",d[k]) for k in ("expected_branch_head","baseline_tree")),
         "DUMMY_DESTINATION_FORBIDDEN")
    return a

def bind_request(a,wrapper,expected_operation,validate_feed):
    """Same five route paths; distinct test envelope around v6 structural packet.
    Production native v6 rejects this envelope. No authority from this check."""
    validate_assignment(a)
    need(isinstance(wrapper,dict) and set(wrapper)=={"schema","execution_tag",
         "assignment_sha256","request"} and wrapper["schema"]=="spinal-dummy-feed-v1"
         and wrapper["execution_tag"]==TAG and wrapper["assignment_sha256"]==digest(a),
         "DUMMY_REQUEST_SCOPE")
    feed=wrapper["request"]
    validate_feed(feed,feed["worker_id"],expected_operation)
    if expected_operation=="RESET_TARGET":
        need(feed["target_construction_mode"]=="ROOT" and
             feed["target_assignment_sha256"]==digest(a),"DUMMY_RESET_ASSIGNMENT_MISMATCH")
    else:
        need(feed["construction_mode"]=="ROOT","DUMMY_MODE_MISMATCH")
    if expected_operation=="COMPILE":
        from hashlib import sha256
        rows=feed["packet"]["files"]
        need(len(rows)==1 and rows[0]["path"]==a["destination"]["proof_path"] and
             rows[0]["action"]=="add" and
             sha256(rows[0]["code"].encode()).hexdigest()==a["source_sha256"],
             "DUMMY_SOURCE_SCOPE")
    return feed

def fixture_snap(a,feed):
    """Only for isolated simulation. Never synthesize production work audit."""
    need(feed["construction_mode"]=="ROOT","DUMMY_MODE_MISMATCH")
    # This digest identifies a synthetic fixture, not an actual audit receipt.
    return Snap("ROOT",feed["contract_sha256"],feed["lease_sha256"],
                feed["generation"],feed["workspace_epoch"],feed["request_id"],digest(feed),
                feed["packet"]["resulting_inventory_sha256"],
                digest({"schema":"DUMMY_SIMULATION_NOT_A_WORK_AUDIT","assignment":digest(a)})).record()

def terminal(a,snap,flag,simulation):
    validate_assignment(a)
    need(type(simulation) is bool and flag["closure_id"]==snap["closure_id"] and
         flag["execution_tag"]==TAG and flag["proof_evidence"] is False
         and flag["production_registry_admission"] is False,"DUMMY_FLAG_SCOPE")
    return {"schema":"spinal-dummy-status-v1","execution_tag":TAG,"construction_mode":"ROOT",
            "status":"DUMMY_SIMULATION_COMPLETE" if simulation else TERMINAL,
            "simulation":simulation,"closure_id":snap["closure_id"],
            "assignment_sha256":digest(a),"conditional_type":a["expected_type_display"],
            "proof_evidence":False,"production_registry_admission":False,
            "flag":flag}
