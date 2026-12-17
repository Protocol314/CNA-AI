"""P2-E private result archive and authenticated session entry."""
from collections import Counter
from pathlib import Path
import sys

import audit_e
import custody as store
from custody import check,digest
import gateway
import outcome
import readings_e
import runs_e

NUM = "P2-E"
BASE = Path(__file__).resolve().parent
LOCAL = readings_e.LOCAL
DEST = LOCAL/"review-001"
PINS = readings_e.PINS
PARENT = gateway.PARENT
CONTENT = "a77d91b6d63ef937056d6c0752a3e70148366c5b1fe749638a66b94cdea4fbed"
TABLES = ("coverage","issues","setups","samples","events")
GROUPS = (
    ("handoff","gateway","5.2 11.0 13.28 14.0 15.0","test_only_unfinished_battles_can_start"),
    ("fire","armored","14.11 14.12 14.21 14.22 14.23 14.24 14.25 14.26 14.35 14.41 14.42 14.43",
     "test_every_ordered_pair_shift_and_saturation test_source_example_and_conflicts test_explicit_declines_no_roll_and_no_invented_transfer"),
    ("exchange","armored","14.44 14.45 14.46 14.6",
     "test_exchange_is_simultaneous test_asymmetric_pool_and_losses_split_between_roles"),
    ("differential","clash","11.32 11.33 11.34 11.35 15.16 15.21 15.22 15.23 15.24 15.25 15.26 15.27 15.28 15.51 15.52 15.53 15.54 15.55 15.61 15.62 15.63 15.64",
     "test_morale_size_and_cp_snapshot test_no_guessing_above_table_or_missing_size"),
    ("result","clash","15.71 15.72 15.73 15.74 15.75 15.76 15.77 15.78 15.79",
     "test_joint_readings_and_gap_counts test_engagement_reciprocal_and_overrun_rounds_up"),
    ("loss","damage","15.81 15.82 15.83 15.84 15.85 15.86 15.87 15.88 15.89",
     "test_captured_not_removed_twice test_refusal_cost_and_owner_allocation"),
    ("withdraw","damage","15.29 17.21 17.22 17.23 17.24 17.25 17.26 17.27 17.4",
     "test_mandatory_withdrawal_has_no_virtual_dead test_refusal_cost_and_owner_allocation"),
    ("accounts","damage","6.14 6.21 6.22 6.24 6.27 9.26 9.28 11.21 11.22 11.23 11.24 11.25 11.26 11.27",
     "test_morale_size_and_cp_snapshot test_pending_cost_and_gap_never_commit"),
    ("commands","outcome","3.1 5.2 14.23 15.81",
     "test_choice_surface_and_no_early_loss_leak test_rejection_atomicity_and_duplicate test_stream_rejection_and_index"),
    ("audit","audit_e","3.1 14.43 15.79 15.86",
     "test_reverse_and_alternate_choices test_rehashed_journal_tampering test_every_sample_replays"),
)
LIMITS = (
    ("TARGET","15.21","Multiple hexes, other active side, probes and renewed battles"),
    ("EXAMPLE","14.43","Printed illustration disagrees with shared table"),
    ("TRANSFER","14.23","Nonzero reassignment and mixed protection"),
    ("COMPOSITION","15.26","Historical maxima, mixed ratings, headquarters and modifiers"),
    ("SCALE","15.77","Shifts outside represented columns"),
    ("GAP","15.79","Missing defender interval"),
    ("CAPTURE","15.73","Prisoner example conflict and subsequent logistics"),
    ("MOVEMENT","17.21","Other routes, motor, stacking conflicts and surrender"),
    ("COST","11.21","Incoming ordinary barrage alone"),
    ("FOLLOW","17.4","Advance, renewed engagement and downstream effects"),
    ("SEAT","15.22","Process isolation and campaign visibility"),
)


def coverage(archive):
    catalog = store.unique(archive["rules"],"case")
    groups = []
    for name,module,keys,tests in GROUPS:
        rows = [catalog[k] for k in keys.split()]
        groups.append(dict(id=name,module=module+".py",rule_ids=[r["rule_id"] for r in rows],
                           source_rows={r["rule_id"]:digest(r) for r in rows},
                           links=sorted({l for r in rows for l in r["links"]}),
                           test_ids=tests.split(),status="DEV_PARTIAL",strict="BLOCKED"))
    issues = [dict(id=k,case=c,rule_id=catalog[c]["rule_id"],scope=text,status="UNRESOLVED")
              for k,c,text in LIMITS]
    return groups,issues


