"""Private P2-J review. Prior transcripts and all unresolved branches are immutable."""
from pathlib import Path
import sys

import audit_j
import drill_j
import rebuild_j
import custody as store
from custody import check,digest
import game_j
import holds_j
import source_j

NUM = "P2-J"
BASE = Path(__file__).resolve().parent
LOCAL = source_j.LOCAL
DEST = LOCAL/"review-001"
PARENT = source_j.PARENT
CONTENT = "4ba26e55ec0ba7261da2713cb564b104ed47ebdcb84d46ca47495af3c1614474"
TABLES = ("coverage","issues","lineage","gaps","samples","episodes","rechecks","organization","rebuilt")
GROUPS = (
    ("source","source_j","5.2 15.79 17.4 19.62",
     "test_parent_gaps"),
    ("lock","prepare_j","5.2 10.31 11.21 15.21 15.22 15.23 15.24 15.25",
     "test_replay_and_secondary test_removal_on_both_sides"),
    ("org","org_j","19.11 19.12 19.13 19.14 19.21 19.22 19.23 19.26 19.28 19.31 19.41 19.42 19.66 19.67",
     "test_dead_child_releases_slot_without_revival test_parent_loss_releases_both_attached_and_detached_survivors test_detached_relation_retains_slot_and_cannot_join_remotely test_no_cross_side_parent_cycle_lost_or_duplicate_key test_reorganization_control_and_no_silent_transfer test_atomic_rejection_and_immutable_input test_cadre_accepts_certified_slots_after_all_children_lost test_substitutes_cannot_double_book_one_vacancy test_detach_reattach_already_assigned_and_reject_overage"),
    ("size","org_j","9.11 9.12 9.21 9.22 9.25 9.26 9.27 9.28 9.4 19.41",
     "test_empty_cadre_stack_and_unverified_structure test_battalion_half_is_not_below_half test_brigade_with_two_organic_slots test_brigade_three_slots_and_empty_cadre test_cadre_accepts_certified_slots_after_all_children_lost"),
    ("replace","org_j","19.61 19.62 19.63 19.66 19.67 19.68 20.41 20.43 20.48 20.49",
     "test_replacement_points_are_consumed_and_charged_once test_pool_restrictions_and_missing_recipient test_independent_replenishment_and_parent_limits"),
    ("drill","drill_j","9.26 9.27 19.21 19.42 19.66 19.67 19.68 20.41",
     "test_organization_drill"),
    ("restore","rebuild_j","9.14 9.25 9.26 9.28 9.4 19.68 20.49",
     "test_rebuild_rechecks_space_before_debit"),
    ("capacity","retreat_j","6.14 8.64 8.65 8.66 8.67 9.14 9.25 9.28 9.35 9.4 15.82",
     "test_pre_and_post_capacity_differs_on_removal test_surviving_reduced_counter_changes_transit_and_stop_capacity test_effective_stack_requires_a_consistent_shell test_company_limit_can_close_a_previously_open_corridor test_dead_origin_still_constrains_direction_without_zone_or_account test_eliminated_members_do_not_consume_combination_budget test_result_is_independent_of_storage_order_and_active_side test_empty_defense_and_empty_board test_all_survival_subsets_match_fresh_live_board_when_origins_intact test_same_corridor_capacity_for_every_screen_size_and_live_count"),
    ("eligibility","retreat_j","6.11 6.21 6.22 6.26 8.62 9.35 10.23 10.26 15.81 15.82",
     "test_charges_and_collapse_use_post_loss_accounts test_dead_units_cannot_restore_a_capability_budget_or_consume_it test_covering_zone_and_enemy_occupancy_remain_effective test_removed_counter_links_must_be_clean_before_retreat test_illegal_post_loss_changes_cannot_create_a_free_path test_plan_requires_exact_live_roster_and_disjoint_branches test_origin_and_profile_must_be_certified_before_any_losses"),
    ("combat","battle_j","6.24 6.27 9.26 9.28 9.35 11.21 15.53 15.61 15.71 15.77 15.81 15.82 15.83 15.85 15.86 15.87 19.62",
     "test_removal_on_both_sides test_exact_half_and_below_half test_claim_changes_capacity test_no_phantom_engagement test_prisoners_are_included test_route_identity_even_when_count_unchanged test_refusal_does_not_create_travel"),
    ("owner","game_j","5.2 15.22 15.82 15.83 18.13",
     "test_atomic_commands_and_privacy test_rehashed_changes"),
    ("holds","holds_j","9.26 9.27 9.28 15.82 15.83 19.31",
     "test_claim_inventory test_witness_ambiguity test_mutated_witness test_claim_identity test_parent_binding test_audit_is_independent"),
    ("handoff","check_lock_j","5.2 10.31 15.21 15.24",
     "test_replay_and_secondary test_rehashed_changes"),
    ("audit","audit_j","6.24 9.26 9.28 9.35 15.53 15.81 15.82 15.83 15.85 15.87",
     "test_replay_and_secondary test_rehashed_changes test_route_identity_even_when_count_unchanged"),
)

