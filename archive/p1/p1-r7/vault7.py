"""Single-writer archive. A complete manifest, externally anchored, is required to read it."""
import csv
import io
import os

import source7 as src
from source7 import canonical, check, digest, sha
import review7 as work

DEST = src.PRIVATE/"revision-007"
MANIFEST = "manifest.json"
CODE = ("source7.py","review7.py","vault7.py","cli.py","DESIGN.md","tests/test_r7.py")


def csv_view(doc):
    labels = {"KEEP_INDEX":"기존 색인 유지", "CONFIRM_TARGET":"적용 전 대상 재검증",
              "HOLD_CONFLICT":"판본·해석 충돌 보류", "HOLD_DEPENDENCY":"선행조건 보류",
              "NO_INDEPENDENT_EDIT":"독립 수정 없음", "PROFILE_LIMIT":"기본 범위 제외",
              "SPECIFY":"조건 명세 필요", "CHECK_CELLS":"표·표식 세부 대조",
              "PREPARE_EDIT":"한정 변경안 필요"}
    out = io.StringIO(newline="")
    writer = csv.writer(out,lineterminator="\n")
    writer.writerow(["순번","우선순위","참조","위치","판정","근거","다음 확인","추가 대조",
                     "판독면","연관 참조","선행 필수","ADR","이번 적용"])
    for r in doc["queue"]:
        fields = [r["rank"],r["priority"],r["id"],r["locator"],labels[r["verdict"]],
                  r["finding"],r["next"],(r["comparison"] or {}).get("finding",""),
                  " ".join(r["inspected"])," ".join(r["related"])," ".join(r["depends_on"]),
                  r["adr"] or "",0]
        writer.writerow(["'"+s if isinstance(s,str) and s.lstrip().startswith(("=","+","-","@"))
                         else s for s in fields])
    return out.getvalue().encode("utf-8-sig")


def encode(doc):
    check(digest(doc)==work.baseline(),"REBUILD")
    header = {k:v for k,v in doc.items() if k not in (*work.TABLES,"values")}
    frames = {"revision.json":canonical(header)+b"\n","values.json":canonical(doc["values"])+b"\n",
              "priorities.csv":csv_view(doc)}
    for table in work.TABLES:
        for n,part in enumerate(src.vault6.chunks(doc[table]),1):
            frames[f"{table}-{n:03}.jsonl"] = part
    index = dict(format="r7/local/1",parent=src.ANCHOR,content=digest(doc),
                 build={name:src.file_hash(src.BASE/name,65536) for name in CODE},
                 rows={name:len(doc[name]) for name in work.TABLES},
                 sha256={name:sha(body) for name,body in frames.items()})
    frames[MANIFEST] = canonical(index)+b"\n"
    check(all(0<len(b)<=65536 for b in frames.values())
          and sum(map(len,frames.values()))<=2*1024*1024,"SIZE")
    return frames,sha(frames[MANIFEST])


def write_once(path,body):
    with path.open("xb") as out:
        out.write(body)
        out.flush()
        os.fsync(out.fileno())


def compare(frames,pending=False):
    src.safe(DEST,src.PRIVATE)
    check(DEST.is_dir(),"MISSING")
    names = {"manifest.pending" if pending and k==MANIFEST else k:v for k,v in frames.items()}
    with os.scandir(DEST) as entries:
        remaining = set(names)
        for entry in entries:
            check(entry.name in remaining,"MEMBERS")
            remaining.remove(entry.name)
    check(not remaining,"PARTIAL")
    for k,v in names.items():
        check(src.checked(DEST/k,sha(v))==v,"BYTES")


def publish(doc,anchor):
    frames,expected = encode(doc)
    check(anchor==expected,"ANCHOR")
    src.safe(DEST,src.PRIVATE)
    DEST.mkdir(exist_ok=False)
    for name,body in frames.items():
        write_once(DEST/("manifest.pending" if name==MANIFEST else name),body)
    compare(frames,pending=True)
    (DEST/"manifest.pending").rename(DEST/MANIFEST)
    compare(frames)
    return expected


def verify(doc,anchor):
    frames,expected = encode(doc)
    check(anchor==expected,"ANCHOR")
    compare(frames)
    return expected
