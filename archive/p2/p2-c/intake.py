"""Local P2-C review and authenticated session entry."""
from dataclasses import asdict
from fractions import Fraction
import json
from pathlib import Path
import sys

import crossing
import custody as store
from custody import check,digest
import engine
import evidence
import inputs
import referee
import scenarios
import wear

NUM = "P2-C"
BASE = Path(__file__).resolve().parent
LOCAL = inputs.LOCAL
DEST = LOCAL/"review-001"
PARENT = inputs.PARENT
PINS = inputs.PINS
CONTENT = "48b00d844db15c047a1dba77bdba28de469c6a389de974f3e321e48ea589f0f1"
TABLES = ("coverage","issues","examples","setups","samples","events")

GROUPS = (
    ("order","crossing","5.2 8.51 8.53 8.54 21.22 21.23 21.24 21.25 21.26 21.27",
     "test_stops_across_cycles_sides_and_stage test_control_changes_stop_order_before_reaction"),
    ("wear","wear","21.11 21.12 21.13 21.14 21.21 21.28 21.29 21.31 21.32 21.33 21.34 21.35 21.37 21.38",
     "test_every_ordered_pair test_source_examples test_shifts_combine_before_clamping"),
    ("placement","crossing","9.26 9.28 21.36 21.41 21.42 21.44 21.52 21.53",
     "test_placement_boundary test_exhausted_cannot_be_reused test_ambiguous_shell_rolls_back_full_batch"),
    ("duty","duty","8.53 10.11 10.14 10.15 10.21 10.26 10.31 10.32 11.0 12.44 15.23 15.24 15.25",
     "test_group_by_enemy_hex_and_preserve_origins test_waiver_and_prior_commitment test_postcheck_versus_prior_announcement"),
    ("fallback","alternatives","10.33 10.34 10.35 11.32 11.34 12.0 12.21 12.22",
     "test_hold_off_uses_trusted_strength test_mandatory_does_not_vanish"),
    ("withdraw","alternatives","6.21 6.22 8.61 8.62 8.64 10.36 15.82",
     "test_proven_inability_only test_no_exit_blocks_before_order"),
    ("replay","referee","3.1 5.2 21.31 21.34 10.31",
     "test_draw_order_rejections_and_stream test_replay_prefix_and_terminal test_independent_prefixes_and_rehashed_errors")
)
LIMITS = (
    ("SEQUENCE","5.2","Printed reference REF01 and conflicting dice summary. Sequential DEV reading only"),
    ("WEATHER","21.37","Rain road conversion and conflicting storm denominators"),
    ("ROUNDING","21.35","Printed percent and fractional gloss produce different integers"),
    ("STOCK","21.36","Combined groups, distribution, mixed or assigned transport and HQ exceptions"),
    ("SIZE","9.28","Reduced organizational class, partial readiness and formation recomputation"),
    ("ORIGIN","21.41","Ambiguous intervening cells and unsupported terrain"),
    ("MARKERS","21.43","Loads, occupancy conflict, capture, recovery and later effects"),
    ("SCOPE","10.31","Unconfirmed eligibility, reaction relocation, multi-target allocation and exceptional ground"),
    ("SUPPORT","10.34","Nonintegral strength, complex targets, supply and actual execution"),
    ("RETREAT","10.36","Other routes, motor movement, surrender and alternate losses"),
    ("PROBE","15.94","Disclosure timing TIME02 and differential not derived here"),
    ("COMBAT","11.0","Only a handoff. No combat result, cost settlement or victory"),
)


def printed(archive):
    path = evidence.ARCHIVE.parent/"B.json"
    sequence = json.loads(store.pinned(path,archive["readings"]["B"]))["sequence"]
    return [r[0] for r in sequence]


def coverage(parent):
    catalog = store.unique(parent["rules"],"case")
    rows = []
    for name,module,keys,tests in GROUPS:
        sources = [catalog[key] for key in keys.split()]
        rows.append(dict(id=name,module=module+".py",rule_ids=[r["rule_id"] for r in sources],
                         source_rows={r["rule_id"]:digest(r) for r in sources},
                         links=sorted({l for r in sources for l in r["links"]}),
                         test_ids=tests.split(),status="DEV_PARTIAL",strict="BLOCKED"))
    issues = [dict(id=i,case=c,rule_id=catalog[c]["rule_id"],scope=note,status="UNRESOLVED")
              for i,c,note in LIMITS]
    return rows,issues


