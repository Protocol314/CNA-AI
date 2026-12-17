"""Assemble private P2-H transcripts. Earlier provenance and holds remain immutable."""
from pathlib import Path
import sys

import audit_h
import custody as store
from custody import check,digest
import game_h
import source_h
import split_h

NUM = "P2-H"
BASE = Path(__file__).resolve().parent
LOCAL = source_h.LOCAL
DEST = LOCAL/"review-001"
PARENT = source_h.PARENT
CONTENT = "8301c99089aa1fd66e98b39189a45bc620958991f6ee8493bac7d18882dbddcc"
TABLES = ("coverage","issues","lineage","gaps","samples","episodes","stops")
GROUPS = (
    ("source","source_h","5.2 15.79 17.4",
     "test_parent_and_gaps test_gaps_cannot_be_filled"),
    ("orders","split_h","5.2 10.31 11.21 12.11 12.13 15.21 15.22 15.23 15.24 15.25 15.26",
     "test_shared_counter_and_two_required_hexes test_all_positive_splits_and_shared_price test_optional_support_and_shared_fan test_fan_geometry_and_changed_start test_reject_split_double_spend test_live_uneven_split_and_replay"),
    ("support","split_h","11.21 11.22 11.23 11.24 11.25 11.26 11.27 13.21 13.28 15.29",
     "test_back_choice_pin_and_held_screen test_pin_never_falls_through test_barrage_discount_is_local test_withheld_support_never_claims"),
    ("lock","split_h","5.2 15.22 15.25",
     "test_private_first_lock_and_stale_rejection test_reverse_seat_lock_and_replay test_forged_assignments_and_truncation"),
    ("capacity","withdraw_h","6.14 8.64 8.65 8.66 8.67 9.35 15.82",
     "test_shared_corridor_rechecks_capacity_at_every_step test_all_residual_capacities_and_target_orders test_entire_group_moves_or_stays_together test_independent_company_limit_also_applies_in_transit test_partial_prefix_before_blocked_step test_no_illegal_departure_or_backtracking test_interference_and_order test_legal_paths_depend_on_occupancy"),
    ("exit","withdraw_h","6.11 6.14 6.21 6.22 6.26 10.23 10.26 15.81 15.82",
     "test_all_prefixes_preserve_voluntary_accounts test_retreat_ends_only_the_departing_engagement test_enemy_occupancy_and_uncovered_zone test_only_friendly_combat_occupants_negate_zone test_unmodeled_surrender_on_entry_is_not_silently_skipped test_incapable_member_blocks_group test_fractional_overrun_is_not_treated_as_a_blocked_route test_unable_to_finish_movement_without_negative_budget"),
    ("corridor","withdraw_h","9.35 15.82",
     "test_endpoint_identity_and_stale_source test_symmetric_equal_length_supply_routes test_only_nearest_destinations_and_tied_routes test_reject_bad_context_and_unresolved_terrain test_uncertified_corridor_cannot_offer_partial_routes"),
    ("reserve","reserve_h","6.14 6.22 11.21 18.23 18.24 18.25 18.26",
     "test_batch_validates_all_before_returning_or_reusing_history test_mixed_is_explicit_and_atomic test_one_close_per_counter_across_cycles_and_targets test_mixed_prior_penalty_not_repeated test_two_role_matrix_in_one_or_two_windows test_exact_limits_and_failure_on_later_counter test_eligibility_and_collapse_after_extra_dp test_shape_duplicate_and_unknown_rejection test_shared_origin_projection_and_optional_participants"),
    ("results","game_h","6.27 9.26 9.28 15.28 15.52 15.53 15.61 15.63 15.71 15.73 15.79 17.21 17.22 17.23 17.27 17.4",
     "test_shared_pool_pays_once test_live_uneven_split_and_replay test_exact_half_is_atomic test_roll_stream_per_target_and_reverse_lock"),
    ("ledger","game_h","6.24 6.3 11.21 11.27 15.81 15.82 15.83 15.85 15.86 15.87",
     "test_two_contacts_survive test_double_vacancy_and_no_double_cost test_claim_reallocation_does_not_change_rolls test_barrage_discount_is_local"),
    ("seats","game_h","5.2 15.22 15.24 15.82 18.13",
     "test_duplicate_command_and_private_choice test_writer_serializes_racing_orders test_seat_ownership_duplicate_and_types"),
    ("audit","audit_h","5.2 6.27 11.21 15.24 15.82 15.85 17.4",
     "test_scripts_replay_and_audit test_rehashed_journal_changes test_blocked_path_with_rebuilt_command_chain"),
    ("independent","check_h","6.27 9.35 15.53 15.63 15.79 15.82 15.87 17.4",
     "test_scripts_replay_and_audit test_interference_and_order test_claim_reallocation_does_not_change_rolls"),
)

