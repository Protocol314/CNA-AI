"""P2-N split assignments, gross invoices and infantry prisoner transfers."""
from pathlib import Path
import sys

import audit_n
import transfer_n
import custody as store
from custody import check,digest
import game_n
import source_n


NUM = "P2-N"
BASE = Path(__file__).resolve().parent
LOCAL = source_n.LOCAL
DEST = LOCAL/"review-001"
PARENT = source_n.PARENT
CONTENT = "9a32875f5e2bd33dfa3f2af3d3e3ee44864823434bd3ac3b58464bf6ca4e633c"
TABLES = ("coverage","issues","lineage","gaps","samples","episodes","retries","transfers")
GROUPS = (
    ("lineage","source_n","5.2 6.14 17.4",
     "test_parent_and_extension test_interrupted_commands test_reject_false_retry_origin"),
    ("allocation","assign_n","10.31 15.21 15.22 15.23 15.24 15.25",
     "test_all_splits_and_permutations test_indivisible_and_optional_pass test_multiple_origins_and_prepaid test_same_origin_distinct_counters_and_no_alias test_losses_never_increase_later_share test_earlier_death_requires_history test_reject_bad_locks_and_targets test_geometry_and_split_fan test_fail_before_oversized_enumeration test_report_and_status test_missing_or_malformed_prior_position test_empty_and_forbidden_defender_shares test_prior_defender_eliminated_and_shared_origin_retained test_exhaustive_small_integer_products"),
    ("orders","game_n","5.2 6.14 8.23 10.31 11.21 11.22 15.22 15.23 15.24 15.81",
     "test_scripts_and_replay test_partial_prepaid_and_prior_prisoners test_one_counter_two_targets test_private_lock_and_duplicate_actor test_unresolved_second_target_is_atomic"),
    ("price","battle_n","6.21 6.22 6.27 6.3 11.21 11.22 11.23 11.24 11.25 11.26 11.27 15.53 15.61 15.62 15.63",
     "test_defense_cycle test_credit_and_irreversible_dp test_one_counter_two_targets test_partial_prepaid_and_prior_prisoners"),
    ("surrender","battle_n","15.88 17.21 17.22 17.23 17.24 17.25 17.26 17.27 17.4 28.11",
     "test_forced_surrender test_both_surrender_engage_no_assault test_defending_surrender_no_capture_roll test_basic_morale_surrender_exception test_raw_before_cap test_no_mixed_defender_conversion test_all_added_morale_cells test_gap_is_not_surrender"),
    ("loss","battle_n","9.26 15.53 15.74 15.77 15.79 15.81 15.82 15.83 15.85 15.86 15.87 28.11",
     "test_multi_origin_loss_and_locked_remainder test_partial_prepaid_and_prior_prisoners test_counter_and_prisoner_balance"),
    ("voluntary","prison_n","6.21 6.22 6.26 17.51 17.52 17.53 17.54 28.11 28.12 28.14",
     "test_entire_hex_prior_prisoners_and_reciprocal_links test_both_owners_and_recipient_choice test_overage_is_incremental_and_preserves_fractions test_incapacitating_payment_is_atomic test_no_implicit_recipient_or_remote_transfer test_unsupported_profile_corruption_and_dead_id_collision test_immediate_move_of_entire_new_group test_group_limits_extra_metadata_and_free_movement test_validate_group_and_total test_every_step_and_path_shape test_occupation_at_any_entry_or_when_staying test_source_control_is_not_entry_and_friendly_cover_does_not_allow_entry test_control_reversed_and_checked_on_later_step"),
    ("placement","transfer_n","5.2 17.51 17.52 17.54 28.11 28.12 28.14",
     "test_transfers_and_actor"),
    ("combat_audit","check_battle_n","6.22 6.27 6.3 11.27 15.53 15.83 15.88 17.23 17.24 17.25 17.26 17.4",
     "test_independent_reader_never_calls_primary test_basic_morale_surrender_exception test_all_added_morale_cells test_scripts_and_replay"),
    ("post_audit","check_post_n","6.22 6.3 15.83 15.85 15.86 15.87 17.25 28.11",
     "test_counter_and_prisoner_balance test_both_surrender_engage_no_assault test_defending_surrender_no_capture_roll"),
    ("transfer_audit","check_prison_n","17.51 17.52 17.54 28.11 28.12 28.14",
     "test_transfers_and_actor"),
    ("trace","audit_n","5.2 6.14 8.22 8.23 10.31 15.22 15.24 15.81 17.4 28.11",
     "test_scripts_and_replay test_rehashed_trace test_reject_false_retry_origin test_independent_reader_never_calls_primary"),
)

