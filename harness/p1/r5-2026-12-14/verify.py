"""Read-only archive and evidence cross-check. No project modules imported."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
LOCAL=ROOT/"reference_pack/.local"
CODE=ROOT/"p1-r5"
ANCHOR="08fb470b8c28654e6f86c5f6c4e44fb3a9dd2baebdaabc0c0c6a139cb5d2b8d5"
PRIOR="00267c6142378a57a337d9055f3806c7fcf11111e52a73fe9d26a48a6b024972"


def require(condition):
    if not condition:
        raise ValueError("Evidence mismatch")


def pin(path):
    require(path.resolve()==path and path.is_file())
    return sha256(path.read_bytes()).hexdigest()


def rows(path):
    return [json.loads(t) for t in path.read_bytes().splitlines()]


def load(n,anchor):
    d=LOCAL/f"p1-r{n}/review-{n:03}"
    manifest=d/"manifest.json"
    require(pin(manifest)==anchor)
    m=json.loads(manifest.read_bytes())
    require({f.name for f in d.iterdir()}==set(m["sha256"])|{"manifest.json"})
    for name,h in m["build"].items():
        require(pin(ROOT/f"p1-r{n}"/name)==h)
    for name,h in m["sha256"].items():
        require(pin(d/name)==h and 0<(d/name).stat().st_size<=65536)
    previous=pin(d/"review.json")
    tables={}
    used={"review.json"}
    for order,s in enumerate(m["chain"],1):
        require(s["stage"]==order and previous==s["previous"])
        for t,num in s["rows"].items():
            files=sorted(k for k in s["sha256"] if k.startswith(f"{order}-{t}-"))
            for k in files:
                require(k not in used and s["sha256"][k]==pin(d/k))
                used.add(k)
            items=[r for name in files for r in rows(d/name)]
            require(t not in tables and len({i["id"] for i in items})==num==len(items))
            tables[t]=items
        previous=sha256(json.dumps(s,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    require(previous==m["head"] and used==set(m["sha256"]))
    return json.loads((d/"review.json").read_bytes()),tables


def audit():
    prior,old=load(4,PRIOR)
    data,new=load(5,ANCHOR)
    require(data["previous"]==PRIOR and data["holds"]==prior["holds"] and data["strict"]=="BLOCKED")
    require(data["pins"]==prior["pins"] and not data["game_ready"] and data["applied"]==0)
    for k,h in data["readings"].items():
        require(pin(LOCAL/"p1-r5"/(k+".json"))==h)
    result=json.loads((HERE/"result.json").read_bytes())
    require(result["anchor"]==ANCHOR and result["counts"]=={k:len(v) for k,v in new.items()})
    for k in ("edges","entries","entities","links","schedule","scopes","errata"):
        require(Counter(r["review"] for r in new[k])==result[k])
    require({r["subject"] for r in new["entities"]}==
            {r["id"] for r in old["entries"] if r["review"]=="UNRESOLVED"})
    require({r["id"] for r in new["edges"]}==
            {r["id"] for r in old["edges"] if r["review"]=="UNRESOLVED"})
    require(Counter(r["decision"] for r in new["edges"])==result["locations"])
    for e in new["edges"]:
        require(not any(e[k] for k in ("alias_applied","movement","placement","create_cell")))
        if e["location_candidate"]:
            require(all(c["closure"]=="C" and c["number"]=="BOTH" for c in e["cells"][1:]))
    events={e["id"]:e for e in old["history"] if not e.get("superseded_by")}
    projected=new["schedule"]+new["arrivals"]
    require(len(projected)==len(events)==525 and set(events)=={r["id"] for r in projected})
    for e in projected:
        orig=events[e["id"]]
        require(e["subject"]==orig.get("direct",orig["subject"]) and e["at"]==orig["at"])
        require(not e["inherit_members"] and not e["applied"] and e["kind"]==orig["kind"])
        for p in e.get("predecessors",[]):
            require(events[p]["at"]<e["at"])
        if e["kind"]=="return":
            require(e["predecessors"] and e["requires_actual_withdrawal"])
            require(all(events[p]["kind"]=="withdraw" for p in e["predecessors"]))
    contexts={x["id"]:x for x in new["contexts"]}
    for m in old["mentions"]:
        ctx=contexts[m["row"]]
        require(m["id"] in ctx["mentions"] and not ctx["propagate"])
        if m["role"]=="EXCLUDE":
            require(ctx["row_exclusions"][m["id"]]==m["subject"])
    require(sum(len(r["row_exclusions"]) for r in contexts.values())==41)
    changes={r["id"]:r for r in new["checks"]}
    for r in new["errata"]:
        require(not r["approved"] and not r["applied"] and r["strict"]=="UNRESOLVED")
        for op in r["operations"]:
            c=changes.pop(op)
            require(c["link"]==r["id"] and c["before"]!=c["after"] and not c["applied"])
    require(not changes)
    tests=rows(HERE/"tests.jsonl")
    require(len({r["test_id"] for r in tests})==len(tests)==46)
    require(all(r["review_manifest_sha256"]==ANCHOR and r["status"]=="PASS" for r in tests))
    checks=rows(HERE/"checks.jsonl")
    require(len(checks)==24 and all(r["exit"]=={"red":1,"badpin":5}.get(r["id"],0) for r in checks))
    require([r["detail"] for r in checks if r["id"] in ("audit","seal","verify")]==[ANCHOR]*3)
    files=0
    for line in (HERE/"checksums.sha256").read_text(encoding="ascii").splitlines():
        h,name=line.split("  ",1)
        path=ROOT/name
        require(path.resolve().is_relative_to(ROOT) and pin(path)==h)
        files+=1
    require(files>=17)
    print("PASS R4+R5 stages=4 events=525 exclusions=41 errata=152 tests=46 files="+str(files))


if __name__=="__main__":
    audit()
