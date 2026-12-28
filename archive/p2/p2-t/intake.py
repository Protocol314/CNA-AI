"""Private, versioned review of P2-T development scenarios."""
from pathlib import Path
import sys

import audit_t
import custody as store
from custody import check,digest
import game_t
import source_t

NUM = "P2-T"
BASE = Path(__file__).resolve().parent
LOCAL = source_t.LOCAL
DEST = LOCAL/"review-001"
PARENT = source_t.PARENT
CONTENT = "ac945a96104235f3307f9afa76c913a695bca552664a0e760e58ee7262b13a2c"
TABLES = ("coverage","issues","lineage","gaps","samples","episodes")
GROUPS = (
    ("source","source_t","5.2 8.25 15.23 28.12","test_private_parent_receipt test_identical_parent_not_mutated"),
    ("escort","escort_t","8.17 8.64 8.65 28.13 28.14 28.17 28.21 28.22 28.23",
     "test_convoy_budget_does_not_reset test_convoy_combined_site_limit test_escort_rejects_bad_owner_route_and_composition test_guard_voluntary_and_collapse_edges test_sep_056_departure_excess"),
    ("relief","escort_t","6.27 9.35 28.11 28.17 28.22 28.23 28.24",
     "test_escort_shared_leave_and_relief test_empty_intake_cannot_launch test_last_escort_uncovers_old_group test_relief_by_line_reserves_one_toe test_relief_same_site_guard_and_donor_checks"),
    ("arrival","battle_t","8.17 13.1 13.21 13.22 13.23 13.24 13.26 13.28 15.12 15.29 15.54",
     "test_all_arrivals_without_dice test_all_arrival_refusal_loss test_pre_assault_ownership_and_engaged_lock test_guard_transfer_before_automatic"),
    ("loss","battle_t","9.35 11.21 11.27 13.28 15.29 15.82 15.83 15.87",
     "test_two_arrivals_refusal_and_split test_all_arrival_refusal_loss test_arrival_mixed_and_next_segment"),
    ("repeat","game_t","8.25 15.16 15.23 15.73 15.81 15.82 15.83 28.22",
     "test_arrival_mixed_and_next_segment test_convoy_then_replacement_reengage test_donor_reprices_followup test_new_guard_casualty_and_origin"),
    ("receipt","intake_t","15.85 15.86 28.11 28.12 28.14 28.17 28.22 28.23 28.24",
     "test_second_capture_site_and_escape test_opposite_captor_new_detail test_hidden_claim_and_required_receipt"),
    ("authority","game_t","5.2 8.17 15.23 28.13 28.22",
     "test_one_relief_and_four_steps test_guard_privacy_version_and_terminal test_gap_preserves_ancestry_and_rng"),
    ("check","check_escort_t","28.13 28.14 28.17 28.22 28.23 28.24",
     "test_independent_replay test_forged_missing_transfer_and_duplicate_escort"),
    ("journal","audit_t","5.2 8.25 13.28 15.29 15.82 28.22 28.23",
     "test_independent_replay test_rehashed_records test_forged_missing_transfer_and_duplicate_escort"),
)
LIMITS = (
    ("WINDOW","8.25","A bounded convoy and subsequent optional assault, no general scheduler or stage reset"),
    ("LOCK","15.81","Existing engagement stays locked until another result or future stage transition"),
    ("RETIRE","13.21","At most two CW counters enter the same adjacent clear destination"),
    ("CONTACT","13.22","No contact surcharge outside hostile control on this withdrawal"),
    ("EMPTY","15.29","Treat all retreat arrivals as zero allocation, not intrinsically unrated units"),
    ("PENALTY","15.87","Zero commitment gets fixed disorganization without an additional percentage test"),
    ("ROUND","15.82","Inherited S weighted refusal losses and largest-remainder ties"),
    ("TABLE","15.79","Unresolved CRT or morale cells stop the declaration atomically"),
    ("SINK","15.82","One supply destination and conservative capacity checks"),
    ("CONVOY","28.13","One newly received batch and four clear steps, stationary settlement at each entry"),
    ("POST","28.22","One exchange per handoff, new guard inherits paid CP and cohesion"),
    ("SHARE","28.17","Sentries shared only when stationary, corrected 1:5 escort ratio"),
    ("SECOND","28.12","Subsequent immediate intake closes this fork, no third engagement"),
    ("WATER","28.24","No later water, training or recapture clock"),
    ("OTHER","15.16","No other attacking origin, reaction, recovery or advance in this profile"),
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
    for name in game_t.CASES:
        row = game_t.run(p,name)
        audit = audit_t.verify(p,row)
        replay = game_t.replay(p,row)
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
    origins = {r["id"]:r["state"] for r in p.previous["episodes"]}
    summary = dict(profile=source_t.PROFILE,graph_hash=p.dp.graph.hash,population=len(lineage),
                   completed=sum(bool(r["closing_tip"]) for r in lineage),
                   blocked_samples=sum(not r["closing_tip"] for r in lineage),
                   samples=len(samples),battles=len(battles),decisions=len(events),
                   origins=len({r["origin"] for r in episodes}),parent_camps=len(camps),
                   parent_limits=len(p.previous["issues"]),positive_cells=180,
                   parent_episodes=len(origins),automatic=sum(bool(b.get("automatic")) for b in battles),
                   mixed=sum(bool(b["retired"]) and not b.get("automatic") for b in battles),
                   splits=sum(len({tuple(v) for v in b.get("paths",{}).values()})>1 for b in battles),
                   transfers=sum(e["action"]=="TRANSFER" for e in events),
                   withdrawals=sum(e["action"]=="RETIRE" for e in events),
                   escorts=sum(e["action"]=="ESCORT" for e in events),
                   reliefs=sum(e["action"]=="RELIEVE" for e in events),
                   new_escapes=sum(len(r["state"]["lots"])-len(origins[r["origin"]]["lots"]) for r in episodes),
                   guard_losses=sum(k not in ("r","b","c") for r in episodes for k in r["state"].get("fresh",{})),
                   losses=sum(n for r in episodes for n,c in r["state"].get("fresh",{}).values()),
                   captives=sum(r["totals"]["new_captives"] for r in episodes),
                   raw_draws=sum(len(t["raw"]) for b in battles for t in b["rolls"]),
                   composition_holds=p.parent["summary"]["composition_holds"],addendum="HOLD",
                   groups=len(groups),rule_ids=len(ids),references=len(evidence),limitations=len(issues),
                   holds_unresolved=len(archive["holds"]),gaps={r["id"]:r["blocked"] for r in p.gaps},
                   ledger="PASS",replay="PASS",land_rules="PARTIAL",victory="NOT_RUN",full="BLOCKED")
    return dict(format="land-guard-convoy/1",stage=NUM,parent=PARENT,profile=source_t.PROFILE,
                source_lock=archive["source_lock"],page_index=archive["page_index"],pins=archive["pins"],
                evidence=evidence,rights=archive["rights"],distribution="EXCLUDED",additional_build=source,
                readings=p.previous["readings"].copy(),strict="BLOCKED",holds=archive["holds"],rules_applied=0,engine_input=False,
                game_ready=False,new_approvals=0,new_applied=0,summary=summary,coverage=groups,issues=issues,
                lineage=lineage,gaps=p.gaps,samples=samples,episodes=episodes,
                addendum=p.parent["addendum"])


def build():
    return assemble(source_t.load())


def _verified(anchor):
    p = source_t.load()
    doc = assemble(p)
    store.verify(sys.modules[__name__],doc,anchor)
    return p,doc


def open_session(anchor,key):
    p,_ = _verified(anchor)
    return game_t.sample(p,key)


def views(doc):
    return {"summary.csv":store.csv_bytes(("id","node","version","tip"),
            [(r["id"],r["node"],r["version"],r["tip"]) for r in doc["samples"]])}
