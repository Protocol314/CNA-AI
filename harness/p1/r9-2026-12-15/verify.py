"""Stand-alone R9 replay from private files. Only the prior audit scripts are reused."""
import csv
from collections import Counter
from hashlib import file_digest, sha256
import json
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
LOCAL = ROOT/"reference_pack/.local"
R4 = LOCAL/"p1-r4/review-004"
R5 = LOCAL/"p1-r5/review-005"
R7 = LOCAL/"p1-r7/revision-007"
R8 = LOCAL/"p1-r8/review-008"
PACK = LOCAL/"p1-r9"
OUT = PACK/"revision-009"
ANCHOR = "2f04cf3ab8bf49bd18a8af4c3a4effc854ebcb87c64ab7c77f17ab52146406aa"


def require(condition):
    if not condition:
        raise ValueError("R9 verification mismatch")


def pin(path):
    require(path.is_relative_to(ROOT) and path.resolve()==path and path.is_file())
    with path.open("rb") as f:
        return file_digest(f,"sha256").hexdigest()


def digest(item):
    body = json.dumps(item,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
    return sha256(body).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def lines(path):
    return [json.loads(row) for row in path.read_bytes().splitlines()]


def rows(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))


def unique(records,size):
    keyed = {r["id"]:r for r in records}
    require(len(keyed)==len(records)==size)
    return keyed


def table(directory,key):
    return [r for f in sorted(directory.glob("*"+key+"-*.jsonl")) for r in lines(f)]


def archive():
    previous = HERE.parent/"r8-2026-12-14/verify.py"
    require(pin(previous)=="fd6b59cb1fd325a76d43c8d1bb64020dd25ff9b71f66f89a092ad2a04ac76a09")
    check8 = runpy.run_path(str(previous))
    check8["replay"]()
    require(pin(OUT/"manifest.json")==ANCHOR)
    manifest = read(OUT/"manifest.json")
    require(manifest["parent"]==check8["ANCHOR"])
    require(set(manifest["sha256"])|{"manifest.json"}=={p.name for p in OUT.iterdir()})
    for name,h in manifest["sha256"].items():
        require(pin(OUT/name)==h and 0<(OUT/name).stat().st_size<=65536)
    for name,h in manifest["build"].items():
        require(pin(ROOT/"p1-r9"/name)==h)
    doc = read(OUT/"revision.json")
    doc["values"] = read(OUT/"values.json")
    require(manifest["rows"]==dict(register=152,transcript=31,journal=12,decisions=11,roster=43))
    for name,n in manifest["rows"].items():
        doc[name] = table(OUT,name)
        require(len(doc[name])==n)
    prior = read(R8/"review.json")
    require(digest(doc)==manifest["content"] and doc["previous"]==manifest["parent"])
    require(doc["parent_content"]==read(R8/"manifest.json")["content"] and
            doc["r7"]==pin(R7/"manifest.json") and doc["preview"]==prior["preview"])
    for name in ("rights","pins","source_lock","page_index","distribution","strict","holds"):
        require(doc[name]==prior[name])
    require(not any(doc[k] for k in ("game_ready","engine_input","strict_approvals","rules_applied",
                                      "new_approvals")))
    return doc,manifest


