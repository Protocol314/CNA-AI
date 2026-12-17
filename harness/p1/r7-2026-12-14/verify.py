"""Independent, read-only R5/R6 to R7 replay. This program imports no project code."""
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
LOCAL = ROOT/"reference_pack/.local"
PRIVATE = LOCAL/"p1-r7"
OUT = PRIVATE/"revision-007"
R5 = "08fb470b8c28654e6f86c5f6c4e44fb3a9dd2baebdaabc0c0c6a139cb5d2b8d5"
R6 = "50e72fb7067c53d275fe996b8eae8c72097398b2cbd3e687e9ea0f5bc538431f"
R7 = "932b13a912a670ea0edf83184d4204443a3233eb9e876da7eb751ddb0dd28af4"


def require(condition):
    if not condition:
        raise ValueError("evidence mismatch")


def pin(path):
    require(path.is_relative_to(ROOT) and path.resolve()==path and path.is_file())
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def digest(value):
    encoded = json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(",",":"))
    return hashlib.sha256(encoded.encode()).hexdigest()


def manifest(folder,anchor,ver):
    path = folder/"manifest.json"
    require(pin(path)==anchor)
    index = load(path)
    require(set(index["sha256"])|{"manifest.json"}=={p.name for p in folder.iterdir()})
    for name,h in index["build"].items():
        require(pin(ROOT/f"p1-r{ver}"/name)==h)
    for name,h in index["sha256"].items():
        f = folder/name
        require(0<f.stat().st_size<=65536 and pin(f)==h)
    return index


def table(folder,name):
    return [json.loads(line) for p in sorted(folder.glob("*"+name+"-*.jsonl"))
            for line in p.read_bytes().splitlines()]


def unique(rows,count):
    indexed={r["id"]:r for r in rows}
    require(len(rows)==len(indexed)==count)
    return indexed


