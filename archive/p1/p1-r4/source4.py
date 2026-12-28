"""Trust the external R3 manifest before loading its dependency graph."""
import hashlib
import json
import os
from pathlib import Path
import stat
import sys

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
LOCAL = ROOT / "reference_pack/.local"
PRIVATE = LOCAL / "p1-r4"
R3 = ROOT / "p1-r3"
ANCHOR = "1aee0ea4822661165452a189613eee5b419ce895d56659e685ed46aa1760b551"
READERS = "06b6ede61e95ac6958ea1a5232b6516c32d2f58b3695f90b320c4b12caf97ce8"
FILES = ("AX/events","CW/events","AX/oa","CW/oa","AX/joins","CW/joins",
         "opening","decisions","PC/faces","IC/faces","ED/edges")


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


fixed = json.loads(checked(LOCAL/"p1-r3/review-003/manifest.json", ANCHOR))
for name, pin in fixed["build"].items():
    checked(R3/name,pin)
sys.path.insert(0,str(R3))
import package3
import vault
from lineage import inputs, parse, canonical, digest, exact, file_hash


def previous():
    old = package3.build()
    vault.verify(old, ANCHOR)
    check(old["strict"]=="BLOCKED" and old["applied"]==0 and not old["game_ready"],"PROFILE")
    return old


def pins():
    hashes = parse(checked(BASE/"readers.json",READERS))
    exact(hashes,FILES)
    hashes["adjudication"]="9f4f04e0045cef7dbbfa311337d50971d6b6d3fb86ab24695db5ee00c4129325"
    return hashes


def readings():
    return {name:parse(checked(PRIVATE/(name+".json"),pin)) for name,pin in pins().items()}


def pages(old):
    index = inputs.page_hashes()
    result = {s:dict(p) for s,p in old["pages_gray72"].items()}
    for s,nums in {"charts-axis":[*range(1,24),30,35,36], "charts-cw":[*range(1,22),27,29,31],
                   "counters":range(1,7),"maps":range(1,6),"errata-1979-09":range(1,5),
                   "air-logistics-rules":[7,8,13,15,27,31,41],"land-rules":[9,10,15,30,45]}.items():
        for n in nums:
            result[s][str(n)] = index[s,n]
    return result