def replay(doc):
    prior = table(R7,"transcript")
    require(prior==doc["transcript"][:19] and digest(table(R7,"journal"))==doc["r7_journal"])
    require(len({r["slot"] for r in doc["transcript"]})==31)
    baseline = read(R7/"values.json")
    allowed = table(R8,"approvals")
    auth = unique(table(R8,"decisions"),30)
    candidates = table(R7,"candidates")
    proof = read(R8/"review.json")["preview"]
    before = {c["id"]:c["before"] for c in candidates}
    require(len(before)==12 and not before.keys() & {r["slot"] for r in prior})
    require(digest(before)==proof["before"] and digest(allowed)==proof["batch"])
    state = baseline|before
    require(digest(state)==doc["pre"])
    changes = rows(OUT/"changes.csv")
    edits = {}
    for n,(a,c,r,op,view) in enumerate(zip(allowed,candidates,doc["transcript"][19:],
                                           doc["journal"],changes,strict=True),1):
        k = c["link"]
        slot = digest([c["page"],c["field"]])
        require(k==op["link"]==a["link"]==r["link"]==view["참조"])
        require(slot==op["slot"]==a["id"]==c["id"]==r["slot"] and slot not in edits)
        require(n==op["n"]==a["sequence"]==int(view["순번"]))
        require(auth[k]["approved"] and not auth[k]["pending"] and slot in auth[k]["fields"])
        require(a["authority"]=="PRIVATE_TRANSCRIPTION_ONLY" and a["approved"] and not a["applied"])
        require(op["approval"]==r["proof"]==digest(a) and op["decision"]==digest(auth[k]))
        require(all(op[key]==a[key]==r[key] for key in ("page","face","scope","guard")))
        require(r["target"]==op["field"]==c["field"]==view["위치"])
        require(op["restriction"]==a["restriction"]==view["제한"] and not op["propagate"]
                and not r["propagate"] and r["local_applied"] and not r["strict_approved"])
        require(state[slot]==c["before"]==op["before"]==r["before"]==view["이전"])
        require(digest(state)==op["pre"] and c["proposed"]==r["value"]==op["after"])
        value = c["proposed"]
        require(view["현재"]==("'" + value if value.lstrip().startswith(("=","-","+","@")) else value))
        state[slot] = edits[slot] = value
        require(digest(state)==op["post"])
    require(digest(edits)==proof["after"]==doc["delta"] and len(set(a["link"] for a in allowed))==9)
    require(state==doc["values"] and len(state)==26 and digest(state)==doc["post"])
    for op in reversed(doc["journal"]):
        require(digest(state)==op["post"])
        state[op["slot"]] = op["before"]
        require(digest(state)==op["pre"])
    require(state==baseline|before)


def roster(doc):
    require(pin(R4/"manifest.json")=="00267c6142378a57a337d9055f3806c7fcf11111e52a73fe9d26a48a6b024972")
    for name,h in read(R4/"manifest.json")["sha256"].items():
        require(pin(R4/name)==h)
    original = table(R4,"oa")
    events = table(R5,"arrivals")
    selected = read(R7/"revision.json")["bindings"]["OA-1"]
    require(selected==[r["oa"] for r in doc["roster"]])
    keyed = {r["id"]:r for r in original}
    subjects = {keyed[k]["subject"] for k in selected}
    require(len(subjects)==43 and sum(r["subject"] in subjects for r in original)==45)
    faces = {r["subject"]:r["id"] for r in table(R4,"faces") if r["subject"] in subjects}
    relevant = [e for e in events if e["subject"] in subjects|{keyed[k]["table"] for k in selected}]
    by_id = unique(relevant,5)
    require(Counter(r["kind"] for r in relevant)=={"attach":2,"initial":2,"arrive":1})
    for row in doc["roster"]:
        s = keyed[row["oa"]]
        e = by_id[row["event"]]
        require(s["subject"]==row["subject"] and faces[s["subject"]]==row["face"])
        require(s["table"]==row["table"]==e["subject"] and row["at"]==e["at"]==s["at"])
        require(e["kind"]==row["kind"] and not row["applied"])
        if s["alias"]:
            att = by_id[row["attachment"]]
            require(s["alias"]==keyed[row["original"]]["key"] and att["subject"]==s["subject"])
            require(att["row"]==e["row"] and "NOT_ARRIVAL" in att["flags"] and att["kind"]=="attach")
        else:
            require(row["original"]==row["oa"] and row["attachment"] is None)
    require(Counter(r["kind"] for r in doc["roster"])=={"initial":29,"arrive":14})


