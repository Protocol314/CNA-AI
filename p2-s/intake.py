"""Private, versioned review of P2-S development scenarios."""
from pathlib import Path
import sys

import audit_s
import custody as store
from custody import check,digest
import game_s
import source_s

NUM = "P2-S"
BASE = Path(__file__).resolve().parent
LOCAL = source_s.LOCAL
DEST = LOCAL/"review-001"
PARENT = source_s.PARENT
CONTENT = "1471ffe890305c693a3cdbaee47add0db3aecf8b24b7e226326c31c03542966c"
TABLES = ("coverage","issues","lineage","gaps","samples","episodes")
GROUPS = (
    ("source","source_s","5.2 13.28 28.22","test_sealed_parent_private test_mixed_reopens_parent_target"),
    ("defense","battle_s","6.27 11.21 11.27 13.28 15.53 15.61 15.64 15.83 15.87 17.23 28.22",
     "test_mixed_rating_and_exposed_pool test_arrival_identity_and_zero_defense test_committed_penalty"),
    ("allocation","battle_s","13.28 15.71 15.73 15.74 15.77 15.82 15.83 15.85 15.86 15.87 15.89",
     "test_mixed_owner_loss_choice test_equal_distance_compatibility test_split_refusal_owner_ties test_fractional_priority_and_whole_shortfall test_split_shape_and_single_draw"),
    ("withdraw","roster_s","8.53 9.25 9.28 9.35 10.31 13.21 13.28 15.12 15.82",
     "test_mixed_reopens_parent_target test_joint_prefix_and_stationary_capacity test_stopped_units_count_on_later_steps test_route_canonical_authority test_routes_survivor_charges"),
    ("exposure","roster_s","15.82 15.83 28.13 28.17 28.22 28.23 28.24",
     "test_retaining_a_sentry test_repricing_can_remove_capture test_capture_does_not_restore_escaped_prisoners"),
    ("intake","transfer_s","28.11 28.12 28.13 28.14 28.17 28.21 28.22 28.23 28.24",
     "test_transfer_multi_source_and_donor test_shared_site_without_duplicate_guard test_unguarded_escape_uses_prisoner_contacts test_camp_limit_in_transit"),
    ("command","game_s","5.2 13.28 15.82 15.83 28.12 28.22",
     "test_gap_rejection_is_atomic test_mixed_retreat_and_transfer test_transfer_window_privacy_and_lock test_transfer_rejects_bad_path_and_double_spend"),
    ("second","check_battle_s","13.28 15.73 15.82 15.83 15.87 17.23 17.4",
     "test_second_reading test_split_refusal_owner_ties test_independent_replay"),
    ("receipt","check_transfer_s","28.11 28.12 28.14 28.22 28.23 28.24",
     "test_independent_replay test_forged_duplicate_route_and_missing_intake"),
    ("journal","audit_s","5.2 8.53 10.31 13.28 15.82 28.22 28.23",
     "test_independent_replay test_rehashed_journals test_forged_duplicate_route_and_missing_intake"),
)
LIMITS = (
    ("TARGET","13.28","No all-arrival defense or combat with several attacking origins"),
    ("ROLE","13.28","Prior arrivals pay and affect morale but supply neither strength nor size"),
    ("CLAIM","15.83","Prior arrivals in owner loss and prisoner choice pool"),
    ("PENALTY","15.87","Committed strength denominator excludes prior arrivals"),
    ("ROUND","15.82","Unequal shortfalls use weighted total and owner ties at largest remainder cutoff"),
    ("STACK","9.35","Simultaneous prefixes and checks before and after losses on clear ground only"),
    ("ROUTE","15.82","One supply sink and at most 4096 pre-loss plans"),
    ("TABLE","15.79","Unreadable predecessor cells still block"),
    ("DUTY","10.31","Inherited PIN interpretation and one AX target"),
    ("INBOUND","28.12","One batch per captor in AX then CW order with simple paths up to three entries"),
    ("DETAIL","28.22","New guard inherits donor expenditure and cohesion and leaves one line point"),
    ("JOIN","28.17","Shared stationary sentry only with same captor, no convoy"),
    ("CLOCK","28.24","No later water, training, transport or recapture"),
    ("EXIT","28.12","Transfer closes the combat fork before voluntary redeployment"),
    ("CREDIT","6.24","No subsequent recovery, advance or other engagements"),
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
    refs = set(p.previous["evidence"])|{"land-rules:14","land-rules:15","land-rules:17",
             "land-rules:18","land-rules:21","land-rules:40","errata-1979-09:1","errata-1979-09:2"}
    refs.update("land-rules:"+str(r["page"]) for r in archive["rules"] if r["rule_id"] in ids)
    evidence = store.evidence(store.pages(),sorted(refs))
    episodes,samples = [],[]
    for name in game_s.CASES:
        row = game_s.run(p,name)
        audit = audit_s.verify(p,row)
        replay = game_s.replay(p,row)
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
    summary = dict(profile=source_s.PROFILE,graph_hash=p.dp.graph.hash,population=len(lineage),
                   completed=sum(bool(r["closing_tip"]) for r in lineage),
                   blocked_samples=sum(not r["closing_tip"] for r in lineage),
                   samples=len(samples),battles=len(battles),decisions=len(events),
                   origins=len({r["origin"] for r in episodes}),parent_camps=len(camps),
                   parent_limits=len(p.previous["issues"]),positive_cells=180,
                   mandatory=sum(bool(r["report"]["mandatory"]) for r in episodes),
                   mixed=sum(bool(b["retired"]) for b in battles),
                   retreats=sum(any(b.get("paths",{}).values()) for b in battles),
                   refusals=sum("paths" in b and not any(b["paths"].values()) for b in battles),
                   splits=sum(len({tuple(v) for v in b.get("paths",{}).values()})>1 for b in battles),
                   transfers=sum(e["action"]=="TRANSFER" for e in events),
                   retained=sum(r["totals"].get("retained",0) for r in episodes),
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
    return dict(format="land-guard-split/1",stage=NUM,parent=PARENT,profile=source_s.PROFILE,
                source_lock=archive["source_lock"],page_index=archive["page_index"],pins=archive["pins"],
                evidence=evidence,rights=archive["rights"],distribution="EXCLUDED",additional_build=source,
                readings=p.previous["readings"].copy(),strict="BLOCKED",holds=archive["holds"],rules_applied=0,engine_input=False,
                game_ready=False,new_approvals=0,new_applied=0,summary=summary,coverage=groups,issues=issues,
                lineage=lineage,gaps=p.gaps,samples=samples,episodes=episodes,
                addendum=p.parent["addendum"])


def build():
    return assemble(source_s.load())


def _verified(anchor):
    p = source_s.load()
    doc = assemble(p)
    store.verify(sys.modules[__name__],doc,anchor)
    return p,doc


def open_session(anchor,key):
    p,_ = _verified(anchor)
    return game_s.sample(p,key)


def views(doc):
    return {"summary.csv":store.csv_bytes(("id","node","version","tip"),
            [(r["id"],r["node"],r["version"],r["tip"]) for r in doc["samples"]])}