LIMITS = (
    ("PARENT","9.26","Prior brigades lack assigned battalion strengths and attachment history"),
    ("PROVISIONAL","9.27","Unassigned attachments and additional slots outside the certified pair"),
    ("DIVISION","9.28","Divisions, special categories and organization trees beyond two levels"),
    ("RECREATE","19.62","Incomplete ADD-13 remains HOLD. No recreation from zero"),
    ("HQ","19.63","Rebuilding lost HQ and cadre eligibility"),
    ("REPLENISH","19.68","Odd points, detached recipients, overage or missing provenance"),
    ("STOCK","20.41","Lost recipient and replacement reassignment"),
    ("RESTACK","9.14","Excess after proposed reconstitution needs separate stacking ruling"),
    ("TIMING","15.82","Ordering of losses versus mandatory retreat outside fixed travel choices"),
    ("MIXED","15.83","Mixed shortfalls, origin remainders, heterogeneous or partly committed formations"),
    ("PIN","15.29","Fully pinned defense under SEP-033-1"),
    ("TABLE","15.79","Unprinted defender interval"),
    ("MORALE","17.4","Omitted pair and levels outside the private reading"),
    ("HALF","6.27","Exact halves of equal-largest cohesion levels"),
    ("ACCESS","5.2","Single process, no competitive isolation"),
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
    rechecks = holds_j.review(p)
    check(holds_j.audit(p.parent,rechecks)==digest(rechecks),"RECHECK")
    ids = {k for g in groups for k in g["rule_ids"]}
    refs = set(p.parent["evidence"])|{"charts-shared:2","charts-shared:6","charts-cw:24",
                                    "land-rules:16","land-rules:29","land-rules:30","land-rules:31"}
    refs.update("land-rules:"+str(r["page"]) for r in archive["rules"] if r["rule_id"] in ids)
    evidence = store.evidence(store.pages(),sorted(refs))
    episodes,samples = [],[]
    for name in game_j.CASES:
        row = game_j.run(p,name)
        audit = audit_j.verify(p,row)
        replay = game_j.replay(p,row)
        closing = row["closing"]
        check(audit==replay==row["hash"] and closing["cursor"]["node"]=="III.H","END")
        episodes.append(row)
        samples.append(dict(id=name,origin=digest(row["raw"]),tip=row["hash"],audit_tip=audit,
                            replay_tip=replay,node="III.H",last_state=digest(closing),
                            version=closing["cursor"]["version"]))
    organization = drill_j.run(p.dp.movement)
    drill_j.audit(p.dp.movement,organization)
    rebuilt = rebuild_j.snapshots(p.dp.movement,episodes)
    rebuild_j.audit(p.dp.movement,episodes,rebuilt)
    files = sorted([*BASE.glob("*.py"),*(BASE/"tests").glob("test_*.py")])
    source = {f.relative_to(BASE).as_posix():store.sha(f.read_bytes()) for f in files
              if f.name not in ("intake.py","cli.py","test_review.py")}
    lineage = p.parent["lineage"]
    battles = [r["battle"] for r in episodes]
    summary = dict(profile=source_j.PROFILE,graph_hash=p.dp.graph.hash,population=len(lineage),
                   completed=sum(bool(r["closing_tip"]) for r in lineage),
                   blocked_samples=sum(not r["closing_tip"] for r in lineage),
                   samples=len(samples),assignments=sum(len(e["assignment"]) for e in episodes),
                   decisions=sum(len(e["commands"]) for e in episodes),
                   raw_draws=sum(len(r["raw"]) for e in episodes for r in e["battle"]["rolls"]),
                   steps=sum(len(b["movement"]) for b in battles),
                   removed=sum(len(e["closing"]["removed"]) for e in episodes),
                   reduced=sum(u["size"]=="company" for e in episodes for u in e["closing"]["units"].values()),
                   changed=sum(b["capacity"]["prior"]!=b["capacity"]["current"] for b in battles),
                   organization=len(organization),rebuilt=sum(r["status"]=="APPLIED_DEV" for r in rebuilt),
                   rebuild_holds=sum(r["status"]!="APPLIED_DEV" for r in rebuilt),
                   rechecked=len(rechecks),composition_holds=len(rechecks),addendum="HOLD",
                   groups=len(groups),rule_ids=len(ids),references=len(evidence),limitations=len(issues),
                   holds_unresolved=len(archive["holds"]),gaps={r["id"]:r["blocked"] for r in p.gaps},
                   ledger="PASS",replay="PASS",land_rules="PARTIAL",victory="NOT_RUN",full="BLOCKED")
    return dict(format="land-reconstitute/1",stage=NUM,parent=PARENT,profile=source_j.PROFILE,
                source_lock=archive["source_lock"],page_index=archive["page_index"],pins=archive["pins"],
                evidence=evidence,rights=archive["rights"],distribution="EXCLUDED",additional_build=source,
                readings={},strict="BLOCKED",holds=archive["holds"],rules_applied=0,engine_input=False,
                game_ready=False,new_approvals=0,new_applied=0,summary=summary,coverage=groups,issues=issues,
                lineage=lineage,gaps=p.gaps,samples=samples,episodes=episodes,rechecks=rechecks,
                organization=organization,rebuilt=rebuilt,addendum=source_j.addendum())


def build():
    return assemble(source_j.load())


def open_session(anchor,name,*,reverse=False):
    p = source_j.load()
    store.verify(sys.modules[__name__],assemble(p),anchor)
    return game_j.Session(p,name,reverse)


def views(doc):
    return {"summary.csv":store.csv_bytes(("id","node","version","tip"),
            [(r["id"],r["node"],r["version"],r["tip"]) for r in doc["samples"]])}
