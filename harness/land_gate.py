"""BG. Review the bounded P2 evidence and keep the release gates distinct.

The public command verifies the current test set and sealed publication.
run() additionally needs the private archives through BF. Neither path
authorizes new play, changes the ledger or sends data to an external service.
"""
import argparse
from collections import Counter
import csv
from dataclasses import asdict
from hashlib import sha256
import io
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from harness import land_check
from land import engine, integration, operations, qualification, replay_audit, scenarios
from land.kernel import canonical, digest, integer, require


_TIP = "2ba195992007dbeb51d63629841c174ea5e4e3995b140fdb1de3b4a778f98e61"
_HOLDS = "3296c6e7d0c84c367de53d19ff8a29f805786a12a466433310e679afc5c8d53e"
_R13 = "f01c25a4ba1d3c903db6ed4aa584ae7058c758d19b73d814284cb74372c2b77d"
_PORTS = "4c68a42df26fd879a47903c2f9bc8d1e3f6182d58655b7a5113b3abaa9ba9cee"
_LOCAL = "fe068b60abb9bad7dc16049055a55abb31c413fe13c6fe9e6e89160e35dcf9cc"
_STEPS = tuple(land_check.code(i) for i in range(29))
_STATUS = dict(OS_COMPLETE=9,BLOCKED=1,CLOSED=10,RUNNING=2,SHORT_COMPLETE=11,TERMINAL=3)


def inputs():
    base = ROOT/"harness/p1/r13-2026-12-15"
    blobs = {k:(land_check.EVIDENCE/(k+".json")).read_bytes() for k in _STEPS}
    blobs.update(holds=(base/"holds.csv").read_bytes(),r13=(base/"result.json").read_bytes())
    return blobs


def _book(blobs):
    require(type(blobs) is dict and blobs.keys() == {*_STEPS,"holds","r13"} and
            all(type(b) is bytes for b in blobs.values()),"BG_EVIDENCE")
    pin,book,methods = None,{},set()
    for k in _STEPS:
        raw = blobs[k]
        row = json.loads(raw)
        require(type(row) is dict and row.get("stage") == "P2-"+k and
                row.get("previous") == pin and row.get("strict") == "BLOCKED" and
                row.get("scope") == "DEV-LAND","BG_CHAIN_"+k)
        extra = row.get("added_tests")
        require(type(extra) is list and extra and all(type(e) is str for e in extra)
                and len(set(extra)) == len(extra) and methods.isdisjoint(extra),"BG_SUITE")
        methods.update(extra)
        require(integer(row.get("passing"),1) and len(methods) == row["passing"],"BG_COUNT")
        book[k] = row
        pin = sha256(raw).hexdigest()
    require(pin == _TIP and len(methods) == 576,"BG_EXTERNAL_PIN")
    return book


def _open(blobs):
    require(sha256(blobs["holds"]).hexdigest() == _HOLDS and
            sha256(blobs["r13"]).hexdigest() == _R13,"BG_R13_PIN")
    holds = list(csv.DictReader(io.StringIO(blobs["holds"].decode("utf8"))))
    previous = json.loads(blobs["r13"])
    require(previous["p1_fixture_gate"] == "PASS" and previous["strict"] == "BLOCKED"
            and previous["unresolved"] == len(holds) == 6 and
            previous["holds_released"] == previous["strict_approvals"] == 0
            and all(h["strict"] == "UNRESOLVED" and h["release_gap"] for h in holds),"BG_HOLDS")
    return [h["id"] for h in holds]


def coverage(bf):
    """Separate the Land index from the abstract variant before aggregating."""
    sections = bf["sections"]
    require(type(sections) is dict and set(sections) == {str(i) for i in range(1,33)}
            and sections["32"] == {"NO_DIRECT_LINK":61},"BG_VARIANT")
    land = Counter()
    for n in range(1,32):
        line = sections[str(n)]
        require(type(line) is dict and line and all(integer(v,1) for v in line.values()),"BG_ROW")
        land.update(line)
    require(land == dict(DEV_REFERENCE=406,STRUCTURE_ONLY=20,NO_DIRECT_LINK=495)
            and land+Counter(sections["32"]) == bf["by_status"]
            and sum(land.values())+61 == bf["index"]["indexed"] == 982,"BG_LEDGER")
    require(bf["independent"] == sum(_STATUS.values()) and canonical(bf["status"]) == canonical(_STATUS)
            and bf["boundaries"] == 146 and bf["commands"] == 8327 and bf["draws"] == 2246
            and bf["legacy_suites"] == 44 and bf["p1"] == 501 and bf["p2"] == 1277
            and bf["trials"] == 32 and bf["accepted"] == 1483
            and bf["rejected"] == bf["accepted"]*4,"BG_POPULATION")
    return dict(land=dict(land),land_count=sum(land.values()),variant_only=sum(sections["32"].values()),
                sample_status=bf["status"],cases=bf["boundaries"])