def rulings(doc):
    notes = {}
    require(set(doc["readers"])==set("LSOC"))
    for code,h in doc["readers"].items():
        path = PACK/(code+".json")
        require(pin(path)==h)
        notes[code] = read(path)
    prior = unique(table(R8,"register"),152)
    r7 = unique(table(R7,"register"),152)
    queue = unique(table(R7,"queue"),120)
    actual = unique(doc["register"],152)
    cases = unique(doc["decisions"],11)
    approved = {r["id"] for r in prior.values() if r["approved_next"]}
    deferred = {k for k,q in queue.items() if q["priority"]==1 and prior[k]["ruling"]=="RETAIN"}
    require(cases.keys()==deferred and not approved.intersection(deferred))
    matrix = unique(rows(HERE/"dispositions.csv"),152)
    require(prior.keys()==actual.keys()==matrix.keys()==r7.keys())
    for k,row in actual.items():
        old = prior[k]
        view = matrix[k]
        q = queue.get(k,{})
        require(view["r7"]==r7[k]["verdict"] and view["strict"]==row["strict"])
        require(view["depends_on"]==" ".join(q.get("depends_on",[])) and view["adr"]==(q.get("adr") or ""))
        require(int(view["evidence_pages"])==len(cases.get(k,{}).get("pages",{})))
        require(int(view["applied_private"])==int(row["local_applied"]))
        require(row["prior"]==digest(old) and row["previous"]==old["ruling"]==view["r8"])
        require(row["local_applied"]==(old["local_applied"] or k in approved))
        require(row["applied_r7"]==old["local_applied"]==bool(int(view["applied_r7"])))
        require(row["new_slots"]==[op["slot"] for op in doc["journal"] if op["link"]==k])
        require(row["strict"]=="UNRESOLVED" and not any(row[p] for p in
                ("approved_next","applies_to_rules","strict_approved")))
        require(view["r9"]==row["ruling"]==("APPLIED_PRIVATE" if k in approved else
                                           cases.get(k,{}).get("outcome","RETAIN")))
        require(int(view["added_fields"])==len(row["new_slots"]) and view["rules_applied"]=="0")
        require(view["rank"]==str(queue[k]["rank"] if k in queue else "") and
                view["priority"]==str(queue[k]["priority"] if k in queue else ""))
    index = ROOT/"harness/p0/2026-12-14/page-index.csv"
    require(pin(index)==doc["page_index"])
    pages = {r["source_id"]+":"+r["pdf_page"]:r["gray72_sha256"] for r in rows(index)}
    seen = set()
    for owner in "LSO":
        for k,tag,reason,limit,refs in notes[owner]:
            r = cases[k]
            q = queue[k]
            require(k not in seen and r["prior"]==digest(q) and r["rank"]==q["rank"])
            require((owner,tag,reason,limit)==(r["owner"],r["outcome"],r["finding"],r["limit"]))
            require(r["pages"]=={p:pages[p] for p in refs} and q["inspected"].items()<=r["pages"].items())
            require(not r["approved"] and not r["applied"] and r["strict"]=="UNRESOLVED")
            seen.add(k)
    require(seen==deferred)
    for r,view in zip(doc["decisions"],rows(OUT/"review.csv"),strict=True):
        require(r["id"]==view["참조"] and r["finding"]==view["근거"] and r["limit"]==view["남은 조건"])
    dep = doc["dependency"]
    prev = unique(table(R8,"decisions"),30)["SEP-068-1"]
    require(dep["prior"]==digest(prev) and dep["dependent"]==prev["id"])
    require(dep["pending"]==prev["depends_on"]==[dep["requires"]]==["SEP-067-1"])
    require(dep["evidence"]==digest(cases[dep["requires"]]) and not dep["ready"] and not dep["applied"])
    k,before,after,reason,refs = notes["C"]
    c = doc["candidate"]
    require(k==c["link"]=="SEP-103-1" and c["before"]==before!=after==c["proposed"])
    require(c["second"]==reason and refs==[c["target"],c["source"]])
    require(not c["approved"] and not c["applied"] and k not in {r["link"] for r in doc["transcript"]})
    require(Counter(r["outcome"] for r in cases.values())=={"SUPPORTED":7,"SPLIT":4})
    require(Counter(queue[k]["priority"] for k in queue if k not in cases and prior[k]["ruling"]=="RETAIN")
            =={2:64,3:15})


