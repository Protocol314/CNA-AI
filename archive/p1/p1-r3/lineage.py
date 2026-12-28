"""Bounded evidence inputs. This is a read-only extension of the R2 review."""
from hashlib import sha256
import os
from pathlib import Path
import stat
import sys

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
LOCAL = ROOT / "reference_pack/.local"
PRIVATE = LOCAL/"p1-r3"
R2 = ROOT/"p1-r2"
ANCHOR = "430e8690ee87fa8f88d5446696909f6245f38ce9fbbf4b851c9f2637036fb077"
EDITION = "624ed7d7da85db7d16e8600afb4d0afa03c409a41fa5ef082aa97de9e2524026"
D05 = "704e4a892b972edf73b0efa666162eae585a983470a908f34ebe448db7503195"
LINKS = "a29ac7847de2450084e6cbacb9a2fdd881e06e2ad85968fbfb273bf121d373e1"
QUEUE = "80c1a9f832b8f46d65f87b4f269e5e94ae94a3c2120f8a732e23b117b76e4230"
READINGS = "4c934e09a1a202f7c032d6d5b02504b1ab8e75c0584938ba462a11f3e935461a"


def read_local(path):
    info = path.lstat()
    if (not path.is_relative_to(ROOT) or path.resolve() != path or not stat.S_ISREG(info.st_mode)
            or not 0 < info.st_size <= 65536):
        raise ValueError("PATH")
    with path.open("rb") as stream:
        if not os.path.samestat(info, os.fstat(stream.fileno())):
            raise ValueError("CHANGED")
        raw = stream.read(65537)
    if len(raw) != info.st_size:
        raise ValueError("SIZE")
    return raw


def checked(path, pin):
    raw = read_local(path)
    if sha256(raw).hexdigest() != pin:
        raise ValueError("SHA256")
    return raw


def dependencies():
    # The external R2 anchor fixes its input/codec import chain, not just the old data.
    import json
    fixed = json.loads(checked(LOCAL/"p1-r2/review-002/manifest.json", ANCHOR))
    for name, pin in fixed["build"].items():
        checked(R2/name, pin)


dependencies()
sys.path.insert(0, str(R2))
import archive
import review
import inputs
from provenance import exact, canonical, parse, digest, pinned, file_hash


def sources():
    before = review.build()
    archive.verify(before, ANCHOR)
    locked = parse(pinned(inputs.P0/"final-2026-12-14/source-lock.json", inputs.LOCK))
    rights = inputs._csv(inputs.AP/"rights.csv", inputs.RIGHTS)
    pins = before["sources"].copy()
    name = "counters"
    record, = (r for r in locked["sources"] if r["source_id"] == name)
    scope, = (r for r in rights if r["source_id"] == name)
    source = ROOT / record["local_path"]
    if (any(scope[k] != "YES" for k in ("private_review", "private_transcription", "private_conversion"))
            or any(scope[k] != "EXCLUDED" for k in ("publication", "redistribution"))
            or scope["sha256"] != record["sha256"] or source.stat().st_size != record["bytes"]
            or file_hash(source, 64*1024*1024) != record["sha256"]):
        raise ValueError("SOURCE")
    pins[name] = scope["sha256"]
    editions = inputs._csv(inputs.P0/"final-2026-12-14/document-review.csv", EDITION)
    ids = {r["source_id"]: r["edition"] for r in editions if pins.get(r["source_id"]) == r["sha256"]}
    exact(ids, pins)
    decisions = parse(pinned(inputs.P0/"decisions-2026-12-14/adjudications.json", D05))
    item, = (d for d in decisions["decisions"] if d["id"] == "D05")
    if item["authority"] != "PROJECT" or item["strict"] != "BLOCKED":
        raise ValueError("D05")
    return before, pins, ids


def batches():
    layout = {"A": ["errata"], "B": ["errata"], "M": ["maps"], "O": ["roster"],
              "R": ["maps", "roster"]}
    pins = parse(checked(BASE/"readers.json", READINGS))
    exact(pins, layout)
    data = {}
    for who, names in layout.items():
        exact(pins[who], names)
        for kind in names:
            raw = parse(checked(PRIVATE/who/(kind+".json"), pins[who][kind]))
            exact(raw, ["reader", "rows"] + {"errata": [], "maps": ["sha256"], "roster": ["hashes"]}[kind])
            if raw["reader"] != who:
                raise ValueError("WRONG_READER")
            data[who, kind] = raw
    return data, pins
