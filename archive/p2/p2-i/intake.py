"""Private P2-I review. Prior transcripts and all unresolved branches are immutable."""
from pathlib import Path
import sys

import audit_i
import custody as store
from custody import check,digest
import game_i
import holds_i
import source_i

NUM = "P2-I"
BASE = Path(__file__).resolve().parent
LOCAL = source_i.LOCAL
DEST = LOCAL/"review-001"
PARENT = source_i.PARENT
CONTENT = "e13cdcd4b29bda4ecc2dd90779790a9a4e530738b737f8e590b3bf6792e1badb"
TABLES = ("coverage","issues","lineage","gaps","samples","episodes","stops","rechecks")
GROUPS = (
    ("source","source_i","5.2 15.79 17.4",
     "test_handoff_and_gaps test_fraction_and_table_stop"),
    ("half","holds_i","6.27 17.22 17.27 17.4",
     "test_half_proof test_swapped_stop_proof test_rounding_scope"),
    ("pinned","holds_i","15.12 15.29 15.54 15.55",
     "test_pin_proof test_pin_scope test_erratum_approval"),
    ("lock","prepare_i","5.2 10.31 11.21 15.21 15.22 15.23 15.24 15.25",
     "test_two_origins_one_result test_three_origins test_reversed_claim_and_lock_order"),
    ("route","path_i","6.11 6.14 6.22 8.64 8.65 8.66 8.67 9.35 15.82",
     "test_complete_two_and_three_counter_plan_sets test_held_back_counter_and_step_then_key_charges test_no_split_via_shared_transit_no_merger test_capacity_during_transit_and_at_destination test_all_pairs_of_residual_capacities_with_three_defenders test_direction_side_and_storage_order_do_not_change_choices test_moves_must_increase_separation_from_all_sources"),
    ("exit","path_i","6.21 6.26 9.35 10.23 10.26 15.81 15.82",
     "test_contact_is_cleared_only_for_departing_group test_partial_movement_and_individual_capability test_enemy_occupancy_and_friendly_cover test_unresolved_surrender_and_cost_are_not_downgraded_to_stay test_bad_or_incomplete_plan test_scope_closed_before_stay test_enumeration_limit_does_not_silently_truncate"),
    ("proportional","allocate_i","15.21 15.23 15.24 15.25 15.83 15.85 15.86 15.87",
     "test_side_rounding_and_empty_owner_choice test_origin_share_exact_and_owner_freedom_within_origin test_fractional_origin_split_blocks_both_entry_points test_interleaved_origins_and_one_absent_counter test_capture_total_is_included_once_not_rounded_per_origin test_small_complete_distribution_against_cartesian_product test_unequal_contribution"),
    ("defense","allocate_i","15.77 15.82 15.83 15.85 15.87",
     "test_equal_shortfall_rounds_combined_rate_once test_different_shortfalls_add_exact_local_minima_to_pooled_base test_overrun_and_capture_include_exact_surcharge test_ordinary_withheld_receiver_adds_no_weight test_partial_defender_cannot_lose_unassigned_quantity test_overrun_with_held_defense_has_distinct_unresolved_pool test_untrusted_rows_and_schema_leave_inputs_intact test_ceiling_and_search_bound"),
    ("result","battle_i","6.27 9.26 9.28 15.28 15.52 15.53 15.61 15.63 15.71 15.73 15.74 15.77 15.79 17.21 17.22 17.23",
     "test_two_origins_one_result test_cohesion_penalty_and_shell_hold test_fraction_and_table_stop test_capture_and_refusal_totals"),
    ("post","battle_i","6.24 6.3 8.62 11.21 11.22 11.23 11.24 11.25 11.26 11.27 15.81 15.82 15.83 15.87",
     "test_blocked_stay_and_full_vacancy test_each_source_charged_once test_held_all_move_and_may_absorb test_distinct_shortfalls_are_personal test_all_pairs_engage_and_no_contact_duplication"),
    ("owner","game_i","5.2 15.22 15.82 15.83 18.13",
     "test_private_first_claim_and_rejection test_seat_command_atomicity_and_finality test_reversed_claim_and_lock_order test_routes_refresh_and_reject_shared_transit"),
    ("lock_audit","check_lock_i","5.2 10.31 15.21 15.23 15.24",
     "test_replay_and_secondary test_rehashed_changes test_stop_witness_and_rehash"),
    ("path_audit","check_route_i","9.35 10.26 15.82",
     "test_three_origins test_replay_and_secondary test_rebuilt_chain_with_illegal_origin_and_transit"),
    ("audit","audit_i","5.2 6.24 11.21 15.24 15.53 15.79 15.81 15.82 15.83 15.85 15.87 17.4",
     "test_replay_and_secondary test_rehashed_changes test_rebuilt_chain_with_illegal_origin_and_transit test_stop_witness_and_rehash"),
)

