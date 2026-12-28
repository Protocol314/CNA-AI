"""P2-L authenticated duty, repeated combat and return to joint organization."""
from pathlib import Path
import sys

import audit_l
import custody as store
from custody import check,digest
import game_l
import source_l


NUM = "P2-L"
BASE = Path(__file__).resolve().parent
LOCAL = source_l.LOCAL
DEST = LOCAL/"review-001"
PARENT = source_l.PARENT
CONTENT = "eb4e00c0167c869ed964ba6a802265c7159a332ea739c77454ca542f43863b51"
TABLES = ("coverage","issues","lineage","gaps","samples","episodes","stops")
GROUPS = (
    ("source","source_l","5.2 6.14 15.79 17.4",
     "test_sources_and_both_orders test_origin_mismatch_and_remaining_stops"),
    ("projection","duties_l","8.25 8.62 8.63 8.64 8.65 8.66 8.67 8.68 10.23 10.26 10.31 15.81",
     "test_authenticated_continuations test_voluntary_links_preserve_outside_engagement test_projection_reassessment_does_not_erase_prior_links test_zero_stack_is_still_a_participating_counter test_branch_recomputes_from_survivors_not_unit_ids test_reject_inconsistent_obligations_and_active_windows test_several_projecting_targets_cannot_consume_the_same_pool test_reject_ineligible_counter_and_bad_stack_class test_reject_ghost_or_asymmetric_engagement test_no_full_x_to_w_commitment_if_hex_is_empty"),
    ("sequence","flow_l","5.2 6.13 6.14 6.15 6.16 8.21 8.22 8.23 8.24 8.25 16.17",
     "test_prefix_stops_before_ack_of_cw_duty test_all_nodes_and_actors_from_authenticated_graph test_required_assault_then_rail_and_forced_patrol_skip test_intervening_host_commands_and_repeats test_foreign_or_wrong_stage_rejected test_quiet_record_cannot_satisfy_required_assault test_quiet_rejoins_exact_predecessor_suffix_with_no_cw_marker"),
    ("lock","game_l","5.2 10.31 11.21 15.21 15.22 15.23 15.24 15.25",
     "test_pass_is_optional_only test_private_atomic_and_typed test_second_lock_failure_is_atomic"),
    ("combat","battle_l","6.21 6.22 6.26 6.27 11.21 11.22 11.23 11.24 11.25 11.26 11.27 15.53 15.77 15.79 17.4",
     "test_sources_and_both_orders test_duty_rng_cp_and_accounts test_losses_change_the_next_roster_and_duty"),
    ("loss","battle_l","9.26 9.28 9.35 15.81 15.82 15.83 15.85 15.86 15.87",
     "test_duty_rng_cp_and_accounts test_losses_change_the_next_roster_and_duty"),
    ("repeat","game_l","6.13 6.14 8.21 8.22 8.23 8.24 8.25 8.62 10.31 15.81",
     "test_sources_and_both_orders test_duty_rng_cp_and_accounts test_last_admissible_cycle test_losses_change_the_next_roster_and_duty"),
    ("handoff","game_l","5.2 6.14 6.24 15.81 16.17 18.14",
     "test_duty_rng_cp_and_accounts test_pass_is_optional_only test_joint_reorganization_and_single_writer"),
    ("battle_audit","check_battle_l","6.27 11.21 11.27 15.53 15.79 15.82 15.83 15.85 15.86 15.87 17.4",
     "test_k_duty_roles_and_claims test_j_links_and_capture test_j_unanimous_refusal_before_rounding test_j_reduced_size_and_discarded_rng_bytes test_three_round_stream_without_reset test_attacker_capture_and_dp_on_current_strength test_capture_flag_draws_even_with_zero_rounded_loss test_secondary_reading_gaps_stop_before_settlement test_bad_scope_and_half_tie"),
    ("posting_audit","check_post_l","6.14 6.24 6.26 9.26 10.31 15.81 15.83 15.87",
     "test_links_and_projection_are_separate test_cumulative_losses_dead_history_and_cross_target_links test_new_engagement_and_exact_half test_stage_boundary_clears_links_and_resets_accounts_once test_wrong_owner_counts_and_stale_info test_vacancy_and_overage_are_blocked test_bad_prior_roster_and_reintroduced_dead_id test_dead_records_cannot_retain_contacts_or_live_strength test_remote_unit_remains_untouched_and_nonparticipant test_live_collapse_after_loss_is_unresolved"),
    ("window_audit","flow_l","5.2 6.14 8.22 16.17",
     "test_quiet_record_cannot_satisfy_required_assault test_audit_rejects_missing_duplicated_or_forged_parts test_independent_verifier_reads_guards_and_effects"),
    ("trace","audit_l","5.2 6.14 8.25 10.31 15.21 15.81 15.82 15.83",
     "test_sources_and_both_orders test_pass_is_optional_only test_rehashed_forgery test_losses_change_the_next_roster_and_duty test_joint_reorganization_and_single_writer"),
)

