"""Audit R8 from the archived inputs. Does not import application modules."""
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
LOCAL = ROOT/"reference_pack/.local"
PACK = LOCAL/"p1-r8"
OUT = PACK/"review-008"
R7 = LOCAL/"p1-r7/revision-007"
ANCHOR = "040901de535f1b2c786c003dbf53861d7f786420761356defbd4d389770391ba"


def require(cond):
    if not cond:
        raise ValueError("review evidence mismatch")


def read(path):
    return json.loads(path.read_bytes())


def csv_rows(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))


def replay():
    path = HERE.parent/"r7-2026-12-14/verify.py"
    require(path.resolve()==path and sha256(path.read_bytes()).hexdigest()==
            "0f6755d73826aa2c8366ed87e8b72db75c15fda4fb23776589785b8c09204f77")
    previous = runpy.run_path(str(path))
    previous["replay"]()
    pin,digest,table,unique = (previous[k] for k in ("pin","digest","table","unique"))
    meta = previous["manifest"](OUT,ANCHOR,8)
    doc = read(OUT/"review.json")
    require(meta["rows"]==dict(decisions=30,approvals=12,register=152))
    for key,n in meta["rows"].items():
        doc[key] = table(OUT,key)
        unique(doc[key],n)
    require(digest(doc)==meta["content"])
    prior = read(R7/"revision.json")
    require(meta["parent"]==doc["previous"]==previous["R7"])
    require(doc["parent_content"]==read(R7/"manifest.json")["content"])
    require(doc["values_hash"]==digest(read(R7/"values.json")))
    require(doc["journal_hash"]==digest(table(R7,"journal")))
    require(all(doc[k]==prior[k] for k in ("source_lock","pins","page_index","rights","strict",
                                            "distribution","holds","game_ready","engine_input")))
    require(not any(doc[k] for k in ("strict_approvals","new_applied","rules_applied")))
    index = ROOT/"harness/p0/2026-12-14/page-index.csv"
    require(pin(index)==doc["page_index"])
    pages = {r["source_id"]+":"+r["pdf_page"]:r["gray72_sha256"] for r in csv_rows(index)}
    raw = {}
    for name,h in doc["sources"].items():
        path = PACK/(name+".json")
        require(pin(path)==h)
        raw[name] = read(path)
    require(set(raw)==set("XYNSR")|{"controls"})
    queue = unique(table(R7,"queue"),120)
    prior_reg = unique(table(R7,"register"),152)
    reg = unique(doc["register"],152)
    cases = unique(doc["decisions"],30)
    matrix = unique(csv_rows(HERE/"dispositions.csv"),152)
    require(reg.keys()==prior_reg.keys()==matrix.keys())
    held = {k for k,q in queue.items() if q["verdict"].startswith("HOLD_")}
    targets = {k for k,q in queue.items() if q["verdict"]=="CONFIRM_TARGET"}
    require(len(held)==21 and len(targets)==9 and cases.keys()==held|targets)
    require(Counter(queue[k]["verdict"] for k in held)=={"HOLD_DEPENDENCY":6,"HOLD_CONFLICT":15})
    require(Counter(queue[k]["priority"] for k in targets)=={1:5,2:4})
    require({k for k,x in reg.items() if x["approved_next"]}==targets)
    for k,r in reg.items():
        old = prior_reg[k]
        row = matrix[k]
        require(r["prior"]==digest(old) and r["previous"]==old["verdict"]==row["previous"])
        require(r["local_applied"]==old["local_applied"]==bool(int(row["applied_r7"])))
        require(not r["applies_to_rules"] and not r["strict_approved"] and
                r["strict"]==row["strict"]=="UNRESOLVED" and row["new_applied"]=="0")
        require(r["ruling"]==row["ruling"]==cases.get(k,{}).get("ruling","RETAIN"))
        require(row["approved_fields"]==str(len(cases.get(k,{}).get("fields",[]))))
        require(row["rank"]==str(queue[k]["rank"] if k in queue else ""))
        require(row["priority"]==str(queue[k]["priority"] if k in queue else ""))
    seen = set()
    for owner in "NSR":
        for k,tag,reason,limit,refs in raw[owner]:
            c = cases[k]
            require(k not in seen and c["owner"]==owner and tag==c["ruling"])
            require(not c["approved"] and not c["fields"] and c["finding"]==reason)
            require(c["limit"]==limit and c["pages"]=={p:pages[p] for p in refs})
            seen.add(k)
    require(seen==held and cases["SEP-068-1"]["pending"]==["SEP-067-1"])
    cited = set()
    for row,d in zip(csv_rows(OUT/"review.csv"),doc["decisions"],strict=True):
        k = d["id"]
        q = queue[k]
        require(q["rank"]==int(row["R7 순번"]) and k==row["참조"] and row["이번 적용"]=="0")
        require(q["verdict"]==d["previous"] and d["prior"]==digest(q) and
                d["approved"] is (k in targets) and not d["applied"] and d["strict"]=="UNRESOLVED")
        require(d["pending"]==d["depends_on"]==q["depends_on"] and d["related"]==q["related"])
        require(all(pages[n]==h for n,h in d["pages"].items()))
        cited.update(d["pages"])
    require(len(cited)==75)
    before,after = {},{}
    source = table(R7,"candidates")
    require(not targets.intersection(k for k,r in prior_reg.items() if r["local_applied"]))
    for n,(t,a,x,y) in enumerate(zip(source,doc["approvals"],raw["X"],raw["Y"],strict=True),1):
        k = t["link"]
        key = digest([t["page"],t["field"]])
        require(a["prior"]==digest(t) and key==a["id"] and key not in before)
        require((t|{"approved":True}).items()<=a.items() and not a["applied"])
        require(a["authority"]=="PRIVATE_TRANSCRIPTION_ONLY" and a["parent"]==previous["R7"])
        guard,limit,extras = raw["controls"]["guards"][k]
        require(a["guard"]==guard and a["restriction"]==cases[k]["limit"]==limit)
        require(a["sequence"]==x[0]==y[0]==n and a["before"]==x[1]==y[1])
        require(y[2]==a["proposed"] and x[2]==(y[2].lower() if n==1 else y[2]))
        require(a["exact"]==(x[2]==y[2]) and a["agreed"] and a["before"]!=a["proposed"])
        src,p,h = queue[k]["prior_pages"][0]
        require(x[4]==y[4]==[t["page"],f"{src}:{p}"])
        require(a["pages"]=={p:pages[p] for p in x[4]+extras})
        require(t["source_hash"]==h==pages[x[4][1]] and t["page_hash"]==pages[x[4][0]])
        require(cases[k]["fields"]==[s["id"] for s in source if s["link"]==k])
        before[key],after[key] = x[1],y[2]
    require(doc["preview"]==dict(before=digest(before),after=digest(after),persisted=False,
                                 batch=digest(doc["approvals"])))
    require(doc["bindings"]["observation"]["initial"]==prior["bindings"]["OA-3-origin"]["start"])
    detail = read(HERE/"result.json")
    require(detail["anchor"]==ANCHOR and detail["new_applied"]==0 and
            detail["rulings"]==Counter(cases[k]["ruling"] for k in held)==
            {"SUPPORTED":8,"SPLIT":10,"HOLD":3})
    require(detail["approved_fields"]==len(before)==12 and detail["approved_links"]==len(targets))
    require(detail["existing_links"]==sum(r["local_applied"] for r in reg.values())==13 and
            detail["existing_fields"]==len(table(R7,"journal"))==14)
    tests = [json.loads(line) for line in (HERE/"tests.jsonl").read_bytes().splitlines()]
    require(len(tests)==len({t["test_id"] for t in tests})==detail["tests"]["passed"]==30)
    require(all(t["revision"]==ANCHOR and t["status"]=="PASS" for t in tests))
    checks = [json.loads(line) for line in (HERE/"checks.jsonl").read_bytes().splitlines()]
    by_check = unique(checks,len(checks))
    require(all(r["exit"]==r["expected"] for r in checks))
    require({r["id"]:r["ran"] for r in checks if r["id"].startswith("reg-")}==
            {"reg-p1-synthetic":45,"reg-ap":14,"reg-p1-source":48,"reg-p1-r2":52,
             "reg-p1-r3":45,"reg-p1-r4":40,"reg-p1-r5":46,"reg-p1-r6":48,"reg-p1-r7":24})
    require(by_check["test"]["ran"]==by_check["optimized"]["ran"]==len(tests))
    require(by_check["seal"]["exit"]==by_check["verify"]["exit"]==0 and
            by_check["repeat"]["exit"]==by_check["stale"]["exit"]==5 and
            by_check["no-apply"]["exit"]==2 and by_check["pdf-pages-pinned"]["exit"]==0)
    require(sum(r["ran"] for r in checks if r["id"].startswith("reg-"))==
            detail["tests"]["regression"]==362)
    expected = {f"p1-r8/{name}" for name in (*meta["build"],"README.md")}
    expected.update({"harness/context/phase-01-r8.md","harness/reviews/P1-QA-010.md"})
    expected.update(f"harness/p1/{HERE.name}/{name}" for name in
                    ("checks.jsonl","tests.jsonl","dispositions.csv","verify.py","result.json","check_pages.py"))
    for line in (HERE/"checksums.sha256").read_text(encoding="ascii").splitlines():
        h,name = line.split("  ",1)
        require(name in expected and pin(ROOT/name)==h)
        expected.remove(name)
    require(not expected)
    print("PASS R8 | 21 reheard | 9 private approvals, 12 fields | 0 applied | strict BLOCKED")


if __name__=="__main__":
    replay()
