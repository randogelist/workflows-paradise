"""Mode-bound automatic delivery. Runs only as a trusted Netcup manager extension.
Compiler audit, signing and registry admission are independently trusted host
services, not worker callbacks. This module executes the actual GitHub and
Docker delivery steps and binds their observed results to durable evidence.
"""
import os
import re
import socket
import subprocess
from pathlib import Path
from snap import MODES, STAGES, need, hex64, digest
from evidence import (REGISTRY, ARCHIVES, canonical, sha, parse, trusted, read,
                      hash_file, verified_json, sign_record, match, package_changes)
from github_release import GitHubRelease, HOST
from source_export import SourceExporter

FENCE=("construction_mode","contract_sha256","lease_sha256","generation","workspace_epoch")
PROFILE="NATIVE_MODE_BOUND_AUTO_CLOSE"

def scope(rec):
    c=rec["context"]; s=rec["snap"]; a=c["assignment"]; q=c["request"]
    return {**{k:s[k] for k in FENCE},"closure_id":s["closure_id"],
            "trigger_request_id":s["trigger_request_id"],
            "trigger_request_sha256":s["trigger_request_sha256"],
            "worker_id":q["worker_id"],"principal_id":c["principal_id"],
            "provider_commit":a["provider_commit"]}

def expected_decl(a):
    mode=a["construction_mode"]
    d={"kind":MODES[mode],"qualified_name":a["designated_"+mode.lower()+"_declaration"],
       "type_sha256":a["exact_elaborated_type_sha256"],
       "target_endpoint_sha256":a["target_endpoint"]["canonical_identity_sha256"],
       "premise_contract_sha256":a["premise_contract_sha256"]}
    if mode=="BRIDGE":
        d["source_endpoint_sha256"]=a["source_endpoint"]["canonical_identity_sha256"]
    return d

def manifest_scope(rec):
    a=rec["context"]["assignment"]; q=rec["context"]["request"]; s=rec["snap"]
    return {**{k:s[k] for k in FENCE},"profile":PROFILE,
            "provider_commit":a["provider_commit"],"toolchain":"leanprover/lean4:v4.33.0",
            "mathlib_free":True,"foundation_sha256":a["foundation_sha256"],
            "environment_lock_sha256":a["environment_lock_sha256"],
            "library_lock_sha256":q["library_lock_sha256"],
            "canonical_type_sha256":a["exact_elaborated_type_sha256"],
            "axiom_policy_sha256":a["allowed_axiom_policy_sha256"]}

