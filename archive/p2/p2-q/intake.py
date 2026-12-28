"""Private, versioned review of P2-Q development scenarios."""
from pathlib import Path
import sys

import audit_q
import audit_watch_q
import watch_q
import custody as store
from custody import check,digest
import game_q
import source_q

NUM = "P2-Q"
BASE = Path(__file__).resolve().parent
LOCAL = source_q.LOCAL
DEST = LOCAL/"review-001"
PARENT = source_q.PARENT
CONTENT = "f8f93003127f50890267943092ba406f0fd6ccda10dd70f9b6bcbe5a7dee69d1"
TABLES = ("coverage","issues","lineage","gaps","samples","episodes","camps")
GROUPS = (
    ("source","source_q","5.2 6.14 8.23 10.24 28.17 28.22",
     "test_prefix_authority test_legacy_profile_and_gaps"),
    ("advance","game_q","6.14 6.24 8.21 8.22 8.23 10.24 17.25",
     "test_paid_crossing test_expiry_even_if_unused test_previous_range_before_removal test_close_is_not_an_extra_step"),
    ("movement","game_q","8.17 8.23 8.62 8.63 8.68 10.21 10.24 10.26 10.31 15.81",
     "test_only_the_vacated_destination test_expiry_blocks_old_crossing test_debt_and_non_exception test_prepaid_contact_collapse_is_local"),
    ("combat_audit","audit_q","6.24 8.23 10.24 10.31 15.16 15.81 15.88",
     "test_replay_reverse_and_alternate test_rehashed_crossings test_independent_readers"),
    ("detail","guard_q","8.17 28.13 28.14 28.17 28.21 28.22",
     "test_original_wire_shape_and_snapshot_independence test_detached_guard_returns_only_to_actual_donor test_guard_overage_voluntary_cap_and_opposing_phase test_no_stationary_company_overflow"),
    ("reaction","guard_q","8.51 8.52 8.53 8.54 8.55 10.24 10.26 13.21 13.22 13.24 13.27 28.22",
     "test_reaction_only_on_certified_non_pinned_trigger_and_no_break_charge test_retreat_uses_separate_window_distant_limit_and_contact_cost test_entry_stop_and_friendly_cover"),
    ("guard_audit","check_guard_q","8.17 8.53 10.26 13.24 28.13 28.17 28.22 28.23",
     "test_last_sentry_leaves_all_lots_in_place_for_escape test_escort_excess_at_origin_then_neighbor_coverage_and_own_cp test_escort_keeps_eight_cp_limit_and_no_partial_effects test_malformed_or_unauthorized_actions_are_atomic test_opening_rejects_unsettled_or_previously_escaped_pool test_check_details_before_activation test_guard_transition_agreement test_independent_readers"),
    ("departure","watch_q","8.53 10.24 13.21 28.13 28.17 28.22 28.23 28.24",
     "test_vacancy_only_after_last_guard test_escort_then_depart test_escort_shares_activation"),
    ("command","watch_q","5.2 8.53 13.21 28.22",
     "test_atomic_windows_and_pin test_no_reuse_or_duplicate_return test_authority_and_stale_command"),
    ("watch_audit","audit_watch_q","10.24 13.24 28.13 28.22 28.23 28.24",
     "test_guard_menu_matches_replay test_rehashed_custody test_independent_readers"),
)
LIMITS = (
    ("RP","6.24","Inherit P2-P experimental surrender and split credit, not a strict ruling"),
    ("RADIUS","8.23","Movement-close eligibility after removal of the last defender in the local view"),
    ("CROSS","10.24","One CW mover, two clear steps, immediate next segment after full vacancy only"),
    ("WINDOW","6.14","Three local repeats, two targets, no new phase after a quiet segment"),
    ("EMPTY","15.24","No surviving attacker committed to next target"),
    ("MIXED","15.88","Mixed morale and nonuniform individual surrender"),
    ("DETAIL","28.22","Company per guard point, zero initial cohesion and inherited group effort"),
    ("REACT","8.53","Specific guard reaction permission against general nonmotor restriction"),
    ("RETREAT","13.24","Host certifies one approach and adjacent withdrawal before combat"),
    ("GUARD_BATTLE","28.22","Pin establishes approach only. Subsequent guard combat and casualties unresolved"),
    ("JOIN","28.17","Shared stationary guard. Moving capacity per assigned detail only"),
    ("TIME","28.24","Immediate escape receipt only. Subsequent time, water, training and re-entry held"),
    ("SUPPLY","28.15","Full supply ledger not integrated"),
    ("DEPART","28.16","No port or departure procedure"),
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
    refs = set(p.parent["evidence"])|{"land-rules:14","land-rules:15","land-rules:17",
             "land-rules:18","land-rules:21","land-rules:40","errata-1979-09:1","errata-1979-09:2"}
    refs.update("land-rules:"+str(r["page"]) for r in archive["rules"] if r["rule_id"] in ids)
    evidence = store.evidence(store.pages(),sorted(refs))
    episodes,samples = [],[]
    for name in game_q.CASES:
        row = game_q.run(p,name)
        audit = audit_q.verify(p,row)
        replay = game_q.replay(p,row)
        end = row["closing"]["cursor"]
        check(audit==replay==row["hash"] and end["node"]=="III.C" and end["os"]==2,"END")
        samples.append(dict(id=name,origin=row["source"],tip=row["hash"],audit_tip=audit,
                            replay_tip=replay,node=end["node"],version=end["version"],
                            last_state=digest(row["closing"])))
        episodes.append(row)
    camps = [watch_q.run(p,k) for k in watch_q.CASES]
    for r in camps:
        check(watch_q.replay(p,r)==audit_watch_q.verify(p,r)==r["hash"],"CAMP")
    files = sorted([*BASE.glob("*.py"),*(BASE/"tests").glob("test_*.py")])
    source = {f.relative_to(BASE).as_posix():store.sha(f.read_bytes()) for f in files
              if f.name not in ("intake.py","cli.py","test_review.py")}
    lineage = p.parent["lineage"]
    rounds = [r for e in episodes for r in e["rounds"]]
    combats = [c for r in rounds for c in r["combats"]]
    summary = dict(profile=source_q.PROFILE,graph_hash=p.dp.graph.hash,population=len(lineage),
                   completed=sum(bool(r["closing_tip"]) for r in lineage),
                   blocked_samples=sum(not r["closing_tip"] for r in lineage),
                   samples=len(samples),camps=len(camps),
                   guard_commands=sum(len(r["commands"]) for r in camps),
                   escape_lots=sum(len(r["lots"]) for r in camps),
                   guard_openings=sum(len(r["opened"]) for r in camps),
                   detached_at_close=sum(r["totals"]["detached"] for r in camps),
                   waiting=sum(r["totals"]["waiting"] for r in camps),
                   reactions=sum(e["action"]=="REACT" for r in camps for e in r["commands"]),
                   retreats=sum(e["action"]=="RETREAT" for r in camps for e in r["commands"]),
                   available=sum(bool(r["advance"]["available"]) for r in rounds),
                   crossings=sum(len(r["advance"]["used"]) for r in rounds),
                   vacancies=sum(c["vacancy"] is not None for c in combats),
                   next_target=sum(c["vacancy"] is not None for r in rounds for c in r["combats"][:-1]),
                   next_round=sum(any(c["vacancy"] for c in r["combats"]) for e in episodes
                                  for r in e["rounds"][:-1]),
                   parent_limits=len(p.parent["issues"]),
                   surrender=sum(bool(c["battle"]["surrender"]) for c in combats),
                   refunds=sum(sum(c["battle"]["refunds"].values()) for c in combats),
                   converged=sum(len(c["info"]["origins"])>1 for c in combats),
                   split=sum(len({k for c in r["combats"] for k in c["info"]["attackers"]})<
                             sum(len(c["info"]["attackers"]) for c in r["combats"]) for r in rounds),
                   battles=len(combats),repeats=len(rounds),
                   origins=len(p.sources),steps=sum(len(r["moves"]) for r in rounds),
                   multi=sum(len(r["targets"])>1 for r in rounds),
                   shared=sum(bool(c["info"]["prepaid"]) for c in combats),
                   combat_excess=sum(sum(c["battle"]["overage"].values()) for c in combats),
                   extension=list(p.extra),decisions=sum(len(e["commands"]) for e in episodes),
                   raw_draws=sum(len(t["raw"]) for c in combats for t in c["battle"]["rolls"]),
                   phase_edges=sum(len(e["tail"])+1 for e in episodes)+sum(len(r["edges"]) for r in rounds),
                   losses=sum(sum(c["battle"]["due"].values()) for c in combats),
                   captives=sum(sum(c["battle"]["captured"].values()) for c in combats),
                   composition_holds=p.parent["summary"]["composition_holds"],addendum="HOLD",
                   groups=len(groups),rule_ids=len(ids),references=len(evidence),limitations=len(issues),
                   holds_unresolved=len(archive["holds"]),gaps={r["id"]:r["blocked"] for r in p.gaps},
                   ledger="PASS",replay="PASS",land_rules="PARTIAL",victory="NOT_RUN",full="BLOCKED")
    return dict(format="land-pursuit/1",stage=NUM,parent=PARENT,profile=source_q.PROFILE,
                source_lock=archive["source_lock"],page_index=archive["page_index"],pins=archive["pins"],
                evidence=evidence,rights=archive["rights"],distribution="EXCLUDED",additional_build=source,
                readings={},strict="BLOCKED",holds=archive["holds"],rules_applied=0,engine_input=False,
                game_ready=False,new_approvals=0,new_applied=0,summary=summary,coverage=groups,issues=issues,
                lineage=lineage,gaps=p.gaps,samples=samples,episodes=episodes,camps=camps,
                addendum=p.parent["addendum"])


def build():
    return assemble(source_q.load())


def _verified(anchor):
    p = source_q.load()
    doc = assemble(p)
    store.verify(sys.modules[__name__],doc,anchor)
    return p,doc


def open_session(anchor,key):
    p,_ = _verified(anchor)
    return game_q.Session(p,key,game_q.CASES[key][0])


def open_camp(anchor,key):
    p,_ = _verified(anchor)
    return watch_q.Watch(p,key,*watch_q.CASES[key][:2])


def views(doc):
    return {"summary.csv":store.csv_bytes(("id","node","version","tip"),
            [(r["id"],r["node"],r["version"],r["tip"]) for r in doc["samples"]])}