LIMITS = (
    ("PROPORTION","15.83","Fractional loss quotas for distinct attacking origins"),
    ("REFUSAL","15.82","Uncommitted defending points with untraveled steps or fractional individual extra loss"),
    ("OVERRUN","15.77","Held defenders during an overrun"),
    ("SHELL","9.28","Brigade size change or elimination"),
    ("TERRAIN","9.35","Multiple supply distances, terrain choices, displacement or additional surrender"),
    ("MIXED","15.83","Mixed ratings, formations, and distinct equipment categories"),
    ("PIN","15.29","SEP-033-1 for a fully pinned target"),
    ("TABLE","15.79","Unprinted defender interval"),
    ("MORALE","17.4","Missing ordered pair and levels outside transcribed range"),
    ("HALF","6.27","Exact halves of equal-largest cohesion levels"),
    ("ACCESS","5.2","Same process, no competitive isolation"),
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
    rechecks = holds_i.verify(p)
    ids = {k for g in groups for k in g["rule_ids"]}
    refs = set(p.parent["evidence"])|{"charts-shared:1","land-rules:13","land-rules:17",
                                   "land-rules:23","land-rules:24","land-rules:25"}
    refs.update("land-rules:"+str(r["page"]) for r in archive["rules"] if r["rule_id"] in ids)
    evidence = store.evidence(store.pages(),sorted(refs))
    episodes,samples,stops = [],[],[]
    for name in game_i.CASES:
        row = game_i.run(p,name)
        audit = audit_i.verify(p,row)
        replay = game_i.replay(p,row)
        closing = row["closing"]
        check(audit==replay==row["hash"] and closing["cursor"]["node"]=="III.H","END")
        episodes.append(row)
        samples.append(dict(id=name,origin=digest(row["raw"]),tip=row["hash"],audit_tip=audit,
                            replay_tip=replay,node="III.H",last_state=digest(closing),
                            version=closing["cursor"]["version"]))
    for name in game_i.STOPS:
        row = game_i.stop(p,name)
        check(row["hash"]==audit_i.verify(p,row)==game_i.stop(p,name)["hash"],"STOP")
        stops.append(row)
    files = sorted([*BASE.glob("*.py"),*(BASE/"tests").glob("test_*.py")])
    source = {f.relative_to(BASE).as_posix():store.sha(f.read_bytes()) for f in files
              if f.name not in ("intake.py","cli.py","test_review.py")}
    lineage = p.parent["lineage"]
    battles = [r["battle"] for r in episodes]
    summary = dict(profile=source_i.PROFILE,graph_hash=p.dp.graph.hash,population=len(lineage),
                   completed=sum(bool(r["closing_tip"]) for r in lineage),
                   blocked_samples=sum(not r["closing_tip"] for r in lineage),
                   samples=len(samples),new_stops=len(stops),
                   assignments=sum(len(e["assignment"]) for e in episodes+stops),
                   decisions=sum(len(e["commands"]) for e in episodes),
                   raw_draws=sum(len(r["raw"]) for e in episodes+stops for r in e["battle"]["rolls"]),
                   vacated=sum(r["closing"]["vacated"] for r in episodes),
                   split=sum(len({tuple(path) for _,path in b["plan"] if path})>1 for b in battles),
                   moved=sum(bool(path) for b in battles for _,path in b["plan"]),
                   steps=sum(len(b["movement"]) for b in battles),
                   three_origins=sum(len(b["origins"])==3 for b in battles),
                   groups=len(groups),rule_ids=len(ids),references=len(evidence),limitations=len(issues),
                   holds_unresolved=len(archive["holds"]),gaps={r["id"]:r["blocked"] for r in p.gaps},
                   rechecked={r["id"]:r["blocked"] for r in rechecks},
                   ledger="PASS",replay="PASS",land_rules="PARTIAL",victory="NOT_RUN",full="BLOCKED")
    return dict(format="land-converge/1",stage=NUM,parent=PARENT,profile=source_i.PROFILE,
                source_lock=archive["source_lock"],page_index=archive["page_index"],pins=archive["pins"],
                evidence=evidence,rights=archive["rights"],distribution="EXCLUDED",additional_build=source,
                readings={},strict="BLOCKED",holds=archive["holds"],rules_applied=0,engine_input=False,
                game_ready=False,new_approvals=0,new_applied=0,summary=summary,coverage=groups,issues=issues,
                lineage=lineage,gaps=p.gaps,samples=samples,episodes=episodes,stops=stops,rechecks=rechecks)


def build():
    return assemble(source_i.load())


def open_session(anchor,name,*,reverse=False):
    p = source_i.load()
    store.verify(sys.modules[__name__],assemble(p),anchor)
    return game_i.Session(p,name,reverse)


def views(doc):
    return {"summary.csv":store.csv_bytes(("id","node","version","tip"),
            [(r["id"],r["node"],r["version"],r["tip"]) for r in doc["samples"]])}
