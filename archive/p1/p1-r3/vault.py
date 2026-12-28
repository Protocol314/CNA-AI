"""One write-once output. Verify by exact reconstruction, never trust stored flags."""
from hashlib import sha256
import os

from lineage import BASE, PRIVATE, canonical, file_hash, checked
from inputs import IntegrityError

DEST = PRIVATE / "review-003"
CODE = ("cli.py","lineage.py","catalog.py","joins.py","identity.py","markers.py","package3.py",
        "vault.py","readers.json","queue.csv","DESIGN.md","READERS.md","BOUNDARY.md","IDENTITY.md")
DATA = ("maps.json","roster.json","errata.jsonl","first_subjects.jsonl","review.json")
MANIFEST = "manifest.json"
LIMIT = 65536


def encode(package):
    meta = package.copy()
    frames = {name+".jsonl": b"".join(canonical(item)+b"\n" for item in meta.pop(name))
              for name in ("first_subjects", "errata")}
    frames["maps.json"] = canonical(meta.pop("maps"))+b"\n"
    frames["roster.json"] = canonical(meta.pop("roster"))+b"\n"
    frames["review.json"] = canonical(meta)+b"\n"
    index = {"format": "r3/local/1", "build": {file: file_hash(BASE/file, LIMIT) for file in CODE},
             "sha256": {k: sha256(frames[k]).hexdigest() for k in DATA}}
    frames[MANIFEST] = canonical(index)+b"\n"
    if any(not 0 < len(v) <= LIMIT for v in frames.values()):
        raise IntegrityError("SIZE")
    return frames, sha256(frames[MANIFEST]).hexdigest()


def safe_directory():
    for part in (DEST, PRIVATE, PRIVATE.parent, PRIVATE.parent.parent):
        if part.is_symlink() or part.is_junction() or part.resolve() != part:
            raise IntegrityError("DIRECTORY")


def seal(package):
    frames, anchor = encode(package)
    safe_directory()
    DEST.mkdir(exist_ok=False)
    for name in (*DATA, MANIFEST):
        with (DEST/("manifest.pending" if name == MANIFEST else name)).open("xb") as out:
            out.write(frames[name])
            out.flush()
            os.fsync(out.fileno())
    (DEST/"manifest.pending").rename(DEST/MANIFEST)
    verify(package, anchor)
    return anchor


def verify(package, anchor):
    frames, expected = encode(package)
    if anchor != expected:
        raise IntegrityError("ANCHOR")
    safe_directory()
    remaining = set(frames)
    with os.scandir(DEST) as entries:
        for entry in entries:
            if entry.name not in remaining:
                raise IntegrityError("MEMBERS")
            remaining.remove(entry.name)
    if remaining:
        raise IntegrityError("MEMBERS")
    for name, raw in frames.items():
        if checked(DEST/name, sha256(raw).hexdigest()) != raw:
            raise IntegrityError("REBUILD")
    return anchor
