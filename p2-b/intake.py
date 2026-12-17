"""Private development pack, anchored to the preceding phase graph."""
from dataclasses import asdict
from fractions import Fraction
import json
from pathlib import Path
import sys

import audit
import custody as store
from custody import check, digest
import engine
import evidence
import fixtures
import initiative
import phase
import points

BASE = Path(__file__).resolve().parent
NUM = "P2-B"
LOCAL = evidence.LOCAL
DEST = LOCAL/"review-001"
PARENT = evidence.PARENT
PINS = evidence.PINS
CONTENT = "a64d5ae3a304cf6da0536147d4073eed8e07c21a63a86b433c0e19224d3aafb8"
TABLES = ("coverage","issues","examples","setups","samples","events")

# A locator indicates a dependency, never certification of a whole case.
GROUPS = (
    ("balance","points","6.11 6.12 6.13 6.14 6.15 6.16 6.17 6.21 6.22 6.3",
     "test_immutable_os_balance_and_incremental_excess test_formation_minimum_uses_allowance_not_remaining"),
    ("cohesion","points","6.23 6.24 6.26 6.27 6.28 6.29",
     "test_collapse_crossing_does_not_clamp test_mixed_size_and_nested_ties test_vacating_is_an_event_not_a_stage_reset"),
    ("initiative","initiative","3.1 4.6 7.11 7.12 7.13 7.14 7.15 7.16 7.2",
     "test_opening_and_random test_conditions_and_date_boundaries test_real_ratings"),
    ("move","board","8.11 8.13 8.14 8.15 8.16 8.17 8.18 8.19 8.21 8.22 8.23 8.24",
     "test_cap test_zone_entry_stop_and_break test_repeat_is_segment_bound"),
    ("terrain","terrain","8.31 8.32 8.33 8.34 8.35 8.37 8.41 8.42 8.43 8.44 8.45 8.46 8.47",
     "test_base_and_additive_edge test_directed_cliff test_dev_track_only_and_no_rounding test_wadi_and_rain"),
    ("response","board","8.51 8.52 8.53 8.54 8.55 8.56 19.43 19.44",
     "test_prior_zoc_and_pinning test_reaction_is_exclusive test_confirmed_single_detachment"),
    ("contact","board","8.61 8.62 8.63 8.64 8.65 8.66 8.67 8.68",
     "test_engagement_and_advance test_zone_entry_stop_and_break"),
    ("rail","board","8.71 8.72 8.73 8.74 8.75 8.76 8.77 8.78",
     "test_rail test_rail_blocked_sections"),
    ("stack","board","9.14 9.25 9.31 9.32 9.33 9.34 9.4",
     "test_road_stack test_exhausted_cannot_overstack"),
    ("control","board","10.11 10.14 10.15 10.21 10.22 10.23 10.24 10.26 10.28 10.29 10.31",
     "test_reaction_never_enters_zone test_engagement_and_advance test_duty_blocks_combat"),
    ("stage","engine","5.1 5.2 6.14 6.16 21.23 21.24 21.25",
     "test_complete_replay test_semantic_audit test_budget_atomic"),
)

LIMITS = (
    ("DP","6.21","Fractional incremental overrun and disputed loss reference"),
    ("AVERAGE","6.27","Exact half between two integer representative values"),
    ("PARENT","8.56","Unknown post-detachment size, multi-level or multiple detachments and truck reassignment"),
    ("RESERVE","18.22","Unreleased reserve and initial movement exception"),
    ("MINE","8.37","Mine and engineer effects"),
    ("TRACK","8.46","D10 relative costs only in the isolated profile"),
    ("SALT","8.44","Road access where body and note differ"),
    ("RAIN","8.41","Rail bridge during rain and mixed rain coverage"),
    ("RAIL","8.73","Negative cohesion recovery conflict, later reaction and cargo handling"),
    ("TRANSIT","9.32","Multiple consecutive overcapacity transits and interrupted transit"),
    ("COMBAT","10.31","Mandatory combat, involuntary displacement and combat loss effects"),
    ("TRANSPORT","8.98","Convoys, off-map transport, reinforcements and real map eligibility"),
    ("BREAKDOWN","21.24","BP accrual only, no vehicle losses or readiness adjudication"),
)


def examples(rules):
    vectors = evidence.readings()["examples"]
    result = []

    def add(k,ok):
        check(ok,"SOURCE_EXAMPLE")
        result.append(dict(case=k,passed=True))

    for v in vectors["cost"]:
        a = points.Account(v["cpa"],v["start"])
        for step in v["steps"]:
            a = points.spend(a,Fraction(step),rules)
        add(v["case"],a.spent==v["spent"] and a.cohesion==v["cohesion"] and
            max(0,a.cpa-a.spent)==v["remaining"])
    v = vectors["aggregate"]
    add(v["case"],points.aggregate((1,n) for n in v["levels"])==v["outcome"])
    v = vectors["initiative"]
    winner,_,rng = initiative.roll(v["seed_sample"],0,v["gt_sample"],rules,leader=False,german=False)
    add(v["case"],winner==v["winner"] and [s["die"] for s in rng["scores"].values()]==v["rolls"]
        and [s["total"] for s in rng["scores"].values()]==v["totals"])
    for cpa,limit in vectors["limits"]:
        add("8.17",cpa*Fraction(rules["voluntary_factor"])==limit)
    return result


