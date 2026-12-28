"""Private, versioned review of P2-AA development scenarios."""
from pathlib import Path
import sys

import audit_aa
import inputs
import wear_aa
import custody as store
from custody import check,digest
import scenarios_aa
import game_aa
import source_aa

NUM = "P2-AA"
BASE = Path(__file__).resolve().parent
LOCAL = source_aa.LOCAL
DEST = LOCAL/"review-001"
PARENT = source_aa.PARENT
CONTENT = "6e5581c88a3a1c3b1a0369688fcaa90777ecf76fb020e164ba2fd54bb650ba40"
TABLES = ("coverage","issues","lineage","gaps","samples","episodes")
GROUPS = (
    ("source","source_aa","5.2 8.17 21.11","test_source test_stage_closure"),
    ("motion","motion_aa","8.17 8.22 8.23 8.51 8.52 8.53 8.54 8.55 10.24 10.26",
     "test_motor_clear test_motor_reaction test_cycles test_first_stop"),
    ("wear","wear_aa","5.2 21.11 21.12 21.21 21.22 21.23 21.24 21.25 21.26 21.27 21.28 21.29 21.31 21.32 21.33 21.34 21.35 21.36 21.38 21.41",
     "test_wear_journey test_wear_stop_order test_wear_interrupted test_wear_raw_history "
     "test_wear_eliminated test_wear_reset test_wear_fail_closed test_first_stop test_conservation"),
    ("retreat","game_aa","8.64 8.65 8.66 8.67 8.68 13.1 13.21 13.28 15.82 15.83 15.87 21.23 28.24",
     "test_withdrawal test_route_after_claims test_route_mixed test_wear_eliminated test_motor_handoff"),
    ("prior","motion_aa","8.53 8.54 10.31 10.32 15.23 15.24",
     "test_prior_duty test_priority test_lapse test_stop_pledge test_unresolved test_pin_then_release"),
    ("barrage","barrage_aa","3.1 5.2 12.21 12.22 12.23 12.31 12.41 12.42 12.43 12.44 12.46",
     "test_barrage_orders test_barrage_eligibility test_barrage_individual test_barrage_simultaneous "
     "test_barrage_rng test_barrage_pass test_barrage_recheck test_barrage_sealed test_barrage_order"),
    ("exposure","battle_aa","10.32 11.21 11.22 11.23 11.24 11.25 11.27 12.44 13.1 15.14 15.21 15.29",
     "test_pin test_pin_effect test_pin_expiry test_charge test_route_mixed test_unresolved"),
    ("reader","audit_aa","5.2 8.53 11.27 12.44 15.82 21.31 21.34",
     "test_conservation test_barrage_order test_stage_closure test_replay test_rehashed"),
    ("journal","game_aa","5.2 8.53 12.23 21.31",
     "test_single_writer test_observation test_barrage_sealed test_forged test_truncation test_replay"),
)
LIMITS = (
    ("START","5.2","Synthetic Z openings and support overlays in OS2. No formal campaign input"),
    ("RATE","8.17","Clear tariff shared with ordinary movement only. No roads, loads or weather"),
    ("STOCK","21.36","Independent homogeneous support pools. No mixed equipment, attachments or passenger losses"),
    ("ROUNDING","21.35","Disagreement between percentage and fractional rounding blocks settlement"),
    ("TIMING","21.23","Post-batch voluntary and forced stops checked immediately in development"),
    ("MARKER","21.41","Stop location only. Recovery, towing, capture and resupply unresolved"),
    ("READINESS","21.28","Empty motor pools may not move. No automatic conversion to foot"),
    ("PLEDGE","8.53","One active prior commitment per target hex. No replacement after departure"),
    ("PRIOR_PIN","10.32","No automatic cancellation when a committed attacker is pinned"),
    ("SUPPORT","12.21","One synthetic allocation per side to identified adjacent non-guard line"),
    ("EQUIPMENT","12.46","No direct motorized targets, truck losses or transport allocation"),
    ("PIN","12.44","SEP-024-1 held. Individual suppression without automatic whole-stack effect"),
    ("ZERO","15.29","SEP-033-1 held. No automatic result for fully pinned defenders"),
    ("COST","11.21","Standalone passive receipt uses common tariff in development only"),
    ("FORM","28.22","No new detail from a member with barrage cost in this segment"),
    ("FRONT","10.31","Z guard and geometry limits, two targets, four defenders, no independent guard duty"),
    ("HISTORY","15.14","All post-combat arrivals and changed origins with unequal credits unresolved"),
    ("ROUTE","15.82","Three clear steps per line or response, X route and S allocation bounds"),
    ("CHART","15.83","No extrapolated gaps. Prior LOW tie choice and six holds remain"),
    ("INHERIT","28.24","Z intake, waiting and contact boundaries retained. No supply, air or victory"),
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
    refs = set(p.z_review["evidence"])|{"land-rules:14","land-rules:15","land-rules:17",
             "land-rules:18","land-rules:21","land-rules:40","errata-1979-09:1","errata-1979-09:2"}
    refs.update("land-rules:"+str(r["page"]) for r in archive["rules"] if r["rule_id"] in ids)
    for table in inputs.readings()[:2]:
        refs.update(table["refs"])
    refs.update(p.dp.rates["refs"])
    evidence = store.evidence(store.pages(),sorted(refs))
    episodes,samples = [],[]
    for name in scenarios_aa.CASES:
        row = game_aa.run(p,name)
        audit = audit_aa.verify(p,row)
        replay = game_aa.replay(p,row)
        check(audit==replay==row["hash"],"AA_REPLAY")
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
    openings = [scenarios_aa.opening(p,row["id"],wear_aa.initialize)[1] for row in episodes]
    turns = [t for s in states for t in s["rounds"][s["offset"]:]]
    battles = [t["battle"] for t in turns]
    claims = [entry for t in turns for plan in t["claims"].values() for entry in plan]
    segments = [z for s in states for z in s["segments"]]
    batches = [e["args"] for row in episodes for e in row["commands"] if e["action"]=="TRANSFER"]
    recaptured = [s["receipts"][k] for s,opening in zip(states,openings,strict=True)
                  for k in s["receipts"].keys()-opening["receipts"].keys() if s["receipts"][k]["exit"]>=0]
    checks = [x for s in states for x in s["wear"]["checks"]]
    fires = [b for s in states for b in s["barrages"]]
    summary = dict(wear_stops=len(checks),wear_rolls=sum(bool(x["dice"]) for x in checks),
                   wear_raw=sum(len(x["draws"]) for x in checks),breakdowns=sum(x["broken"] for x in checks),
                   motor_stops={op:sum(x["op"]==op for x in checks) for op in ("MOVE","REACT","RETREAT","ROUTE")},
                   prior_declarations=sum(e["action"]=="MOVE" and len(e["args"])==3 for e in events),
                   lapsed=sum(len(z["lapsed"]) for z in segments),
                   prior_kept=sum(len(z["pledges"]) for z in segments),
                   barrage_orders=sum(len(b["rolls"]) for b in fires),
                   barrage_raw=sum(b["index_end"]-b["index_start"] for b in fires),
                   pins=sum(len(b["pinned"]) for b in fires),
                   pinned_routes=sum(bool(path) and k in t["pinned"] for t in turns for k,path in t["route"]),
                   barrage_windows=len(fires),fire_cp=sum(sum(b["cost"].values()) for b in fires),
                   reactions=sum(e["action"]=="REACT" for e in events),
                   reaction_windows=sum(e["action"]=="RESUME" for e in events),
                   withdrawals=sum(e["action"]=="RETREAT" for e in events),
                   withdraw_windows=sum(e["action"]=="STAY" for e in events),
                   walks=sum(len(s["walks"]) for s in states),
                   walk_home=sum(w[3]=="WAIT" for s in states for w in s["walks"]),
                   reverse_entries=sum(len(s["rescues"]) for s in states),
                   reverse_points=sum(r[-1] for s in states for r in s["rescues"]),
                   pre_arrivals=sum(len(t["withdrawn"]) for t in turns),
                   post_arrivals=sum(len(t["joined"]) for t in turns),
                   combined=sum(bool(t["withdrawn"] and t["joined"]) for t in turns),
                   automatic=sum(bool(b.get("automatic")) for b in battles),
                   transfers=len(batches),formations=sum(a[1]=="FORM" for a in batches),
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
                   mixed=sum(bool(t["arrivals"]) and not t["battle"].get("automatic") for t in turns),
                   arrivals=sum(len(t["arrivals"]) for t in turns),
                   guarded=sum(any(k.startswith("g") for k in t["aliases"]) for t in turns),
                   fallen=sum(len(s["fallen"]) for s in states),
                   guard_captured=sum(s["ledger"][k][2] for s in states for k in s["fallen"]),
                   routed=sum(bool(t["route"]) for t in turns),
                   split=sum(len({tuple(path) for _,path in t["route"]})>1 for t in turns),
                   two_destinations=sum(len({path[-1] for _,path in t["route"] if path})>1 for t in turns),
                   first_ax=sum(row["active"]=="AX" for row in episodes),
                   first_cw=sum(row["active"]=="CW" for row in episodes),
                   profile=source_aa.PROFILE,graph_hash=p.dp.graph.hash,population=len(lineage),
                   completed=sum(bool(r["closing_tip"]) for r in lineage),
                   blocked_samples=sum(not r["closing_tip"] for r in lineage),
                   samples=len(samples),battles=len(battles),decisions=len(events),
                   origins=len({r["origin"] for r in episodes}),parent_episodes=len(p.z_review["episodes"]),
                   parent_limits=len(p.z_review["issues"]),positive_cells=180,
                   losses=sum(n for _,n,c in claims),captives=sum(c for _,n,c in claims),
                   raw_draws=sum(len(t["raw"]) for b in battles for t in b["rolls"]),
                   composition_holds=p.parent["summary"]["composition_holds"],addendum="HOLD",
                   groups=len(groups),rule_ids=len(ids),references=len(evidence),limitations=len(issues),
                   holds_unresolved=len(archive["holds"]),gaps={r["id"]:r["blocked"] for r in p.gaps},
                   ledger="PASS",replay="PASS",land_rules="PARTIAL",victory="NOT_RUN",full="BLOCKED")
    return dict(format="land-motor-commit/1",stage=NUM,parent=PARENT,profile=source_aa.PROFILE,
                source_lock=archive["source_lock"],page_index=archive["page_index"],pins=archive["pins"],
                evidence=evidence,rights=archive["rights"],distribution="EXCLUDED",additional_build=source,
                readings=p.previous["readings"].copy(),strict="BLOCKED",holds=archive["holds"],rules_applied=0,engine_input=False,
                game_ready=False,new_approvals=0,new_applied=0,summary=summary,coverage=groups,issues=issues,
                lineage=lineage,gaps=p.gaps,samples=samples,episodes=episodes,
                addendum=p.parent["addendum"])


def build():
    return assemble(source_aa.load())


def _verified(anchor):
    p = source_aa.load()
    doc = assemble(p)
    store.verify(sys.modules[__name__],doc,anchor)
    return p,doc


def open_session(anchor,key):
    p,_ = _verified(anchor)
    return game_aa.Session(p,key)


def views(doc):
    return {"summary.csv":store.csv_bytes(("id","node","version","tip"),
            [(r["id"],r["node"],r["version"],r["tip"]) for r in doc["samples"]])}
