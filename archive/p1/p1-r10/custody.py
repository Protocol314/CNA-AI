"""Private evidence chain utilities. All paths come from the pinned editions or the stage."""
import argparse
from contextlib import redirect_stdout
import csv
from hashlib import file_digest, sha256
import io
import json
import os
from pathlib import Path
import re
import runpy
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT/"reference_pack/.local"
BASELINE = ROOT/"harness/p1/r9-2026-12-15/verify.py"
VERIFY9 = "dca0410f9cfe6101f0d324621b8524087952a42d2832c82b939130163c9debca"
R4 = "00267c6142378a57a337d9055f3806c7fcf11111e52a73fe9d26a48a6b024972"
R9 = "2f04cf3ab8bf49bd18a8af4c3a4effc854ebcb87c64ab7c77f17ab52146406aa"


def check(condition,label):
    if not condition:
        raise ValueError(label)


def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()


def sha(body):
    return sha256(body).hexdigest()


def digest(value):
    return sha(canonical(value))


def safe(path,root=ROOT):
    check(path.is_relative_to(root) and path.resolve()==path and ".." not in path.parts,"SCOPE")
    for part in (path,*path.parents):
        if part==ROOT:
            break
        check(not part.is_symlink() and not part.is_junction(),"LINK")


def pinned(path,expected):
    safe(path)
    check(path.is_file() and 0<path.stat().st_size<=65536,"SIZE")
    raw = path.read_bytes()
    check(sha(raw)==expected,"PIN")
    return raw


def unique(rows,key="id"):
    index = {r[key]:r for r in rows}
    check(len(index)==len(rows),"DUPLICATE")
    return index


def directory(n):
    return LOCAL/f"p1-r{n}"/f"{'revision' if n in (7,9) else 'review'}-{n:03}"


def table(n,name):
    return [json.loads(line) for f in sorted(directory(n).glob("*"+name+"-*.jsonl"))
            for line in f.read_bytes().splitlines()]


def header(n):
    return json.loads((directory(n)/("revision.json" if n in (7,9) else "review.json")).read_bytes())


def archive(n,anchor):
    folder = directory(n)
    index = json.loads(pinned(folder/"manifest.json",anchor))
    check(set(index["sha256"])|{"manifest.json"}=={p.name for p in folder.iterdir()},"MEMBERS")
    for name,h in index["sha256"].items():
        pinned(folder/name,h)
    for name,h in index["build"].items():
        pinned(ROOT/name,h)
    doc = header(n)
    for name,count in index["rows"].items():
        doc[name] = table(n,name)
        check(len(doc[name])==count,"ROWS")
    check(digest(doc)==index["content"] and doc["parent"]==index["parent"] and
          doc["strict"]=="BLOCKED" and doc["stage"]==n and not doc["engine_input"],"PARENT")
    return doc


def baseline():
    pinned(BASELINE,VERIFY9)
    with redirect_stdout(io.StringIO()):
        runpy.run_path(str(BASELINE))["main"]()
    index = json.loads(pinned(directory(4)/"manifest.json",R4))
    for key,h in index["sha256"].items():
        pinned(directory(4)/key,h)
    r9 = header(9)
    check(r9["distribution"]=="EXCLUDED" and r9["strict"]=="BLOCKED" and
          not r9["engine_input"] and not r9["rules_applied"] and
          r9["holds"]=={f"H0{i}":"UNRESOLVED" for i in range(1,7)},"CLEARANCE")
    return r9


def notes(stage):
    return {k:json.loads(pinned(stage.LOCAL/(k+".json"),p)) for k,p in stage.PINS.items()}


def pages():
    path = ROOT/"harness/p0/2026-12-14/page-index.csv"
    with path.open("rb") as f:
        check(file_digest(f,"sha256").hexdigest()==header(9)["page_index"],"PAGE_INDEX")
    with path.open(encoding="utf-8-sig",newline="") as f:
        return {r["source_id"]+":"+r["pdf_page"]:r["gray72_sha256"] for r in csv.DictReader(f)}


def evidence(index,refs):
    check(refs and len(set(refs))==len(refs) and all(p in index for p in refs),"PAGES")
    return {p:index[p] for p in refs}


def envelope(stage,base,**fields):
    return dict(format="private-review/1",stage=stage.NUM,parent=stage.PARENT,
                readings=stage.PINS.copy(),pins=base["pins"],page_index=base["page_index"],
                rights=base["rights"],source_lock=base["source_lock"],r9_values=base["post"],
                distribution="EXCLUDED",strict="BLOCKED",holds=base["holds"],
                engine_input=False,game_ready=False,new_approvals=0,new_applied=0,
                rules_applied=0,strict_approvals=0,**fields)


def csv_bytes(labels,rows):
    s = io.StringIO(newline="")
    writer = csv.writer(s,lineterminator="\n")
    writer.writerow(labels)
    for row in rows:
        writer.writerow(["'"+v if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@"))
                         else v for v in row])
    return s.getvalue().encode("utf-8-sig")


