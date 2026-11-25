"""Actual, isolated DUMMY GitHub and inert Docker archive delivery.
Only the approved host service can call this code. Never writes production flags/catalog.
"""
from common import *
import gzip
from urllib.parse import urlencode
from source_export import SourceExporter, valid_path
from github_release import GitHubRelease, API, UPLOAD, _request, _json_response, _hash

class DummyExporter(SourceExporter):
    def __init__(self,a,token):
        root_host()
        d=a["root"]["destination"]
        need(d["repository"]==SOURCE_REPO and d["repository_id"]=="1471642416"
             and d["branch"]==DEST_BRANCH and d["expected_branch_head"]==SOURCE_COMMIT
             and d["baseline_tree"]==DEST_TREE and d["proof_path"]=="dummy/delivery/QFB_DUMMY.lean"
             and d["flag_path"]==".spinal/DUMMY-CLOSURE.json","DUMMY_DESTINATION_MISMATCH")
        need(isinstance(token,str) and token and "\n" not in token and "\r" not in token,"WRITE_TOKEN_REQUIRED")
        self.repo=d["repository"];self.repo_id=d["repository_id"];self.branch=d["branch"]
        self.baseline=d["expected_branch_head"];self.baseline_tree=d["baseline_tree"]
        self.allowed=frozenset((d["proof_path"],));self.flag_path=d["flag_path"]
        self.base="/repos/"+self.repo
        self.headers={"Authorization":"Bearer "+token,"User-Agent":"spinal-dummy-live",
                      "X-GitHub-Api-Version":"2022-11-28","Accept":"application/vnd.github+json"}
    def head(self):
        repo=self.get(self.base)
        need(repo["private"] is True and str(repo["id"])==self.repo_id,"PRIVATE_DUMMY_REPO_REQUIRED")
        return super().head()
    def baseline_check(self):
        need(self.head()==self.baseline and self.commit(self.baseline)["tree"]["sha"]==self.baseline_tree,
             "DUMMY_BASE_ADVANCED")
        tree=self.tree(self.baseline_tree)
        need(not set(tree)&(set(self.allowed)|{self.flag_path,".spinal/UNCONDITIONAL.json"}),
             "DUMMY_DELIVERY_PATH_ALREADY_PRESENT")
        return tree

class DummyRelease(GitHubRelease):
    def __init__(self,a,token,folder):
        d=a["artifact_destination"]
        need(d["repository"]==SOURCE_REPO and d["repository_id"]=="1471642416"
             and d["visibility_scope"]=="PRIVATE_DUMMY_ONLY"
             and re.fullmatch(r"dummy-[A-Za-z0-9._-]{3,80}-",d["asset_prefix"]),
             "DUMMY_RELEASE_SCOPE_MISMATCH")
        super().__init__(d["repository"],d["release_id"],token)
        self.prefix=d["asset_prefix"];self.folder=trusted(folder,directory=True)
        self.repository_id=d["repository_id"]
    def verify(self):
        repo=self._get(self.repo);release=self._get(self.repo+"/releases/"+self.release_id)
        need(str(repo["id"])==self.repository_id and repo["private"] is True
             and str(release["id"])==self.release_id and release["draft"] is False
             and release["tag_name"].startswith("dummy-"),"PRIVATE_DUMMY_RELEASE_REQUIRED")
    def publish_dummy(self,kind):
        need(kind in ("bundle.tar.gz","receipt.json","receipt.hmac","docker.tar"),"DUMMY_ASSET_KIND")
        path=trusted(self.folder/kind);expected,size=hash_file(path)
        need(0<size<2*1024**3,"DUMMY_ASSET_SIZE")
        self.verify();name=self.prefix+expected+"."+kind;row=self._find(name)
        with path.open("rb") as stream:
            need(_hash(stream)==(expected,size),"DUMMY_ASSET_CHANGED")
            if row is None:
                stream.seek(0)
                headers=dict(self.headers,**{"Content-Type":"application/octet-stream",
                                               "Content-Length":str(size)})
                url=self.repo+"/releases/"+self.release_id+"/assets?"+urlencode({"name":name})
                row=_json_response(*_request(UPLOAD,"POST",url,headers,stream),201)
            stream.seek(0);need(_hash(stream)==(expected,size),"DUMMY_ASSET_CHANGED")
        need(row["name"]==name and row["state"]=="uploaded" and row["size"]==size
             and type(row["id"]) is int and row["id"]>0,"DUMMY_ASSET_UNRECONCILED")
        need(self._readback(row["id"],size)==(expected,size),"DUMMY_ASSET_READBACK_MISMATCH")
        return {"asset_id":row["id"],"name":name,"sha256":expected,"bytes":size,"readback_verified":True}

