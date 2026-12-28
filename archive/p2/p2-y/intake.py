"""Private, versioned review of P2-Y development scenarios."""
from pathlib import Path
import sys

import audit_y
import custody as store
from custody import check,digest
import scenarios_y
import game_y
import source_y

NUM = "P2-Y"
BASE = Path(__file__).resolve().parent
LOCAL = source_y.LOCAL
DEST = LOCAL/"review-001"
PARENT = source_y.PARENT
CONTENT = "a871a7b8513072182ba1cac5a84a0cc29d2a83fc9557d492b616cc60018ce0c9"
TABLES = ("coverage","issues","lineage","gaps","samples","episodes")
GROUPS = (
    ("inputs","source_y","5.2 8.22 28.11","test_source test_stage_closure"),
    ("repeat","game_y","8.17 8.22 8.23 8.25 8.64 8.68 10.24 10.31 15.16 15.21 15.22 15.23 15.24 15.26",
     "test_both_fronts test_live_duty test_optional test_repeat_limit test_swap_persists test_any_assault"),
    ("advance","game_y","6.22 6.23 6.24 8.17 8.23 10.24","test_advance test_cycle_cost"),
    ("arrival","battle_y","9.35 10.23 10.26 13.28 15.14 15.74 15.82 15.83 28.22",
     "test_guard_arrival test_three_lines test_dead_arrival test_arrival_links test_fresh_commitment test_route_bounds"),
    ("charges","check_battle_y","11.24 11.25 11.27 15.14 15.83 15.85 15.86 15.87",
     "test_defense_cap test_guard_arrival test_three_lines test_cycle_cost"),
    ("entry","arrival_y","28.11 28.12 28.13 28.17 28.22 28.23 28.24 28.25",
     "test_entry_simultaneous test_entry_tick_order test_entry_mixed_occupancy test_entry_casualty_and_standing "
     "test_entry_wait_and_new_exit test_entry_transit test_entry_friendly_hold test_entry_capacity test_entry_cost "
     "test_entry_reissue test_entry_requires_movement"),
    ("intake","game_y","15.83 28.11 28.12 28.13 28.22 28.23 28.24 28.25",
     "test_retreat_entry test_entry_barrier test_casualty_cannot_enter test_overlapping_intakes "
     "test_combined test_escort test_no_double_count"),
    ("authority","game_y","5.2 8.22 28.11","test_observation test_single_writer test_entry_barrier"),
    ("journal","audit_y","5.2 15.21 15.82 28.11 28.22 28.25",
     "test_live_stream test_replay test_forged test_truncation test_stage_closure"),
)
LIMITS = (
    ("START","5.2","Frozen X and W inputs plus synthetic continuations at OS2 only"),
    ("CYCLE","8.22","Maximum four cycles per side and three steps per moving line"),
    ("FRONT","10.31","One line per attacked hex. Up to two compulsory targets"),
    ("GUARD","28.22","Guard-only attack duty blocked"),
    ("ARRIVAL","15.14","Previously uncommitted arrivals excluded from rating in the same segment"),
    ("DEBIT","11.24","Charge only the remaining defense allowance on a second exposure"),
    ("ROUTE","15.82","Clear routes to E/N with four defenders and at most 4096 vectors"),
    ("ROUND","15.83","S refusal allocation, LOW rating ties, no missing results inferred"),
    ("GAIN","6.24","Apply vacancy gain after sole surrender only in DEV"),
    ("FRIEND","28.24","Friendly counter entering a free escape lot remains unresolved"),
    ("TRANSIT","28.25","No free lot admission on through traffic without a stationary arrival"),
    ("MIXED","28.25","Occupied hexes do not trigger automatic recapture. No other mergers inferred"),
    ("WAIT","28.24","No water, month turnover, training, vehicle or supply settlement"),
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
    refs = set(p.x_review["evidence"])|{"land-rules:14","land-rules:15","land-rules:17",
             "land-rules:18","land-rules:21","land-rules:40","errata-1979-09:1","errata-1979-09:2"}
    refs.update("land-rules:"+str(r["page"]) for r in archive["rules"] if r["rule_id"] in ids)
    evidence = store.evidence(store.pages(),sorted(refs))
    episodes,samples = [],[]
    for name in scenarios_y.CASES:
        row = game_y.run(p,name)
        audit = audit_y.verify(p,row)
        replay = game_y.replay(p,row)
        check(audit==replay==row["hash"],"Y_REPLAY")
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
    openings = [scenarios_y.opening(p,row["id"])[1] for row in episodes]
    turns = [t for s in states for t in s["rounds"][s["offset"]:]]
    battles = [t["battle"] for t in turns]
    claims = [entry for t in turns for plan in t["claims"].values() for entry in plan]
    segments = [z for s in states for z in s["segments"]]
    batches = [e["args"] for row in episodes for e in row["commands"] if e["action"]=="TRANSFER"]
    recaptured = [s["receipts"][k] for s,opening in zip(states,openings,strict=True)
                  for k in s["receipts"].keys()-opening["receipts"].keys() if s["receipts"][k]["exit"]>=0]
    summary = dict(transfers=len(batches),formations=sum(a[1]=="FORM" for a in batches),
                   shared=sum(a[1]=="SHARE" for a in batches),posted=sum(a[1]=="POST" for a in batches),
                   escaped=sum(a[1]=="ESCAPE" for a in batches),
                   recaptures=len(recaptured),recovered=sum(x["count"] for x in recaptured),
                   escorts=sum(e["action"]=="ESCORT" for e in events),
                   moves=sum(e["action"]=="MOVE" for e in events),
                   repeats=sum(e["action"]=="AGAIN" for e in events),
                   segments=len(segments),transitions=sum(len(r["trace"]) for r in episodes),
                   dual=sum(len(z["report"]["mandatory"])==2 for z in segments),
                   mandatory=sum(len(z["report"]["mandatory"]) for z in segments),
                   opposite=sum(len(z["report"]["mandatory"]) for r in episodes
                                for z in r["state"]["segments"] if z["side"]!=r["active"]),
                   origins_charged=sum(len(z["paid"]) for z in segments),
                   mixed=sum(bool(t["arrivals"]) for t in turns),
                   arrivals=sum(len(t["arrivals"]) for t in turns),
                   guarded=sum(any(k.startswith("g") for k in t["aliases"]) for t in turns),
                   fallen=sum(len(s["fallen"]) for s in states),
                   guard_captured=sum(s["ledger"][k][2] for s in states for k in s["fallen"]),
                   routed=sum(bool(t["route"]) for t in turns),
                   split=sum(len({tuple(path) for _,path in t["route"]})>1 for t in turns),
                   two_destinations=sum(len({path[-1] for _,path in t["route"] if path})>1 for t in turns),
                   first_ax=sum(row["active"]=="AX" for row in episodes),
                   first_cw=sum(row["active"]=="CW" for row in episodes),
                   profile=source_y.PROFILE,graph_hash=p.dp.graph.hash,population=len(lineage),
                   completed=sum(bool(r["closing_tip"]) for r in lineage),
                   blocked_samples=sum(not r["closing_tip"] for r in lineage),
                   samples=len(samples),battles=len(battles),decisions=len(events),
                   origins=len({r["origin"] for r in episodes}),parent_episodes=len(p.x_review["episodes"]),
                   parent_limits=len(p.x_review["issues"]),positive_cells=180,
                   losses=sum(n for _,n,c in claims),captives=sum(c for _,n,c in claims),
                   raw_draws=sum(len(t["raw"]) for b in battles for t in b["rolls"]),
                   composition_holds=p.parent["summary"]["composition_holds"],addendum="HOLD",
                   groups=len(groups),rule_ids=len(ids),references=len(evidence),limitations=len(issues),
                   holds_unresolved=len(archive["holds"]),gaps={r["id"]:r["blocked"] for r in p.gaps},
                   ledger="PASS",replay="PASS",land_rules="PARTIAL",victory="NOT_RUN",full="BLOCKED")
    return dict(format="land-repeated-fronts/1",stage=NUM,parent=PARENT,profile=source_y.PROFILE,
                source_lock=archive["source_lock"],page_index=archive["page_index"],pins=archive["pins"],
                evidence=evidence,rights=archive["rights"],distribution="EXCLUDED",additional_build=source,
                readings=p.previous["readings"].copy(),strict="BLOCKED",holds=archive["holds"],rules_applied=0,engine_input=False,
                game_ready=False,new_approvals=0,new_applied=0,summary=summary,coverage=groups,issues=issues,
                lineage=lineage,gaps=p.gaps,samples=samples,episodes=episodes,
                addendum=p.parent["addendum"])


def build():
    return assemble(source_y.load())


def _verified(anchor):
    p = source_y.load()
    doc = assemble(p)
    store.verify(sys.modules[__name__],doc,anchor)
    return p,doc


def open_session(anchor,key):
    p,_ = _verified(anchor)
    return game_y.Session(p,key)


def views(doc):
    return {"summary.csv":store.csv_bytes(("id","node","version","tip"),
            [(r["id"],r["node"],r["version"],r["tip"]) for r in doc["samples"]])}
