"""P2-D local reproducible review, with no campaign data export."""
from collections import Counter
from pathlib import Path
import runpy
import sys

import audit_d
import bridge
import combat
import custody as store
from custody import check,digest
import fixtures
import phase

NUM = "P2-D"
BASE = Path(__file__).resolve().parent
LOCAL = bridge.LOCAL
DEST = LOCAL/"review-001"
PINS = bridge.PINS
PARENT = bridge.PARENT
CONTENT = "6f073efa7c36471398c3414627305fb119f2dc94f57595a22ee1911ecc8a342c"
TABLES = ("coverage","issues","setups","samples","events","dockets")
GROUPS = (
    ("handoff","bridge","5.2 8.53 10.31 10.32 10.33 10.34 10.35 11.0",
     "test_authentic_start_only test_required_contact_and_support_cannot_disappear"),
    ("sequence","combat","5.2 11.0 12.0 13.0 14.0 15.0",
     "test_no_skip_or_stale_command test_receipts_have_single_writer_and_scoped_ids"),
    ("privacy","combat","11.0 12.23 12.24 15.22 15.94",
     "test_secret_submission_and_detached_snapshots test_wrong_owner_cannot_query_strength_or_class test_private_declaration_cannot_reject_a_defense"),
    ("candidates","offers","11.0 12.23 13.1 14.26 15.16",
     "test_bounded_seat_choices_reach_a_valid_handoff test_choice_examples_include_split_and_single_step"),
    ("position","allocation","11.11 12.11 12.12 12.13 12.14 12.15 12.16 12.18 14.13",
     "test_positions_cover_adjacent_guns_once_per_side test_sealed_stance_survives_retreat_without_reopening"),
    ("barrage","barrage","3.1 10.34 11.32 11.34 12.21 12.22 12.23 12.31 12.32 12.41 12.42 12.43 12.44 12.46 12.6",
     "test_individual_targets_and_simultaneous_opposing_choices test_independent_readings_and_mutations test_pin_is_simultaneous_and_prevents_retreat test_rng_order_rejection_and_cursor"),
    ("retreat","fallback","6.14 8.17 8.61 8.62 8.64 10.26 13.1 13.21 13.22 13.23 13.24 13.25 13.26 13.27 13.28",
     "test_contact_once test_non_adjacent_cap_includes_expensive_first_hex test_multiple_moves_are_atomic test_zoc_stops_and_cannot_cross"),
    ("shares","allocation","11.0 12.18 13.28 14.12 14.13 14.21 14.22 14.26 15.16 15.21 15.23 15.24",
     "test_one_ledger_per_counter_exact_positive_integers_no_double_use test_all_partitions_at_even_and_odd_strength test_close_targets_must_also_be_neighbors_of_each_other"),
    ("classification","combat","10.31 14.23 15.22 15.25 15.29 15.91 15.94",
     "test_private_printed_examples test_probe_uses_all_close_shares_per_participating_counter test_docket_defers_resolution_and_distinguishes_participants"),
    ("costs","costs","6.3 11.21 11.22 11.23 11.24 11.25 11.26 11.27 15.96",
     "test_unknowns_do_not_partially_post test_retreat_keeps_early_cost_and_occupants test_charge_only_on_completed_segment"),
    ("replay","audit_d","3.1 5.2 11.0 12.42 13.28 15.25",
     "test_replay_and_reverse_seat_order test_rehashed_errors_block_both_paths test_no_missing_or_extra_event"),
)
LIMITS = (
    ("SCOPE","10.31","Single target and verified declarations only, no elective extra battles"),
    ("POSITION","12.11","Armor placement conflict, HQ, attached and special classes"),
    ("BARRAGE","11.32","Unsupported rounding, independent groups, higher bands and column shifts"),
    ("LOSS","12.45","Loss distribution, vehicles, facilities and actual logistics"),
    ("TRAVEL","13.21","Motor, reserve, compound terrain, alternate roads and surrender"),
    ("VACATED","13.28","Vacated declared target, later advance or renewal"),
    ("ANTI","14.23","Optional reassignment and actual results at the anti window"),
    ("PROBE","15.94","TIME02 disclosure and basic differential for a mandatory probe"),
    ("CLOSE","15.26","Basic and adjusted differential, modifiers, results and subsequent losses"),
    ("EMPTY","15.29","Mandatory outcome of an undefended assault awaits retreat resolution"),
    ("COST","11.21","Ordinary incoming barrage alone and disputed combinations"),
    ("SEAT","12.24","Synthetic target names only, no enforced seat isolation or fog of war"),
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


def windows(pack,start,trace):
    # The first sealed submission increments the command version, not the
    # printed graph. Verify the projected joint transitions against P2-A.
    projected = []
    c = start.cursor
    for e in trace:
        check(c.node==e["node"],"WINDOW_SOURCE")
        if e["choice"]:
            actors,options = pack.graph.options(c)
            edge = options[e["choice"]]
            check(edge.effect=="KEEP" and e["target"]==edge.target,"WINDOW_EDGE")
            projected.append(dict(node=c.node,choice=e["choice"],target=edge.target,
                                  active=c.active,holder=c.holder,actors=list(actors)))
        else:
            check(e["node"] in combat.JOINT and e["target"]==c.node,"WINDOW_SELF")
        c = phase.Cursor(**e["state"]["cursor"])
    runpy.run_path(str(BASE.parent/"p2-a/independent.py"))["check_windows"](projected)
    return len(projected)


def references(doc):
    return set(doc["evidence"])


def assemble(pack,archive):
    rates,table,second = bridge.readings()
    groups,issues = coverage(archive)
    ids = {i for g in groups for i in g["rule_ids"]}
    refs = set(rates["refs"]+table["refs"]+second["refs"]+bridge.examples()["refs"])
    refs.update("land-rules:"+str(r["page"]) for r in archive["rules"] if r["rule_id"] in ids)
    pages = store.evidence(store.pages(),sorted(refs))
    samples,setups,events,dockets = [],[],[],[]
    for name,(parent,stop) in fixtures.CASES.items():
        s = fixtures.run(pack,name)
        raw,trace = s.raw(),s.events
        independent = audit_d.verify(raw,trace,second)
        tip = combat.replay(pack,raw,trace)
        count = windows(pack,pack.starts[parent],trace)
        check(independent==tip==s.tip and s.state.hold==stop,"TIP")
        docket = s.docket()
        samples.append(dict(id=name,parent=parent,parent_tip=raw["parent_tip"],setup_hash=digest(raw),
                            events=len(trace),edges=count,version=s.version,stop=stop,
                            node=s.state.cursor.node,settled=s.state.settled,tip=s.tip,
                            replay_tip=tip,audit_tip=independent,last_state=trace[-1]["after"],
                            docket_hash=digest(docket),draws=s.state.index))
        setups.append(raw)
        dockets.append(dict(id=name,targets=docket))
        events.extend(trace)
    check({x["parent"] for x in samples}==pack.starts.keys(),"POPULATION")
    files = sorted([*BASE.glob("*.py"),*(BASE/"tests").glob("test_*.py")])
    source = {p.relative_to(BASE).as_posix():store.sha(p.read_bytes()) for p in files
              if p.name not in ("intake.py","cli.py","test_review.py")}
    rolls = [r for e in events for r in e["rolls"]]
    summary = dict(profile=combat.PROFILE,graph_hash=pack.graph.hash,parents=len(pack.starts),
                   samples=len(samples),events=len(events),edges=sum(s["edges"] for s in samples),
                   actions=dict(Counter(e["action"] for e in events)),
                   stops=dict(Counter(s["stop"] for s in samples)),
                   handoffs=sum(s["stop"].endswith("_HANDOFF") for s in samples),
                   completed=sum(s["settled"] for s in samples),
                   blocked_samples=sum(s["stop"].startswith("UNRESOLVED") for s in samples),
                   table_outcomes=bridge.reconcile(rates,table,second),cost_parameters=len(second["costs"]),
                   examples=len(bridge.examples()["examples"]),rolls=len(rolls),
                   raw_draws=sum(s["draws"] for s in samples),pins=sum(r["result"]=="PIN" for r in rolls),
                   retreat_steps=sum(len(e["charges"]) for e in events),
                   groups=len(groups),references=len(pages),rule_ids=len(ids),limitations=len(issues),
                   holds_unresolved=len(archive["holds"]),prior_c_limits=12,ledger="PASS",replay="PASS",
                   land_rules="PARTIAL",victory="NOT_RUN",full="BLOCKED")
    return dict(format="land-assign/1",stage=NUM,parent=PARENT,readings=PINS.copy(),
                source_lock=archive["source_lock"],page_index=archive["page_index"],pins=archive["pins"],
                evidence=pages,rights=archive["rights"],distribution="EXCLUDED",additional_build=source,
                profile=combat.PROFILE,strict="BLOCKED",holds=archive["holds"],rules_applied=0,
                engine_input=False,game_ready=False,new_approvals=0,new_applied=0,summary=summary,
                coverage=groups,issues=issues,setups=setups,samples=samples,events=events,dockets=dockets)


def build():
    return assemble(*bridge.load())


def open_session(anchor,parent):
    pack,archive = bridge.load()
    store.verify(sys.modules[__name__],assemble(pack,archive),anchor)
    return combat.Session(pack,parent,parent)


def views(doc):
    rows = [(s["id"],s["parent"],s["events"],s["edges"],s["draws"],s["stop"],s["tip"])
            for s in doc["samples"]]
    return {"summary.csv":store.csv_bytes(("id","parent","events","edges","raw_draws","stop","tip"),rows)}