def coverage(parent):
    index = store.unique(parent["rules"],"case")
    rows = []
    for name,module,keys,tests in GROUPS:
        rules = [index[k] for k in keys.split()]
        rows.append(dict(id=name,module=module+".py",rule_ids=[r["rule_id"] for r in rules],
                         source_rows={r["rule_id"]:digest(r) for r in rules},test_ids=tests.split(),
                         links=sorted({k for r in rules for k in r["links"]}),
                         status="DEV_PARTIAL",strict="BLOCKED"))
    issues = [dict(id=k,case=case,status="UNRESOLVED",scope=note,rule_id=index[case]["rule_id"])
              for k,case,note in LIMITS]
    return rows,issues


def references(doc):
    return set(doc["evidence"])


def build():
    parent,rules = evidence.source()
    graph = phase.Graph(parent["nodes"],parent["edges"])
    check(graph.hash==parent["summary"]["graph_hash"],"PHASE")
    outline = json.loads(store.pinned(evidence.ARCHIVE.parent/"B.json",parent["readings"]["B"]))
    printed = [r[0] for r in outline["sequence"]]
    coverage_rows,issues = coverage(parent)
    samples,setups,events = [],[],[]
    for name in fixtures.NAMES:
        start = fixtures.data(name)
        raw = engine.plain(asdict(start))
        trace = fixtures.run(graph,rules,start)
        replay = engine.replay(graph,rules,start,trace)
        independent = audit.verify(raw,trace,rules,graph.hash,printed)
        tip = trace[-1]["hash"]
        check(tip==replay==independent,"TIP")
        samples.append(dict(id=name,gt=start.gt,setup_hash=digest(raw),events=len(trace),
                            moves=sum(e["action"]=="MOVE" for e in trace),
                            responses=sum(e["action"]=="REACT" for e in trace),
                            rail=sum(e["action"]=="RAIL" for e in trace),
                            stop=trace[-1]["target"],tip=tip,replay_tip=replay,audit_tip=independent))
        setups.append(raw)
        events.extend(trace)
    pages = store.evidence(store.pages(),evidence.page_refs())
    examples_ = examples(rules)
    files = sorted([*BASE.glob("*.py"),*(BASE/"tests").glob("test_*.py")])
    hashes = {p.relative_to(BASE).as_posix():store.sha(p.read_bytes()) for p in files
              if p.name not in ("intake.py","cli.py","test_review.py")}
    summary = dict(profile=engine.PROFILE,graph_hash=graph.hash,parameter_hash=digest(rules),
                   samples=len(samples),events=len(events),examples=len(examples_),
                   references=len(pages),groups=len(coverage_rows),limitations=len(issues),
                   rule_ids=len({k for r in coverage_rows for k in r["rule_ids"]}),
                   holds_unresolved=len(parent["holds"]),prior_issues=len(parent["issues"]),
                   moves=sum(s["moves"] for s in samples),reactions=sum(s["responses"] for s in samples),
                   rail=sum(s["rail"] for s in samples),closures=sum(e["closed"] for e in events),
                   detachments=sum(e["detachment"] is not None for e in events),
                   attempts=sum(e["rng"] is not None for e in events),
                   ties=sum(e["choice"]=="TIE" for e in events),
                   raw_draws=sum(len(e["rng"]["draws"]) for e in events if e["rng"]),
                   ledger="PASS",replay="PASS",land_rules="PARTIAL",victory="NOT_RUN",full="BLOCKED")
    return dict(format="land-movement/1",stage=NUM,parent=PARENT,readings=PINS.copy(),
                source_lock=parent["source_lock"],page_index=parent["page_index"],pins=parent["pins"],
                evidence=pages,rights=parent["rights"],distribution="EXCLUDED",additional_build=hashes,
                profile=engine.PROFILE,strict="BLOCKED",holds=parent["holds"],rules_applied=0,
                engine_input=False,game_ready=False,new_approvals=0,new_applied=0,summary=summary,
                printed=printed,parameters=rules,coverage=coverage_rows,issues=issues,
                examples=examples_,setups=setups,samples=samples,events=events)


def open_session(anchor,name):
    doc = build()
    store.verify(sys.modules[__name__],doc,anchor)
    parent,rules = evidence.source()
    graph = phase.Graph(parent["nodes"],parent["edges"])
    return engine.Session(graph,rules,fixtures.data(name))


def views(doc):
    rows = []
    for e in doc["events"]:
        if e["rng"] or e["costs"] or e["closed"] or e["action"]=="RAIL":
            rows.append((e["sample"],e["gt"],e["os"],e["version"],e["node"],e["actor"],
                         e["action"],e["choice"],e["args"].get("unit",""),
                         " / ".join(r["cp"] for r in e["costs"]),
                         " / ".join(r["bp"] for r in e["costs"]),
                         " / ".join(e["pending"]),e["hash"]))
    return {"ledger.csv":store.csv_bytes(("sample","gt","os","version","node","actor","action",
                    "branch","unit","step_cp","step_bp","pending","event_hash"),rows)}
