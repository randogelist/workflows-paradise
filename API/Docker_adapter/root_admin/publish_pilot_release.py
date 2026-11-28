"""Publish the verified, fixed Netcup pilot result from a GitHub-hosted release job."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import sys
import tarfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request

REPO = "randogelist/workflows-paradise"
SOURCE = "9469c29d5a7459bd4a3c47b8d412aa1c184726eb"
TAG = "bitcoin-prime-root-pilot-100000-20261128"
ASSET = "BitcoinPrimeRootPilot-Netcup-results.tar.gz"
TITLE = "Netcup C prime-root pilot (100,000 templates, seed 20261128)"
BODY = "Direct C experiment on 100,000 synthetic headers at native source " + SOURCE + ". The release tag marks publication on main. The archive includes the native ELF, paired counts and checksum receipts."
KNOWN = {
    "BitcoinPrimeRootPilot": "69c0e2c1f81e0b9bebdf1741d5b0b819fa2b16a4a2e4cb54c7034a0d23b261db",
    "report.json": "3e322b3a44b117660914fb50cd5a8de5a058a944d83d15a85225bf1e3437d362",
    "SHA256SUMS": "0c3affb85936ba72fe0895b91b9baa7070b9fd0db9035c98bdc10c1c56a5bb5c",
}
API = "https://api.github.com/repos/" + REPO
UPLOAD = "https://uploads.github.com/repos/" + REPO
LIMIT = 256 * 1024
META_LIMIT = 4 * 1024 * 1024


def require(ok, code):
    if not ok:
        raise RuntimeError(code)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def validate(path, expected):
    require(re.fullmatch("[a-f0-9]{64}", expected), "MALFORMED_ARCHIVE_SHA")
    file_stat = path.lstat()
    require(stat.S_ISREG(file_stat.st_mode) and 0 < file_stat.st_size <= LIMIT, "ARCHIVE_SIZE")
    data = path.read_bytes()
    require(digest(data) == expected, "ARCHIVE_HASH")
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        files = {}
        for member in archive:
            require(member.isfile() and re.fullmatch("[A-Za-z0-9_.-]+", member.name)
                    and member.name not in files and 0 <= member.size <= 100000, "ARCHIVE_MEMBER")
            files[member.name] = archive.extractfile(member).read()
            require(len(files) <= 11 and sum(map(len,files.values())) <= LIMIT, "ARCHIVE_EXPANDED_SIZE")
    names = {"BitcoinPrimeRootPilot.c", "BitcoinPrimeRootPilot", "compiler.txt", "build.log",
             "self-check.txt", "parity-native.json", "parity-reference.json", "report.json",
             "receipt.txt", "SHA256SUMS", "ci-receipt.json"}
    require(set(files) == names and all(digest(files[k]) == v for k,v in KNOWN.items()), "FIXED_RESULT_HASH")
    for line in files["SHA256SUMS"].decode("ascii").splitlines():
        checksum, name = line.split("  ")
        require(digest(files[name]) == checksum, "NATIVE_MANIFEST")
    receipt = json.loads(files["ci-receipt.json"])
    require(receipt.get("source_revision") == SOURCE and receipt.get("report_sha256") == KNOWN["report.json"]
            and receipt.get("binary_sha256") == KNOWN["BitcoinPrimeRootPilot"]
            and receipt.get("checksums_sha256") == KNOWN["SHA256SUMS"], "NATIVE_SOURCE_BINDING")
    return data


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def request(method, url, *, data=None, accept="application/vnd.github+json", mime=None, authenticated=True, limit=META_LIMIT):
    headers = {"User-Agent":"netcup-prime-root-publisher", "Accept":accept, "Cache-Control":"no-cache"}
    if authenticated:
        parsed = urlsplit(url)
        require(parsed.scheme == "https" and parsed.netloc in {"api.github.com","uploads.github.com"},
                "AUTHORIZATION_DESTINATION")
        headers["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
        headers["X-GitHub-Api-Version"] = "2022-11-28"
    if mime:
        headers["Content-Type"] = mime
    op = build_opener(NoRedirect())
    try:
        response = op.open(Request(url, method=method, data=data, headers=headers),timeout=40)
    except HTTPError as error:
        response = error
    with response:
        body = response.read(limit+1)
        require(len(body)<=limit,"RESPONSE_TOO_LARGE")
        return response.status, response.headers, body


def rest(method, path, value=None, allowed=(200,)):
    payload = json.dumps(value).encode() if value is not None else None
    status, _, body = request(method, API+path, data=payload, mime="application/json" if payload else None)
    if status not in allowed:
        detail = ""
        if status == 403:
            try:
                msg = json.loads(body).get("message", "").lower()
                if "resource not accessible" in msg:
                    detail = "_APP_PERMISSION"
                elif "workflow" in msg:
                    detail = "_WORKFLOW_PERMISSION"
                elif "rate limit" in msg:
                    detail = "_RATE_LIMIT"
            except (TypeError, ValueError):
                pass
        raise RuntimeError("GITHUB_" + method + "_" + str(status) + detail)
    return status, json.loads(body) if body else None


def tag_target():
    status, ref = rest("GET","/git/ref/tags/"+TAG,allowed=(200,404))
    if status == 404:
        return None
    obj = ref["object"]
    for _ in range(4):
        require(re.fullmatch("[a-f0-9]{40}",obj["sha"]),"INVALID_TAG_OBJECT")
        if obj["type"] == "commit":
            # The immutable release records both the publication commit and the exact
            # native source. An existing, unrelated tag may never be claimed.
            compare = rest("GET", "/compare/" + SOURCE + "..." + obj["sha"])[1]
            require(compare["status"] in {"ahead","identical"}, "TAG_SOURCE_ANCESTRY")
            return obj["sha"]
        require(obj["type"] == "tag","INVALID_TAG_TYPE")
        obj = rest("GET","/git/tags/"+obj["sha"])[1]["object"]
    raise RuntimeError("TAG_NESTING_LIMIT")


def lookup_release():
    status, release = rest("GET","/releases/tags/"+TAG,allowed=(200,404))
    if status == 200:
        return release
    # Drafts can be absent from the tag endpoint before publication.
    _, recent = rest("GET","/releases?per_page=100")
    return next((r for r in recent if r["tag_name"] == TAG), None)


def verify_release(r):
    require(r and r["tag_name"] == TAG and type(r["id"]) is int and r["id"] > 0, "RELEASE_ID")
    if r["draft"]:
        require(r["target_commitish"] == "main" and r["name"] == TITLE and r["body"] == BODY,
                "DRAFT_RELEASE_CONFLICT")
    else:
        require(tag_target() is not None and r["name"] == TITLE and r["body"] == BODY, "PUBLISHED_TAG_MISSING")
    return r


def get_asset(release_id):
    _, assets = rest("GET",f"/releases/{release_id}/assets?per_page=100")
    require(len(assets) <= 1 and all(a["name"] == ASSET for a in assets), "RELEASE_ASSET_CONFLICT")
    return assets[0] if assets else None


def read_asset(asset, size, expected):
    require(type(asset["id"]) is int and asset["size"] == size and asset.get("state") == "uploaded","ASSET_SIZE_STATE")
    if asset.get("digest"):
        require(asset["digest"] == "sha256:"+expected,"ASSET_API_DIGEST")
    url = API + "/releases/assets/" + str(asset["id"])
    status,headers,body = request("GET",url,accept="application/octet-stream",limit=LIMIT)
    for _ in range(3):
        if status == 200:
            break
        require(status in (301,302,303,307,308),"ASSET_DOWNLOAD_HTTP_"+str(status))
        location = headers.get("Location","")
        dest = urlsplit(location)
        require(dest.scheme == "https" and dest.hostname in {"release-assets.githubusercontent.com",
                "objects.githubusercontent.com","github-releases.githubusercontent.com"}
                and dest.username is None and dest.password is None and dest.port in (None,443),"ASSET_CDN_HOST")
        status,headers,body = request("GET",location,authenticated=False,accept="application/octet-stream",limit=LIMIT)
    require(status == 200 and len(body) == size and digest(body) == expected,"ASSET_BYTE_READBACK")


def publish(archive, expected):
    require(rest("GET","")[1]["private"] is True, "PRIVATE_REPOSITORY_REQUIRED")
    require(rest("GET","/commits/"+SOURCE)[1]["sha"] == SOURCE, "SOURCE_MISSING")
    prior_tag = tag_target()
    release = lookup_release()
    require(release is not None or prior_tag is None, "EXISTING_UNRELATED_TAG")
    if release is None:
        status, result = rest("POST","/releases",dict(tag_name=TAG,target_commitish="main",name=TITLE,
                              body=BODY,draft=True,prerelease=True,make_latest="false"),allowed=(201,422))
        release = result if status==201 else lookup_release()
    release_id = verify_release(release)["id"]
    asset = get_asset(release_id)
    if asset is None:
        require(release["draft"],"EXISTING_PUBLISHED_RELEASE_WITHOUT_ASSET")
        status, _, _ = request("POST",UPLOAD+f"/releases/{release_id}/assets?name="+ASSET,
                               data=archive,mime="application/gzip")
        require(status in (201,422),"UPLOAD_REJECTED_"+str(status))
        asset = get_asset(release_id)
    require(asset is not None,"UPLOADED_ASSET_MISSING")
    read_asset(asset,len(archive),expected)
    if release["draft"]:
        rest("PATCH",f"/releases/{release_id}",{"draft":False,"prerelease":True,"make_latest":"false"})
    final = verify_release(rest("GET",f"/releases/{release_id}")[1])
    publication_commit = tag_target()
    require(not final["draft"] and publication_commit, "RELEASE_PUBLICATION")
    item = get_asset(release_id)
    require(item and item["id"] == asset["id"], "PUBLISHED_ASSET_CHANGED")
    read_asset(item,len(archive),expected)
    return {"repository":REPO,"tag":TAG,"source":SOURCE,"publication_commit":publication_commit,"asset":ASSET,"asset_id":asset["id"],
            "sha256":expected,"size":len(archive),"release_id":release_id,
            "url":"https://github.com/"+REPO+"/releases/tag/"+TAG}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--archive",type=Path,required=True)
    parser.add_argument("--sha256",required=True)
    parser.add_argument("--source",required=True)
    args=parser.parse_args()
    require(args.source==SOURCE and os.environ.get("GITHUB_REPOSITORY")==REPO and os.environ.get("GH_TOKEN"),
            "PUBLISH_CONTEXT")
    data=validate(args.archive,args.sha256)
    receipt=publish(data,args.sha256)
    print("BITCOIN_PILOT_RELEASE="+json.dumps(receipt,sort_keys=True))


if __name__=="__main__":
    try:
        main()
    except (RuntimeError,OSError,URLError,ValueError,KeyError,tarfile.TarError) as exc:
        # Standard exceptions may include signed URLs or private response text.
        code = str(exc) if type(exc) is RuntimeError and re.fullmatch("[A-Z0-9_]{1,96}",str(exc)) else type(exc).__name__
        sys.exit("PUBLISH_FAILED_"+code)
