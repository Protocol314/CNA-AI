"""Bootstrap from the R8 seal and require the unchanged private evidence."""
from hashlib import sha256
import json
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
LOCAL = ROOT/"reference_pack/.local"
PRIVATE = LOCAL/"p1-r9"
ANCHOR = "040901de535f1b2c786c003dbf53861d7f786420761356defbd4d389770391ba"
PINS = {
    "L": "b25e62c43a872820e5bc09756fea6f1e02e7380c95527dc0b3c4bff96f81bbf5",
    "S": "411668c02e8235273be78cd27f7b40d060065e499da3bbaf01628658790afaa9",
    "O": "0ea82d3cc17727f08d1f43c801835344b43a1e9a21002cc5587f877c3b921a2f",
    "C": "51364745548381315990c6d5ed924b695a4b37817873ac4fbb792a179e47e7cd",
}


def original(path,expected):
    if path.resolve()!=path or not path.is_relative_to(ROOT) or not path.is_file():
        raise ValueError("SCOPE")
    with path.open("rb") as f:
        body = f.read(65537)
    if len(body)>65536 or sha256(body).hexdigest()!=expected:
        raise ValueError("PIN")
    return body


fixed = json.loads(original(LOCAL/"p1-r8/review-008/manifest.json",ANCHOR))
for name,pin in fixed["build"].items():
    original(ROOT/"p1-r8"/name,pin)
sys.path.insert(0,str(ROOT/"p1-r8"))
import source8
import review8
import vault8
from source8 import canonical, check, checked, digest, file_hash, page_index, parse, safe, sha
from vault6 import chunks


def parents():
    old,events,r7 = source8.parent()
    r8 = review8.assemble(old,events,r7,source8.readings())
    vault8.verify(r8,ANCHOR)
    check(digest(r8)==fixed["content"] and r8["parent_content"]==digest(r7)
          and r8["previous"]==fixed["parent"] and r8["profile"]=="PRIVATE_REVIEW_ONLY"
          and r8["strict"]=="BLOCKED" and not r8["preview"]["persisted"]
          and not any(r8[k] for k in ("new_applied","strict_approvals","engine_input","rules_applied"))
          and r8["distribution"]=="EXCLUDED" and r8["rights"]==r7["rights"],"PREVIOUS")
    return old,events,r7,r8


def readings():
    return {k:parse(checked(PRIVATE/(k+".json"),pin)) for k,pin in PINS.items()}
