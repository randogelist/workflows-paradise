"""Pure conservative theorem registry resolution candidate.

Inputs must be independently authenticated by the manager and filtered
for the caller's access. This cannot certify evidence, check actual
compiled objects or establish completeness of Lean dependencies.
"""
import hashlib
import json
import re

H = re.compile(r"[0-9a-f]{64}\Z")
NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)*\Z")
KINDS = frozenset(("CANONICAL_DEFINITION", "UNCONDITIONAL_THEOREM",
                   "UNCONDITIONAL_BRIDGE"))
MAX = 100000

def need(ok, why):
    if not ok:
        raise ValueError(why)

def ishash(x):
    return isinstance(x, str) and H.fullmatch(x) is not None

def name(x):
    return isinstance(x, str) and len(x) <= 256 and NAME.fullmatch(x) is not None

def canon(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode()

def digest(x):
    return hashlib.sha256(canon(x)).hexdigest()

def hash_list(xs):
    return (isinstance(xs, list) and len(xs) <= MAX and
            all(ishash(x) for x in xs) and len(set(xs)) == len(xs))

def index(catalog, expected_catalog_sha256):
    need(ishash(expected_catalog_sha256) and digest(catalog) ==
         expected_catalog_sha256, "CATALOG_DIGEST_MISMATCH")
    need(isinstance(catalog, dict) and set(catalog) ==
         {"schema", "revision", "packages", "declarations"}
         and catalog["schema"] == "spinal-theorem-catalog-v1"
         and type(catalog["revision"]) is int and catalog["revision"] >= 0,
         "CATALOG_FIELDS")
    pkgs, decls = {}, {}
    need(isinstance(catalog["packages"], list) and len(catalog["packages"]) <= MAX
         and isinstance(catalog["declarations"], list) and
         len(catalog["declarations"]) <= MAX, "CATALOG_SIZE")
    for p in catalog["packages"]:
        need(isinstance(p, dict) and set(p) ==
             {"bundle_sha256", "compatibility_sha256", "manifest_sha256",
              "evidence_record_sha256", "dependencies", "modules",
              "eligible_for_reuse", "revoked"}, "PACKAGE_FIELDS")
        for k in ("bundle_sha256", "compatibility_sha256", "manifest_sha256",
                  "evidence_record_sha256"):
            need(ishash(p[k]), "PACKAGE_HASH")
        key=p["bundle_sha256"]
        need(key not in pkgs and hash_list(p["dependencies"]) and
             key not in p["dependencies"], "PACKAGE_ID_OR_DEPENDENCIES")
        need(type(p["eligible_for_reuse"]) is bool and type(p["revoked"]) is bool,
             "PACKAGE_STATE")
        need(isinstance(p["modules"], dict) and 0 < len(p["modules"]) <= MAX
             and all(name(n) and ishash(h) for n,h in p["modules"].items()),
             "MODULE_INVENTORY")
        # Module hash is a manifest-bound module artifact inventory digest,
        # not necessarily the digest of the .olean alone.
        pkgs[key]=p
    for d in catalog["declarations"]:
        need(isinstance(d, dict) and set(d) ==
             {"id", "qualified_name", "module", "kind", "type_sha256",
              "package_sha256", "interface_id", "interface_version",
              "exact_type", "tags", "eligible_for_reuse"}, "DECLARATION_FIELDS")
        for k in ("id", "type_sha256", "package_sha256"):
            need(ishash(d[k]), "DECLARATION_HASH")
        need(d["id"] not in decls and d["package_sha256"] in pkgs
             and name(d["qualified_name"]) and name(d["module"])
             and d["module"] in pkgs[d["package_sha256"]]["modules"],
             "DECLARATION_ID_OR_MODULE")
        need(d["kind"] in KINDS and type(d["eligible_for_reuse"]) is bool,
             "DECLARATION_KIND")
        need(isinstance(d["exact_type"],str) and 0<len(d["exact_type"])<=65536
             and isinstance(d["tags"],list) and len(d["tags"])<=64
             and all(isinstance(t,str) and len(t)<=128 for t in d["tags"]),
             "DECLARATION_TEXT")
        need((d["interface_id"] is None and d["interface_version"] is None) or
             (ishash(d["interface_id"]) and ishash(d["interface_version"])),
             "INTERFACE_IDENTITY")
        if d["kind"] == "CANONICAL_DEFINITION":
            need(ishash(d["interface_id"]), "DEFINITION_INTERFACE_REQUIRED")
        decls[d["id"]]=d
    return pkgs,decls

def resolve(catalog, expected_catalog_sha256, compatibility_sha256,
            selected_ids, allowed_package_ids, foundation_modules,
            foundation_interfaces, foundation_declaration_names):
    """Return a candidate lock; caller verifies receipts and real bytes.

    foundation_interfaces maps canonical interface IDs to exact version
    digests. Explicit allowed package IDs reflect the active principal's
    authorization (including transitive dependencies), not a user override.
    Foundation inventory and compatibility key are independently verified.
    Conservative rule: reject duplicate module or declaration owners even
    if their digests match; deduplicate verified packages during ingestion.
    """
    need(ishash(compatibility_sha256) and hash_list(selected_ids)
         and bool(selected_ids) and hash_list(allowed_package_ids), "SELECTION")
    need(isinstance(foundation_modules,dict) and
         all(name(n) and ishash(h) for n,h in foundation_modules.items()),
         "FOUNDATION_MODULES")
    need(isinstance(foundation_interfaces,dict) and
         all(ishash(n) and ishash(h) for n,h in foundation_interfaces.items()),
         "FOUNDATION_INTERFACES")
    need(isinstance(foundation_declaration_names,list) and
         all(name(n) for n in foundation_declaration_names)
         and len(set(foundation_declaration_names)) ==
             len(foundation_declaration_names), "FOUNDATION_DECLARATIONS")
    pkgs,decls=index(catalog,expected_catalog_sha256)
    allowed=set(allowed_package_ids)
    roots=[]
    for i in selected_ids:
        need(i in decls and decls[i]["eligible_for_reuse"] is True,
             "DECLARATION_NOT_ELIGIBLE")
        roots.append(decls[i]["package_sha256"])
    # Iterative topological closure; no arbitrary recursion or path selection.
    color,order={},[]
    stack=[(p,False) for p in reversed(sorted(set(roots)))]
    while stack:
        p,finish=stack.pop()
        if finish:
            color[p]=2
            order.append(p)
            continue
        if color.get(p)==2:
            continue
        need(color.get(p)!=1,"PACKAGE_DEPENDENCY_CYCLE")
        need(p in allowed,"PACKAGE_NOT_AUTHORIZED")
        need(p in pkgs,"MISSING_PACKAGE")
        row=pkgs[p]
        need(row["eligible_for_reuse"] is True and row["revoked"] is False,
             "PACKAGE_NOT_ELIGIBLE")
        need(row["compatibility_sha256"]==compatibility_sha256,
             "INCOMPATIBLE_PACKAGE")
        color[p]=1
        stack.append((p,True))
        stack.extend((d,False) for d in reversed(sorted(row["dependencies"])))
    owners={n:"FOUNDATION" for n in foundation_modules}
    modules=dict(foundation_modules)
    for p in order:
        for n,h in sorted(pkgs[p]["modules"].items()):
            need(n not in owners,"DUPLICATE_MODULE_OWNER")
            owners[n]=p
            modules[n]=h
    interfaces=dict(foundation_interfaces)
    names=set(foundation_declaration_names)
    selected_packages=set(order)
    # Check all indexed declarations of selected packages, not just the
    # requested one. Actual full namespace closure still needs host review.
    for d in decls.values():
        if d["package_sha256"] not in selected_packages:
            continue
        need(d["eligible_for_reuse"] is True,"PACKAGE_DECLARATION_NOT_ELIGIBLE")
        n=d["qualified_name"]
        need(n not in names,"DUPLICATE_DECLARATION_OWNER")
        names.add(n)
        i,v=d["interface_id"],d["interface_version"]
        if i is not None:
            need(i not in interfaces or interfaces[i]==v,"INTERFACE_VERSION_CONFLICT")
            interfaces[i]=v
    lock={"schema":"spinal-theorem-registry-lock-v1",
          "catalog_sha256":expected_catalog_sha256,
          "compatibility_sha256":compatibility_sha256,
          "selected_declaration_ids":sorted(selected_ids),
          "packages_in_dependency_order":order,
          "package_manifests":{p:pkgs[p]["manifest_sha256"] for p in order},
          "evidence_records":{p:pkgs[p]["evidence_record_sha256"] for p in order},
          "module_inventory":modules,"canonical_interfaces":interfaces,
          "imports":sorted({decls[i]["module"] for i in selected_ids}),
          "classification":"CANDIDATE_LOCK_ONLY",
          "requires_independent_receipt_object_and_scope_verification":True,
          "proof_evidence":False}
    return {"lock":lock,"lock_sha256":digest(lock)}