def reports(doc,manifest):
    summary = read(HERE/"result.json")
    require(summary["anchor"]==ANCHOR and summary["content"]==digest(doc))
    for k in ("pre","post","delta","previous","strict","holds","new_approvals","rules_applied"):
        require(summary[k]==doc[k])
    require(summary["applied_links"]==sum(r["local_applied"] for r in doc["register"])==22)
    require(summary["added_links"]==len({r["link"] for r in doc["journal"]})==9)
    require(summary["added_fields"]==12 and summary["applied_fields"]==26 and summary["preserved"]==5)
    require(summary["still_unapproved"]==111 and summary["outside_review"]=={"2":64,"3":15})
    require(summary["outcomes"]==Counter(r["outcome"] for r in doc["decisions"]))
    cohort = [r for r in doc["register"] if r["priority"] is not None]
    first = [r for r in cohort if r["priority"]==1]
    retained = [r for r in cohort if r["previous"]==r["ruling"]=="RETAIN"]
    first_status = Counter(r["previous"] if r["ruling"]=="RETAIN" else r["ruling"] for r in first)
    require(summary["first_priority"]==dict(total=len(first),applied=first_status["APPLIED_PRIVATE"],
            supported=first_status["SUPPORTED"],split=first_status["SPLIT"],hold=first_status["HOLD"]))
    require(summary["r7_unapproved_cohort"]==dict(total=len(cohort),applied=9,
            reviewed_unapproved=len(cohort)-9-len(retained),pending_review=len(retained)))
    sizes = [path.stat().st_size for path in OUT.iterdir()]
    require(summary["archive"]==dict(files=len(sizes),bytes=sum(sizes),largest=max(sizes)))
    require(summary["pages"]["pages"]==46 and summary["pages"]["status"]=="PASS")
    tests = lines(HERE/"tests.jsonl")
    require(len(tests)==len({t["test_id"] for t in tests})==summary["tests"]["passed"]==34)
    require(all(t["revision"]==ANCHOR and t["status"]==t["optimized"]=="PASS" for t in tests))
    log = lines(HERE/"checks.jsonl")
    checks = unique(log,len(log))
    require({r["id"] for r in log if r["exit"]!=r["expected"]}=={"first"})
    require(checks["first"]["exit"]==1 and checks["fixed"]["exit"]==0)
    regression = {r["id"]:r["ran"] for r in log if r["id"].startswith("reg-")}
    require(regression=={"reg-p1-synthetic":45,"reg-ap":14,"reg-p1-source":48,"reg-p1-r2":52,
                         "reg-p1-r3":45,"reg-p1-r4":40,"reg-p1-r5":46,"reg-p1-r6":48,
                         "reg-p1-r7":24,"reg-p1-r8":30})
    require(sum(regression.values())==summary["tests"]["regression"]==392)
    require(checks["test"]["ran"]==checks["optimized"]["ran"]==len(tests))
    require(all(checks[k]["exit"]==0 for k in ("parent","pages","audit","apply","verify")))
    require(checks["stale"]["exit"]==checks["repeat"]["exit"]==5)
    paths = {f"p1-r9/{p}" for p in (*manifest["build"],"README.md")}
    paths.update({"harness/context/phase-01-r9.md","harness/reviews/P1-QA-011.md"})
    paths.update(f"harness/p1/{HERE.name}/{p}" for p in ("checks.jsonl","tests.jsonl",
                 "result.json","dispositions.csv","verify.py","check_pages.py"))
    for line in (HERE/"checksums.sha256").read_text(encoding="ascii").splitlines():
        h,p = line.split("  ",1)
        require(p in paths and pin(ROOT/p)==h)
        paths.remove(p)
    require(not paths)


def main():
    doc,manifest = archive()
    replay(doc)
    roster(doc)
    rulings(doc)
    reports(doc,manifest)
    print("PASS R9 | 9 links, 12 private changes | cumulative 22 links, 26 fields | "
          "5 preserved | 11 reviewed | strict BLOCKED")


if __name__=="__main__":
    main()