def replay():
    d5 = LOCAL/"p1-r5/review-005"
    d6 = LOCAL/"p1-r6/review-006"
    manifest(d5,R5,5)
    manifest(d6,R6,6)
    index = manifest(OUT,R7,7)
    require(index["parent"]==R6)
    header = load(OUT/"revision.json")
    require(header["previous"]==R6 and header["parent_preview"]==load(d6/"review.json")["preview"])
    require(header["strict"]=="BLOCKED" and not any(header[k] for k in
            ("game_ready","engine_input","rules_applied","strict_approvals")))
    require(header["holds"]=={f"H0{n}":"UNRESOLVED" for n in range(1,7)})
    require(header["distribution"]=="EXCLUDED")
    parent = ROOT/"harness/p0/final-2026-12-14/source-lock.json"
    require(header["source_lock"]==pin(parent))
    for row in load(parent)["sources"]:
        require(pin(ROOT/row["local_path"])==row["sha256"]==header["pins"][row["source_id"]])
    require(len(header["pins"])==10)
    for n,h in header["readers"].items():
        require(pin(PRIVATE/(n+".json"))==h)
    require(pin(PRIVATE/"targets.json")==header["targets"])
    require(pin(PRIVATE/"adjudicated.json")==header["adjudicated"])
    doc = {**header,"values":load(OUT/"values.json")}
    for k,n in index["rows"].items():
        doc[k] = table(OUT,k)
        require(len(doc[k])==n)
    require(index["content"]==digest(doc))

    decisions = unique(table(d6,"decisions"),152)
    plan = unique(table(d6,"plan"),19)
    checks = unique(table(d5,"checks"),19)
    current = unique(doc["transcript"],19)
    applied = unique(doc["journal"],14)
    reg = unique(doc["register"],152)
    queue = unique(doc["queue"],120)
    require(checks.keys()==plan.keys()==current.keys() and reg.keys()==decisions.keys())
    allowed = {f"SEP-{i:03}-1" for i in (28,42,44,45,52,55,56,62,63,71,74,75,77)}
    require(allowed=={k for k,d in decisions.items() if d["local_approved"]})
    require(allowed=={k for k,r in reg.items() if r["local_applied"]})
    ids = {k for k,p in plan.items() if p["link"] in allowed}
    require(ids==set(applied) and len({r["slot"] for r in plan.values()})==19)
    state = {plan[k]["slot"]:checks[k]["before"] for k in ids}
    require(digest(state)==header["parent_preview"]["before"])
    for number,row in enumerate(doc["journal"],1):
        k = row["id"]
        p = plan[k]
        require(row["n"]==number and p["approved"] and not p["applied"])
        require(all(row[f]==p[f] for f in ("id","slot","target","before","after","link",
                                          "proof","decision_hash","action")))
        require(row["proof"]==checks[k]["binding"] and
                row["decision_hash"]==digest(decisions[row["link"]]))
        require(row["pre"]==digest(state) and state[p["slot"]]==checks[k]["before"])
        state[p["slot"]] = checks[k]["after"]
        require(row["post"]==digest(state))
    require(state==doc["values"] and digest(state)==header["parent_preview"]["after"])
    for k,r in current.items():
        c = checks[k]
        require(r["before"]==c["before"] and r["link"]==c["link"] and not c["applied"])
        require(r["local_applied"] is (k in ids) and r["slot"]==plan[k]["slot"])
        require(r["value"]==c["after" if k in ids else "before"])
    require(set(queue)=={k for k,d in decisions.items() if d["disposition"]=="DEFER"})
    for k,r in reg.items():
        require(r["prior"]==digest(decisions[k]) and not r["strict_approved"] and
                r["strict"]=="UNRESOLVED" and not r["applies_to_rules"])
        for ref in r["related"]:
            require(k in reg[ref]["related"])
    order = [q["priority"] for q in doc["queue"]]
    require(order==sorted(order) and set(order)=={1,2,3})
    first = {k:(owner,kind,finding,todo,refs) for owner in "LAR"
             for k,kind,finding,todo,refs in load(PRIVATE/(owner+".json"))}
    second = {k:(text,pages) for owner in "BC"
              for k,text,pages in load(PRIVATE/(owner+".json"))}
    require(set(first)==set(queue) and len(second)==34)
    updates = {k:(kind,text,todo) for k,kind,text,todo in load(PRIVATE/"adjudicated.json")}
    require(set(updates)=={"ADD-11","OA-3","COUNTER-1","SEP-106-1"})
    for k,(kind,text,todo) in updates.items():
        first[k]=(first[k][0],kind,text,todo,first[k][4])
    with (OUT/"priorities.csv").open(encoding="utf-8-sig",newline="") as f:
        report = list(csv.DictReader(f))
    for rank,(r,row) in enumerate(zip(doc["queue"],report,strict=True),1):
        k = r["id"]
        require(r["rank"]==rank==int(row["순번"]) and k==row["참조"] and
                int(row["우선순위"])==r["priority"] and row["이번 적용"]=="0")
        require(r["reconciled"] is (k in updates) and r["finding"]==row["근거"] and r["next"]==row["다음 확인"])
        require(first[k]==(r["owner"],r["kind"],r["finding"],r["next"],r["primary"]))
        require(r["verdict"]==reg[k]["verdict"] and not r["applied"] and not r["local_approved"])
        require(all(r["inspected"][s+":"+str(n)]==h for s,n,h in decisions[k]["evidence"][:2]))
        if k in second:
            require(second[k][0]==r["comparison"]["finding"] and
                    set(second[k][1])==set(r["comparison"]["pages"]))
    proposals = unique(doc["candidates"],12)
    require(len({r["link"] for r in proposals.values()})==9)
    for r in proposals.values():
        require(queue[r["link"]]["verdict"]=="CONFIRM_TARGET" and not r["approved"]
                and not r["applied"] and r["proposed"]!=r["before"])
    with (HERE/"dispositions.csv").open(encoding="utf-8-sig",newline="") as f:
        matrix = unique(list(csv.DictReader(f)),152)
    require(matrix.keys()==reg.keys())
    for k,r in matrix.items():
        require(r["verdict"]==reg[k]["verdict"] and r["prior"]==decisions[k]["disposition"])
        require(r["priority"]==str(queue[k]["priority"] if k in queue else ""))
        require(r["rank"]==str(queue[k]["rank"] if k in queue else ""))
        require(int(r["local_changes"])==len(reg[k]["operations"]) and r["rules_applied"]=="0")
    stats = load(HERE/"result.json")
    require(pin(PRIVATE/"changes.md")==stats["view_sha256"])
    summary = (PRIVATE/"changes.md").read_text(encoding="utf-8").splitlines()
    for op in doc["journal"]:
        line, = [s for s in summary if s.startswith(f"| {op['n']} | {op['link']} |")]
        require(all("`"+op[k]+"`" in line for k in ("before","after","target")))
    require(stats["anchor"]==R7 and stats["applied_private"]==13 and stats["changed"]==14)
    require(stats["priority"]==Counter(map(str,order)) and
            stats["verdict"]==Counter(r["verdict"] for r in queue.values()))
    tests = [json.loads(s) for s in (HERE/"tests.jsonl").read_bytes().splitlines()]
    require(len(tests)==stats["tests"]["passed"]==len({t["test_id"] for t in tests})
            and all(t["status"]=="PASS" and t["revision"]==R7 for t in tests))
    checks = unique([json.loads(line) for line in (HERE/"checks.jsonl").read_bytes().splitlines()],19)
    require({k for k,r in checks.items() if r["exit"]!=r["expected"]}=={"first","stale-parent"})
    require(checks["stale-parent-explicit"]["exit"]==5)
    require({k:r["ran"] for k,r in checks.items() if k.startswith("reg-")}==
            {"reg-p1-synthetic":45,"reg-ap":14,"reg-p1-source":48,"reg-p1-r2":52,
             "reg-p1-r3":45,"reg-p1-r4":40,"reg-p1-r5":46,"reg-p1-r6":48})
    require(sum(r["ran"] for k,r in checks.items() if k.startswith("reg-"))==
            stats["tests"]["regression"]==338)
    for line in (HERE/"checksums.sha256").read_text(encoding="ascii").splitlines():
        h,name = line.split("  ",1)
        require(pin(ROOT/name)==h)
    print("PASS R5/R6/R7 | 10 sources | 13 links, 14 private changes, 5 unchanged | "
          "120 dispositions | 12 unapproved targets | strict BLOCKED")


if __name__=="__main__":
    replay()
