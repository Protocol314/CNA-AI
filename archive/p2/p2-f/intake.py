"""P2-F authenticated local evidence. Keep private command bodies out of public reports."""
from collections import Counter
from pathlib import Path
import sys

import again_f
import audit_f
import audit_tail
import chain_f
import custody as store
from custody import check,digest
import cycle_f
import run_f

NUM = "P2-F"
BASE = Path(__file__).resolve().parent
LOCAL = chain_f.LOCAL
DEST = LOCAL/"review-001"
PINS = chain_f.PINS
PARENT = chain_f.PARENT
CONTENT = "f644f14ce22a3c767c828282579947a13fb10c08e3755da57a6b210ae41f3849"
TABLES = ("coverage","issues","prefix","lineage","setups","samples","events","finishes")
GROUPS = (
    ("lineage","chain_f","5.2 6.14 11.0 13.28 15.29 15.81 15.82",
     "test_replayed_prefix_population test_lineage_and_holds test_status_and_casualties_restored test_early_departure_is_not_an_award"),
    ("advance","pursuit","8.11 8.13 8.14 8.15 8.16 8.17 8.21 8.23 8.31 9.31 10.21 10.22 10.23 10.24 10.26",
     "test_advancing_is_an_optional_paid_step test_zoc_exception_pays_contact_and_stops test_shared_origin_not_vacated_and_expired_privilege test_paid_advance_recomputes_pressure"),
    ("contact","pursuit","8.24 8.61 8.62 8.63 8.64 8.65 8.66 8.67 8.68 15.81 15.93",
     "test_contact_without_projection_once_and_through_movement test_engaged_overrides_contact_and_forgets_only_departing_pair test_separate_engagement_and_participation"),
    ("renew","renew","8.21 8.22 8.25 10.11 10.14 10.15 10.31 10.32 15.21 15.22 15.23 15.24 15.25",
     "test_stationary_mandatory_and_elective_repeat test_last_opponent_must_leave_before_link_clears test_no_reuse_across_optional_targets"),
    ("cycle","cycle_f","5.2 8.2 8.22 8.23 8.25 18.13 18.21 18.25 18.26",
     "test_no_immediate_advance_or_reserve_injection test_full_chain_and_reverse_choices"),
    ("wear","cycle_f","21.24 21.25 21.26 21.27 21.31 21.33 21.34 21.35 21.41",
     "test_motor_route_and_breakdown_carry test_wear_stream_keeps_prior_band_and_index"),
    ("assault","again_f","6.21 6.22 6.24 11.21 11.27 15.23 15.25 15.26 15.28 15.61 15.62 15.71 15.73 15.77 15.79 15.82 15.83 15.85 15.87",
     "test_full_chain_and_reverse_choices test_rehash_falsified_settlement"),
    ("morale","again_f","6.22 15.61 17.21 17.22 17.23 17.24 17.27 17.4",
     "test_morale_transposition test_missing_or_uncovered_morale_never_defaults"),
    ("isolation","cycle_f","5.2 8.22 8.25",
     "test_only_bound_actor_receives_choices_and_no_double_submit test_malformed_movement_does_not_consume_randomness"),
    ("audit","audit_f","3.1 5.2 8.23 10.24 21.24",
     "test_every_script_replays test_rehash_falsified_transitions test_truncation_reordering_and_genesis"),
    ("settlement","audit_tail","6.14 8.25 11.21 15.81 15.85",
     "test_status_and_casualties_restored test_rehash_falsified_settlement"),
)
LIMITS = (
    ("SCOPE","8.22","Single active line, one extra cycle, four movement steps in the bounded runner"),
    ("RESERVE","18.13","No actual reserve unit in the certified starts"),
    ("MOVE","8.21","Mixed terrain, split formations and enemy motor reactions during repeat"),
    ("COST","11.21","Only unopposed pre-assault departure without barrage was recovered"),
    ("PROBE","15.94","Prior disclosure timing conflict"),
    ("RESULT","15.79","Missing defender interval"),
    ("MORALE","17.22","One missing ordered pair and untranscribed cohesion rows"),
    ("NEW","15.23","Additional attacks with retained engagement, gun-position choices and multiple objectives"),
    ("SUPPLY","8.25","Certified ammunition availability only, no logistics ledger or campaign players"),
    ("VISIBILITY","5.2","Same-process adapters with no enforced isolation"),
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
    archive = pack.archive
    groups,issues = coverage(archive)
    ids = {i for g in groups for i in g["rule_ids"]}
    refs = set(pack.wear["refs"]+pack.second["wear"]["refs"]+pack.second["result"]["morale_refs"]
               +pack.epack.close["refs"]+pack.dpack.rates["refs"])
    refs.update("land-rules:"+str(r["page"]) for r in archive["rules"] if r["rule_id"] in ids)
    pages = store.evidence(store.pages(),sorted(refs))
    samples,setups,events,finishes = [],[],[],[]
    for name in run_f.NAMES:
        s = run_f.run(pack,name)
        raw,trace,state = s.raw(),s.events,s.state
        independent = audit_f.verify(raw,trace,pack.second)
        tip = cycle_f.replay(pack,raw,trace)
        check(independent==tip==s.tip and state["hold"],"TIP")
        item = again_f.finish(pack,s)
        h = audit_tail.verify(raw,trace,item,pack.second)
        close = item["closing"]
        check(h==item["hash"] and close["cursor"]["node"]=="III.H","TERMINAL")
        rolls = item["outcome"]["rolls"] if item["outcome"] else []
        draws = state["wear_index"]-raw["initial"]["wear_index"]+sum(len(r["raw"]) for r in rolls)
        count = len(raw["bridge"])+len(item["tail"])+sum(bool(e["choice"]) for e in trace+item["assignment"])
        samples.append(dict(id=name,parent=raw["route"][-1][0],parent_tip=raw["parent_tip"],
                            setup_hash=digest(raw),events=len(trace),edges=count,
                            version=close["cursor"]["version"],stop=state["hold"],node=close["cursor"]["node"],
                            tip=tip,replay_tip=tip,audit_tip=independent,closing_tip=h,
                            last_state=digest(close),draws=draws,cycle=close["cursor"]["cycle"]))
        setups.append(raw)
        finishes.append(item)
        events.extend(trace)
    check(set(run_f.NAMES)==pack.starts.keys(),"POPULATION")
    files = sorted([*BASE.glob("*.py"),*(BASE/"tests").glob("test_*.py")])
    source = {p.relative_to(BASE).as_posix():store.sha(p.read_bytes()) for p in files
              if p.name not in ("intake.py","cli.py","test_review.py")}
    deferred = [x for x in pack.lineage.values() if not x["admitted"]]
    summary = dict(profile=chain_f.PROFILE,graph_hash=pack.graph.hash,
                   population=len(pack.lineage),prefixes=len(pack.prefix),
                   prefix_events=sum(x["events"] for x in pack.prefix),
                   prefix_draws=sum(x["draws"] for x in pack.prefix),
                   samples=len(samples),events=len(events),edges=sum(s["edges"] for s in samples),
                   actions=dict(Counter(e["action"] for e in events)),
                   stops=dict(Counter(s["stop"] for s in samples)),
                   previous_holds=dict(Counter(x["source_stop"] for x in deferred)),
                   recovered=sum(bool(x["bridge"]) for x in setups),
                   bridges=sum(len(x["bridge"]) for x in setups),
                   assignment_events=sum(len(x["assignment"]) for x in finishes),
                   tail_edges=sum(len(x["tail"]) for x in finishes),
                   second_combats=sum(x["outcome"] is not None for x in finishes),
                   advanced=sum(any(e["sample"]==s["id"] and e["action"]=="MOVE" and
                                e["args"][1] in s["initial"]["segment"]["advance"] for e in events)
                                for s in setups),
                   completed=len(finishes),blocked_samples=len(deferred),
                   raw_draws=sum(s["draws"] for s in samples),morale_pairs=360,morale_gaps=1,
                   groups=len(groups),references=len(pages),rule_ids=len(ids),limitations=len(issues),
                   holds_unresolved=len(archive["holds"]),prior_e_limits=11,ledger="PASS",replay="PASS",
                   land_rules="PARTIAL",victory="NOT_RUN",full="BLOCKED")
    return dict(format="land-follow/1",stage=NUM,parent=PARENT,readings=PINS.copy(),
                source_lock=archive["source_lock"],page_index=archive["page_index"],pins=archive["pins"],
                evidence=pages,rights=archive["rights"],distribution="EXCLUDED",additional_build=source,
                profile=chain_f.PROFILE,strict="BLOCKED",holds=archive["holds"],rules_applied=0,
                engine_input=False,game_ready=False,new_approvals=0,new_applied=0,summary=summary,
                prefix=pack.prefix,lineage=list(pack.lineage.values()),finishes=finishes,
                coverage=groups,issues=issues,setups=setups,samples=samples,events=events)


def build():
    return assemble(chain_f.load())


def open_session(anchor,name):
    pack = chain_f.load()
    store.verify(sys.modules[__name__],assemble(pack),anchor)
    return cycle_f.Session(pack,name)


def views(doc):
    rows = [(s["id"],s["parent"],s["events"],s["edges"],s["draws"],s["stop"],s["tip"])
            for s in doc["samples"]]
    return {"summary.csv":store.csv_bytes(("id","parent","events","edges","raw_draws","stop","tip"),rows)}
