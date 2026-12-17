"""Write a review only. Reject existing destinations, partial and unlisted files."""
import csv
import io
import os

import source8 as src
from source8 import canonical, check, digest, sha
from vault7 import write_once
import review8 as work

DEST = src.PRIVATE/"review-008"
CODE = ("source8.py","review8.py","vault8.py","cli.py","DESIGN.md","tests/test_r8.py")
MANIFEST = "manifest.json"


def csv_view(doc):
    labels = {"SUPPORTED":"한정 근거 확인","SPLIT":"분리 판정","HOLD":"보류",
              "APPROVE_PRIVATE":"후속 비공개 전사 승인"}
    out = io.StringIO(newline="")
    writer = csv.writer(out,lineterminator="\n")
    writer.writerow(["R7 순번","우선순위","참조","이전 판정","재심 결과","근거 또는 제한 코드",
                     "범위 및 남은 조건","위치 수","직접 선행","관련","근거 면","ADR","이번 적용"])
    for r in doc["decisions"]:
        cells = [r["rank"],r["priority"],r["id"],r["previous"],labels[r["ruling"]],
                 r["finding"],r["limit"],len(r["fields"])," ".join(r["pending"]),
                 " ".join(r["related"])," ".join(r["pages"]),r["adr"] or "",0]
        writer.writerow(["'"+v if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@"))
                         else v for v in cells])
    return out.getvalue().encode("utf-8-sig")


def encode(doc):
    check(digest(doc)==work.CONTENT,"REVIEW")
    head = {k:v for k,v in doc.items() if k not in work.TABLES}
    frames = {"review.json":canonical(head)+b"\n","review.csv":csv_view(doc)}
    for table in work.TABLES:
        for n,body in enumerate(src.source7.vault6.chunks(doc[table]),1):
            frames[f"{table}-{n:03}.jsonl"] = body
    meta = dict(format="r8/review/1",parent=src.ANCHOR,content=work.CONTENT,
                build={k:src.file_hash(src.BASE/k,65536) for k in CODE},
                rows={k:len(doc[k]) for k in work.TABLES},
                sha256={name:sha(body) for name,body in frames.items()})
    frames[MANIFEST] = canonical(meta)+b"\n"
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


def seal(doc,anchor):
    frames,expected = encode(doc)
    check(anchor==expected,"ANCHOR")
    src.safe(DEST,src.PRIVATE)
    DEST.mkdir(exist_ok=False)
    pending = {("manifest.pending" if name==MANIFEST else name):body for name,body in frames.items()}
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
