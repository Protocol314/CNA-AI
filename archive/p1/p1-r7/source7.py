"""Read fixed local artifacts. Check the parent program before importing it."""
from hashlib import sha256
import json
import os
from pathlib import Path
import stat
import sys

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
LOCAL = ROOT / "reference_pack/.local"
PRIVATE = LOCAL / "p1-r7"
R6 = ROOT / "p1-r6"
ANCHOR = "50e72fb7067c53d275fe996b8eae8c72097398b2cbd3e687e9ea0f5bc538431f"
PARENT = "f59ddfbfec2b6ca2eaaeb97733b441200203922a2ab2aadccc17dde63e4b04cd"
READERS = {
    "R": "3e22964a01ad407acfa351a10e5a888bb6b1d9cc26aec8b93ab85431c031a6ab",
    "L": "7001b637e4211942e84ac71177fd6fc58c5241fc061dfb95960574ebf9d797e1",
    "A": "e131780cb8d874e08791438cdccb27972dbc99786a12d1231979deebe72918ce",
}
SECOND = {"B":"e64f7e8f8a08b2b0e53cc067a1d8d55846b72caf3539d9bb2b398e7fcbdcea76",
          "C":"e54c1de512414e7780c3e48e146e35a32ebfdd3b7ec543c5d73db3b460829995"}
ADJUDICATED = "37f058540cc070dbf3357dc0e6c5b8a000b32ac99b045b10e7b2265c4b29375d"
TARGETS = "fb7bcee2d120812b30cd6091f03aadcb5171d75121b74055594e4e1033ea8f3d"


def check(condition, label):
    if not condition:
        raise ValueError(label)


def sha(body):
    return sha256(body).hexdigest()


def safe(path, base=ROOT):
    check(path.is_relative_to(base) and path.resolve()==path and ".." not in path.parts, "SCOPE")
    for node in (path,*path.parents):
        if node==ROOT:
            break
        check(not node.is_junction() and not node.is_symlink(),"LINK")


def checked(path, pin):
    safe(path)
    info = path.lstat()
    check(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= 65536, "FILE")
    with path.open("rb") as f:
        check(os.path.samestat(info,os.fstat(f.fileno())), "REPLACED")
        raw = f.read(65537)
    check(len(raw)==info.st_size and sha(raw)==pin, "PIN")
    return raw


fixed = json.loads(checked(LOCAL/"p1-r6/review-006/manifest.json", ANCHOR))
for member, pin in fixed["build"].items():
    checked(R6/member,pin)
sys.path.insert(0,str(R6))
import source6
import package6
import vault6
import clearance
from source6 import canonical, parse, digest, inputs, file_hash


def previous():
    old, prev = source6.previous()
    base = package6.assemble(old,prev,source6.readings())
    vault6.verify(base,ANCHOR)
    check(digest(base)==PARENT and base["profile"]=="PRIVATE-STAGING"
          and not base["engine_input"] and not base["preview"]["persisted"]
          and not base["applied"] and not base["strict_approvals"], "R6")
    return old,prev,base


def readings():
    return {k:parse(checked(PRIVATE/(k+".json"),pin)) for k,pin in READERS.items()}


def comparisons():
    return {k:parse(checked(PRIVATE/(k+".json"),pin)) for k,pin in SECOND.items()}


def page_index():
    return {r["source_id"]+":"+r["pdf_page"]:r["gray72_sha256"] for r in
            inputs._csv(inputs.P0/"2026-12-14/page-index.csv", inputs.PAGE_INDEX)}
