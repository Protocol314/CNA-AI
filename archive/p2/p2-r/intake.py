"""Private, versioned review of P2-R development scenarios."""
from pathlib import Path
import sys

import audit_r
import custody as store
from custody import check,digest
import game_r
import source_r

NUM = "P2-R"
BASE = Path(__file__).resolve().parent
LOCAL = source_r.LOCAL
DEST = LOCAL/"review-001"
PARENT = source_r.PARENT
CONTENT = "8c636fc9d33a5b2e5ea82cd2cafe2e48ab03acac5a91ba324fd897a84b5abe3d"
TABLES = ("coverage","issues","lineage","gaps","samples","episodes")
GROUPS = (
    ("source","source_r","5.2 17.23 17.24 17.4 28.22",
     "test_parent_authentication_and_copy test_positive_morale_boundaries test_profile_is_private"),
    ("duty","roster_r","8.53 10.11 10.15 10.31 13.1 13.21 13.28 15.12",
     "test_reaction_is_not_barrage_pin test_prior_commitment_is_individual test_remaining_pressure_recomputed_after_departure test_retreat_arrival_excluded"),
    ("defense","battle_r","6.27 11.21 11.27 15.53 15.61 15.64 17.23 17.24 28.22",
     "test_guard_defense_invoice test_net_line_strength_and_guard_choice test_guard_surrender_and_cost_exhaustion test_typed_battle_and_geometry test_tie_and_stream_coordinates"),
    ("damage","battle_r","15.71 15.73 15.74 15.77 15.82 15.83 15.85 15.86 15.89",
     "test_refusal_and_captures test_route_without_reroll test_guard_only_source_and_shared_reserve"),
    ("retreat","roster_r","9.25 9.28 9.35 15.82 28.13 28.23",
     "test_forced_retreat_reprices_without_new_roll test_pre_and_post_capacity test_route_owner_and_illegal_paths"),
    ("coverage","roster_r","28.11 28.13 28.14 28.17 28.21 28.22 28.23 28.24",
     "test_loss_owner_decides_last_sentry test_guard_only_source_and_shared_reserve test_post_return_and_reoccupation"),
    ("redeploy","game_r","8.17 8.65 8.68 10.24 15.81 28.22",
     "test_contact_and_voluntary_ledger test_no_double_redeployment test_engagement_blocks_reassignment"),
    ("command","game_r","5.2 15.83 28.22",
     "test_authority_and_stale_input test_hidden_claim_and_reverse test_gap_rejection_keeps_both_clocks"),
    ("second","check_battle_r","15.73 15.82 15.83 17.23 17.4 28.22",
     "test_positive_morale_boundaries test_gap_rejection_keeps_both_clocks test_independent_replay"),
    ("journal","audit_r","8.53 10.31 13.28 15.82 28.22 28.23",
     "test_independent_replay test_rehashed_records test_hidden_claim_and_reverse"),
)
LIMITS = (
    ("PIN","8.53","Individual announcement released when that guard withdraws, distinct from barrage pin"),
    ("TARGET","13.28","Block targets containing earlier retreat arrivals pending split loss and defense pools"),
    ("DUTY","10.31","One active AX infantry unit and one target only"),
    ("GUARD","28.22","Guard companies defend only, no offensive contribution or supply ledger"),
    ("ROUTE","15.82","Joint retreat towards fixed local supply site only, no individual routings"),
    ("STACK","9.35","Require capacity before and after loss, no recovery of precluded routes"),
    ("COHESION","6.27","Low endpoint for tied levels, no special morale bonus"),
    ("TABLE","15.79","Earlier unreadable table cells remain blocked"),
    ("CREDIT","6.24","Subsequent recovery and advance outside this handoff"),
    ("REDEPLOY","8.23","Separate subsequent CW window with one voluntary step per guard"),
    ("JOIN","28.17","One common sentry at rest, no escort or reinforcement in this window"),
    ("RETURN","28.22","Reassignment timing, guard carrying expense and cohesion back to donor"),
    ("TRANSFER","28.12","New prisoners remain in the combat ledger pending authorized placement"),
    ("CLOCK","28.24","Immediate escape receipts only, later water, training and recapture held"),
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
    for name in game_r.CASES:
        row = game_r.run(p,name)
        audit = audit_r.verify(p,row)
        replay = game_r.replay(p,row)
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
    summary = dict(profile=source_r.PROFILE,graph_hash=p.dp.graph.hash,population=len(lineage),
                   completed=sum(bool(r["closing_tip"]) for r in lineage),
                   blocked_samples=sum(not r["closing_tip"] for r in lineage),
                   samples=len(samples),battles=len(battles),decisions=len(events),
                   origins=len({r["origin"] for r in episodes}),parent_camps=len(camps),
                   parent_limits=len(p.parent["issues"]),positive_cells=180,
                   mandatory=sum(bool(r["report"]["mandatory"]) for r in episodes),
                   retreats=sum(bool(b.get("route")) for b in battles),
                   refusals=sum("route" in b and not b["route"] for b in battles),
                   withdrawals=sum(e["action"]=="RETREAT" for e in events),
                   returns=sum(e["action"]=="RETURN" for e in events),
                   moves=sum(e["action"]=="MOVE" for e in events),
                   reassignments=sum(e["action"]=="POST" for e in events),
                   new_escapes=sum(len(r["state"]["lots"])-len(camps[r["origin"]]["lots"]) for r in episodes),
                   guard_losses=sum(k.startswith("g") for r in episodes for k in r["state"]["losses"]),
                   guard_captures=sum(c for r in episodes for k,(_,c) in r["state"]["losses"].items()
                                      if k.startswith("g")),
                   losses=sum(r["totals"]["lost"] for r in episodes),
                   captives=sum(r["totals"]["captured"] for r in episodes),
                   raw_draws=sum(len(t["raw"]) for b in battles for t in b["rolls"]),
                   composition_holds=p.parent["summary"]["composition_holds"],addendum="HOLD",
                   groups=len(groups),rule_ids=len(ids),references=len(evidence),limitations=len(issues),
                   holds_unresolved=len(archive["holds"]),gaps={r["id"]:r["blocked"] for r in p.gaps},
                   ledger="PASS",replay="PASS",land_rules="PARTIAL",victory="NOT_RUN",full="BLOCKED")
    return dict(format="land-guard-combat/1",stage=NUM,parent=PARENT,profile=source_r.PROFILE,
                source_lock=archive["source_lock"],page_index=archive["page_index"],pins=archive["pins"],
                evidence=evidence,rights=archive["rights"],distribution="EXCLUDED",additional_build=source,
                readings=source_r.PINS.copy(),strict="BLOCKED",holds=archive["holds"],rules_applied=0,engine_input=False,
                game_ready=False,new_approvals=0,new_applied=0,summary=summary,coverage=groups,issues=issues,
                lineage=lineage,gaps=p.gaps,samples=samples,episodes=episodes,
                addendum=p.parent["addendum"])


def build():
    return assemble(source_r.load())


def _verified(anchor):
    p = source_r.load()
    doc = assemble(p)
    store.verify(sys.modules[__name__],doc,anchor)
    return p,doc


def open_session(anchor,key):
    p,_ = _verified(anchor)
    return game_r.sample(p,key)


def views(doc):
    return {"summary.csv":store.csv_bytes(("id","node","version","tip"),
            [(r["id"],r["node"],r["version"],r["tip"]) for r in doc["samples"]])}
