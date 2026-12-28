"""P2-M authenticated duty, repeated combat and return to joint organization."""
from pathlib import Path
import sys

import audit_m
import check_stop_m
import custody as store
from custody import check,digest
import game_m
import source_m


NUM = "P2-M"
BASE = Path(__file__).resolve().parent
LOCAL = source_m.LOCAL
DEST = LOCAL/"review-001"
PARENT = source_m.PARENT
CONTENT = "984395209263ae704298421dda83d80753b2dee48ebd832ef19263630bde2b26"
TABLES = ("coverage","issues","lineage","gaps","samples","episodes","stops")
GROUPS = (
    ("source","source_m","5.2 6.14 17.4",
     "test_parent_and_extension test_scripts_and_replay"),
    ("move","move_m","6.13 6.14 6.21 6.22 6.26 8.14 8.15 8.16 8.17 8.23 8.24 8.61 8.62 8.63 8.64 8.65 8.66 8.67 8.68 10.23 10.24 10.31 15.81",
     "test_all_certified_rounds_stationary_and_single_departures test_contact_without_zone_needs_certified_prior_pair test_moving_one_partner_preserves_all_other_links test_multiple_targets_and_sources_are_grouped_by_hex test_stop_on_entering_enemy_control_and_prohibit_direct_crossing test_friendly_occupant_negates_zone_only_for_movement test_proximity_binds_at_start_even_if_repeat_flag_is_forged test_overage_is_incremental_and_voluntary_limit_is_preserved test_full_intermediate_hex_may_not_be_the_endpoint test_atomic_invalid_orders_and_duplicate_activation test_closed_scope_and_stale_pressure test_unresolved_collapse_and_fractional_overrun"),
    ("phase","window_m","5.2 6.14 8.21 8.22 8.23 8.25 16.17",
     "test_both_recorded_repeats_at_each_authenticated_fork test_host_offsets_and_same_engagement_on_quiet test_each_edge_is_an_enabled_printed_transition test_terminal_branch_retains_rail_and_patrol_skip_until_next_os test_multiple_cycles_with_host_versions test_wrong_branch_version_owner_or_effect_rejected test_entry_requires_certified_fork test_replay_never_calls_primary_effects_or_options test_auditor_checks_even_same_target_effects"),
    ("allocation","game_m","10.31 11.21 11.22 11.23 15.21 15.22 15.23 15.24 15.25",
     "test_two_targets_one_origin_invoice test_moves_contact_and_new_assignment test_authority_duty_and_reused_id test_joint_privacy_and_second_target_rollback test_elimination_before_second_target"),
    ("price","battle_m","6.21 6.22 6.26 6.27 11.21 11.22 11.23 11.24 11.25 11.26 11.27 15.53 15.61 15.62 15.63 17.21 17.22 17.23 17.24 17.4",
     "test_scripts_and_replay test_paid_cohesion_precedes_morale test_two_targets_one_origin_invoice test_defensive_discount_and_prior_excess test_two_unresolved_attempts_restore_state test_overage_not_charged_twice_after_move"),
    ("outcomes","battle_m","6.21 9.26 15.74 15.77 15.79 15.81 15.82 15.83 15.85 15.86 15.87 15.88",
     "test_scripts_and_replay test_two_targets_one_origin_invoice test_defensive_discount_and_prior_excess test_overage_not_charged_twice_after_move test_elimination_before_second_target"),
    ("handoff","game_m","5.2 6.14 6.24 8.22 8.25 15.81",
     "test_scripts_and_replay test_quiet_departure_keeps_rng test_no_new_segment_and_immediate_close"),
    ("atomic","game_m","5.2 15.22 15.23 15.24",
     "test_rehashed_trace test_two_unresolved_attempts_restore_state test_authority_duty_and_reused_id test_joint_privacy_and_second_target_rollback"),
    ("price_audit","check_battle_m","6.21 6.22 6.27 11.21 11.27 15.53 15.79 15.83 15.87 17.21 17.23 17.25 17.4",
     "test_shared_charge_not_shared_morale_or_claims test_prepaid_does_not_repay_on_another_target test_incremental_cost_changes_price_before_morale test_two_prices_and_no_price_both_block test_only_consistent_defender_overage_is_posted test_uncommitted_counter_blocked_by_overage test_scope_and_typed_inputs test_unresolved_levels_and_fractional_points test_even_unused_full_quote_must_be_resolvable test_half_strength_and_rng_rejections test_missing_morale_cell_is_not_resolved_by_repricing test_missing_table_entry_does_not_emit_a_journal test_level_tie_checked_after_costs"),
    ("state_audit","check_post_m","6.14 6.21 6.22 8.23 8.24 8.65 8.66 10.23 10.24 10.31 15.81 15.83 15.87",
     "test_all_pinned_reports_and_postings test_break_one_partner_only test_last_assault_contact_and_overage test_origin_and_destination_control test_origin_invoice_and_target_specific_penalty test_fractional_dp_and_lost_links test_cumulative_elimination_preserves_other_pairs test_no_moving_after_collapse_or_forged_contact"),
    ("blocked","check_stop_m","6.22 11.27 17.25 17.26 17.4",
     "test_two_unresolved_attempts_restore_state"),
    ("trace","audit_m","5.2 6.14 8.22 8.23 10.31 15.22 15.24 15.81 17.4",
     "test_scripts_and_replay test_rehashed_trace test_no_new_segment_and_immediate_close"),
)

