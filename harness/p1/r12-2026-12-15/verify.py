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
NUM = 12
ANCHOR = "d0fb7907b74a6abcf42ba4b2c354273850534382a351fe3e1a820254688a025e"
PARENT = "107ded60bbea4d91410f2ffefb233c961333ce2834a5f27151f27adf12e8658e"
PRIOR = ROOT/"harness/p1/r11-2026-12-15/verify.py"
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
    require(pin(PRIOR)=="90b602e795f946cc97c82feb7b78769d7d8470ee2286e2da735edf36a6f5ed23")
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
    require(not notes)
    r2,r3,r4,r5,r6,r10,r11 = (LOCAL/f"p1-r{i}/review-{i:03}" for i in (2,3,4,5,6,10,11))
    p2,p3 = r2/"seams.jsonl",r3/"maps.json"
    require([pin(p2),pin(p3)]==doc["input_hashes"])
    rows = table(r11,"register")
    require(doc["register"]==rows and digest(rows)==doc["previous_register"])
    require(doc["fields"]==table(R9,"transcript") and doc["internal_edge"]==
            next(r for r in doc["fields"] if r["link"]=="MAP-D"))
    require(len(doc["proposals"])==44 and not any(
            r["approved"] or r["applied"] for r in doc["proposals"]))
    for n,folder in ((10,r10),(11,r11)):
        require([dict(r,stage=n) for r in table(folder,"candidates")]==
                [r for r in doc["proposals"] if r["stage"]==n])
    require(doc["proposals"][0]["id"]==digest(read(R9/"revision.json")["candidate"]))
    seams = unique(doc["seams"])
    require(len(seams)==240)
    layers = [[json.loads(line) for line in p2.read_bytes().splitlines()],
              read(p3)["groups"],table(r4,"edges"),table(r5,"edges"),table(r6,"borders")]
    for idx,items in enumerate(layers):
        require(len(items)==sum(r["last"]>=idx+2 for r in seams.values()))
        for item in items:
            if idx<2:
                item["id"]=item["seam"]+str(item["row"]).zfill(2)
            r = seams[item["id"]]
            require(r["history"][idx]==item and r["strict"]=="UNRESOLVED")
            require(not (r["movement"] or r["merge"] or r["placement"] or r["create_cell"]))
    require({k:v for r in seams.values() for k,v in r["probes"].items()}==read(p3)["probes"])
    subjects = unique(doc["subjects"])
    faces = unique(doc["faces"])
    oa = unique(doc["oa"])
    events = unique(doc["events"])
    for data,folder,name in ((subjects,r4,"subjects"),(faces,r4,"faces"),(oa,r4,"oa"),
                             (unique(doc["contexts"]),r5,"contexts")):
        source = unique(table(folder,name))
        require(source.keys()==data.keys())
        for k,r in source.items():
            require({field:data[k][field] for field in r}==r)
    for name,folder in (("relations",r6),("exceptions",r4),("mentions",r4),
                        ("members",r6),("scopes",r5)):
        require(unique(doc[name])==unique(table(folder,name)))
    original = unique(table(r4,"entries"))
    for row in table(r5,"entries"):
        k = row["id"]
        s = subjects[k]
        require(s["original_entry"]==original[k] and s["entry"]==row)
        require(k==oa[row["oa"]]["subject"]==faces[row["face"]]["subject"])
        if row["start"]:
            event = events[row["start"]]
            require(event["subject"]==k and event["at"]==row["at"])
    for r in table(R9,"roster"):
        require(oa[r["oa"]]["roster"]==r and events[r["event"]]["subject"]==r["table"])
    require(Counter(k for s in subjects.values() for k in s["face_ids"])==Counter(faces.keys()))
    require(Counter(k for s in subjects.values() for k in s["oa_ids"])==
            Counter(k for k,v in oa.items() if v["subject"]))
    old = unique(table(r4,"history"))
    new = unique(table(r5,"arrivals")+table(r5,"schedule"))
    require(len(events)==525 and events.keys()==new.keys())
    require(unique(doc["superseded"])=={k:old[k] for k in old.keys()-new.keys()})
    require(Counter(k for s in subjects.values() for k in s["event_ids"])==Counter(events.keys()))
    for k,r in events.items():
        require(r["prior"]==digest(old[k]) and {f:r[f] for f in new[k]}==new[k])
        require(k in subjects[r["subject"]]["event_ids"] and not r["applied"])
        require(all(events[p]["at"]<r["at"] for p in r.get("predecessors",[])))
        if r["kind"]=="return":
            require(r["requires_actual_withdrawal"] and r["predecessors"] and
                    all(events[t]["kind"]=="withdraw" for t in r["predecessors"]))
    require(Counter(x["kind"] for x in events.values())==doc["summary"]["kinds"])
    require(len(doc["page_hashes"])==159 and doc["summary"]["approved_passages"]==0)
    # The complete 152-row lineage is distinct from the later 120-row queue.
    ancestors = unique(table(r6,"decisions"))
    for folder in (R7,LOCAL/"p1-r8/review-008",R9,r10,r11):
        registry = unique(table(folder,"register"))
        require(registry.keys()==ancestors.keys() and len(registry)==152)
        for k,v in registry.items():
            require(v["prior"]==digest(ancestors[k]))
        ancestors = registry
    queue = unique(table(R7,"queue"))
    rulings = unique(doc["rulings"])
    require(rulings.keys()==ancestors.keys() and len(queue)==120)
    stages = {7:queue,8:unique(table(LOCAL/"p1-r8/review-008","decisions")),
              9:unique(table(R9,"decisions")),10:unique(table(r10,"decisions")),
              11:unique(table(r11,"decisions"))}
    for k,row in rulings.items():
        require(row["register_hash"]==digest(ancestors[k]) and not row["propagate"])
        require(row["versions"]==[dict(stage=n,sha256=digest(data[k]))
                                  for n,data in stages.items() if k in data])
    for n,key in ((5,"entities"),(6,"identities")):
        for r in table(r5 if n==5 else r6,key):
            require(subjects[r["subject"]]["entity_review" if n==5 else "identity"]==r)
    for link in table(r5,"links"):
        require(events[link["id"]]["group"]==link)


if __name__=="__main__":
    main()