def references(doc):
    return set(doc["evidence"])


def assemble(pack):
    archive,b = pack.archive,pack.second
    groups,issues = coverage(archive)
    ids = {i for g in groups for i in g["rule_ids"]}
    refs = set(pack.anti["refs"]+pack.close["refs"]+b["refs"]+b["morale_refs"]+b["overrun"]["refs"])
    refs.add("land-rules:26")  # prisoner illustration, ADR P2-E-02
    refs.update("land-rules:"+str(r["page"]) for r in archive["rules"] if r["rule_id"] in ids)
    pages = store.evidence(store.pages(),sorted(refs))
    samples,setups,events = [],[],[]
    for name in runs_e.NAMES:
        s = runs_e.run(pack,name)
        raw,trace,state = s.raw(),s.events,s.state
        independent = audit_e.verify(raw,trace,b)
        tip = outcome.replay(pack,raw,trace)
        check(independent==tip==s.tip and state["hold"],"TIP")
        samples.append(dict(id=name,parent=raw["parent"],parent_tip=raw["parent_tip"],
                            setup_hash=digest(raw),events=len(trace),edges=sum(bool(e["choice"]) for e in trace),
                            version=s.version,stop=state["hold"],node=state["cursor"]["node"],
                            settled=state["settled"],tip=s.tip,replay_tip=tip,audit_tip=independent,
                            last_state=trace[-1]["after"],draws=state["index"]))
        setups.append(raw)
        events.extend(trace)
    check({x["id"] for x in samples}==pack.starts.keys(),"POPULATION")
    files = sorted([*BASE.glob("*.py"),*(BASE/"tests").glob("test_*.py")])
    source = {p.relative_to(BASE).as_posix():store.sha(p.read_bytes()) for p in files
              if p.name not in ("intake.py","cli.py","test_review.py")}
    rolls = [r for e in events for r in e["rolls"]]
    summary = dict(profile=gateway.PROFILE,graph_hash=pack.graph.hash,inherited=len(gateway.HANDOFF),
                   synthetic=len(gateway.SYNTHETIC),comparisons=pack.comparisons,
                   samples=len(samples),events=len(events),edges=sum(s["edges"] for s in samples),
                   actions=dict(Counter(e["action"] for e in events)),
                   stops=dict(Counter(s["stop"] for s in samples)),
                   completed=sum(s["settled"] for s in samples),
                   blocked_samples=sum(not s["settled"] for s in samples),
                   rolls=len(rolls),raw_draws=sum(s["draws"] for s in samples),
                   groups=len(groups),references=len(pages),rule_ids=len(ids),limitations=len(issues),
                   holds_unresolved=len(archive["holds"]),prior_d_limits=12,ledger="PASS",replay="PASS",
                   land_rules="PARTIAL",victory="NOT_RUN",full="BLOCKED")
    return dict(format="land-result/1",stage=NUM,parent=PARENT,readings=PINS.copy(),
                source_lock=archive["source_lock"],page_index=archive["page_index"],pins=archive["pins"],
                evidence=pages,rights=archive["rights"],distribution="EXCLUDED",additional_build=source,
                profile=gateway.PROFILE,strict="BLOCKED",holds=archive["holds"],rules_applied=0,
                engine_input=False,game_ready=False,new_approvals=0,new_applied=0,summary=summary,
                coverage=groups,issues=issues,setups=setups,samples=samples,events=events)


def build():
    return assemble(gateway.load())


def open_session(anchor,name):
    pack = gateway.load()
    store.verify(sys.modules[__name__],assemble(pack),anchor)
    return outcome.Session(pack,name)


def views(doc):
    rows = [(s["id"],s["parent"],s["events"],s["edges"],s["draws"],s["stop"],s["tip"])
            for s in doc["samples"]]
    return {"summary.csv":store.csv_bytes(("id","parent","events","edges","raw_draws","stop","tip"),rows)}
