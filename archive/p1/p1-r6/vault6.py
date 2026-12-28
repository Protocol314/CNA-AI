"""Private staged, bounded, deterministic output. Manifest is committed last."""
from hashlib import sha256
import os

from source6 import BASE, PRIVATE, canonical, checked, check, file_hash, digest
from package6 import STAGES, TABLES, validate
from inputs import IntegrityError

DEST=PRIVATE/"review-006"
CODE=("cli.py","source6.py","roster6.py","borders6.py","clearance.py","measure.py",
      "package6.py","vault6.py","sources.json","DESIGN.md","tests/test_r6.py")
MANIFEST="manifest.json"
LIMIT=65536


def chunks(rows):
    pieces=[]
    current=bytearray()
    for item in rows:
        line=canonical(item)+b"\n"
        check(len(line)<=LIMIT,"ROW_SIZE")
        if len(current)+len(line)>LIMIT:
            pieces.append(bytes(current))
            current.clear()
        current.extend(line)
    if current:
        pieces.append(bytes(current))
    return pieces


def encode(package):
    validate(package)
    names={k:v for k,v in package.items() if k not in TABLES}
    frames={"review.json":canonical(names)+b"\n"}
    chain=[]
    last=sha256(frames["review.json"]).hexdigest()
    for stage,tables in enumerate(STAGES,1):
        parts={}
        for table in tables:
            for n,body in enumerate(chunks(package[table]),1):
                path=f"{stage}-{table}-{n:03}.jsonl"
                frames[path]=body
                parts[path]=sha256(body).hexdigest()
        record={"previous":last,"stage":stage,"sha256":parts,
                "rows":{t:len(package[t]) for t in tables}}
        last=digest(record)
        chain.append(record)
    index={"format":"r6/local/1","build":{k:file_hash(BASE/k,LIMIT) for k in CODE},
           "chain":chain,"head":last,"sha256":{k:sha256(v).hexdigest() for k,v in frames.items()}}
    frames[MANIFEST]=canonical(index)+b"\n"
    check(all(0<len(v)<=LIMIT for v in frames.values()) and
          sum(map(len,frames.values()))<=8*1024*1024,"SIZE")
    return frames,sha256(frames[MANIFEST]).hexdigest()


def safe_directory():
    for part in (DEST, PRIVATE, PRIVATE.parent, PRIVATE.parent.parent):
        if part.is_symlink() or part.is_junction() or part.resolve() != part:
            raise IntegrityError("DIRECTORY")


def seal(package):
    frames, anchor = encode(package)
    safe_directory()
    DEST.mkdir(exist_ok=False)
    for name in frames:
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
