"""Private, versioned review of P2-U development scenarios."""
from pathlib import Path
import sys

import audit_u
import custody as store
from custody import check,digest
import game_u
import source_u

NUM = "P2-U"
BASE = Path(__file__).resolve().parent
LOCAL = source_u.LOCAL
DEST = LOCAL/"review-002"
PARENT = source_u.PARENT
CONTENT = "f6a777d1bb6a588a78d11f5e3724f1fff36a649f54c1a7dbf36c630a0e620415"
TABLES = ("coverage","issues","lineage","gaps","samples","episodes")
GROUPS = (
    ("source","source_u","5.2 6.14 8.22 28.12",
     "test_pinned_ancestry test_prefix_excludes_temporary_moves"),
    ("clock","game_u","5.2 6.14 6.16 8.18 8.22 8.23 8.25 15.81 28.13 28.22",
     "test_escort_clock test_handoff_and_rail test_stage_closing_only_once test_transfer_then_convoy"),
    ("gain","after_u","6.21 6.22 6.23 6.24 13.28 15.29 15.82 15.87",
     "test_immediate_gain test_twice_then_paid_advance test_only_direct_complete_vacancy test_recovery_caps_and_idle"),
    ("advance","after_u","8.14 8.15 8.17 8.23 8.24 9.35 10.24 10.31 15.81",
     "test_expire_on_movement_end test_vacancy_exception_keeps_duty test_no_stop_with_mandatory_target"),
    ("break","after_u","8.61 8.62 8.63 8.64 8.65 8.66 8.67 8.68 13.21 13.22 13.26 15.74 15.81",
     "test_locked_price test_old_engagement_survives_second_attack test_last_link_and_partial_release test_opposing_withdrawal_costs"),
    ("cohorts","convoy_u","8.17 8.18 28.12 28.13 28.14 28.17 28.21 28.22 28.23 28.24",
     "test_escort_three_generations test_convoy_parent_offers test_repeated_group_and_legacy_allowance test_convoy_bound_and_rollback"),
    ("posts","convoy_u","8.64 8.65 8.66 8.67 8.68 28.17 28.22 28.23",
     "test_mixed_break_cost_and_surviving_link test_convoy_departure_does_not_clear_stationary_marks test_convoy_contact_relief_and_id_reuse test_relief_limit_and_origin"),
    ("charges","check_move_u","8.17 8.64 8.66 10.24 13.22 13.26",
     "test_vacancy_exception_keeps_duty test_opposing_withdrawal_costs test_last_link_and_partial_release"),
    ("handoff","check_convoy_u","8.64 8.68 28.13 28.17 28.22",
     "test_convoy_control_and_markers_do_not_stack test_contact_escort_cost test_convoy_parent_offers"),
    ("authority","game_u","5.2 8.23 15.79 28.13",
     "test_guard_privacy_and_actor test_atomic_gap test_truncation_and_actor_swap"),
    ("ledger","audit_u","5.2 6.24 8.67 13.28 15.81 15.82 28.11 28.13",
     "test_independent_replay test_rehashed_forgeries test_truncation_and_actor_swap"),
)
LIMITS = (
    ("START","5.2","Synthetic AX first, OS1, initialized at the S combat prefix. No campaign setup"),
    ("CARRY","6.14","Q expenditures are input balances. No retroactive scheduling of earlier Q movement"),
    ("QUIET","8.22","One optional repeat assault and a final quiet move. CW has a quiet guard movement segment"),
    ("RANGE","8.23","One paid step per mover per G.1. No reserves or vehicles"),
    ("DUTY","10.31","No multiple targets or guard-only mandatory attack. Unresolved duties cannot be skipped"),
    ("BREAK","8.64","Apply marker cost to convoy departure and pre-assault withdrawal outside hostile control"),
    ("LINK","15.81","Retain each surviving pair until departure or OS end, including a stationary repeat assault"),
    ("CONTROL","13.26","At most two CW withdrawals to one adjacent uncontrolled clear hex"),
    ("ZERO","15.29","Inherit T zero commitment, no double penalty, pooled refusal losses and tie policy"),
    ("GAIN","6.24","No recovery for voluntary departures. A surrender vacancy is unresolved"),
    ("GAP","15.79","No interpolation for CRT or morale gaps"),
    ("RECEIPT","28.12","Fresh S/T intake formation separate from on-site relief. No inherited contact on fresh detail"),
    ("POST","28.22","One relief per captor. No new relief detail from contact or engaged donor"),
    ("H","28.13","Prisoner escort on foot only. No independent trucks, off-map or convoy reaction"),
    ("WATER","28.24","No escapee time advancement, training, supply or water settlement"),
    ("REST","6.24","Stage end on the local ledger only. No training, rail, repair or air decisions"),
)


def coverage(archive):
    catalog = store.unique(archive["rules"],"case")
    groups = []
    for key,module,cases,tests in GROUPS:
        rows = [catalog[n] for n in cases.split()]
        groups.append(dict(id=key,module=module+".py",rule_ids=[r["rule_id"] for r in rows],
                           source_rows={r["rule_id"]:digest(r) for r in rows},
                           test_ids=tests.split(),links=sorted({x for r in rows for x in r["links"]}),
                           status="DEV_PARTIAL",strict="BLOCKED"))
    issues = [dict(id=k,case=n,scope=s,rule_id=catalog[n]["rule_id"],status="UNRESOLVED")
              for k,n,s in LIMITS]
    return groups,issues


