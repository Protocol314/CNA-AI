"""One write-once output. Verify by exact reconstruction, never trust stored flags."""
from hashlib import sha256
import os

from provenance import BASE, PRIVATE, IntegrityError, canonical, file_hash, pinned

DEST = PRIVATE / "review-002"
CODE = ("cli.py", "provenance.py", "boundaries.py", "schedules.py", "corrections.py",
        "review.py", "archive.py", "readers.json", "READERS.md")
DATA = ("seams.jsonl", "roster.json", "errata.jsonl", "review.json")
MANIFEST = "manifest.json"
LIMIT = 65536


def encode(package):
    meta = package.copy()
    frames = {name+".jsonl": b"".join(canonical(item)+b"\n" for item in meta.pop(name))
              for name in ("seams", "errata")}
    frames["roster.json"] = canonical(meta.pop("roster"))+b"\n"
    frames["review.json"] = canonical(meta)+b"\n"
    index = {"format": "r2/local/1", "build": {file: file_hash(BASE/file, LIMIT) for file in CODE},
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
        if pinned(DEST/name, sha256(raw).hexdigest()) != raw:
            raise IntegrityError("REBUILD")
    return anchor
