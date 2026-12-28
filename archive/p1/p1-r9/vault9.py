"""One immutable private revision. A partial directory is never reused."""
import csv
import io
import os

import source9 as src
from source9 import canonical, check, digest, sha
from vault7 import write_once
import review9 as work

DEST = src.PRIVATE/"revision-009"
CODE = ("source9.py","review9.py","vault9.py","cli.py","DESIGN.md","tests/test_r9.py")
MANIFEST = "manifest.json"


def csv_bytes(columns,rows):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream,lineterminator="\n")
    writer.writerow(columns)
    for row in rows:
        writer.writerow(["'"+v if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@"))
                         else v for v in row])
    return stream.getvalue().encode("utf-8-sig")


def encode(doc):
    check(digest(doc)==work.CONTENT,"CONTENT")
    head = {k:v for k,v in doc.items() if k not in (*work.TABLES,"values")}
    frames = {"revision.json":canonical(head)+b"\n","values.json":canonical(doc["values"])+b"\n"}
    frames["changes.csv"] = csv_bytes(
        ["순번","참조","대상 면","위치","이전","현재","범위","제한","전파","정식 적용"],
        ([op["n"],op["link"],op["page"],op["field"],op["before"],op["after"],
          op["scope"],op["restriction"],0,0] for op in doc["journal"]))
    labels = {"SUPPORTED":"한정 근거 확인","SPLIT":"분리 판정","HOLD":"보류"}
    frames["review.csv"] = csv_bytes(
        ["R7 순번","참조","판정","근거","남은 조건","관련","근거 면","ADR","신규 승인","이번 적용"],
        ([r["rank"],r["id"],labels[r["outcome"]],r["finding"],r["limit"]," ".join(r["related"]),
          " ".join(r["pages"]),r["adr"] or "",0,0] for r in doc["decisions"]))
    for table in work.TABLES:
        for n,body in enumerate(src.chunks(doc[table]),1):
            frames[f"{table}-{n:03}.jsonl"] = body
    index = dict(format="r9/local/1",parent=src.ANCHOR,content=work.CONTENT,
                 build={k:src.file_hash(src.BASE/k,65536) for k in CODE},
                 rows={k:len(doc[k]) for k in work.TABLES},
                 sha256={name:sha(body) for name,body in frames.items()})
    frames[MANIFEST] = canonical(index)+b"\n"
    check(all(0<len(b)<=65536 for b in frames.values())
          and sum(map(len,frames.values()))<=1024*1024,"SIZE")
    return frames,sha(frames[MANIFEST])


def compare(frames):
    src.safe(DEST,src.PRIVATE)
    with os.scandir(DEST) as entries:
        remaining = set(frames)
        for entry in entries:
            check(entry.name in remaining,"MEMBERS")
            remaining.remove(entry.name)
    check(not remaining,"PARTIAL")
    for name,body in frames.items():
        check(src.checked(DEST/name,sha(body))==body,"BYTES")


def publish(doc,anchor):
    frames,expected = encode(doc)
    check(anchor==expected,"ANCHOR")
    src.safe(DEST,src.PRIVATE)
    DEST.mkdir(exist_ok=False)
    pending = {("manifest.pending" if k==MANIFEST else k):v for k,v in frames.items()}
    for name,body in pending.items():
        write_once(DEST/name,body)
    compare(pending)
    (DEST/"manifest.pending").rename(DEST/MANIFEST)
    compare(frames)
    return expected


def verify(doc,anchor):
    frames,expected = encode(doc)
    check(anchor==expected,"ANCHOR")
    compare(frames)
    return expected
