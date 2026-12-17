"""Read-only verification independent of the gate builder. Uses the standalone R1 replay."""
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
NUM = 13
ANCHOR = "731851d9cbe811ef309fc1098ea23060c1f0b6c9d6c5a6ebef1f09295f9d5f5a"
PARENT = "d0fb7907b74a6abcf42ba4b2c354273850534382a351fe3e1a820254688a025e"
PRIOR = ROOT/"harness/p1/r12-2026-12-15/verify.py"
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
    require(pin(PRIOR)=="7763983f3d9a2106aa707c63b48daf09e7128014d989d16b897c28e1d52f50df")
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
    paths.update({"p1-r13/source_replay.py","p1-r13/tests/test_source_replay.py"})
    paths.update(f"harness/p1/{HERE.name}/{n}" for n in ("holds.csv","validation.csv","regression.jsonl"))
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
    check_totals(doc)
    print(f"PASS R{NUM} | {len(doc['register'])} references | verified private stage | strict BLOCKED")


def replay(doc,notes):
    r12 = LOCAL/"p1-r12/review-012"
    p0 = ROOT/"harness/p0"
    ap = ROOT/"harness/p1/applicability-2026-12-14"
    ledger = p0/"decisions-2026-12-14"
    scope = read(ledger/"scope.json")
    rows = table(r12,"register")
    require(not notes and rows==doc["register"] and digest(rows)==doc["previous_register"])
    register = unique(rows)
    require(len(register)==152 and all(r["status"]!="PENDING" for r in rows))
    dispositions = unique(doc["dispositions"])
    require(dispositions.keys()==register.keys())
    for k,r in register.items():
        item = dispositions[k]
        require(item["sha256"]==digest(r) and item["status"]==r["status"])
        group = ("PRIVATE_APPLIED" if r["applied"] else
                 "UNAPPROVED" if r["priority"] else "OTHER_DISPOSITION")
        require(group==item["population"])
    require(Counter(x["population"] for x in dispositions.values())==
            {"PRIVATE_APPLIED":22,"OTHER_DISPOSITION":19,"UNAPPROVED":111})
    summary = doc["summary"]
    require(summary["p1_fixture_gate"]=="PASS" and summary["p1_source_data"]=="PARTIAL")
    require(summary["p2"]=="NOT_STARTED" and not summary["p2_execution_authorized"])
    require(all(summary[k]=="BLOCKED" for k in ("full_adjudicated","competitive","production_import")))
    require(summary["unresolved"]==6 and not summary["holds_released"])
    require(pin(ledger/"scope.json")=="5f6d65649337f607d7832333461e8c693e1bcec8cd74be58a316acd4da5cbb2d")
    require(pin(ledger/"adjudications.json")=="704e4a892b972edf73b0efa666162eae585a983470a908f34ebe448db7503195")
    require(pin(ap/"holds.json")=="c3388364139b375cbfa2027bc425c818f4808015d9d501f6067b4b94641e8359")
    criteria = unique(read(ap/"holds.json"))
    ads = unique(read(ledger/"adjudications.json")["decisions"])
    findings = unique(doc["findings"])
    old = unique(scope["holds"])
    require(len(findings)==6 and criteria.keys()==old.keys()==findings.keys()==doc["holds"].keys())
    with (p0/"2026-12-14/page-index.csv").open(encoding="utf-8-sig",newline="") as f:
        pages = {r["source_id"]+":"+r["pdf_page"]:r["gray72_sha256"] for r in csv.DictReader(f)}
    require(len(pages)==216 and len(set(pages.values()))==196)
    require(pages=={p:h for row in doc["sources"] for p,h in row["pages"].items()})
    require(doc["pins"]=={r["id"]:r["sha256"] for r in doc["sources"]})
    for k,r in findings.items():
        require(r["criteria_hash"]==digest(criteria[k]) and r["scope_hash"]==digest(old[k]))
        require(r["decision_ids"]==criteria[k]["decision_ids"] and set(r["decision_ids"])<=ads.keys())
        require(not r["released"] and r["strict"]==doc["holds"][k]=="UNRESOLVED" and r["remaining"])
        require(r["pages"]=={f"{s}:{i}":pages[f"{s}:{i}"] for s,nums in
                             criteria[k]["pdf"].items() for i in nums})
        require(r["release_test"]==criteria[k]["release_test"])
    counts = {k:f["observed"] for k,f in findings.items()}
    require(counts["H01"]["seams"]==len(table(r12,"seams"))==240)
    require(counts["H02"]["possible"]==sum(r["status"]=="POSSIBLE" for r in table(r12,"faces"))==4)
    require(counts["H02"]["conditional_returns"]==sum(r["kind"]=="return" and
            r["requires_actual_withdrawal"] for r in table(r12,"events"))==21)
    require(counts["H03"]["open_exceptions"]==sum(r["until"] is None for r in table(r12,"exceptions"))==2)
    require(counts["H04"]["distinct_images"]==196 and not counts["H04"]["scoring_authorized"])
    require(counts["H05"]["unapproved"]==111 and counts["H05"]["other"]==19)
    require(counts["H06"]["ruling"]==register["SEP-032-1"]["status"]=="SPLIT")
    require(len(unique(doc["inventory"]))==len(scope["inventory"])==21)
    require({r["id"]:r["prior"] for r in doc["inventory"]}==
            {r["inventory_id"]:digest(r) for r in scope["inventory"]})
    require(len(unique(doc["decisions"]))==len(ads)==20 and all(
            r["sha256"]==digest(ads[r["id"]]) and not r["approved"] for r in doc["decisions"]))
    replay_fixture(doc)


