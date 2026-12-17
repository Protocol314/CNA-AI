"""Independent read-only replay. Never imports the stage implementation."""
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
LOCAL = ROOT/"reference_pack/.local"
R9 = LOCAL/"p1-r9/revision-009"
R7 = LOCAL/"p1-r7/revision-007"
NUM = 10
ANCHOR = "47acda7a037875918259bad595636d2e4b0fd0952786eebafb6c12c2c19039ee"
PARENT = "2f04cf3ab8bf49bd18a8af4c3a4effc854ebcb87c64ab7c77f17ab52146406aa"
PRIOR = ROOT/"harness/p1/r9-2026-12-15/verify.py"
OUT = LOCAL/f"p1-r{NUM}"/f"review-{NUM:03}"


def require(condition):
    if not condition:
        raise ValueError("evidence mismatch")


def pin(path):
    require(path.is_relative_to(ROOT) and path.resolve()==path and path.is_file())
    return sha256(path.read_bytes()).hexdigest()


def digest(obj):
    return sha256(json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def read(p):
    return json.loads(p.read_bytes())


def table(folder,key):
    return [json.loads(line) for f in sorted(folder.glob("*"+key+"-*.jsonl"))
            for line in f.read_bytes().splitlines()]


def unique(rows):
    r = {item["id"]:item for item in rows}
    require(len(rows)==len(r))
    return r


def source():
    require(pin(PRIOR)=="dca0410f9cfe6101f0d324621b8524087952a42d2832c82b939130163c9debca")
    runpy.run_path(str(PRIOR))["main"]()
    require(pin(OUT/"manifest.json")==ANCHOR)
    meta = read(OUT/"manifest.json")
    require(set(meta["sha256"])|{"manifest.json"}=={f.name for f in OUT.iterdir()})
    for name,h in meta["sha256"].items():
        require(pin(OUT/name)==h and 0<(OUT/name).stat().st_size<=65536)
    for name,h in meta["build"].items():
        require(pin(ROOT/name)==h)
    doc = read(OUT/"review.json")
    for name,count in meta["rows"].items():
        doc[name] = table(OUT,name)
        require(len(doc[name])==count)
    require(meta["parent"]==doc["parent"]==PARENT and digest(doc)==meta["content"])
    r9 = read(R9/"revision.json")
    require(doc["stage"]==NUM and doc["r9_values"]==r9["post"]==digest(read(R9/"values.json")))
    require(all(doc[k]==r9[k] for k in ("strict","holds","pins","source_lock","rights","distribution")))
    require(not any(doc[k] for k in ("engine_input","game_ready","rules_applied","new_approvals",
                                      "strict_approvals","new_applied")))
    notes = {}
    for k,h in doc["readings"].items():
        path = OUT.parent/(k+".json")
        require(pin(path)==h)
        notes[k] = read(path)
    return doc,notes,meta


def reports(doc,meta):
    result = read(HERE/"result.json")
    require(result["anchor"]==ANCHOR and result["content"]==meta["content"])
    require(doc["summary"].items()<=result.items() and result["new_applied"]==0)
    data = [json.loads(l) for l in (HERE/"checks.jsonl").read_bytes().splitlines()]
    checks = unique(data)
    require(all(checks[k]["exit"]==0 for k in ("test","audit","seal","verify","pages")))
    require(checks["test"]["tests"]==result["tests"]>0)
    paths = set(meta["build"])|{f"p1-r{NUM}/README.md",f"harness/reviews/P1-QA-{NUM+2:03}.md",
                               f"harness/context/phase-01-r{NUM}.md"}
    paths.update(f"harness/p1/{HERE.name}/{n}" for n in ("result.json","checks.jsonl",
                 "verify.py","dispositions.csv","tests.jsonl"))
    tests = [json.loads(s) for s in (HERE/"tests.jsonl").read_bytes().splitlines()]
    require(len(unique(tests))==result["tests"] and all(t["status"]=="PASS" for t in tests))
    for line in (HERE/"checksums.sha256").read_text(encoding="ascii").splitlines():
        h,name = line.split("  ",1)
        require(name in paths and pin(ROOT/name)==h)
        paths.remove(name)
    require(not paths)
    with (HERE/"dispositions.csv").open(encoding="utf-8-sig",newline="") as f:
        matrix = unique(list(csv.DictReader(f)))
    require(len(matrix)==len(doc["register"])==152)
    for row in doc["register"]:
        entry = matrix[row["id"]]
        require(entry["status"]==row["status"] and int(entry["applied"])==row["applied"]
                and entry["strict"]==row["strict"]=="UNRESOLVED")
    require(sum(r["applied"] for r in doc["register"])==22)


def main():
    doc,notes,meta = source()
    replay(doc,notes)
    reports(doc,meta)
    print(f"PASS R{NUM} | {len(doc['register'])} references | verified private stage | strict BLOCKED")


def replay(doc,notes):
    old = unique(table(R9,"register"))
    queue = unique(table(R7,"queue"))
    active = {k for k,q in queue.items() if q["priority"]==2 and q["verdict"]!="CONFIRM_TARGET"}
    decisions = unique(doc["decisions"])
    require(decisions.keys()==active and len(active)==64)
    c = unique(doc["candidates"])
    require(len(c)==39 and len({r["link"] for r in c.values()})==25)
    require(not c.keys() & {x["slot"] for x in table(R9,"transcript")})
    faces = {tuple(r["position"]):r for r in table(LOCAL/"p1-r4/review-004","faces") if "position" in r}
    seen,seen_fields = set(),set()
    for owner,group in notes.items():
        for k,status,reason,limit,refs,items in group:
            r = decisions[k]
            require(k not in seen and r["owner"]==owner and r["outcome"]==status)
            require(r["prior"]==digest(queue[k]) and set(refs)==r["pages"].keys())
            require(reason==r["finding"] and limit==r["limit"] and not r["approved"] and not r["applied"])
            seen.add(k)
            for page,field,before,after in items:
                key = digest([page,field])
                row = c[key]
                require(key not in seen_fields and key in r["slots"] and row["link"]==k)
                require(before==row["before"]!=row["proposed"]==after and row["page"] in refs)
                require(not row["approved"] and not row["applied"])
                seen_fields.add(key)
                if page.startswith("counters:"):
                    pos = (int(page.split(":")[1]),*map(int,field.split("/")[:2]))
                    require(faces[pos]["id"]==row["face"]["id"] and
                            faces[pos]["subject"]==row["face"]["subject"])
    require(seen==active and seen_fields==c.keys())
    reg = unique(doc["register"])
    require(reg.keys()==old.keys() and {k for k,r in reg.items() if r["reviewed"]}==active)
    for k,r in reg.items():
        require(r["prior"]==digest(old[k]) and r["applied"]==old[k]["local_applied"])
    require({k for k,r in reg.items() if r["status"]=="PENDING"}==
            {k for k,q in queue.items() if q["priority"]==3})
    require(Counter(r["outcome"] for r in decisions.values())=={"SPLIT":23,"SUPPORTED":41})


if __name__=="__main__":
    main()
