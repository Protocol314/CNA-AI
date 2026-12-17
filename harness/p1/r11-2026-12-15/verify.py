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
NUM = 11
ANCHOR = "107ded60bbea4d91410f2ffefb233c961333ce2834a5f27151f27adf12e8658e"
PARENT = "47acda7a037875918259bad595636d2e4b0fd0952786eebafb6c12c2c19039ee"
PRIOR = ROOT/"harness/p1/r10-2026-12-15/verify.py"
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
    require(pin(PRIOR)=="133b5c1b7e76280fb510ddf3de0b859deb0905346ee7b221ce52681373d382b9")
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
    ten = LOCAL/"p1-r10/review-010"
    prev = table(ten,"register")
    require(digest(prev)==doc["previous_register"])
    pending = {r["id"] for r in prev if r["status"]=="PENDING"}
    queue = unique(table(R7,"queue"))
    eight = unique(table(LOCAL/"p1-r8/review-008","decisions"))
    held = {k for k,q in queue.items() if q["verdict"].startswith("HOLD_")}
    require(len(held)==21 and len(pending)==15 and not held&pending)
    decisions = unique(doc["decisions"])
    require(decisions.keys()==held|pending)
    proposals = unique(doc["candidates"])
    prior_slots = {r["slot"] for r in table(R9,"transcript")}|set(unique(table(ten,"candidates")))
    require(len(proposals)==4 and len(prior_slots|set(proposals))==74)
    seen,slots = set(),set()
    for owner,group in notes.items():
        for k,status,reason,limit,refs,items in group:
            r = decisions[k]
            require(k not in seen and (k in pending)==(owner=="T"))
            seen.add(k)
            require([r["outcome"],r["finding"],r["limit"]]==[status,reason,limit])
            require(r["owner"]==owner and set(refs)==r["pages"].keys() and r["prior"]==digest(queue[k]))
            require(not r["applied"] and not r["approved"] and r["strict"]=="UNRESOLVED")
            if k in held:
                require(r["prior_review"]==digest(eight[k]) and status==eight[k]["ruling"])
            for page,label,before,after in items:
                slot = digest([page,label])
                t = proposals[slot]
                require(t["link"]==k and k in pending and slot in r["slots"] and page in refs)
                require(not t["applied"] and not t["approved"] and t["before"]==before and
                        t["proposed"]==after and t["page_hash"]==r["pages"][page])
                slots.add(slot)
    require(seen==decisions.keys() and slots==proposals.keys())
    rows = unique(doc["register"])
    for r in prev:
        k = r["id"]
        target = rows[k]
        require(target["prior"]==digest(r) and target["applied"]==r["applied"])
        require(target["status"]==(decisions[k]["outcome"] if k in decisions else r["status"]))
        require(target["status"]!="PENDING" and target["priority"]==r["priority"])
    needs = set()
    for edge in doc["links"]:
        k,t = edge["source"],edge["target"]
        require(k in seen and edge["reference"]==digest(rows[t]) and not edge["propagate"])
        if edge["required"]:
            needs.add((k,t))
            require(not edge["applied"])
    require(needs=={(k,t) for k in seen for t in queue[k]["depends_on"]})
    require(Counter(r["priority"] for r in rows.values() if r["priority"] and not r["applied"])==
            {1:32,2:64,3:15})


if __name__=="__main__":
    main()