LIMITS = (
    ("FRACTION","15.83","Individual fractional shortfall and unequal remainders"),
    ("CAUSAL","9.35","Travel made possible by its own additional loss"),
    ("LATE","15.82","Movement by a counter removed by incremental losses"),
    ("MOVEMENT","8.62","Nonstationary repeats, disengagement or new arrivals"),
    ("TARGET","10.31","Multiple defending hexes, exemptions, hold-off and voluntary changes of target"),
    ("SUPPLY","11.21","Fresh ammunition assumed each round, inventory not charged"),
    ("OVERAGE","6.21","Spending above printed allowance or depending on a defense discount"),
    ("HALF","6.27","Unadjudicated cohesion ties"),
    ("RETREAT","15.82","Alternative AX routes and partial travel after a return assault"),
    ("VACANCY","6.24","Empty defending hex or disabled survivors after return"),
    ("WEATHER","5.2","Scripted acknowledgments, including weather, transport and reorganization"),
    ("COMPOSITION","9.26","Twelve inherited brigade claims with unknown child records"),
    ("RECREATE","19.62","ADD-13 stays on hold"),
    ("PIN","15.29","SEP-033-1 remains on hold"),
    ("TABLE","15.79","Unprinted defender interval"),
    ("MORALE","17.4","Missing pair and unsupported levels"),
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
    refs = set(p.parent["evidence"])|{"land-rules:14","land-rules:15","land-rules:18","land-rules:19"}
    refs.update("land-rules:"+str(r["page"]) for r in archive["rules"] if r["rule_id"] in ids)
    evidence = store.evidence(store.pages(),sorted(refs))
    episodes,samples = [],[]
    for name in source_l.CASES:
        row = game_l.run(p,name)
        audit = audit_l.verify(p,row)
        replay = game_l.replay(p,row)
        end = row["closing"]["cursor"]
        check(audit==replay==row["hash"] and end["node"]=="III.C" and end["os"]==2,"END")
        samples.append(dict(id=name,origin=row["source"],tip=row["hash"],audit_tip=audit,
                            replay_tip=replay,node=end["node"],version=end["version"],
                            last_state=digest(row["closing"])))
        episodes.append(row)
    stops = [dict(id=r["id"],source=r["hash"],status=r["status"],reason=r["reason"])
             for r in p.parent["stops"] if r["id"]!="duty"]
    check([r["id"] for r in stops]==["fraction","circular"],"OTHER_STOPS")
    files = sorted([*BASE.glob("*.py"),*(BASE/"tests").glob("test_*.py")])
    source = {f.relative_to(BASE).as_posix():store.sha(f.read_bytes()) for f in files
              if f.name not in ("intake.py","cli.py","test_review.py")}
    lineage = p.parent["lineage"]
    rounds = [r for e in episodes for r in e["rounds"]]
    summary = dict(profile=source_l.PROFILE,graph_hash=p.dp.graph.hash,population=len(lineage),
                   completed=sum(bool(r["closing_tip"]) for r in lineage),
                   blocked_samples=sum(not r["closing_tip"] for r in lineage),
                   samples=len(samples),stops=len(stops),battles=len(rounds),
                   initial_required=sum(bool(e["rounds"][0]["info"]["mandatory"]) for e in episodes),
                   repeats=len(rounds)-len(episodes),
                   mandatory=sum(bool(r["info"]["mandatory"]) for r in rounds),
                   decisions=sum(len(e["commands"]) for e in episodes),
                   raw_draws=sum(len(t["raw"]) for r in rounds for t in r["battle"]["rolls"]),
                   phase_edges=sum(len(e["prefix"])+len(e["tail"])+1 for e in episodes)
                               +sum(len(r["edges"]) for r in rounds),
                   losses=sum(sum(r["battle"]["due"].values()) for r in rounds),
                   captives=sum(sum(r["battle"]["captured"].values()) for r in rounds),
                   composition_holds=p.parent["summary"]["composition_holds"],addendum="HOLD",
                   groups=len(groups),rule_ids=len(ids),references=len(evidence),limitations=len(issues),
                   holds_unresolved=len(archive["holds"]),gaps={r["id"]:r["blocked"] for r in p.gaps},
                   ledger="PASS",replay="PASS",land_rules="PARTIAL",victory="NOT_RUN",full="BLOCKED")
    return dict(format="land-return/1",stage=NUM,parent=PARENT,profile=source_l.PROFILE,
                source_lock=archive["source_lock"],page_index=archive["page_index"],pins=archive["pins"],
                evidence=evidence,rights=archive["rights"],distribution="EXCLUDED",additional_build=source,
                readings={},strict="BLOCKED",holds=archive["holds"],rules_applied=0,engine_input=False,
                game_ready=False,new_approvals=0,new_applied=0,summary=summary,coverage=groups,issues=issues,
                lineage=lineage,gaps=p.gaps,samples=samples,episodes=episodes,stops=stops,
                addendum=p.parent["addendum"])


def build():
    return assemble(source_l.load())


def open_session(anchor,name):
    p = source_l.load()
    store.verify(sys.modules[__name__],assemble(p),anchor)
    return game_l.Session(p,name)


def views(doc):
    return {"summary.csv":store.csv_bytes(("id","node","version","tip"),
            [(r["id"],r["node"],r["version"],r["tip"]) for r in doc["samples"]])}
