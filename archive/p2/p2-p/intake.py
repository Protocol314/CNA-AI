"""Private, versioned review of P2-P development scenarios."""
from pathlib import Path
import sys

import audit_p
import audit_pool_p
import camps_p
import custody as store
from custody import check,digest
import fixtures_p
import game_p
import source_p

NUM = "P2-P"
BASE = Path(__file__).resolve().parent
LOCAL = source_p.LOCAL
DEST = LOCAL/"review-001"
PARENT = source_p.PARENT
CONTENT = "aa630438337f435019040fe83b569cc59bbd94015a0842436770b6d6df72c973"
TABLES = ("coverage","issues","lineage","gaps","samples","episodes","camps")
GROUPS = (
    ("source","source_p","5.2 6.14 15.88 17.25 28.17",
     "test_profile_and_input_boundaries test_earlier_board_and_source_lock"),
    ("vacancy","game_p","6.21 6.22 6.23 6.24 6.27 15.88 17.25 17.26",
     "test_first_vacancy test_recovery_changes_second_loss test_no_credit_for_cost_only"),
    ("follow","game_p","8.23 10.31 15.16 15.22 15.23 15.24 15.25 15.81",
     "test_legacy_stop_is_atomic test_defender_followup test_followup_scope test_all_closed_and_handoff_limits"),
    ("battle_audit","audit_p","6.24 15.16 15.83 15.85 15.86 17.25",
     "test_rehashed_battle test_empty_and_reverse_replay test_independent_readers"),
    ("placement","camps_p","28.0 28.11 28.12 28.14",
     "test_double_surrender_and_pool test_earlier_board_and_source_lock test_merge_and_departure"),
    ("camp","pool_p","28.13 28.14 28.17 28.21 28.22",
     "test_opening_snapshot_exact_shape_and_isolation test_sentry_can_cover_multiple_stationary_lots_only test_shared_donor_debits_once_and_never_returns_another_groups_guard test_capacity_applies_during_transit_and_after_shortfall test_movement_budget_is_per_source_and_not_reset_by_stops test_shared_camp_threshold_by_sum_and_unique_ids"),
    ("command","camps_p","5.2 28.13 28.17 28.22 28.23",
     "test_guard_authority_and_isolation test_menu_matches_host_and_replay test_action_scope_typed_state_and_canonical_replay"),
    ("entry","camps_p","28.23 28.24 28.25",
     "test_no_duplicate_recapture test_reissue_is_not_new_capture test_recapture_requires_exclusive_site_and_authorized_source"),
    ("pool_audit","check_pool_p","28.14 28.17 28.21 28.22 28.23 28.24 28.25",
     "test_occupancy_and_control_before_escape test_inverse_owner_uses_hostile_pressure_not_a_fixed_side test_authenticated_reissue_with_attrition_and_duplicate_guard test_same_stage_carry_and_exhausted_budget test_consumed_receipt_cannot_hide_impossible_dry_loss test_independent_readers"),
    ("transfer_audit","audit_pool_p","28.11 28.12 28.13 28.14 28.17 28.23 28.24 28.25",
     "test_rehashed_prisoners test_merge_and_departure test_menu_matches_host_and_replay"),
)
LIMITS = (
    ("RP","6.24","Surrender as direct vacancy, immediate credit to split participants, GAIN vs HOLD"),
    ("ADVANCE","8.23","Stationary replay only for the first repeat after a vacancy"),
    ("EMPTY","15.24","No surviving attacker committed to next target"),
    ("MIXED","15.88","Mixed morale and nonuniform individual surrender"),
    ("WINDOW","6.14","Three local repeats, two targets, clear terrain only"),
    ("JOIN","28.17","Single common sentry including a stationary group of five or fewer"),
    ("DONOR","28.22","One point left in original infantry, no guard battle or separate guard movement account"),
    ("CARRY","28.13","Cumulative expense across escape and recapture in one stage"),
    ("ENTRY","28.25","Scripted arrival events and new guard window, no full movement segment"),
    ("TIME","28.24","Stage, water and training are external. Equal distance ties held"),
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
    refs = set(p.parent["evidence"])|{"land-rules:5","land-rules:22","land-rules:13","land-rules:14","land-rules:15",
                                      "land-rules:18","land-rules:19","land-rules:23","land-rules:24",
                                      "land-rules:25","land-rules:26","land-rules:27","land-rules:28","land-rules:40",
                                      "charts-shared:1","charts-shared:5","errata-1979-09:2"}
    refs.update("land-rules:"+str(r["page"]) for r in archive["rules"] if r["rule_id"] in ids)
    evidence = store.evidence(store.pages(),sorted(refs))
    episodes,samples = [],[]
    for name in game_p.CASES:
        row = game_p.run(p,name)
        audit = audit_p.verify(p,row)
        replay = game_p.replay(p,row)
        end = row["closing"]["cursor"]
        check(audit==replay==row["hash"] and end["node"]=="III.C" and end["os"]==2,"END")
        samples.append(dict(id=name,origin=row["source"],tip=row["hash"],audit_tip=audit,
                            replay_tip=replay,node=end["node"],version=end["version"],
                            last_state=digest(row["closing"])))
        episodes.append(row)
    camps = [camps_p.run(p,episodes,k) for k in fixtures_p.CASES]
    for r in camps:
        check(camps_p.replay(p,episodes,r)==audit_pool_p.verify(p,episodes,r)==r["hash"],"CAMP")
    files = sorted([*BASE.glob("*.py"),*(BASE/"tests").glob("test_*.py")])
    source = {f.relative_to(BASE).as_posix():store.sha(f.read_bytes()) for f in files
              if f.name not in ("intake.py","cli.py","test_review.py")}
    lineage = p.parent["lineage"]
    rounds = [r for e in episodes for r in e["rounds"]]
    combats = [c for r in rounds for c in r["combats"]]
    summary = dict(profile=source_p.PROFILE,graph_hash=p.dp.graph.hash,population=len(lineage),
                   completed=sum(bool(r["closing_tip"]) for r in lineage),
                   blocked_samples=sum(not r["closing_tip"] for r in lineage),
                   samples=len(samples),camps=len(camps),
                   guard_commands=sum(len(r["commands"]) for r in camps),
                   escape_lots=sum(len(r["lots"]) for r in camps),
                   recaptures=sum("child" in e for r in camps for e in r["state"]["escapes"]),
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
    return dict(format="land-handoff/1",stage=NUM,parent=PARENT,profile=source_p.PROFILE,
                source_lock=archive["source_lock"],page_index=archive["page_index"],pins=archive["pins"],
                evidence=evidence,rights=archive["rights"],distribution="EXCLUDED",additional_build=source,
                readings={},strict="BLOCKED",holds=archive["holds"],rules_applied=0,engine_input=False,
                game_ready=False,new_approvals=0,new_applied=0,summary=summary,coverage=groups,issues=issues,
                lineage=lineage,gaps=p.gaps,samples=samples,episodes=episodes,camps=camps,
                addendum=p.parent["addendum"])


def build():
    return assemble(source_p.load())


def _verified(anchor):
    p = source_p.load()
    doc = assemble(p)
    store.verify(sys.modules[__name__],doc,anchor)
    return p,doc


def open_session(anchor,key):
    p,_ = _verified(anchor)
    return game_p.sample(p,key)


def open_camp(anchor,key):
    p,doc = _verified(anchor)
    return camps_p.Camp(p,key,doc["episodes"])


def views(doc):
    return {"summary.csv":store.csv_bytes(("id","node","version","tip"),
            [(r["id"],r["node"],r["version"],r["tip"]) for r in doc["samples"]])}
