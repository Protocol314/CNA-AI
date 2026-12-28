"""Private, versioned review of P2-X development scenarios."""
from pathlib import Path
import sys

import audit_x
import custody as store
from custody import check,digest
import scenarios_x
import game_x
import source_x

NUM = "P2-X"
BASE = Path(__file__).resolve().parent
LOCAL = source_x.LOCAL
DEST = LOCAL/"review-001"
PARENT = source_x.PARENT
CONTENT = "25cff3ed0a1a6c142df8c0f0929a88bc0db70b45810fdd86a393c58988d2723f"
TABLES = ("coverage","issues","lineage","gaps","samples","episodes")
GROUPS = (
    ("inputs","source_x","5.2 8.22 28.11","test_source test_both_owners"),
    ("assignment","game_x","10.31 15.16 15.21 15.22 15.23 15.24 15.25 15.26",
     "test_full_declaration test_order_locked test_optional"),
    ("cost","game_x","11.24 11.25 28.22","test_shared_origin test_overage"),
    ("guards","game_x","15.74 15.76 15.82 15.83 15.85 15.86 15.87 28.22 28.23",
     "test_guard_defense test_fallen test_refusal test_partial test_live_stream test_loss_before_travel"),
    ("paths","routes_x","9.25 9.35 10.23 10.26 15.82 15.83",
     "test_split test_product_includes_stand_partial_split_and_shared_prefix test_nearest_sink_and_locked_transit "
     "test_enemy_and_zone_need_preexisting_cover test_joint_capacity_applies_in_transit_and_after_loss"),
    ("arrival","check_routes_x","9.35 10.23 10.26 15.82 28.22",
     "test_shared_step_charges_only_new_overage_and_releases_links test_stationary_guard_keeps_assignment_and_engagement "
     "test_loss_removes_mover_xithout_resurrection test_invalid_scope_and_counter_list "
     "test_surviving_collapse_blocks_entire_posting"),
    ("vacancy","game_x","6.22 6.23 6.24 10.24","test_vacancy test_partial"),
    ("custody","game_x","28.11 28.12 28.13 28.17 28.22 28.23 28.24 28.25",
     "test_balance test_claim_barrier test_transfer_barrier test_escort test_share test_formation test_escape_tie"),
    ("authority","game_x","5.2 8.22 28.11","test_single_xriter test_observation test_mutable_orders"),
    ("journal","audit_x","5.2 15.21 15.82 28.11 28.22","test_forged test_truncation test_replay"),
)
LIMITS = (
    ("START","5.2","Two W endpoints and synthetic development formations only"),
    ("CYCLE","8.22","One stopped movement endpoint to the opponent handoff. No repeated segment"),
    ("FRONT","10.31","One or two mandatory hexes or one optional. No alternate discharge"),
    ("GUARD","28.22","Guard-only attack obligations remain unresolved"),
    ("LOCK","15.21","One whole line per target. Exclude arrival through a later target and reallocation"),
    ("ROUTE","15.82","At most four defenders on clear paths and 4096 route vectors"),
    ("ROUND","15.83","S refusal allocation, LOW rating ties and no interpolation"),
    ("GAIN","6.24","DEV applies vacancy gain to survivors after sole surrender"),
    ("ENTRY","28.25","No automatic entry into active escape lots during combat retreat"),
    ("INTAKE","28.12","W immediate intake and foot escorts. No truck or relief orders"),
    ("COVER","28.17","W stationary shared coverage and unique escape destination only"),
    ("WAIT","28.24","No month turnover, training, water or supply settlement"),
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
    refs = set(p.w_review["evidence"])|{"land-rules:14","land-rules:15","land-rules:17",
             "land-rules:18","land-rules:21","land-rules:40","errata-1979-09:1","errata-1979-09:2"}
    refs.update("land-rules:"+str(r["page"]) for r in archive["rules"] if r["rule_id"] in ids)
    evidence = store.evidence(store.pages(),sorted(refs))
    episodes,samples = [],[]
    for name in scenarios_x.CASES:
        row = game_x.run(p,name)
        audit = audit_x.verify(p,row)
        replay = game_x.replay(p,row)
        check(audit==replay==row["hash"],"X_REPLAY")
        samples.append(dict(id=name,origin=row["origin"],tip=row["hash"],audit_tip=audit,
                            replay_tip=replay,node="DONE",version=len(row["commands"]),
                            last_state=digest(row["state"])))
        episodes.append(row)
    files = sorted([*BASE.glob("*.py"),*(BASE/"tests").glob("test_*.py")])
    source = {f.relative_to(BASE).as_posix():store.sha(f.read_bytes()) for f in files
              if f.name not in ("intake.py","cli.py","test_review.py")}
    lineage = p.parent["lineage"]
    events = [e for row in episodes for e in row["commands"]]
    states = [row["state"] for row in episodes]
    turns = [t for s in states for t in s["rounds"][s["offset"]:]]
    battles = [t["battle"] for t in turns]
    claims = [entry for t in turns for plan in t["claims"].values() for entry in plan]
    receipts = [e["args"] for e in events if e["action"]=="TRANSFER"]
    summary = dict(transfers=len(receipts),formations=sum(a[1]=="FORM" for a in receipts),
                   shared=sum(a[1]=="SHARE" for a in receipts),posted=sum(a[1]=="POST" for a in receipts),
                   escaped=sum(a[1]=="ESCAPE" for a in receipts),
                   escorts=sum(e["action"]=="ESCORT" for e in events),
                   transitions=sum(len(r["trace"]) for r in episodes),
                   dual=sum(len(s["report"]["mandatory"])==2 for s in states),
                   mandatory=sum(len(s["report"]["mandatory"]) for s in states),
                   origins_charged=sum(len(s["paid"]) for s in states),
                   guarded=sum(any(k.startswith("g") for k in t["aliases"]) for t in turns),
                   fallen=sum(len(s["fallen"]) for s in states),
                   guard_captured=sum(s["ledger"][k][2] for s in states for k in s["fallen"]),
                   routed=sum(bool(t["route"]) for t in turns),
                   split=sum(len({tuple(path) for _,path in t["route"]})>1 for t in turns),
                   two_destinations=sum(len({path[-1] for _,path in t["route"] if path})>1 for t in turns),
                   first_ax=sum(row["active"]=="AX" for row in episodes),
                   first_cw=sum(row["active"]=="CW" for row in episodes),
                   profile=source_x.PROFILE,graph_hash=p.dp.graph.hash,population=len(lineage),
                   completed=sum(bool(r["closing_tip"]) for r in lineage),
                   blocked_samples=sum(not r["closing_tip"] for r in lineage),
                   samples=len(samples),battles=len(battles),decisions=len(events),
                   origins=len({r["origin"] for r in episodes}),parent_episodes=len(p.w_review["episodes"]),
                   parent_limits=len(p.w_review["issues"]),positive_cells=180,
                   losses=sum(n for _,n,c in claims),captives=sum(c for _,n,c in claims),
                   raw_draws=sum(len(t["raw"]) for b in battles for t in b["rolls"]),
                   composition_holds=p.parent["summary"]["composition_holds"],addendum="HOLD",
                   groups=len(groups),rule_ids=len(ids),references=len(evidence),limitations=len(issues),
                   holds_unresolved=len(archive["holds"]),gaps={r["id"]:r["blocked"] for r in p.gaps},
                   ledger="PASS",replay="PASS",land_rules="PARTIAL",victory="NOT_RUN",full="BLOCKED")
    return dict(format="land-multi-guard/1",stage=NUM,parent=PARENT,profile=source_x.PROFILE,
                source_lock=archive["source_lock"],page_index=archive["page_index"],pins=archive["pins"],
                evidence=evidence,rights=archive["rights"],distribution="EXCLUDED",additional_build=source,
                readings=p.previous["readings"].copy(),strict="BLOCKED",holds=archive["holds"],rules_applied=0,engine_input=False,
                game_ready=False,new_approvals=0,new_applied=0,summary=summary,coverage=groups,issues=issues,
                lineage=lineage,gaps=p.gaps,samples=samples,episodes=episodes,
                addendum=p.parent["addendum"])


def build():
    return assemble(source_x.load())


def _verified(anchor):
    p = source_x.load()
    doc = assemble(p)
    store.verify(sys.modules[__name__],doc,anchor)
    return p,doc


def open_session(anchor,key):
    p,_ = _verified(anchor)
    return game_x.Session(p,key)


def views(doc):
    return {"summary.csv":store.csv_bytes(("id","node","version","tip"),
            [(r["id"],r["node"],r["version"],r["tip"]) for r in doc["samples"]])}
