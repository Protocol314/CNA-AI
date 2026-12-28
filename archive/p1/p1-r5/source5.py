"""Trust the external R4 manifest before loading its dependency graph."""
import hashlib
import json
import os
from pathlib import Path
import stat
import sys

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
LOCAL = ROOT / "reference_pack/.local"
PRIVATE = LOCAL / "p1-r5"
R4 = ROOT / "p1-r4"
ANCHOR = "00267c6142378a57a337d9055f3806c7fcf11111e52a73fe9d26a48a6b024972"
READERS = "a08ba6973219de2f69b7d6fd52e4d9159565bde7639ec6b967351c956d04edb1"
SEAMS = "a87658a6df4e215ab28600a4996cb81d2e7efbd58548fb1c1437b10b88ac94f9"
FILES = ("E/check", "ID/entities", "M/pairs", "R/audit", "T/relations")


def check(flag, reason):
    if not flag:
        raise ValueError(reason)


def checked(path, pin):
    info = path.lstat()
    check(path.is_relative_to(ROOT) and path.resolve() == path
          and stat.S_ISREG(info.st_mode) and 0 < info.st_size <= 65536, "PATH")
    for part in (path,*path.parents):
        if part == ROOT:
            break
        check(not part.is_junction() and not part.is_symlink(), "LINK")
    with path.open("rb") as stream:
        check(os.path.samestat(info,os.fstat(stream.fileno())), "CHANGED")
        body = stream.read(65537)
    check(len(body) == info.st_size and hashlib.sha256(body).hexdigest() == pin, "PIN")
    return body


fixed = json.loads(checked(LOCAL/"p1-r4/review-004/manifest.json", ANCHOR))
for name, pin in fixed["build"].items():
    checked(R4/name,pin)
sys.path.insert(0,str(R4))
import package4
import vault4
from source4 import inputs, parse, canonical, digest, exact, file_hash
from roster4 import when


def previous():
    old = package4.build()
    vault4.verify(old,ANCHOR)
    check(old["strict"]=="BLOCKED" and old["applied"]==0 and not old["game_ready"],"PROFILE")
    return old


def pins():
    hashes=parse(checked(BASE/"readers.json",READERS))
    exact(hashes,FILES)
    return hashes


def readings():
    return {name:parse(checked(PRIVATE/(name+".json"),h)) for name,h in pins().items()}


def validate_sources(old,raw):
    exact(raw,FILES)
    exact(raw["R/audit"],["maps","relations","entities"])
    a,b,c,d,e="charts-axis","charts-cw","land-rules","errata-1979-09","air-logistics-rules"
    for path,sources in (("ID/entities",(a,b,c,d,"counters")),("T/relations",(b,c,d,e)),
                         ("E/check",(a,b,c,d,e))):
        exact(raw[path],["rows","hashes"])
        check(raw[path]["hashes"]=={s:old["pins"][s] for s in sources},"EDITION")
    exact(raw["M/pairs"],["rows","sha256"])
    check(raw["M/pairs"]["sha256"]==old["pins"]["maps"],"MAP")


def archived():
    # Parent anchors have already been verified through review-004.
    import lineage
    def records(p):
        return [parse(line) for line in p.splitlines()]
    seam=records(checked(LOCAL/"p1-r2/review-002/seams.jsonl",SEAMS))
    p3=LOCAL/"p1-r3/review-003"
    manifest=parse(checked(p3/"manifest.json",package4.src.ANCHOR))
    def r3(name):
        return checked(p3/name,manifest["sha256"][name])
    probes=parse(r3("maps.json"))["probes"]
    detail=records(r3("errata.jsonl"))
    p2=LOCAL/"p1-r2/review-002"
    manifest2=parse(checked(p2/"manifest.json",lineage.ANCHOR))
    batch=records(checked(p2/"errata.jsonl",manifest2["sha256"]["errata.jsonl"]))
    routes=inputs._csv(inputs.P0/"decisions-2026-12-14/errata-routing.csv",inputs.ROUTES)
    return seam,probes,routes,detail,batch


def pages(old,routes):
    index=inputs.page_hashes()
    result={k:dict(v) for k,v in old["pages"].items()}
    for item in routes:
        for key,page,pin in (("source_id","pdf_page","source_sha256"),("base_id","base_pdf","base_sha256")):
            s,n=item[key],item[page]
            check(old["pins"][s]==item[pin],"ROUTE_HASH")
            result[s][n]=index[s,int(n)]
    for s,ns in {"land-rules":[7,9,10,29,30,31,32,36,45,46],
                 "air-logistics-rules":range(31,42)}.items():
        for n in ns:
            result[s][str(n)]=index[s,n]
    return result