def chunks(rows,encode):
    block = bytearray()
    for r in rows:
        line = encode(r)+b"\n"
        check(len(line)<=65536,"LINE")
        if len(block)+len(line)>65536:
            yield bytes(block)
            block.clear()
        block.extend(line)
    if block:
        yield bytes(block)


def encode(stage,doc):
    check(digest(doc)==stage.CONTENT,"CONTENT")
    head = {k:v for k,v in doc.items() if k not in stage.TABLES}
    frames = {"review.json":canonical(head)+b"\n",**stage.views(doc)}
    for key in stage.TABLES:
        for i,part in enumerate(chunks(doc[key],canonical),1):
            frames[f"{key}-{i:03}.jsonl"] = part
    files = [stage.BASE/name for name in ("cli.py","intake.py","DESIGN.md","tests/test_review.py")]
    files.append(Path(__file__).resolve())
    index = dict(parent=stage.PARENT,content=stage.CONTENT,format="private-archive/1",
                 rows={k:len(doc[k]) for k in stage.TABLES},
                 build={p.relative_to(ROOT).as_posix():sha(p.read_bytes()) for p in files},
                 sha256={name:sha(body) for name,body in frames.items()})
    frames["manifest.json"] = canonical(index)+b"\n"
    check(all(0<len(b)<=65536 for b in frames.values()) and
          sum(map(len,frames.values()))<12*1024*1024,"SIZE")
    return frames,sha(frames["manifest.json"])


def compare(stage,frames):
    safe(stage.DEST,stage.LOCAL)
    check({p.name for p in stage.DEST.iterdir()}==set(frames),"MEMBERS")
    for name,raw in frames.items():
        check(pinned(stage.DEST/name,sha(raw))==raw,"BYTES")


def seal(stage,doc,anchor):
    frames,h = encode(stage,doc)
    check(anchor==h,"ANCHOR")
    safe(stage.DEST,stage.LOCAL)
    stage.DEST.mkdir(exist_ok=False)
    pending = {("manifest.pending" if k=="manifest.json" else k):v for k,v in frames.items()}
    for name,body in pending.items():
        with (stage.DEST/name).open("xb") as out:
            out.write(body)
            out.flush()
            os.fsync(out.fileno())
    compare(stage,pending)
    (stage.DEST/"manifest.pending").rename(stage.DEST/"manifest.json")
    compare(stage,frames)
    return h


def verify(stage,doc,anchor):
    frames,h = encode(stage,doc)
    check(anchor==h,"ANCHOR")
    compare(stage,frames)
    return h


def main(stage):
    parser = argparse.ArgumentParser(allow_abbrev=False)
    cmd = parser.add_subparsers(dest="command",required=True)
    for name in ("test","audit","seal","verify","pages"):
        sub = cmd.add_parser(name,allow_abbrev=False)
        if name in ("seal","verify"):
            sub.add_argument("--anchor",required=True)
    args = parser.parse_args()
    if args.command=="test":
        suite = unittest.defaultTestLoader.discover(str(stage.BASE/"tests"))
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        return 0 if result.testsRun and result.wasSuccessful() else 1
    try:
        doc = stage.build()
        if args.command=="pages":
            print(json.dumps(render(stage,doc)))
            return 0
        if args.command=="audit":
            _,anchor = encode(stage,doc)
        else:
            if not re.fullmatch("[0-9a-f]{64}",args.anchor):
                return 2
            anchor = (seal if args.command=="seal" else verify)(stage,doc,args.anchor)
        print(json.dumps(dict(stage=stage.NUM,operation=args.command,anchor=anchor,content=stage.CONTENT,
                              parent=stage.PARENT,strict=doc["strict"],engine_input=False,
                              new_applied=0,new_approvals=0,**doc["summary"]),sort_keys=True))
        return 0
    except FileExistsError:
        print("BLOCKED DESTINATION_EXISTS",file=sys.stderr)
    except (ValueError,KeyError,ImportError,TypeError,IndexError,OSError):
        print("BLOCKED EVIDENCE_OR_ARCHIVE",file=sys.stderr)
    return 5


def render(stage,doc):
    import pymupdf as pdf
    check(digest(doc)==stage.CONTENT,"CONTENT")
    refs = stage.references(doc)
    source = (ROOT/"harness/p0/final-2026-12-14/source-lock.json").read_bytes()
    check(sha(source)==doc["source_lock"] and refs,"LOCK")
    index = pages()
    done = set()
    for row in json.loads(source)["sources"]:
        key = row["source_id"]
        path = ROOT/row["local_path"]
        safe(path,LOCAL)
        with path.open("rb") as f:
            check(file_digest(f,"sha256").hexdigest()==doc["pins"][key],"SOURCE")
        with pdf.open(path) as db:
            for ref in sorted(x for x in refs if x.startswith(key+":")):
                page = db[int(ref.split(":")[1])-1]
                pixels = page.get_pixmap(colorspace=pdf.csGRAY,alpha=False)
                check(sha(pixels.samples)==index[ref],"IMAGE")
                done.add(ref)
    check(done==refs,"MISSING")
    return dict(pages=len(done),sources=len({s.split(":")[0] for s in done}),
                index=digest(sorted(done)),renderer=pdf.__version__)
