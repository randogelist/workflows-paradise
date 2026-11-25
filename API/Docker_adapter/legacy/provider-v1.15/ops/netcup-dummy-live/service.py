"""Dedicated one-assignment DUMMY API, independent Netcup systemd worker.
No production lease manager, arbitrary FEED, shell RPC or public TLS.
"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import *
from compile_qfb import exact_input,compile_once,stop_lane
from delivery_qfb import DummyExporter,DummyRelease,bundle,archive
from live_protocol import validate_plan,make_reset,make_feed,active_scope,wrap,SCOPE,TAG,STATUS_SCHEMA
from run_e2e import safe_json
import threading,fcntl,secrets,time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer

def reason(exc):
    s=str(exc)
    return s if isinstance(exc,Blocked) and re.fullmatch(r"[A-Z0-9_]{3,120}",s) else "HOST_STAGE_FAILED_RECONCILE"

class Manager:
    def __init__(self):
        root_host()
        conf=jsonfile(CONF/"approval.json",private=True)
        need(conf["schema"]=="spinal-dummy-host-approval-v1" and
             conf["maintenance_only"] is True and conf["production_admission"] is False,
             "EXPLICIT_OPERATOR_APPROVAL_REQUIRED")
        self.a=validate_plan(conf["assignment"]);self.aid=digest(self.a)
        need(conf["assignment_sha256"]==self.aid,"APPROVAL_DIGEST_MISMATCH")
        self.event=conf["event_id"]
        need(re.fullmatch(r"QFB-DUMMY-E2E-LIVE-[0-9]{4}",self.event),"EVENT_SCOPE")
        self.auth_hash=conf["api_token_sha256"];need(hex64(self.auth_hash),"TOKEN_HASH_REQUIRED")
        self.token=read(CONF/"github-write.token",limit=1024,private=True).decode().strip()
        self.key=read(CONF/"dummy-signing.key",limit=128,private=True);need(len(self.key)==32,"DUMMY_KEY_REQUIRED")
        self.raw=read(CONF/"QFB_DUMMY.lean",limit=512*1024,private=True)
        exact_input(self.a,self.raw)
        need(self.a["foundation"]==foundation_fields(),"PINNED_FOUNDATION_CHANGED")
        self.folder=mkdir(STATE/self.aid)
        self.path=self.folder/"state.json";self.lock=threading.RLock();self.wake=threading.Event()
        if self.path.exists():
            self.state=jsonfile(self.path,private=True)
            need(self.state["assignment_sha256"]==self.aid,"STATE_ASSIGNMENT_MISMATCH")
            # Never repeat external effects after an ambiguous process death.
            if self.state["phase"] not in ("IDLE","ASSIGNED","QUEUED","RELEASED","RETAINED"):
                self.state["phase"]="RETAINED"
                if self.state.get("feed"):
                    if self.state["feed"]["status"]!="DUMMY-ROOT-CLOSED":
                        self.state["feed"]["status"]="INTERRUPTED"
                    self.state["feed"]["obstruction"]="HOST_RESTART_RECONCILIATION_REQUIRED"
                    self.state["feed"]["sequence"]+=1
                self.save()
        else:
            idle_gate()
            self.state={"schema":"spinal-dummy-live-state-v1","assignment_sha256":self.aid,
                        "phase":"IDLE","reset":None,"feed":None,"active":None,"container_id":None,
                        "stage_history":[]}
            self.save()
        if self.state["phase"]=="QUEUED":self.wake.set()
    def save(self):
        atomic(self.path,self.state)
    def authenticate(self,headers):
        v=headers.get_all("Authorization") or []
        return len(v)==1 and re.fullmatch(r"Bearer [A-Za-z0-9_-]{43,128}",v[0]) and hmac.compare_digest(
            sha(v[0][7:].encode()),self.auth_hash)
    def status_body(self,feed,state,**extra):
        return {"schema":STATUS_SCHEMA,"execution_tag":TAG,"simulation":False,"proof_evidence":False,
            "production_registry_admission":False,"assignment_sha256":self.aid,
            "principal_id":self.a["principal_id"],"worker_id":self.a["worker_id"],
            "request_id":feed["request_id"],"request_sha256":digest(wrap(self.a,feed)),
            "operation":feed["operation"],**{k:feed[k] for k in SCOPE},
            "sequence":0,"status":state,**extra}
    def get(self,rid):
        with self.lock:
            for key in ("reset","feed"):
                row=self.state[key]
                if row and row["request_id"]==rid:return 200,json.loads(canonical(row))
        return 404,{"error":"UNKNOWN_REQUEST"}
    def submit(self,path,w):
        with self.lock:
            if path=="/api/v1/reset_target":
                feed=make_reset(self.a,self.event);expected=wrap(self.a,feed)
                need(digest(w)==digest(expected),"RESET_ASSIGNMENT_OR_REQUEST_MISMATCH")
                if self.state["reset"]:return 200,json.loads(canonical(self.state["reset"]))
                need(self.state["phase"]=="IDLE","DUMMY_LANE_NOT_IDLE")
                idle_gate()
                # Source and release must still match; no compiler on registration.
                # These calls may block; no assignment is allocated until they pass.
                DummyExporter(self.a,self.token).baseline_check()
                DummyRelease(self.a,self.token,self.folder).verify()
                old=self.a["old_scope"];gen=old["generation"]+1
                lease=secrets.token_hex(32)
                contract=digest({"schema":"spinal-dummy-live-contract-v1","execution_tag":TAG,
                    "assignment_sha256":self.aid,"construction_mode":"ROOT",
                    "principal_id":self.a["principal_id"],"worker_id":self.a["worker_id"],
                    "lease_sha256":lease,"generation":gen})
                active={"assignment_sha256":self.aid,"construction_mode":"ROOT","contract_sha256":contract,
                    "lease_sha256":lease,"generation":gen,"workspace_epoch":old["workspace_epoch"]+1,
                    "toolchain":self.a["foundation"]["toolchain"],
                    "library_lock_sha256":self.a["foundation"]["library_lock_sha256"],
                    "source_inventory_sha256":digest(self.a["baseline_inventory"]),
                    "destination":self.a["root"]["destination"]}
                status=self.status_body(feed,"RESET_COMPLETE",data={"active_workspace":active},release_state="HELD")
                self.state.update(phase="ASSIGNED",reset=status,active=active_scope(self.a,status))
                self.save()
                return 200,status
            if path=="/api/v1/feed":
                need(self.state["active"] is not None,"NO_APPROVED_ASSIGNMENT")
                feed=make_feed(self.a,self.state["active"],self.event,self.raw)
                need(digest(w)==digest(wrap(self.a,feed)),"FIXED_SOURCE_OR_FENCE_MISMATCH")
                if self.state["feed"]:return 200,json.loads(canonical(self.state["feed"]))
                need(self.state["phase"]=="ASSIGNED","DUMMY_LANE_NOT_ASSIGNED")
                status=self.status_body(feed,"QUEUED",release_state="HELD",data=None,closure=None)
                self.state.update(phase="QUEUED",feed=status);self.save();self.wake.set()
                return 202,json.loads(canonical(status))
            return 409,{"error":"SINGLE_DUMMY_ASSIGNMENT_OPERATION_REFUSED"}
    def update(self,phase=None,**status):
        with self.lock:
            if phase:self.state["phase"]=phase
            self.state["feed"].update(status)
            self.state["feed"]["sequence"]+=1
            self.save()
    def save_container(self,cid):
        with self.lock:self.state["container_id"]=cid;self.save()
    def stage(self,name,snap,data):
        row={"schema":"spinal-dummy-live-stage-v1","execution_tag":TAG,"proof_evidence":False,
             "production_registry_admission":False,"assignment_sha256":self.aid,
             "closure_id":snap["closure_id"],"trigger_request_sha256":snap["trigger_request_sha256"],
             "stage":name,"data":data}
        h=sign_record(self.folder,"stage-"+name.lower()+".json",row,self.key)
        with self.lock:
            self.state["stage_history"].append({"stage":name,"receipt_sha256":h})
            self.state["feed"]["sequence"]+=1;self.save()
        return h
    def run_pipeline(self):
        a=self.a;folder=self.folder;dest=a["root"]["destination"]
        feed=make_feed(a,self.state["active"],self.event,self.raw)
        request_sha=digest(wrap(a,feed))
        self.update("RUNNING",status="RUNNING",stage="DOCKER_COMPILE")
        exporter=DummyExporter(a,self.token);exporter.baseline_check()
        publisher=DummyRelease(a,self.token,folder);publisher.verify()
        observed=compile_once(a,self.raw,folder,self.save_container)
        work={"schema":"spinal-dummy-live-work-audit-v1","execution_tag":TAG,"proof_evidence":False,
              "production_registry_admission":False,"assignment_sha256":self.aid,
              "trigger_request_sha256":request_sha,
              "candidate_inventory_sha256":feed["packet"]["resulting_inventory_sha256"],
              "compiler_observation":observed}
        wh=sign_record(folder,"work-audit.json",work,self.key)
        snap={"snap_kind":"ROOT_SNAP","execution_tag":TAG,"construction_mode":"ROOT",
            "assignment_sha256":self.aid,"trigger_request_id":feed["request_id"],
            "trigger_request_sha256":request_sha,
            "candidate_inventory_sha256":feed["packet"]["resulting_inventory_sha256"],
            **{k:feed[k] for k in ("contract_sha256","lease_sha256","generation","workspace_epoch")},
            "work_audit_receipt_sha256":wh}
        snap["closure_id"]=digest({"schema":"spinal-dummy-live-snap-v1",**snap})
        self.update("CLOSING",status="CLOSING",stage="ROOT_SNAP",data={"snap":snap})
        self.stage("ROOT_SNAP",snap,{"work_audit_receipt_sha256":wh})
        # DUMMY compile-once final audit of exact unchanged outputs. No profiling
        # rebuild or production final-pass receipt is asserted.
        fh=sign_record(folder,"final-audit.json",{"schema":"spinal-dummy-live-final-audit-v1",
            "execution_tag":TAG,"proof_evidence":False,"closure_id":snap["closure_id"],
            "work_audit_receipt_sha256":wh,"compiler_observation":observed},self.key)
        compiler={**observed,"work_audit_receipt_sha256":wh,"final_audit_receipt_sha256":fh}
        b,bn=bundle(folder,a,self.raw,compiler)
        src=exporter.export(dest["expected_branch_head"],dest["baseline_tree"],
             {dest["proof_path"]:self.raw},"[DUMMY][ROOT-FINALIZE] QFB_DUMMY "+snap["closure_id"],
             snap["closure_id"])
        receipt={"schema":"spinal-dummy-live-final-receipt-v1","execution_tag":TAG,
            "proof_evidence":False,"production_registry_admission":False,
            "assignment_sha256":self.aid,"closure_id":snap["closure_id"],
            "trigger_request_sha256":request_sha,"conditional_type":a["root"]["expected_type_display"],
            "source_commit":src["commit"],"source_tree":src["tree"],
            "final_source_sha256":sha(self.raw),"bundle_sha256":b,"bundle_bytes":bn,"compiler":compiler}
        rh=sign_record(folder,"receipt.json",receipt,self.key)
        self.stage("FINALIZE",snap,{"final_receipt_sha256":rh,"source_commit":src["commit"],"bundle_sha256":b})
        self.update(stage="ARCHIVE")
        arc=archive(folder,self.key)
        self.stage("ARCHIVE",snap,arc)
        self.update(stage="PUBLISH")
        assets={k:publisher.publish_dummy(k) for k in ("bundle.tar.gz","receipt.json","receipt.hmac","docker.tar")}
        ph=self.stage("PUBLISH",snap,{"assets":assets})
        self.update(stage="INDEX")
        # This private test ledger is deliberately not a theorem registry or supply.
        ledger={"schema":"spinal-dummy-test-ledger-v1","execution_tag":TAG,
            "proof_evidence":False,"production_registry_admission":False,"assignment_sha256":self.aid,
            "closure_id":snap["closure_id"],"conditional_type":a["root"]["expected_type_display"],
            "final_receipt_sha256":rh,"publication_readback_receipt_sha256":ph}
        ih=sign_record(folder,"test-ledger.json",ledger,self.key)
        self.stage("INDEX",snap,{"test_ledger_receipt_sha256":ih})
        self.update(stage="FLAG")
        flag={"schema":"spinal-dummy-live-closure-flag-v1","execution_tag":TAG,"simulation":False,
            "proof_evidence":False,"production_registry_admission":False,
            "assignment_sha256":self.aid,"closure_id":snap["closure_id"],"trigger_request_id":feed["request_id"],
            "trigger_request_sha256":request_sha,"conditional_type":a["root"]["expected_type_display"],
            "repository":dest["repository"],"branch":dest["branch"],"source_commit":src["commit"],
            "source_tree":src["tree"],"final_source_sha256":sha(self.raw),"final_receipt_sha256":rh,
            "docker_save_sha256":arc["docker_save_sha256"],"test_ledger_receipt_sha256":ih,
            "publication_readback_receipt_sha256":ph}
        flag_hash=sign_record(folder,"dummy-flag.json",flag,self.key)
        fc=exporter.export(src["commit"],src["tree"],{dest["flag_path"]:canonical(flag)},
             "[DUMMY][CONDITIONAL-CLOSURE] QFB_DUMMY "+snap["closure_id"],snap["closure_id"],flag=True)
        self.stage("FLAG",snap,{"flag_commit":fc["commit"],"flag_sha256":flag_hash})
        closure={"execution_tag":TAG,"conditional_type":a["root"]["expected_type_display"],
            "proof_evidence":False,"production_registry_admission":False,"destination":dest,
            "artifact_destination":a["artifact_destination"],"snap":snap,"compiler":compiler,
            "source_commit":src["commit"],"source_tree":src["tree"],"flag_commit":fc["commit"],
            "flag_tree":fc["tree"],"final_source_sha256":sha(self.raw),"flag_sha256":flag_hash,
            "final_receipt_sha256":rh,"test_ledger_receipt_sha256":ih,
            "publication_readback_receipt_sha256":ph,"assets":assets,**arc}
        self.stage("COMPLETE",snap,{"flag_commit":fc["commit"],"final_receipt_sha256":rh})
        closure["stage_history"]=list(self.state["stage_history"])
        self.update("CLOSING",status="DUMMY-ROOT-CLOSED",stage="RELEASE_PENDING",closure=closure,
                    release_state="RELEASE_PENDING")
        stop_lane(self.state["container_id"],folder,remove=True)
        self.stage("RELEASE",snap,{"container_id":observed["container_id"],"actual_container_removed":True})
        closure["stage_history"]=list(self.state["stage_history"])
        self.update("RELEASED",status="DUMMY-ROOT-CLOSED",stage="COMPLETE",
                    closure=closure,release_state="RELEASED")
    def worker(self):
        while True:
            self.wake.wait();self.wake.clear()
            with self.lock:
                if self.state["phase"]!="QUEUED":continue
            try:self.run_pipeline()
            except Exception as exc:
                obstruction=reason(exc)
                try:
                    if self.state["container_id"] and self.state["phase"]!="RELEASED":
                        stop_lane(self.state["container_id"],self.folder,remove=False)
                except Exception:obstruction="CONTAINER_STOP_OR_RELEASE_RECONCILE"
                with self.lock:
                    s=self.state["feed"]
                    if s["status"]!="DUMMY-ROOT-CLOSED":
                        s["status"]="FAILED_RETAINED"
                    s["obstruction"]=obstruction;s["sequence"]+=1
                    self.state["phase"]="RETAINED";self.save()

class Handler(BaseHTTPRequestHandler):
    protocol_version="HTTP/1.0"
    def log_message(self,*_):pass
    def setup(self):
        super().setup();self.connection.settimeout(30)
    def reply(self,code,obj):
        data=canonical(obj);self.send_response(code)
        self.send_header("Content-Type","application/json");self.send_header("Cache-Control","no-store")
        self.send_header("Content-Length",str(len(data)));self.send_header("Connection","close")
        self.end_headers();self.wfile.write(data);self.close_connection=True
    def do_GET(self):
        if not self.server.manager.authenticate(self.headers):return self.reply(401,{"error":"UNAUTHORIZED"})
        p="/api/v1/status/"
        if not self.path.startswith(p) or not re.fullmatch(r"[A-Za-z0-9._-]{3,96}",self.path[len(p):]):
            return self.reply(404,{"error":"UNKNOWN_ROUTE"})
        try:self.reply(*self.server.manager.get(self.path[len(p):]))
        except Exception:self.reply(503,{"error":"STATUS_UNAVAILABLE"})
    def do_POST(self):
        if not self.server.manager.authenticate(self.headers):return self.reply(401,{"error":"UNAUTHORIZED"})
        try:
            lengths=self.headers.get_all("Content-Length") or []
            need(len(lengths)==1 and re.fullmatch(r"[0-9]{1,7}",lengths[0]) and
                 0<int(lengths[0])<=1024*1024 and not self.headers.get_all("Transfer-Encoding")
                 and self.headers.get_content_type()=="application/json","INVALID_REQUEST_BODY")
            raw=self.rfile.read(int(lengths[0]));need(len(raw)==int(lengths[0]),"INCOMPLETE_REQUEST")
            self.reply(*self.server.manager.submit(self.path,safe_json(raw)))
        except Exception as exc:self.reply(409,{"error":reason(exc)})
class Server(ThreadingHTTPServer):
    daemon_threads=True
    request_queue_size=8
    def __init__(self,m):
        self.manager=m;self.capacity=threading.BoundedSemaphore(8)
        super().__init__(("127.0.0.1",19440),Handler)
    def process_request(self,request,address):
        if not self.capacity.acquire(blocking=False):
            self.shutdown_request(request);return
        try:super().process_request(request,address)
        except BaseException:self.capacity.release();raise
    def process_request_thread(self,request,address):
        try:super().process_request_thread(request,address)
        finally:self.capacity.release()
def main():
    root_host();os.umask(0o077);mkdir(STATE)
    fd=os.open(STATE/"service.lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    trusted(STATE/"service.lock",private=True)
    fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
    m=Manager()
    with Server(m) as server:
        threading.Thread(target=m.worker,daemon=True,name="independent-dummy-worker").start()
        server.serve_forever()
if __name__=="__main__":
    main()