def bundle(folder,a,raw,compiler):
    """Package actual newly built objects and the exact required external image lock."""
    paths={"QFB_DUMMY.lean":raw,"QFB_DUMMY.olean":read(folder/"QFB_DUMMY.olean",limit=64*1024**2),
           "QFB_DUMMY.ilean":read(folder/"QFB_DUMMY.ilean",limit=64*1024**2),
           "audit.log":read(folder/"audit.log"),"build.log":read(folder/"build.log"),
           "Audit.lean":read(folder/"input/Audit.lean"),
           "compiler.json":canonical(compiler),"cache-lock.json":canonical(cache_record())}
    manifest={"schema":"spinal-dummy-binary-package-v1","execution_tag":"DUMMY",
              "proof_evidence":False,"production_registry_admission":False,
              "conditional_type":a["root"]["expected_type_display"],
              "members":{n:{"sha256":sha(v),"bytes":len(v)} for n,v in paths.items()},
              "external_dependency_image":IMAGE,"foundation_sha256":a["foundation"]["foundation_sha256"]}
    paths["manifest.json"]=canonical(manifest)
    dest=folder/"bundle.tar.gz"
    need(not dest.exists(),"DUMMY_BUNDLE_ALREADY_EXISTS_RECONCILE")
    with dest.open("xb") as stream:
        with gzip.GzipFile(filename="",fileobj=stream,mode="wb",mtime=0) as zipped:
            with tarfile.open(fileobj=zipped,mode="w|") as tf:
                for n,data in sorted(paths.items()):
                    row=tarfile.TarInfo(n);row.size=len(data);row.mode=0o444;row.mtime=0
                    tf.addfile(row,io.BytesIO(data))
        stream.flush();os.fsync(stream.fileno())
    with tarfile.open(dest,"r:gz") as tf:
        rows=tf.getmembers();need(len(rows)==len(paths) and {x.name for x in rows}==set(paths),
                                "DUMMY_BUNDLE_INVENTORY_MISMATCH")
        for row in rows:
            need(row.isreg() and tf.extractfile(row).read()==paths[row.name],"DUMMY_BUNDLE_READBACK_MISMATCH")
    return hash_file(dest)

def archive(folder,signing_key):
    r,rh=verified_json(folder/"receipt.json",folder/"receipt.hmac",signing_key)
    need(r["schema"]=="spinal-dummy-live-final-receipt-v1" and r["execution_tag"]=="DUMMY"
         and r["proof_evidence"] is False and r["production_registry_admission"] is False,
         "DUMMY_RECEIPT_SCOPE")
    b,bn=hash_file(folder/"bundle.tar.gz");auth,_=hash_file(folder/"receipt.hmac")
    need((b,bn)==(r["bundle_sha256"],r["bundle_bytes"]),"DUMMY_RECEIPT_BUNDLE_MISMATCH")
    key=digest({"schema":"spinal-dummy-archive-v1","bundle":b,"receipt":rh,"auth":auth})
    ctx=mkdir(folder/"archive-context")
    for n in ("bundle.tar.gz","receipt.json","receipt.hmac"):
        save_once(ctx/n,read(folder/n,limit=128*1024**2))
    save_once(ctx/"Dockerfile",b"FROM scratch\nCOPY bundle.tar.gz receipt.json receipt.hmac /spinal/\n")
    tag="spinal/dummy-archive:sha256-"+key
    dk("build","--network","none","--pull=false","--label","org.spinal.kind=dummy-archive",
       "--tag",tag,str(ctx),timeout=180)
    rows=json.loads(dk("image","inspect",tag).stdout)
    need(len(rows)==1 and re.fullmatch(r"sha256:[a-f0-9]{64}",rows[0]["Id"])
         and rows[0]["Config"]["Labels"]["org.spinal.kind"]=="dummy-archive","DUMMY_ARCHIVE_IMAGE_INVALID")
    image=rows[0]["Id"]
    cid=dk("create","--network","none","--entrypoint","/spinal/never-execute",image).stdout.decode().strip()
    need(hex64(cid),"ARCHIVE_CONTAINER_ID")
    try:
        for n in ("bundle.tar.gz","receipt.json","receipt.hmac"):
            need(container_file(cid,"/spinal/"+n,limit=128*1024**2)==read(ctx/n,limit=128*1024**2),
                 "DUMMY_ARCHIVE_INNER_READBACK_MISMATCH")
    finally:
        dk("rm",cid)
    path=folder/"docker.tar"
    need(not path.exists(),"DUMMY_ARCHIVE_ALREADY_EXISTS_RECONCILE")
    dk("image","save","-o",str(path),image,timeout=180)
    h,size=hash_file(path)
    return {"docker_archive_id":key,"docker_image_id":image,"docker_save_sha256":h,
            "docker_save_bytes":size,"inner_readback_verified":True}
