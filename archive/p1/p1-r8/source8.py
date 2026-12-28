"""Pin the predecessor and raw local evidence before reading any decisions."""
from hashlib import sha256
import json
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
LOCAL = ROOT/"reference_pack/.local"
PRIVATE = LOCAL/"p1-r8"
ANCHOR = "932b13a912a670ea0edf83184d4204443a3233eb9e876da7eb751ddb0dd28af4"
PINS = {
    "X": "92411ec0df5b5f34f822cf49a85c472392dc49cd5effa680f7e493869c1e519f",
    "Y": "86fe62e094101e015f048ed3ac794b5677d3896cf6e222383be54e94452f7b8e",
    "N": "dec8e753f5bc1205fec4b4c1e4378e3875de77eff6efee27e4d02692f4094040",
    "S": "1f3cc7ff6c0a3b917830f3ca274f872da87872b8d674520be42e8bb2a94cb3cf",
    "R": "398b8c01640141273aefb28d2418768aed215b6dc1edad8c2d09299d79011818",
    "controls": "e6c57ab238bae413d2d27044d0d0ec915deb5f98ee97101d1c845dbf79438aaa",
}


def pinned(path, expected):
    if not path.is_relative_to(ROOT) or path.resolve()!=path or path.stat().st_size>65536:
        raise ValueError("PATH")
    raw = path.read_bytes()
    if sha256(raw).hexdigest()!=expected:
        raise ValueError("PIN")
    return raw


fixed = json.loads(pinned(LOCAL/"p1-r7/revision-007/manifest.json",ANCHOR))
for name,pin in fixed["build"].items():
    pinned(ROOT/"p1-r7"/name,pin)
sys.path.insert(0,str(ROOT/"p1-r7"))
import source7
import review7
import vault7
from source7 import canonical, check, checked, digest, file_hash, page_index, parse, safe, sha


def parent():
    old,prev,base = source7.previous()
    doc = review7.assemble(old,prev,base,source7.readings())
    vault7.verify(doc,ANCHOR)
    check(digest(doc)==fixed["content"] and doc["strict"]=="BLOCKED"
          and not doc["engine_input"] and not doc["strict_approvals"]
          and doc["distribution"]=="EXCLUDED" and len(doc["pins"])==10,"PARENT")
    return old,prev,doc


def readings():
    return {name:parse(checked(PRIVATE/(name+".json"),pin)) for name,pin in PINS.items()}
