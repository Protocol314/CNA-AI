"""P2-K custody, separate combat and OS tables linked by sample and receipt."""
from pathlib import Path
import sys

import audit_k
import custody as store
from custody import check,digest
import game_k
import source_k
import stage_k


NUM = "P2-K"
BASE = Path(__file__).resolve().parent
LOCAL = source_k.LOCAL
DEST = LOCAL/"review-001"
PARENT = source_k.PARENT
CONTENT = "bfdded07741b7c183cf036851ed87d6d9dbdd6d1261e33323057ab2c62e4bc88"
TABLES = ("coverage","issues","lineage","gaps","samples","episodes","windows","stops","screened")
GROUPS = (
    ("source","source_k","5.2 6.27 15.79 17.4 19.62",
     "test_immutable_transfer test_past_duty_gates"),
    ("lock","prepare_k","5.2 10.31 11.21 15.21 15.22 15.23 15.24 15.25",
     "test_all_scripts_and_replay test_exact_increment_is_personal"),
    ("shortfall","battle_k","9.26 9.28 9.35 15.77 15.82 15.83 15.85 15.86 15.87",
     "test_exact_increment_is_personal test_split_and_shared test_prisoners_and_collateral_are_not_double_counted test_stayer_removed_no_travel test_guarded_stops test_dual_board_exclusion_keeps_other_choices"),
    ("corridor","path_k","6.14 8.64 8.65 8.66 8.67 9.14 9.25 9.28 9.35 9.4 15.82",
     "test_reduced_size_cannot_create_own_passage test_common_alternative_does_not_license_an_after_only_route test_no_geometry_or_shared_partial_transit test_ordinary_loss_may_already_open_a_corridor test_exact_depth_intersection_for_all_pairs test_final_incapacitation_closes_a_route"),
    ("survivors","path_k","6.11 6.21 6.22 6.26 8.62 9.35 10.23 10.26 15.81 15.82",
     "test_stayer_dies_and_live_routes_are_compared_by_key test_no_positive_depth_for_a_late_elimination test_dead_at_base_is_nominally_full_without_movement_or_refusal test_empty_target_has_one_empty_plan test_reject_bad_step_maps_and_stale_plans test_no_resurrection_or_reversal_between_projections test_screen_changes_and_ghost_obligations_rejected"),
    ("owner","game_k","5.2 15.22 15.82 15.83 18.13",
     "test_observations_are_private_and_submissions_atomic test_rehashed_counterfeits test_claim_schema_and_snapshot_isolation"),
    ("sequence","window_k","5.2 6.13 6.14 6.15 6.16 15.81 18.14",
     "test_every_graph_edge_and_cursor_is_present test_ax_skip_cw_patrol_pass_rail_and_quiet_choices test_swap_is_not_stage_end test_completion_is_separate_and_joint test_external_command_versions_are_preserved test_reject_nonfixture_starts_and_graph_changes"),
    ("stage","stage_k","5.2 6.13 6.14 6.24 8.62 10.31 11.21 15.81 18.14",
     "test_guarded_stops test_past_duty_gates test_cp_persists_until_the_second_handoff"),
    ("absorb","stage_k","6.3 9.14 9.25 9.26 9.28 9.4 19.68 20.21 20.41 20.43 20.48 20.49",
     "test_threshold_and_recovery test_capacity_after_rebuild_blocks_debit test_pool_not_teleported_and_pass"),
    ("window_audit","window_k","5.2 6.14 6.15 6.16",
     "test_audit_does_not_call_production_transition_functions test_audit_rejects_changed_guard_on_cached_graph test_reject_skipped_duplicate_or_forged_edges test_reject_legal_but_unscripted_choice"),
    ("handoff","check_lock_k","5.2 10.31 15.21 15.24",
     "test_all_scripts_and_replay test_rehashed_counterfeits"),
    ("allocation_audit","check_loss_k","6.24 9.26 9.28 9.35 15.81 15.82 15.83 15.85 15.87",
     "test_exact_increment_is_personal test_prisoners_and_collateral_are_not_double_counted test_stayer_removed_no_travel test_dual_board_exclusion_keeps_other_choices"),
    ("stage_audit","check_stage_k","6.13 6.14 6.24 9.26 10.31 19.68 20.49",
     "test_spent_persists_until_both_cycles_end test_lot_location_stock_and_reprojection test_repeat_distance_and_idle_recovery test_exact_half_vs_still_reduced_and_independent_origins test_duty_recomputed_and_engagement_refused test_command_and_full_snapshot_type_integrity"),
    ("trace","audit_k","5.2 6.14 9.35 15.79 15.82 15.83 20.49",
     "test_all_scripts_and_replay test_guarded_stops test_rehashed_counterfeits test_past_duty_gates"),
)

