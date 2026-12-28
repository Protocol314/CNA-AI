"""Trust the external R5 manifest before loading its dependency graph."""
import hashlib
import json
import os
from pathlib import Path
import stat
import sys

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
LOCAL = ROOT / "reference_pack/.local"
PRIVATE = LOCAL / "p1-r6"
R5 = ROOT / "p1-r5"
ANCHOR = "08fb470b8c28654e6f86c5f6c4e44fb3a9dd2baebdaabc0c0c6a139cb5d2b8d5"
READERS = {
    "C/observations": "9e4b12d94e4743bd84a489c42e4f333ec482378d2543a07ae56f877d7ee3c0b4",
    "E/decisions": "33ff4b346647140698cec603b10964ba903dc4b315fa7cdd0f820d967de23927",
    "M/map": "933eaa669ba0d5271a4a8ddee775fb1ca1f1b5c6d131edb9cc230a51eba9f3c3",
    "R/map": "fa1d8bee9fc0cd2c5a8c02af1ee8391d34b079fb1d54c8c8baa90a6204ddc8b6",
}
PUBLIC="c1aecb4ed4f1517fd8148b05bc14f3f62306cf30a881d44fc2fcdb0489df2a3f"
R5_DIGEST="52d5b0fa9e34cd60c2b8b54884012c465ce9c618c74b69d728f90ef557d4b685"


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


fixed = json.loads(checked(LOCAL/"p1-r5/review-005/manifest.json",ANCHOR))
for name,pin in fixed["build"].items():
    checked(R5/name,pin)
sys.path.insert(0,str(R5))
import package5
import vault5
import source5
from source5 import inputs, parse, canonical, digest, exact, file_hash, when


def previous():
    old=source5.previous()
    prev=package5.assemble(old,source5.readings())
    vault5.verify(prev,ANCHOR)
    check(prev["strict"]=="BLOCKED" and not prev["game_ready"] and prev["applied"]==0
          and all(not r["approved"] for r in prev["errata"]),"PROFILE")
    return old,prev


def readings():
    return {key:parse(checked(PRIVATE/(key+".json"),pin)) for key,pin in READERS.items()}


def material(prev,raw):
    exact(raw,READERS)
    core=parse(checked(inputs.P0/"final-2026-12-14/source-lock.json",inputs.LOCK))
    rights={r["source_id"]:r for r in inputs._csv(inputs.AP/"rights.csv",inputs.RIGHTS)}
    pins={}
    for item in core["sources"]:
        k=item["source_id"]
        act=rights[k]
        check(all(act[f]=="YES" for f in ("private_review","private_transcription","private_conversion"))
              and all(act[f]=="EXCLUDED" for f in ("publication","redistribution")),"RIGHTS")
        pins[k]=file_hash(ROOT/item["local_path"],64*1024*1024)
        check(pins[k]==act["sha256"]==item["sha256"],"EDITION")
    check(len(pins)==len(rights)==10 and pins.items()>=prev["pins"].items(),"CORE")
    check(not core["edition_approved"] and not core["external_digest_verified"],"AUTHORITY")
    for k,extra in (("C/observations",{"counters","scenarios"}),("E/decisions",{"charts-axis"})):
        sources={"land-rules","air-logistics-rules","charts-cw","errata-1979-09"}|extra
        check(raw[k]["hashes"]=={s:pins[s] for s in sources},"READER_EDITION")
    check(raw["M/map"]["sha256"]==raw["R/map"]["sha256"]==pins["maps"],"MAP")
    refs=parse(checked(BASE/"sources.json",PUBLIC))
    check({r["id"] for r in refs}=={"H70","Y14","A22","N4","ORG","GEO"} and
          all(not r["official"] for r in refs),"REFERENCE")
    index={(r["source_id"],int(r["pdf_page"])):r for r in
           inputs._csv(inputs.P0/"2026-12-14/page-index.csv",inputs.PAGE_INDEX)}
    reprints=[]
    for n in range(1,21):
        a,b=index["scenarios",n],index["air-logistics-rules",n+28]
        check(a["one_image_raw_sha256"]==b["one_image_raw_sha256"] and a["one_image_raw_sha256"]
              and a["gray72_sha256"]==b["gray72_sha256"],"REPRINT")
        reprints.append(dict(id=n,air=n+28,sha256=a["one_image_raw_sha256"],
                             gray72=a["gray72_sha256"],independent=False))
    pages={s:dict(p) for s,p in prev["pages"].items()}
    for s,more in (("air-logistics-rules",range(29,49)),("scenarios",range(1,21)),
                   ("land-rules",[9,19,23,32,35,38,40,42]),("charts-shared",[15])):
        for num in more:
            pages.setdefault(s,{})[str(num)]=index[s,num]["gray72_sha256"]
    return pins,refs,reprints,pages