def contracts():
    data = [asdict(p) | dict(systems=list(p.systems)) for p in integration.PORTS]
    require(digest(data) == _PORTS and integration.idle() == operations.EMPTY
            and all(p["status"] == "UNRESOLVED" and p["writer"] == "ENGINE" for p in data),
            "BG_CONTRACTS")
    families = {name:qualification.category(name) for name in engine.packages()}
    require(set(families) == replay_audit.DOMAINS and len(families) == 31,"BG_DOMAIN_SET")
    excluded = sorted(section for mode in scenarios.MODES for section in qualification.abstract(mode))
    require(excluded == [32,47,58] and not qualification.abstract("COMBINED"),"BG_EXCLUSION")
    return dict(classification=dict(Counter(families.values())),ports=len(data),contract_pin=_PORTS,
                idle=len(integration.idle()),excluded=excluded)


def evaluate(blobs):
    """Review one frozen development cohort. A changed cohort needs a new decision."""
    book = _book(blobs)
    holds = _open(blobs)
    ba,bb,bc,bd,be,bf = (book["B"+k]["local"] for k in "ABCDEF")
    source = coverage(bf)
    require(ba["linked"]+ba["unlinked"] == ba["candidates"] == 285 and ba["activated"] == 0
            and ba["sample"] == 4 and ba["unlinked"] == 23,"BG_OPENING")
    require(bb["readings"] == 2 and bb["cases"] == source["cases"]
            and bb["playable"] is False and len(holds) == 6,"BG_SCORE")
    require(bc["complete"]+bc["blocked"] == bc["linked"] == 10 and bc["blocked"] == 1
            and bd["stages"]*2 == bd["portions"] == 28 and bd["turns"] == 4,"BG_LINKED")
    require(be["short"] == be["unresolved_scores"] == 11 and be["variants"] == 6
            and be["long_turns"]*3 == be["long_stages"] == 333 and be["early"] == 2,"BG_LIMIT")
    validation = {f"V{i:02}":"PARTIAL" for i in range(1,13)}
    validation["V08"] = "NOT_RUN"
    return source | contracts() | dict(
        stages=len(book),prior_tests=book["BF"]["passing"],parent=_TIP,open_holds=holds,
        clocks=dict(normal=1,automatic=be["early"],short=be["short"]),
        unscored_short=be["unresolved_scores"],validation=validation,fixture="PASS",
        p2="PARTIAL",completion="BLOCKED",strict="BLOCKED",competitive="BLOCKED",
        verified_rules=0,official_runs=0,access="UNRESTRICTED",p3_started=False,p4_started=False,
        blockers=["INCOMPLETE_SETUP","NO_STRICT_APPROVAL","UNLINKED_RULES","UNRESOLVED_RETREAT",
                  "EMPTY_SUBSYSTEMS","SCORE_ASSUMPTIONS","SHORT_INVENTORY","COMBINED_ORDER"])


def exit_code(report, request):
    require(type(request) is str and request in ("fixture","p2","strict"),"BG_REQUEST")
    require(canonical(report) == canonical(evaluate(inputs())),"BG_DECISION")
    field = "completion" if request == "p2" else request
    return 0 if report[field] == "PASS" else 3


def sealed(local):
    """Bind the window totals and private replay commitment to this review."""
    require(digest(local) == _LOCAL,"BG_LOCAL_PIN")
    require(canonical(local["report"]) == canonical(evaluate(inputs())),"BG_PUBLICATION")
    return local


def run():
    from harness.land_windows import review
    raw = inputs()
    report = evaluate(raw)
    measures,rows = review(_book(raw))
    records = [dict(report=report,windows=measures)]+rows
    return sealed(dict(report=report,windows=measures,anchor=digest(records))),records


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    which = parser.add_mutually_exclusive_group()
    which.add_argument("--require-p2",dest="scope",action="store_const",const="p2")
    which.add_argument("--require-strict",dest="scope",action="store_const",const="strict")
    parser.set_defaults(scope="fixture")
    args = parser.parse_args(argv)
    land_check.verify()
    frozen = json.loads((land_check.EVIDENCE/"BG.json").read_bytes())
    require(frozen["previous"] == _TIP and frozen["stage"] == "P2-BG","BG_PUBLICATION")
    local = sealed(frozen["local"])
    print(json.dumps(local,sort_keys=True))
    return exit_code(local["report"],args.scope)


if __name__ == "__main__":
    sys.exit(main())