LIMITS = (
    ("CREDIT","6.3","DEV refunds CP after morale and retains incurred DP. No retroactive ruling"),
    ("SPLIT","17.25","Surrender with other shares or other occupants of the attacking hex"),
    ("MIXED","15.88","Individual defender threshold within a higher combined level"),
    ("BASIC","17.26","Other basic ratings, mixed formations or reversed exceptional ratio"),
    ("MATERIAL","17.55","Voluntary surrender involving equipment and destruction choices"),
    ("GUARDS","28.17","Escort, camps, prior POW occupancy, supply, escape and return"),
    ("ORIGIN","15.83","Fractional origin quotas"),
    ("FRACTION","15.83","Individual fractional shortfall and unequal remainders"),
    ("CAUSAL","9.35","Travel made possible by its own additional loss"),
    ("MOVER","8.23","Multiple active movers, extended paths, reactions or renewed movement after a quiet segment"),
    ("TARGET","15.25","Withheld shares, probes or more targets"),
    ("SUPPLY","11.21","Fresh ammunition assumed, inventory not charged"),
    ("HALF","6.27","Unadjudicated cohesion ties and fractional DP"),
    ("RETREAT","15.82","Voluntary AX alternatives to the standing order"),
    ("VACANCY","6.24","Vacancy RP after surrender, disabled survivors or continuing through vacancy"),
    ("WEATHER","5.2","Scripted acknowledgments including weather, transport and reorganization"),
    ("COMPOSITION","9.26","Twelve inherited brigade claims with unknown child records"),
    ("RECREATE","19.62","ADD-13 stays on hold"),
    ("PIN","15.29","SEP-033-1 remains on hold"),
    ("TABLE","15.79","Unprinted defender interval"),
    ("MORALE","17.4","Missing pair, unsupported levels"),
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
                                      "land-rules:25","land-rules:26","land-rules:27","land-rules:28","land-rules:40",
                                      "charts-shared:1","charts-shared:5","errata-1979-09:2"}
    refs.update("land-rules:"+str(r["page"]) for r in archive["rules"] if r["rule_id"] in ids)
    evidence = store.evidence(store.pages(),sorted(refs))
    episodes,samples = [],[]
    for name in game_n.CASES:
        row = game_n.run(p,name)
        audit = audit_n.verify(p,row)
        replay = game_n.replay(p,row)
        end = row["closing"]["cursor"]
        check(audit==replay==row["hash"] and end["node"]=="III.C" and end["os"]==2,"END")
        samples.append(dict(id=name,origin=row["source"],tip=row["hash"],audit_tip=audit,
                            replay_tip=replay,node=end["node"],version=end["version"],
                            last_state=digest(row["closing"])))
        episodes.append(row)
    retries = [audit_n.retry(p,r) for r in episodes if r["id"] in game_n.RETRIES]
    transfers = transfer_n.examples(p,episodes)
    audit_n.transfers(p,episodes,transfers)
    files = sorted([*BASE.glob("*.py"),*(BASE/"tests").glob("test_*.py")])
    source = {f.relative_to(BASE).as_posix():store.sha(f.read_bytes()) for f in files
              if f.name not in ("intake.py","cli.py","test_review.py")}
    lineage = p.parent["lineage"]
    rounds = [r for e in episodes for r in e["rounds"]]
    combats = [c for r in rounds for c in r["combats"]]
    summary = dict(profile=source_n.PROFILE,graph_hash=p.dp.graph.hash,population=len(lineage),
                   completed=sum(bool(r["closing_tip"]) for r in lineage),
                   blocked_samples=sum(not r["closing_tip"] for r in lineage),
                   samples=len(samples),retries=len(retries),transfers=len(transfers),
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
    return dict(format="land-split-assault/1",stage=NUM,parent=PARENT,profile=source_n.PROFILE,
                source_lock=archive["source_lock"],page_index=archive["page_index"],pins=archive["pins"],
                evidence=evidence,rights=archive["rights"],distribution="EXCLUDED",additional_build=source,
                readings={},strict="BLOCKED",holds=archive["holds"],rules_applied=0,engine_input=False,
                game_ready=False,new_approvals=0,new_applied=0,summary=summary,coverage=groups,issues=issues,
                lineage=lineage,gaps=p.gaps,samples=samples,episodes=episodes,retries=retries,transfers=transfers,
                addendum=p.parent["addendum"])


def build():
    return assemble(source_n.load())


def open_session(anchor,name):
    p = source_n.load()
    store.verify(sys.modules[__name__],assemble(p),anchor)
    return game_n.session(p,name)


def views(doc):
    return {"summary.csv":store.csv_bytes(("id","node","version","tip"),
            [(r["id"],r["node"],r["version"],r["tip"]) for r in doc["samples"]])}