def replay_fixture(doc):
    import subprocess
    import sys
    standalone = ROOT/"p1-r13/source_replay.py"
    require(pin(standalone)==doc["replay_module"]=="e16ecce83c8a872aa340df5fc83040ccff00afc23cb0319d6b280e4a5ca69052")
    require(pin(ROOT/"p1-r13/tests/test_source_replay.py")=="f0a04e4a321e6fdfc0bdb238f116ccb155a5abed1d044aff6019584f4d2b1e00")
    independent = runpy.run_path(str(standalone))["verify"]()
    require(doc["independent"]==independent)
    for prefix in ("","opening_"):
        key = prefix+"prefix_hash"
        require(independent[key]==doc["prefixes"][key])
    probes = doc["prefixes"]["marker_checks"]
    require([r["marker"] for r in probes]==["ORIGINAL"]+["RENAMED"]*4+["REMOVED"])
    require(all(r["relationship_limit"]=="UNRESOLVED" for r in probes))
    synth = ROOT/"p1-synthetic"
    require(pin(synth/"evidence/checksums.sha256")==
            "27836a3ae1b03df118162d0db41397a3ac8459cf34f041a57d76fb59a11979b2")
    for line in (synth/"evidence/checksums.sha256").read_text(encoding="ascii").splitlines():
        h,path = line.split("  ",1)
        require(pin(synth/path)==h)
    proof = subprocess.run([sys.executable,"-I","-B","-X","utf8",str(synth/"src/cna_core/cli.py"),
                            "verify","p1-ad-001","--anchor",
                            "fbd4bc2e462d264b1e98369575642ae3c25fdc71730013ffba44f6bb548ecd66"],
                           cwd=ROOT,capture_output=True,timeout=120)
    require(proof.returncode==0 and json.loads(proof.stdout)==doc["synthetic"])
    require(doc["synthetic"]["full_hash"]==doc["synthetic"]["resumed_hash"]==
            doc["synthetic"]["engine_resume_hash"])
    require(doc["synthetic"]["full_tip"]==doc["synthetic"]["resumed_tip"])
    require(doc["staging"]["profile"]=="PRIVATE-STAGING" and doc["synthetic"]["profile"]=="DEV-SLICE")
    require(independent["observations"]==doc["staging"]["agreed"]==22)
    require(independent["schedule_events"]==7 and independent["opening_events"]==5)


def check_totals(doc):
    result = read(HERE/"result.json")
    require(result["integrity"]=="PASS" and result["status"]=="PARTIAL")
    require(result["pages"]["pages"]==216 and result["pages"]["sources"]==10 and
            result["pages"]["index"]==digest(sorted(p for s in doc["sources"] for p in s["pages"])))
    runs = unique([json.loads(line) for line in (HERE/"regression.jsonl").read_bytes().splitlines()])
    require(len(runs)==14 and all(row["exit"]==0 and row["tests"]>0 for row in runs.values()))
    require(sum(row["tests"] for row in runs.values())==result["prior_tests"]==469)
    require(result["total_tests"]==result["prior_tests"]+result["tests"])
    with (HERE/"holds.csv").open(encoding="utf-8-sig",newline="") as f:
        holds = unique(list(csv.DictReader(f)))
    require(holds.keys()==doc["holds"].keys())
    for r in doc["findings"]:
        require(holds[r["id"]]["strict"]==r["strict"] and
                holds[r["id"]]["decisions"].split()==r["decision_ids"] and
                holds[r["id"]]["criteria_hash"]==r["criteria_hash"])
    with (HERE/"validation.csv").open(encoding="utf-8-sig",newline="") as f:
        coverage = unique(list(csv.DictReader(f)))
    require(set(coverage)=={f"V{i:02}" for i in range(1,13)})
    require(all(row["full_strict"] in ("NOT_RUN","BLOCKED") for row in coverage.values()))
    require(all(row["expected"]==row["exit"] for row in
                (json.loads(s) for s in (HERE/"checks.jsonl").read_bytes().splitlines())))


if __name__=="__main__":
    main()