LIMITS = (
    ("PIN","15.29","SEP-033-1 and zero defense for an entirely pinned target"),
    ("TABLE","15.79","Unprinted defender interval"),
    ("MORALE","17.4","Missing ordered pair and levels outside transcribed range"),
    ("HALF","6.27","Exact halves of equal-largest cohesion levels"),
    ("SPLIT","15.24","One shared origin and two fixed targets only, single mandatory attacker per target"),
    ("EXIT","15.82","Direct clear paths only, no group splitting, displacement or forced surrender"),
    ("RESERVE","18.24","Mixed voluntary roles are an explicit development preflight only"),
    ("ROSTER","9.26","Elimination, brigade shell and mixed formations"),
    ("STATE","11.21","No precombat withdrawal, varied terrain, live logistics or air in this session"),
    ("ACCESS","5.2","Same-process scripted seats, no competitive isolation"),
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


def _stops(p):
    rows = []
    for name,k in game_h.PINNED.items():
        start,lock = game_h.prepare(p,name)
        raw,events = lock.raw(),lock.events
        check(lock.state.pinned==(k,) and lock.tip==split_h.audit(raw,events,p.second["combat"])
              and split_h.replay(p.dp,start,raw,events)==lock.tip,"PIN_REPLAY")
        try:
            game_h.Session(p,name)
        except ValueError as exc:
            check(str(exc)=="UNRESOLVED_SEP_033_1","STOP")
        else:
            raise ValueError("PIN_FELL_THROUGH")
        rows.append(dict(id=name,case="15.29",erratum="SEP-033-1",raw=raw,assignment=events,
                         tip=lock.tip,status="UNRESOLVED",node=lock.state.cursor.node))
    return rows


def assemble(p):
    archive = p.archive
    groups,issues = coverage(archive)
    ids = {k for g in groups for k in g["rule_ids"]}
    refs = set(p.parent["evidence"])|{"charts-shared:1","land-rules:28"}
    refs.update("land-rules:"+str(r["page"]) for r in archive["rules"] if r["rule_id"] in ids)
    evidence = store.evidence(store.pages(),sorted(refs))
    episodes,samples = [],[]
    for name in game_h.CASES:
        row = game_h.run(p,name)
        audit = audit_h.verify(p,row)
        replay = game_h.replay(p,row)
        closing = row["closing"]
        check(audit==replay==row["hash"] and closing["cursor"]["node"]=="III.H","END")
        episodes.append(row)
        samples.append(dict(id=name,origin=digest(row["raw"]),tip=row["hash"],audit_tip=audit,
                            replay_tip=replay,node="III.H",last_state=digest(closing),
                            version=closing["cursor"]["version"]))
    stops = _stops(p)
    results = [r for e in episodes for r in e["results"]]
    files = sorted([*BASE.glob("*.py"),*(BASE/"tests").glob("test_*.py")])
    source = {f.relative_to(BASE).as_posix():store.sha(f.read_bytes()) for f in files
              if f.name not in ("intake.py","cli.py","test_review.py")}
    lineage = p.parent["lineage"]
    summary = dict(profile=source_h.PROFILE,graph_hash=p.dp.graph.hash,population=len(lineage),
                   completed=sum(bool(r["closing_tip"]) for r in lineage),
                   blocked_samples=sum(not r["closing_tip"] for r in lineage),
                   samples=len(samples),new_stops=len(stops),targets=len(results),
                   assignments=sum(len(e["assignment"]) for e in episodes+stops),
                   decisions=sum(len(e["commands"]) for e in episodes),
                   raw_draws=sum(len(r["raw"]) for b in results for r in b["rolls"]),
                   departures=sum(bool(b["path"]) for b in results),
                   blocked_routes=sum(b["blocked"] for b in results),
                   engagements=sum(b["result"]["engaged"] for b in results),
                   groups=len(groups),rule_ids=len(ids),references=len(evidence),limitations=len(issues),
                   holds_unresolved=len(archive["holds"]),gaps={r["id"]:r["blocked"] for r in p.gaps},
                   ledger="PASS",replay="PASS",land_rules="PARTIAL",victory="NOT_RUN",full="BLOCKED")
    return dict(format="land-shared/1",stage=NUM,parent=PARENT,profile=source_h.PROFILE,
                source_lock=archive["source_lock"],page_index=archive["page_index"],pins=archive["pins"],
                evidence=evidence,rights=archive["rights"],distribution="EXCLUDED",additional_build=source,
                readings={},strict="BLOCKED",holds=archive["holds"],rules_applied=0,engine_input=False,
                game_ready=False,new_approvals=0,new_applied=0,summary=summary,coverage=groups,issues=issues,
                lineage=lineage,gaps=p.gaps,samples=samples,episodes=episodes,stops=stops)


def build():
    return assemble(source_h.load())


def open_session(anchor,name,*,reverse=False,plan=None):
    p = source_h.load()
    store.verify(sys.modules[__name__],assemble(p),anchor)
    return game_h.Session(p,name,reverse,plan)


def views(doc):
    return {"summary.csv":store.csv_bytes(("id","node","version","tip"),
            [(r["id"],r["node"],r["version"],r["tip"]) for r in doc["samples"]])}
