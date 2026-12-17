"""Private, versioned review of P2-W development scenarios."""
from pathlib import Path
import sys

import audit_w
import custody as store
from custody import check,digest
import scenarios_w
import game_w
import source_w

NUM = "P2-W"
BASE = Path(__file__).resolve().parent
LOCAL = source_w.LOCAL
DEST = LOCAL/"review-001"
PARENT = source_w.PARENT
CONTENT = "3fe147cb9e8114d6f9e6740857413760fef6867eb2e2a58df4b44c3166af71a8"
TABLES = ("coverage","issues","lineage","gaps","samples","episodes")
GROUPS = (
    ("inputs","source_w","5.2 8.22 28.11","test_source test_two_claims"),
    ("clock","game_w","5.2 6.14 8.22 8.23 15.81 17.21 17.25 28.11 28.12 28.13",
     "test_transfer_clock test_origin_and_owner test_two_claims"),
    ("formation","posts_w","8.64 8.68 28.11 28.12 28.21 28.22",
     "test_multi_origin test_free_placement test_contact_formation test_orphan_and_intake"),
    ("donor","posts_w","8.17 8.18 28.17 28.21 28.22 28.23",
     "test_orphan_survives test_orphan_reassignment test_legacy_return test_return_after_relief test_vacated_post"),
    ("entry","posts_w","28.12 28.23 28.24 28.25",
     "test_wait_is_off_map test_entry_only test_recapture_both_sides test_two_simultaneous_lots"),
    ("balance","posts_w","17.25 28.11 28.22 28.23 28.24 28.25",
     "test_no_double_credit test_duplicate_receipt test_exit_cost_carried"),
    ("escort","convoy_w","8.17 8.18 8.64 8.65 8.66 8.67 8.68 28.13 28.14 28.17 28.21 28.22 28.23",
     "test_orphan_escort test_escort_debit test_multiple_guard_links test_shared_cover_departure test_escort_capacity"),
    ("relief","convoy_w","8.68 28.17 28.22 28.23",
     "test_orphan_relief test_relief_identity test_return_after_relief test_escort_rollback"),
    ("intake_check","check_transfer_w","28.11 28.12 28.22 28.25",
     "test_orphan_reassignment test_recapture_both_sides test_free_placement"),
    ("escort_check","check_convoy_w","8.64 8.68 28.13 28.17 28.22 28.23",
     "test_recaptured_allowance test_escort_rollback test_escort_capacity test_escort_debit"),
    ("authority","game_w","5.2 28.11 28.13 28.25",
     "test_observation test_single_writer test_mutable_orders"),
    ("journal","audit_w","5.2 8.22 28.11 28.13 28.22 28.23 28.24 28.25",
     "test_forged test_truncation test_replay"),
)
LIMITS = (
    ("START","5.2","Known V inputs only. Earlier stage and parent decisions are not campaign setup"),
    ("CYCLE","8.22","V limits on repeat segments and clear terrain movement"),
    ("FRONT","10.31","One mandatory target at a time. Guard combat and split retreat remain outside W"),
    ("RESULT","15.82","V fixed refusal after combat. No interpolation or change to LOW or GAIN/HOLD"),
    ("INTAKE","28.12","Free placement up to three simple steps for original lots only"),
    ("COVER","28.17","Stationary shared coverage and minimum one guard are development decisions"),
    ("DONOR","28.22","One point remains with the donor. Preserve historical identity of a surviving guard"),
    ("SHIFT","8.68","Immediate detachment from contact and later relief use different windows"),
    ("ESCORT","28.13","Foot escort and one relief per captor. No trucks or off-map movement"),
    ("MOVE","8.17","One separate guard step at the start of initial G.1 per guard"),
    ("ENTRY","28.25","Empty-hex enemy entry only. No friendly rendezvous or mixed occupied entry"),
    ("CARRY","28.25","Same-stage recapture inherits lot expenditure, without a new free move"),
    ("WAIT","28.24","No new month, training, walk, water or supply settlement in this profile"),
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
    refs = set(p.v_review["evidence"])|{"land-rules:14","land-rules:15","land-rules:17",
             "land-rules:18","land-rules:21","land-rules:40","errata-1979-09:1","errata-1979-09:2"}
    refs.update("land-rules:"+str(r["page"]) for r in archive["rules"] if r["rule_id"] in ids)
    evidence = store.evidence(store.pages(),sorted(refs))
    episodes,samples = [],[]
    for name in scenarios_w.CASES:
        row = game_w.run(p,name)
        audit = audit_w.verify(p,row)
        replay = game_w.replay(p,row)
        check(audit==replay==row["hash"],"W_REPLAY")
        samples.append(dict(id=name,origin=row["origin"],tip=row["hash"],audit_tip=audit,
                            replay_tip=replay,node="DONE",version=len(row["commands"]),
                            last_state=digest(row["state"])))
        episodes.append(row)
    files = sorted([*BASE.glob("*.py"),*(BASE/"tests").glob("test_*.py")])
    source = {f.relative_to(BASE).as_posix():store.sha(f.read_bytes()) for f in files
              if f.name not in ("intake.py","cli.py","test_review.py")}
    lineage = p.parent["lineage"]
    events = [e for row in episodes for e in row["commands"]]
    turns = [t for r in episodes for t in r["state"]["rounds"]]
    battles = [t["battle"] for t in turns if t["battle"]]
    losses = [v for r in episodes for v in r["state"]["ledger"].values()]
    receipts = [x for r in episodes for x in r["state"]["receipts"].values()]
    summary = dict(transfers=len(receipts),original=sum(x["exit"]<0 for x in receipts),
                   recaptures=sum(x["exit"]>=0 for x in receipts),
                   recaptured_gross=sum(r["totals"]["recaptured"] for r in episodes),
                   held=sum(r["totals"]["held"] for r in episodes),
                   orphan_cases=sum(bool(r["state"]["orphaned"]) for r in episodes),
                   formations=sum(x["mode"]=="FORM" for x in receipts),
                   shared=sum(x["mode"]=="SHARE" for x in receipts),
                   escorts=sum(e["action"]=="ESCORT" for e in events),
                   reliefs=sum(e["action"]=="RELIEVE" for e in events),
                   returns=sum(e["action"]=="RETURN" for e in events),
                   guard_moves=sum(e["action"]=="GUARD" for e in events),
                   transitions=sum(len(r["trace"]) for r in episodes),
                   gains=sum(len(r["state"]["awards"]) for r in episodes),
                   gained_cases=sum(bool(r["state"]["awards"]) for r in episodes),
                   moves=sum(e["action"]=="MOVE" for e in events),
                   repeats=sum(e["action"]=="AGAIN" for e in events),
                   segments=len(turns),mandatory=sum(bool(t["report"]["mandatory"]) for t in turns),
                   compulsory_ax=sum(t["side"]=="AX" and bool(t["report"]["mandatory"]) for t in turns),
                   compulsory_cw=sum(t["side"]=="CW" and bool(t["report"]["mandatory"]) for t in turns),
                   sole_defender=sum(b["surrender"]==["AX"] for b in battles),
                   sole_attacker=sum(b["surrender"]==["CW"] for b in battles),
                   double=sum(len(b["surrender"])==2 for b in battles),
                   profile=source_w.PROFILE,graph_hash=p.dp.graph.hash,population=len(lineage),
                   completed=sum(bool(r["closing_tip"]) for r in lineage),
                   blocked_samples=sum(not r["closing_tip"] for r in lineage),
                   samples=len(samples),battles=len(battles),decisions=len(events),
                   origins=len({r["origin"] for r in episodes}),parent_episodes=len(p.v_review["episodes"]),
                   parent_limits=len(p.v_review["issues"]),positive_cells=180,
                   losses=sum(n for _,n,c in losses),captives=sum(c for _,n,c in losses),
                   raw_draws=sum(len(t["raw"]) for b in battles for t in b["rolls"]),
                   composition_holds=p.parent["summary"]["composition_holds"],addendum="HOLD",
                   groups=len(groups),rule_ids=len(ids),references=len(evidence),limitations=len(issues),
                   holds_unresolved=len(archive["holds"]),gaps={r["id"]:r["blocked"] for r in p.gaps},
                   ledger="PASS",replay="PASS",land_rules="PARTIAL",victory="NOT_RUN",full="BLOCKED")
    return dict(format="land-custody-chain/1",stage=NUM,parent=PARENT,profile=source_w.PROFILE,
                source_lock=archive["source_lock"],page_index=archive["page_index"],pins=archive["pins"],
                evidence=evidence,rights=archive["rights"],distribution="EXCLUDED",additional_build=source,
                readings=p.previous["readings"].copy(),strict="BLOCKED",holds=archive["holds"],rules_applied=0,engine_input=False,
                game_ready=False,new_approvals=0,new_applied=0,summary=summary,coverage=groups,issues=issues,
                lineage=lineage,gaps=p.gaps,samples=samples,episodes=episodes,
                addendum=p.parent["addendum"])


def build():
    return assemble(source_w.load())


def _verified(anchor):
    p = source_w.load()
    doc = assemble(p)
    store.verify(sys.modules[__name__],doc,anchor)
    return p,doc


def open_session(anchor,key):
    p,_ = _verified(anchor)
    return game_w.Session(p,key)


def views(doc):
    return {"summary.csv":store.csv_bytes(("id","node","version","tip"),
            [(r["id"],r["node"],r["version"],r["tip"]) for r in doc["samples"]])}