class Delivery:
    def __init__(self, backend, proof_key, delivery_key, archive_script):
        need(os.geteuid()==0 and socket.gethostname().split(".")[0]==HOST,
             "AUTHORIZED_NETCUP_MANAGER_REQUIRED")
        need(proof_key != delivery_key,"SEPARATE_AUDIT_AND_DELIVERY_KEYS_REQUIRED")
        self.backend=backend
        self.proof_key=proof_key
        self.delivery_key=delivery_key
        self.archive_script=trusted(Path(archive_script))

    def folder(self,rec):
        cid=rec["snap"]["closure_id"]
        need(hex64(cid),"BAD_CLOSURE")
        return trusted(REGISTRY/"staging"/cid,directory=True)

    def auth(self,rec,name):
        folder=self.folder(rec)
        return verified_json(folder/(name+".json"),folder/(name+".hmac"),self.proof_key)

    def receipt(self,rec,stage,data):
        obj={"schema":"spinal-construction-delivery-stage-v1",**scope(rec),
             "stage":stage,"data":data}
        h=sign_record(self.folder(rec),"delivery-"+stage.lower()+".json",obj,self.delivery_key)
        return {"stage":stage,"closure_id":rec["snap"]["closure_id"],
                "construction_mode":rec["snap"]["construction_mode"],"receipt_sha256":h,
                "data":data}

    def previous(self,rec,stage):
        row=rec["evidence"][stage]
        folder=self.folder(rec)
        obj,h=verified_json(folder/("delivery-"+stage.lower()+".json"),
                            folder/("delivery-"+stage.lower()+".hmac"),self.delivery_key)
        match(obj,{"schema":"spinal-construction-delivery-stage-v1",**scope(rec),
                   "stage":stage,"data":row["data"]},"STAGE_RECEIPT_MISMATCH")
        need(h==row["receipt_sha256"],"STAGE_RECEIPT_DIGEST")
        return row

    def final(self,rec):
        r,h=self.auth(rec,"receipt")
        a=rec["context"]["assignment"]; d=a["github_destination"]
        match(r,{"schema":"netcup-construction-final-pass-receipt-v2",**scope(rec),
                 **manifest_scope(rec),"result":"PASS","repository":d["repository"],
                 "branch":d["branch"],"remote_source_readback_verified":True},
              "FINAL_RECEIPT_SCOPE_MISMATCH")
        match(r["declaration"],expected_decl(a),"FINAL_DECLARATION_MISMATCH")
        need(("source_endpoint_sha256" in r["declaration"])==(a["construction_mode"]=="BRIDGE"),
             "FINAL_ENDPOINT_MODE")
        need(hash_file(self.folder(rec)/"bundle.tar.gz")==(r["bundle_sha256"],r["bundle_bytes"]),
             "FINAL_BUNDLE_BYTES_MISMATCH")
        need(hash_file(self.folder(rec)/"manifest.json")[0]==r["manifest_sha256"],
             "FINAL_MANIFEST_MISMATCH")
        return r,h

    def source(self,rec):
        a=rec["context"]["assignment"]
        d=a["github_destination"]
        # backend resolves an operator-approved, repo-scoped host credential;
        # credentials are never stored in the journal or sent to a Leaner.
        return SourceExporter(d,self.backend.source_credential(rec))

    def finalize(self,rec):
        # Idempotent host operation: exact audited frozen candidate is built with
        # pinned read-only dependencies and safe measured annotations. No new
        # compiler launch on a delivery retry if the prepared result already exists.
        self.backend.prepare_final(rec)
        prepared,ph=self.auth(rec,"prepared")
        s=rec["snap"]; a=rec["context"]["assignment"]; dest=a["github_destination"]
        match(prepared,{"schema":"spinal-construction-prepared-v1",**scope(rec),
                        "assignment_sha256":digest(a),"result":"AUDITED_PREPARED",
                        "candidate_inventory_sha256":s["candidate_inventory_sha256"],
                        "work_audit_receipt_sha256":s["work_audit_receipt_sha256"]},
              "PREPARED_SCOPE_MISMATCH")
        folder=self.folder(rec)
        need(hash_file(folder/"bundle.tar.gz")==(prepared["bundle_sha256"],prepared["bundle_bytes"])
             and hash_file(folder/"manifest.json")[0]==prepared["manifest_sha256"],
             "PREPARED_PACKAGE_MISMATCH")
        m=parse(read(folder/"manifest.json"))
        match(m,{"schema":"spinal-construction-package-manifest-v2",**manifest_scope(rec),
                 "binary_protocol":"SPINAL_COMPOSABLE_BINARY_V1",
                 "source_inventory_sha256":prepared["final_source_inventory_sha256"]},
              "PREPARED_MANIFEST_SCOPE")
        match(m["declaration"],expected_decl(a),"PREPARED_DECLARATION_MISMATCH")
        need(("source_endpoint_sha256" in m["declaration"])==(a["construction_mode"]=="BRIDGE"),
             "MANIFEST_ENDPOINT_MODE")
        for k in ("source_inventory_sha256","compiler_build_sha256","profile_timing_sha256",
                  "final_timing_sha256","final_build_receipt_sha256","exact_type_audit_sha256",
                  "transitive_axiom_audit_sha256","serialized_proof_audit_sha256",
                  "full_import_inventory_sha256"):
            need(hex64(m[k]),"MISSING_FINAL_AUDIT_REFERENCE")
        changes=package_changes(folder,prepared,m)
        mode=s["construction_mode"]; target=a[mode.lower()+"_id"]
        message="[SPINAL]["+mode+"-FINALIZE] "+target+" "+s["contract_sha256"]
        source=self.source(rec).export(dest["expected_branch_head"],dest["baseline_tree"],
                                         changes,message,s["closure_id"])
        # Only the trusted final-pass authority may issue receipt.json/hmac.
        self.backend.seal_final(rec,ph,source)
        receipt,rh=self.final(rec)
        match(receipt,{"source_commit":source["commit"],"source_tree":source["tree"],
                       "manifest_sha256":prepared["manifest_sha256"],
                       "bundle_sha256":prepared["bundle_sha256"],"bundle_bytes":prepared["bundle_bytes"],
                       **{k:m[k] for k in ("source_inventory_sha256","compiler_build_sha256",
                           "profile_timing_sha256","final_timing_sha256","final_build_receipt_sha256",
                           "exact_type_audit_sha256","transitive_axiom_audit_sha256",
                           "serialized_proof_audit_sha256","full_import_inventory_sha256",
                           "dependency_packages_in_order","declaration")}},
              "FINAL_RECEIPT_NOT_PREPARED_BYTES")
        return {"prepared_sha256":ph,"final_receipt_sha256":rh,
                "source_commit":source["commit"],"source_tree":source["tree"],
                "bundle_sha256":receipt["bundle_sha256"],"bundle_bytes":receipt["bundle_bytes"]}

    def archive(self,rec):
        f=self.previous(rec,"FINALIZE")["data"]; r,rh=self.final(rec)
        need(rh==f["final_receipt_sha256"],"FINAL_RECEIPT_CHANGED")
        folder=self.folder(rec)
        auth_hash=hash_file(folder/"receipt.hmac")[0]
        key=sha(("SPINAL_CONSTRUCTION_ARCHIVE_V2:"+r["bundle_sha256"]+":"+rh+":"+auth_hash).encode())
        # Fixed local root-owned Docker helper; no shell RPC and no arbitrary args.
        result=subprocess.run(["/bin/bash",str(self.archive_script),str(folder)],
                              stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL,timeout=7200,check=False,
                              env={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LANG":"C.UTF-8"})
        need(result.returncode==0,"DOCKER_ARCHIVE_BLOCKED_RECONCILE")
        path=trusted(ARCHIVES/key,directory=True)
        t=parse(read(path/"transport.json"))
        match(t,{"schema":"spinal-construction-docker-transport-v2","archive_id":key,
                 "bundle_sha256":r["bundle_sha256"],"receipt_sha256":rh,
                 "receipt_auth_sha256":auth_hash,"inner_bytes_readback":True,
                 "registry_admission":False},"DOCKER_TRANSPORT_MISMATCH")
        need(isinstance(t["image_id"],str) and re.fullmatch(r"sha256:[a-f0-9]{64}",t["image_id"])
             and hash_file(path/"image.tar")==(t["docker_save_sha256"],t["docker_save_bytes"]),
             "DOCKER_SAVED_BYTES_MISMATCH")
        return {k:t[k] for k in ("archive_id","image_id","docker_save_sha256","docker_save_bytes")}

    def publish(self,rec):
        f=self.previous(rec,"FINALIZE")["data"]; a=self.previous(rec,"ARCHIVE")["data"]
        r,rh=self.final(rec)
        need(rh==f["final_receipt_sha256"],"FINAL_RECEIPT_CHANGED")
        dest=rec["context"]["assignment"]["github_destination"]["artifact_destination"]
        g=GitHubRelease(dest["repository"],dest["release_id"],self.backend.artifact_credential(rec))
        repo=g._get(g.repo)
        need(repo.get("full_name","").lower()==dest["repository"].lower()
             and (dest["visibility_scope"]=="PUBLIC" or repo.get("private") is True),
             "PUBLICATION_VISIBILITY_MISMATCH")
        folder=self.folder(rec)
        paths={"bundle.tar.gz":folder/"bundle.tar.gz","receipt.json":folder/"receipt.json",
               "receipt.hmac":folder/"receipt.hmac","docker.tar":ARCHIVES/a["archive_id"]/"image.tar"}
        expected={"bundle.tar.gz":(r["bundle_sha256"],r["bundle_bytes"]),
                  "receipt.json":hash_file(paths["receipt.json"]),
                  "receipt.hmac":hash_file(paths["receipt.hmac"]),
                  "docker.tar":(a["docker_save_sha256"],a["docker_save_bytes"])}
        need(expected["receipt.json"][0]==rh,"FINAL_RECEIPT_CHANGED")
        assets={}
        for name,path in paths.items():
            assets[name]=g.publish(path,*expected[name],name)
        # Each publish reads the actual uploaded bytes; no proof admission here.
        return {"assets":assets,"publication_reference":assets["bundle.tar.gz"]["publication_reference"],
                "docker_archive":{**a,"publication_reference":assets["docker.tar"]["publication_reference"],
                                  "readback_verified":True}}

    def index(self,rec):
        f=self.previous(rec,"FINALIZE")["data"]; p=self.previous(rec,"PUBLISH")
        r,rh=self.final(rec)
        need(rh==f["final_receipt_sha256"],"FINAL_RECEIPT_CHANGED")
        # Independently verify all actual import/namespace/ACL evidence and
        # durably admit to the existing registry in its own serializable transaction.
        self.backend.index_verified(rec,rh,p["receipt_sha256"])
        idx,ih=self.auth(rec,"index")
        match(idx,{"schema":"spinal-construction-registry-admission-v1",**scope(rec),
                   "final_receipt_sha256":rh,"bundle_sha256":r["bundle_sha256"],
                   "publication_readback_receipt_sha256":p["receipt_sha256"],
                   "canonical_identity_id":r["declaration"]["canonical_id"],
                   "declaration_kind":r["declaration"]["kind"],
                   "canonical_type_sha256":r["canonical_type_sha256"],
                   "registry_admission_verified":True},"REGISTRY_ADMISSION_MISMATCH")
        need(all(hex64(idx[k]) for k in ("registry_index_sha256","registry_catalog_sha256"))
             and type(idx["registry_catalog_revision"]) is int and idx["registry_catalog_revision"]>=0,
             "REGISTRY_ADMISSION_INCOMPLETE")
        return {**{k:idx[k] for k in ("registry_index_sha256","registry_catalog_sha256",
                                     "registry_catalog_revision")},"index_receipt_sha256":ih}

    def flag(self,rec):
        f=self.previous(rec,"FINALIZE")["data"]; p=self.previous(rec,"PUBLISH")
        i=self.previous(rec,"INDEX")["data"]; r,rh=self.final(rec)
        need(rh==f["final_receipt_sha256"],"FINAL_RECEIPT_CHANGED")
        a=rec["context"]["assignment"]; s=rec["snap"]; dest=a["github_destination"]
        mode=s["construction_mode"]; d=r["declaration"]; archive=p["data"]["docker_archive"]
        flag={"schema":"spinal-construction-unconditional-flag-v2","profile":PROFILE,
              "unconditional_flag":True,"evidence_status":"FROZEN_UNCONDITIONAL",
              mode.lower()+"_id":a[mode.lower()+"_id"],"project_repository":dest["repository"],
              "assigned_branch":dest["branch"],"provider_commit":a["provider_commit"],
              "closure_id":s["closure_id"],"trigger_request_id":s["trigger_request_id"],
              "trigger_request_sha256":s["trigger_request_sha256"],**{k:s[k] for k in FENCE},
              **{k:r[k] for k in ("source_commit","source_tree","source_inventory_sha256",
                                  "canonical_type_sha256","foundation_sha256","environment_lock_sha256",
                                  "library_lock_sha256","axiom_policy_sha256","bundle_sha256","bundle_bytes")},
              "canonical_identity_id":d["canonical_id"],"target_endpoint_sha256":d["target_endpoint_sha256"],
              "final_receipt_sha256":rh,"publication_reference":p["data"]["publication_reference"],
              "publication_readback_receipt_sha256":p["receipt_sha256"],
              **{k:i[k] for k in ("registry_index_sha256","registry_catalog_sha256","registry_catalog_revision")},
              "snap_kind":s["snap_kind"],"work_audit_receipt_sha256":s["work_audit_receipt_sha256"],
              "candidate_inventory_sha256":s["candidate_inventory_sha256"],
              "archive_id":archive["archive_id"],"docker_save_sha256":archive["docker_save_sha256"],
              "docker_save_bytes":archive["docker_save_bytes"],
              "docker_publication_reference":archive["publication_reference"],
              "docker_publication_readback_receipt_sha256":p["receipt_sha256"]}
        if mode=="BRIDGE":
            flag["source_endpoint_sha256"]=d["source_endpoint_sha256"]
        raw=canonical(flag)
        need(sign_record(self.folder(rec),"unconditional-flag.json",flag,self.delivery_key)==sha(raw),
             "FLAG_RECORD_MISMATCH")
        message="[SPINAL][FROZEN-UNCONDITIONAL] "+a[mode.lower()+"_id"]+" "+s["contract_sha256"]
        delivered=self.source(rec).export(r["source_commit"],r["source_tree"],
                      {dest["authorized_flag_path"]:raw},message,s["closure_id"],flag=True)
        return {"project_repository":dest["repository"],"assigned_branch":dest["branch"],
                "construction_mode":mode,"contract_sha256":s["contract_sha256"],
                "closure_id":s["closure_id"],"source_commit":r["source_commit"],"source_tree":r["source_tree"],
                "flag_path":dest["authorized_flag_path"],"flag_commit":delivered["commit"],
                "flag_tree":delivered["tree"],"flag_sha256":sha(raw),"unconditional_flag":True,
                "evidence_status":"FROZEN_UNCONDITIONAL","remote_readback_verified":True,
                "archive_id":archive["archive_id"],"docker_save_sha256":archive["docker_save_sha256"],
                "docker_publication_readback_receipt_sha256":p["receipt_sha256"]}

    def complete(self,rec):
        f=self.previous(rec,"FINALIZE")["data"]; p=self.previous(rec,"PUBLISH")
        i=self.previous(rec,"INDEX")["data"]; flag=self.previous(rec,"FLAG")
        r,rh=self.final(rec)
        need(rh==f["final_receipt_sha256"],"FINAL_RECEIPT_CHANGED")
        need(self.source(rec).head()==flag["data"]["flag_commit"],"FLAG_HEAD_ADVANCED")
        closure={"source_commit":r["source_commit"],"source_tree":r["source_tree"],
                 "final_receipt_sha256":rh,"bundle_sha256":r["bundle_sha256"],
                 "bundle_bytes":r["bundle_bytes"],"publication_reference":p["data"]["publication_reference"],
                 "registry_index_sha256":i["registry_index_sha256"],"final_status":"NETCUP_FINAL_PASS",
                 "publication_status":"NETCUP_PUBLISHED_BINARY","identity_status":"FROZEN_UNCONDITIONAL",
                 "declaration_kind":r["declaration"]["kind"],
                 "docker_archive":{**p["data"]["docker_archive"],
                                   "publication_readback_receipt_sha256":p["receipt_sha256"]}}
        terminal={"status":rec["snap"]["construction_mode"]+"-CLOSED","closure":closure,
                  "branch_flag":{**flag["data"],"flag_verification_receipt_sha256":flag["receipt_sha256"]},
                  "release_state":"RELEASE_PENDING"}
        return terminal

    def release(self,rec):
        need(rec["terminal"] is not None,"TERMINAL_NOT_PERSISTED")
        self.previous(rec,"COMPLETE")
        # Backend owns the actual fenced release, must reconcile existing release.
        self.backend.release_verified(rec)
        rel,rh=self.auth(rec,"release")
        match(rel,{"schema":"spinal-construction-release-v1",**scope(rec),
                   "released":True},"LEASE_RELEASE_UNVERIFIED")
        return {"release_receipt_sha256":rh}

    def perform(self,rec):
        stage=rec["next_stage"]
        need(stage in STAGES,"UNKNOWN_CLOSING_STAGE")
        self.backend.reauthorize_closing(rec)  # current branch/lease/credential/evidence scope
        handler={"FINALIZE":self.finalize,"ARCHIVE":self.archive,"PUBLISH":self.publish,
                 "INDEX":self.index,"FLAG":self.flag,"COMPLETE":self.complete,"RELEASE":self.release}[stage]
        data=handler(rec)
        terminal=data if stage=="COMPLETE" else (
            {**rec["terminal"],"release_state":"RELEASED"} if stage=="RELEASE" else None)
        return self.receipt(rec,stage,data),terminal