LIMITS = (
    ("FRACTION","15.83","Individual fractional shortfall and unequal remainders"),
    ("CAUSAL","9.35","Travel possible only after the additional loss that it would trigger"),
    ("LATE","15.82","Positive distance by a counter removed by additional losses"),
    ("DUTY","10.31","Mandatory CW combat or an engagement after the first cycle"),
    ("WEATHER","5.2","Structural ACK does not adjudicate weather or logistics"),
    ("FOLLOW","5.2","Alternative intervening decisions and non-quiet second cycle"),
    ("LOT","20.48","Prior arrival, assignment, training, payment and transport of replacement lot"),
    ("STOCK","20.41","Lost recipient and reassignment"),
    ("RESTACK","9.14","Reconstitution exceeding current capacity"),
    ("COMPOSITION","9.26","Twelve inherited brigade claims with unknown child records"),
    ("RECREATE","19.62","ADD-13 stays on hold"),
    ("MIXED","15.83","Heterogeneous ratings, withheld points or fractional attacking quotas"),
    ("PIN","15.29","SEP-033-1 remains on hold"),
    ("TABLE","15.79","Unprinted defender interval"),
    ("MORALE","17.4","Missing pair and unsupported levels"),
    ("HALF","6.27","Unadjudicated cohesion ties"),
    ("ACCESS","5.2","Single process seats"),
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
    screened = stage_k.prior_windows(p)
    check(digest(screened)==digest(audit_k.prior_windows(p)),"INHERITED_DUTIES")
    ids = {k for g in groups for k in g["rule_ids"]}
    refs = set(p.parent["evidence"])|{"charts-shared:1","land-rules:12","land-rules:13",
                                   "land-rules:17","land-rules:24","land-rules:25",
                                   "land-rules:30","land-rules:31"}
    refs.update("land-rules:"+str(r["page"]) for r in archive["rules"] if r["rule_id"] in ids)
    evidence = store.evidence(store.pages(),sorted(refs))
    episodes,samples,windows,stops = [],[],[],[]
    for name in game_k.CASES:
        row = game_k.run(p,name)
        audit = audit_k.verify(p,row)
        replay = game_k.replay(p,row)
        end = row["follow"]["finish"]["after"]
        check(audit==replay==row["hash"] and end["node"]=="III.C" and end["os"]==2,"END")
        samples.append(dict(id=name,origin=digest(row["raw"]),tip=row["hash"],audit_tip=audit,
                            replay_tip=replay,node=end["node"],version=end["version"],
                            last_state=digest(row["follow"]["snapshots"]["final"])))
        windows.append(dict(id=name,follow=row.pop("follow")))
        episodes.append(row)
    for name in game_k.STOPS:
        row = game_k.stop(p,name)
        check(audit_k.verify(p,row)==row["hash"]==game_k.stop(p,name)["hash"],"STOP")
        stops.append(row)
    files = sorted([*BASE.glob("*.py"),*(BASE/"tests").glob("test_*.py")])
    source = {f.relative_to(BASE).as_posix():store.sha(f.read_bytes()) for f in files
              if f.name not in ("intake.py","cli.py","test_review.py")}
    lineage = p.parent["lineage"]
    battles = [r["battle"] for r in episodes]
    summary = dict(profile=source_k.PROFILE,graph_hash=p.dp.graph.hash,population=len(lineage),
                   completed=sum(bool(r["closing_tip"]) for r in lineage),
                   blocked_samples=sum(not r["closing_tip"] for r in lineage),
                   samples=len(samples),stops=len(stops),
                   assignments=sum(len(e["assignment"]) for e in episodes+stops),
                   decisions=sum(len(e.get("commands",[])) for e in episodes+stops),
                   raw_draws=sum(len(r["raw"]) for e in episodes+stops for r in e["battle"]["rolls"]),
                   steps=sum(len(b["movement"]) for b in battles),
                   extra=sum(sum(b["extra"].values()) for b in battles),
                   removed=sum(len(e["closing"]["removed"]) for e in episodes),
                   phase_edges=sum(len(w["follow"]["events"])+1 for w in windows),
                   absorbed=sum(w["follow"]["snapshots"]["status"]=="ABSORBED" for w in windows),
                   rebuild_holds=sum(w["follow"]["snapshots"]["status"]=="UNRESOLVED_REBUILD_CAPACITY"
                                     for w in windows),
                   eligible=sum(r["status"]=="QUIET_ELIGIBLE" for r in screened),
                   composition_holds=p.parent["summary"]["composition_holds"],addendum="HOLD",
                   groups=len(groups),rule_ids=len(ids),references=len(evidence),limitations=len(issues),
                   holds_unresolved=len(archive["holds"]),gaps={r["id"]:r["blocked"] for r in p.gaps},
                   ledger="PASS",replay="PASS",land_rules="PARTIAL",victory="NOT_RUN",full="BLOCKED")
    return dict(format="land-shortfall/1",stage=NUM,parent=PARENT,profile=source_k.PROFILE,
                source_lock=archive["source_lock"],page_index=archive["page_index"],pins=archive["pins"],
                evidence=evidence,rights=archive["rights"],distribution="EXCLUDED",additional_build=source,
                readings={},strict="BLOCKED",holds=archive["holds"],rules_applied=0,engine_input=False,
                game_ready=False,new_approvals=0,new_applied=0,summary=summary,coverage=groups,issues=issues,
                lineage=lineage,gaps=p.gaps,samples=samples,episodes=episodes,windows=windows,
                stops=stops,screened=screened,addendum=p.parent["addendum"])


def build():
    return assemble(source_k.load())


def open_session(anchor,name,*,reverse=False):
    p = source_k.load()
    store.verify(sys.modules[__name__],assemble(p),anchor)
    return game_k.Session(p,name,reverse)


def views(doc):
    return {"summary.csv":store.csv_bytes(("id","node","version","tip"),
            [(r["id"],r["node"],r["version"],r["tip"]) for r in doc["samples"]])}
