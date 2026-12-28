"""Small, fixed-layout private staging archive with an out-of-band digest."""
from hashlib import sha256
import os
from pathlib import Path
import re

from inputs import PRIVATE, IntegrityError, canonical, file_hash, parse, read_file

DATA = ("observations.jsonl", "events.jsonl", "review.json")
FILES = (*DATA, "manifest.json")
MAX_SIZE = 65536


def directory(name):
    if type(name) is not str or not re.fullmatch(r"review-(?!000)[0-9]{3}", name):
        raise ValueError("ARCHIVE_ID")
    path = PRIVATE / name
    if path.is_symlink() or path.is_junction() or path.resolve().parent != PRIVATE.resolve():
        raise IntegrityError("ARCHIVE_PATH")
    return path


def _build():
    base = Path(__file__).resolve().parents[1]
    return {p: file_hash(base/p) for p in ("cli.py", "src/inputs.py", "src/seams.py",
                                         "src/timeline.py", "src/staging.py", "src/review_archive.py")}


def encode(package):
    meta = package.copy()
    frames = {}
    for key in ("observations", "events"):
        frames[key + ".jsonl"] = b"".join(canonical(row) + b"\n" for row in meta.pop(key))
    frames["review.json"] = canonical(meta) + b"\n"
    hashes = {k: sha256(data).hexdigest() for k, data in frames.items()}
    manifest = {"schema": "private.review/1.0.0", "build": _build(), "sha256": hashes}
    frames["manifest.json"] = canonical(manifest) + b"\n"
    if any(not 0 < len(data) <= MAX_SIZE for data in frames.values()):
        raise ValueError("ARCHIVE_LIMIT")
    return frames, sha256(frames["manifest.json"]).hexdigest()


def verify_frames(frames, anchor):
    if (frames.keys() != set(FILES) or any(type(b) is not bytes or not 0 < len(b) <= MAX_SIZE
                                           for b in frames.values())
            or sha256(frames["manifest.json"]).hexdigest() != anchor):
        raise IntegrityError("ANCHOR")
    manifest = parse(frames["manifest.json"])
    expected = {"schema": "private.review/1.0.0", "build": _build(),
                "sha256": {k: sha256(frames[k]).hexdigest() for k in DATA}}
    if manifest != expected:
        raise IntegrityError("BUILD_OR_BYTES")
    package = parse(frames["review.json"])
    if type(package) is not dict:
        raise IntegrityError("METADATA")
    for key in ("observations", "events"):
        lines = frames[key + ".jsonl"].splitlines()
        if key in package or not 0 < len(lines) <= 128:
            raise IntegrityError("STREAM")
        package[key] = [parse(line) for line in lines]
    if encode(package)[0] != frames:
        raise IntegrityError("CANONICAL")
    return package


def commit(dest, frames):
    dest.mkdir(exist_ok=False)
    for name in FILES:
        path = dest / ("manifest.pending" if name == "manifest.json" else name)
        with path.open("xb") as stream:
            stream.write(frames[name])
            stream.flush()
            os.fsync(stream.fileno())
    (dest / "manifest.pending").rename(dest / "manifest.json")


def load(name, anchor):
    dest = directory(name)
    remaining = set(FILES)
    with os.scandir(dest) as entries:
        for item in entries:
            if item.name not in remaining:
                raise IntegrityError("MEMBERS")
            remaining.remove(item.name)
    if remaining:
        raise IntegrityError("MEMBERS")
    frames = {}
    for key in FILES:
        path = dest/key
        file_hash(path, MAX_SIZE)
        frames[key] = read_file(path, MAX_SIZE)
    return verify_frames(frames, anchor)