def references(doc):
    return set(doc["evidence"])


def assemble(p):
    archive = p.archive
    groups,issues = coverage(archive)
    ids = {k for g in groups for k in g["rule_ids"]}
    refs = set(p.t_review["evidence"])|{"land-rules:14","land-rules:15","land-rules:17",
             "land-rules:18","land-rules:21","land-rules:40","errata-1979-09:1","errata-1979-09:2"}
    refs.update("land-rules:"+str(r["page"]) for r in archive["rules"] if r["rule_id"] in ids)
    evidence = store.evidence(store.pages(),sorted(refs))
    episodes,samples = [],[]
    for name in game_u.CASES:
        row = game_u.run(p,name)
        audit = audit_u.verify(p,row)
        replay = game_u.replay(p,row)
        check(audit==replay==row["hash"],"GUARD_REPLAY")
        samples.append(dict(id=name,origin=row["origin"],tip=row["hash"],audit_tip=audit,
                            replay_tip=replay,node="DONE",version=len(row["commands"]),
                            last_state=digest(row["state"])))
        episodes.append(row)
    files = sorted([*BASE.glob("*.py"),*(BASE/"tests").glob("test_*.py")])
    source = {f.relative_to(BASE).as_posix():store.sha(f.read_bytes()) for f in files
              if f.name not in ("intake.py","cli.py","test_review.py")}
    lineage = p.parent["lineage"]
    events = [e for row in episodes for e in row["commands"]]
    battles = [r["battle"] for r in episodes if r["battle"]]
    camps = {r["id"]:r for r in p.parent["camps"]}
    origins = {r["id"]:r["state"] for r in p.previous["episodes"]}
    closing = [r["state"]["closing"] for r in episodes]
    summary = dict(transitions=sum(len(r["trace"]) for r in episodes),
                   gains=sum(len(r["state"]["awards"]) for r in episodes),
                   twice=sum(len(r["state"]["awards"])==2 for r in episodes),
                   carried=sum(len(c["engaged"]) for c in closing),
                   moves=sum(e["action"]=="MOVE" for e in events),
                   convoy_windows=sum(e["action"]=="PASS" for e in events),
                   profile=source_u.PROFILE,graph_hash=p.dp.graph.hash,population=len(lineage),
                   completed=sum(bool(r["closing_tip"]) for r in lineage),
                   blocked_samples=sum(not r["closing_tip"] for r in lineage),
                   samples=len(samples),battles=len(battles),decisions=len(events),
                   origins=len({r["origin"] for r in episodes}),parent_camps=len(camps),
                   parent_limits=len(p.t_review["issues"]),positive_cells=180,
                   parent_episodes=len(origins),automatic=sum(bool(b.get("automatic")) for b in battles),
                   mixed=sum(bool(b["retired"]) and not b.get("automatic") for b in battles),
                   splits=sum(len({tuple(v) for v in b.get("paths",{}).values()})>1 for b in battles),
                   transfers=sum(e["action"]=="TRANSFER" for e in events),
                   withdrawals=sum(e["action"]=="RETIRE" for e in events),
                   escorts=sum(e["action"]=="ESCORT" for e in events),
                   reliefs=sum(e["action"]=="RELIEVE" for e in events),
                   new_escapes=sum(len(r["state"]["lots"])-len(origins[r["origin"]]["lots"]) for r in episodes),
                   guard_losses=sum(k not in ("r","b","c") for r in episodes for k in r["state"].get("fresh",{})),
                   losses=sum(n for r in episodes for n,c in r["state"].get("fresh",{}).values()),
                   captives=sum(r["totals"]["new_captives"] for r in episodes),
                   raw_draws=sum(len(t["raw"]) for b in battles for t in b["rolls"]),
                   composition_holds=p.parent["summary"]["composition_holds"],addendum="HOLD",
                   groups=len(groups),rule_ids=len(ids),references=len(evidence),limitations=len(issues),
                   holds_unresolved=len(archive["holds"]),gaps={r["id"]:r["blocked"] for r in p.gaps},
                   ledger="PASS",replay="PASS",land_rules="PARTIAL",victory="NOT_RUN",full="BLOCKED")
    return dict(format="land-stage-continuation/1",stage=NUM,parent=PARENT,profile=source_u.PROFILE,
                source_lock=archive["source_lock"],page_index=archive["page_index"],pins=archive["pins"],
                evidence=evidence,rights=archive["rights"],distribution="EXCLUDED",additional_build=source,
                readings=p.previous["readings"].copy(),strict="BLOCKED",holds=archive["holds"],rules_applied=0,engine_input=False,
                game_ready=False,new_approvals=0,new_applied=0,summary=summary,coverage=groups,issues=issues,
                lineage=lineage,gaps=p.gaps,samples=samples,episodes=episodes,
                addendum=p.parent["addendum"])


def build():
    return assemble(source_u.load())


def _verified(anchor):
    p = source_u.load()
    doc = assemble(p)
    store.verify(sys.modules[__name__],doc,anchor)
    return p,doc


def open_session(anchor,key):
    p,_ = _verified(anchor)
    return game_u.sample(p,key)


def views(doc):
    return {"summary.csv":store.csv_bytes(("id","node","version","tip"),
            [(r["id"],r["node"],r["version"],r["tip"]) for r in doc["samples"]])}