def examples(a,b):
    out = []
    for x in b["examples"]:
        if "checks" in x:
            g = wear.Stock("sample","rated",x["bar"],1)
            actual = []
            for bp in x["bp"]:
                p = wear.plan(g,Fraction(bp),a)
                actual.append(bool(p.dice_count))
                g = wear.resolve(p,(1,1) if p.dice_count else (),a).stock
            check(actual==x["checks"],"COLUMN_EXAMPLE")
        else:
            g = wear.Stock("sample",x["kind"],x["bar"],x["ready"])
            p = wear.plan(g,Fraction(x["bp"]),a,weather=x["weather"])
            result = wear.resolve(p,tuple(x["dice"]),a)
            check(result.broken==x["loss"] and result.stock.ready+x["loss"]==g.ready,"LOSS_EXAMPLE")
        out.append(dict(case=x["case"],kind=x.get("kind","stops"),passed=True))
    return out


def references(doc):
    return set(doc["evidence"])


def build():
    config,archive = inputs.prior()
    a,b = inputs.readings()
    groups,issues = coverage(archive)
    sequence = printed(archive)
    tests = examples(a,b)
    samples,setups,events = [],[],[]
    check(set(scenarios.NAMES)==referee.END.keys(),"POPULATION")
    for name in scenarios.NAMES:
        case = scenarios.data(name)
        raw = engine.plain(asdict(case))
        trace,session = scenarios.run(config,case)
        tip = crossing.replay(config,case,trace)
        independent = referee.verify(raw,trace,config,b,sequence)
        check(tip==independent==session.tip,"TIP")
        samples.append(dict(id=name,setup_hash=digest(raw),gt=case.setup.gt,events=len(trace),
                            stop=session.state.hold or "VI",node=trace[-1]["target"],tip=tip,
                            replay_tip=tip,audit_tip=independent,version=session.version,
                            last_state=session.state.digest(),draws=session.state.wear_index,
                            markers=len(session.state.markers),broken=sum(m.amount for m in session.state.markers)))
        setups.append(raw)
        events.extend(trace)
    refs = set(a["refs"]+b["refs"]+config.endpoints["refs"])
    refs.update("land-rules:"+str(r["page"]) for r in archive["rules"]
                if any(r["rule_id"] in g["rule_ids"] for g in groups))
    pages = store.evidence(store.pages(),sorted(refs))
    files = sorted([*BASE.glob("*.py"),*(BASE/"tests").glob("test_*.py")])
    hashes = {p.relative_to(BASE).as_posix():store.sha(p.read_bytes()) for p in files
              if p.name not in ("intake.py","cli.py","test_review.py")}
    stops = [r for e in events for r in e["checks"]]
    summary = dict(profile=crossing.PROFILE,graph_hash=config.graph.hash,examples=len(tests),
                   table_outcomes=inputs.reconcile(a,b),samples=len(samples),events=len(events),
                   turns=sum(s["stop"]=="VI" for s in samples),
                   handoffs=sum(s["stop"].endswith("HANDOFF") for s in samples),
                   blocked_samples=sum(s["stop"].startswith("UNRESOLVED") for s in samples),
                   actions={k:sum(e["action"]==k for e in events)
                            for k in ("MOVE","REACT","CHECK","PLACE","DECLARE","WITHDRAW")},
                   closures=sum(e["closed"] for e in events),stops=len(stops),
                   rolls=sum(bool(r["dice"]) for r in stops),
                   raw_draws=sum(s["draws"] for s in samples),broken=sum(s["broken"] for s in samples),
                   markers=sum(s["markers"] for s in samples),groups=len(groups),
                   references=len(pages),rule_ids=len({k for g in groups for k in g["rule_ids"]}),
                   limitations=len(issues),holds_unresolved=len(archive["holds"]),prior_b_limits=13,
                   ledger="PASS",replay="PASS",land_rules="PARTIAL",victory="NOT_RUN",full="BLOCKED")
    return dict(format="land-duty/1",stage=NUM,parent=PARENT,readings=PINS.copy(),
                source_lock=archive["source_lock"],page_index=archive["page_index"],pins=archive["pins"],
                evidence=pages,rights=archive["rights"],distribution="EXCLUDED",additional_build=hashes,
                profile=crossing.PROFILE,strict="BLOCKED",holds=archive["holds"],rules_applied=0,
                engine_input=False,game_ready=False,new_approvals=0,new_applied=0,summary=summary,
                printed=sequence,coverage=groups,issues=issues,examples=tests,
                setups=setups,samples=samples,events=events)


def open_session(anchor,name):
    doc = build()
    store.verify(sys.modules[__name__],doc,anchor)
    return crossing.Session(inputs.config(),scenarios.data(name))


def views(doc):
    rows = [(s["id"],s["gt"],s["events"],s["draws"],s["broken"],s["markers"],s["stop"],s["tip"])
            for s in doc["samples"]]
    return {"summary.csv":store.csv_bytes(("id","gt","events","raw_draws","broken","markers","stop","tip"),rows)}