LIMITS = (
    ("PRICE","11.27","Multiple or no consistent defense charge with morale, DEV only"),
    ("SURRENDER","17.25","Surrender result, exception and forced surrender at very low cohesion"),
    ("FRACTION","15.83","Individual fractional shortfall and unequal remainders"),
    ("CAUSAL","9.35","Travel made possible by its own additional loss"),
    ("MOVER","8.23","Multiple active movers, extended paths, reactions or renewed movement after a quiet segment"),
    ("TARGET","15.24","One counter split between targets, multiple origins per target or uncommitted strength"),
    ("SUPPLY","11.21","Fresh ammunition assumed, inventory not charged"),
    ("HALF","6.27","Unadjudicated cohesion ties and fractional DP"),
    ("RETREAT","15.82","Voluntary AX alternatives to the standing order"),
    ("VACANCY","6.24","Defending vacancy or disabled survivors"),
    ("WEATHER","5.2","Scripted acknowledgments including weather, transport and reorganization"),
    ("COMPOSITION","9.26","Twelve inherited brigade claims with unknown child records"),
    ("RECREATE","19.62","ADD-13 stays on hold"),
    ("PIN","15.29","SEP-033-1 remains on hold"),
    ("TABLE","15.79","Unprinted defender interval"),
    ("MORALE","17.4","Missing pair, other basic morale values and unsupported levels"),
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
    ids = {k for g in groups for k in g["rule_ids"]}
    refs = set(p.parent["evidence"])|{"land-rules:13","land-rules:14","land-rules:15",
                                      "land-rules:18","land-rules:19","land-rules:23","land-rules:24",
                                      "land-rules:25","land-rules:26","land-rules:27","charts-shared:5"}
    refs.update("land-rules:"+str(r["page"]) for r in archive["rules"] if r["rule_id"] in ids)
    evidence = store.evidence(store.pages(),sorted(refs))
    episodes,samples = [],[]
    for name in game_m.CASES:
        row = game_m.run(p,name)
        audit = audit_m.verify(p,row)
        replay = game_m.replay(p,row)
        end = row["closing"]["cursor"]
        check(audit==replay==row["hash"] and end["node"]=="III.C" and end["os"]==2,"END")
        samples.append(dict(id=name,origin=row["source"],tip=row["hash"],audit_tip=audit,
                            replay_tip=replay,node=end["node"],version=end["version"],
                            last_state=digest(row["closing"])))
        episodes.append(row)
    stops = []
    for key,(origin,_,_) in game_m.STOPS.items():
        base = next(e for e in episodes if e["id"]==origin)
        row = game_m.stop(p,key,base)
        check(check_stop_m.verify(p,row,base)==row["hash"],"STOP")
        stops.append(row)
    files = sorted([*BASE.glob("*.py"),*(BASE/"tests").glob("test_*.py")])
    source = {f.relative_to(BASE).as_posix():store.sha(f.read_bytes()) for f in files
              if f.name not in ("intake.py","cli.py","test_review.py")}
    lineage = p.parent["lineage"]
    rounds = [r for e in episodes for r in e["rounds"]]
    combats = [c for r in rounds for c in r["combats"]]
    summary = dict(profile=source_m.PROFILE,graph_hash=p.dp.graph.hash,population=len(lineage),
                   completed=sum(bool(r["closing_tip"]) for r in lineage),
                   blocked_samples=sum(not r["closing_tip"] for r in lineage),
                   samples=len(samples),stops=len(stops),battles=len(combats),repeats=len(rounds),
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
    return dict(format="land-remaneuver/1",stage=NUM,parent=PARENT,profile=source_m.PROFILE,
                source_lock=archive["source_lock"],page_index=archive["page_index"],pins=archive["pins"],
                evidence=evidence,rights=archive["rights"],distribution="EXCLUDED",additional_build=source,
                readings=source_m.PINS,strict="BLOCKED",holds=archive["holds"],rules_applied=0,engine_input=False,
                game_ready=False,new_approvals=0,new_applied=0,summary=summary,coverage=groups,issues=issues,
                lineage=lineage,gaps=p.gaps,samples=samples,episodes=episodes,stops=stops,
                addendum=p.parent["addendum"])


def build():
    return assemble(source_m.load())


def open_session(anchor,name):
    p = source_m.load()
    store.verify(sys.modules[__name__],assemble(p),anchor)
    return game_m.session(p,name)


def views(doc):
    return {"summary.csv":store.csv_bytes(("id","node","version","tip"),
            [(r["id"],r["node"],r["version"],r["tip"]) for r in doc["samples"]])}
