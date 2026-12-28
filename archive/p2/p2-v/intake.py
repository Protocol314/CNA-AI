"""Private, versioned review of P2-V development scenarios."""
from pathlib import Path
import sys

import audit_v
import custody as store
from custody import check,digest
import fixtures_v
import game_v
import source_v

NUM = "P2-V"
BASE = Path(__file__).resolve().parent
LOCAL = source_v.LOCAL
DEST = LOCAL/"review-001"
PARENT = source_v.PARENT
CONTENT = "81c98a83425c1b72954ecd9e69cd100e65317bb8a760c3184a8d672990717abe"
TABLES = ("coverage","issues","lineage","gaps","samples","episodes")
GROUPS = (
    ("prefix","source_v","5.2 6.14 8.22 8.23","test_prefix test_source"),
    ("walk","move_v","8.14 8.15 8.17 8.18 8.23 8.24 8.25 9.35 10.24",
     "test_regular_walk test_both_sides test_paid_walk test_cover test_bounds test_vacancy"),
    ("disengage","move_v","8.61 8.62 8.63 8.64 8.65 8.66 8.67 8.68 15.81",
     "test_break_and_continue test_monotonic test_invalid_history"),
    ("duty","game_v","8.22 8.23 10.31 10.32 10.33 10.36",
     "test_two_sides_repeat test_duty_cannot_pass test_projection_lost test_guards test_shared"),
    ("clock","game_v","5.2 6.14 6.16 8.22 15.81 28.13",
     "test_clock test_cross_side_cost test_overage"),
    ("assault","battle_v","6.14 6.16 6.27 15.53 15.79 15.82 15.87",
     "test_origins test_overage test_cross_side_cost test_atomic_gap"),
    ("surrender","battle_v","6.24 17.21 17.22 17.23 17.24 17.25 17.52 28.11",
     "test_morale_surrender test_overage_surrender test_attacker_surrender test_double_surrender"),
    ("recovery","battle_v","6.21 6.22 6.23 6.24 10.24 15.82 17.25",
     "test_earn_then_advance test_surrender_sensitivity test_cap_idle"),
    ("authority","game_v","5.2 10.31 15.79 17.25",
     "test_single_writer test_private_claims test_atomic_gap"),
    ("recount","check_move_v","8.17 8.23 8.64 8.66 10.24 10.31",
     "test_collapse_and_capacity test_paid_walk test_guards test_cover test_invalid_history"),
    ("ledger","audit_v","5.2 6.24 8.22 10.31 15.81 17.25 28.11",
     "test_independent_replay test_forged test_truncation"),
)
LIMITS = (
    ("START","5.2","Synthetic OS1 with AX acting first, or the U pressure prefix at G.1 cycle 3"),
    ("CAP","8.22","Four new segments per side. No upper bound on the game inferred"),
    ("RANGE","8.23","Clear terrain, three steps per unit per segment, no revisits, each hex stop-capable"),
    ("DUTY","10.31","One target per segment, at most two origins, all adjacent regular counters commit"),
    ("GUARD","10.36","No guard duty, shared front, or discretionary substitution for mandatory assault"),
    ("CONTROL","13.26","No firing, reaction, reserve activation or withdrawal before combat"),
    ("ROUTE","15.82","Fixed refusal of all postcombat retreat with the associated additional losses"),
    ("ROUND","6.27","P2-O LOW for half steps, basic morale zero, gross payment before refund"),
    ("GAP","15.79","No interpolation for absent morale or result cells, collapse blocked"),
    ("GAIN","6.24","GAIN and HOLD compare the disputed bonus on sole defender morale surrender"),
    ("VOLUNTARY","17.52","No voluntary, partial or independent pre-assault surrender"),
    ("CAPTURE","28.11","V losses and prisoners counted by origin only, no new custodial assignments"),
    ("H","28.13","Both III.H windows pass. Earlier guards and waiting escapees remain frozen"),
    ("REST","6.24","No training, air, rail, supply, water, recovery of materiel or campaign conclusion"),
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
    refs = set(p.u_review["evidence"])|{"land-rules:14","land-rules:15","land-rules:17",
             "land-rules:18","land-rules:21","land-rules:40","errata-1979-09:1","errata-1979-09:2"}
    refs.update("land-rules:"+str(r["page"]) for r in archive["rules"] if r["rule_id"] in ids)
    evidence = store.evidence(store.pages(),sorted(refs))
    episodes,samples = [],[]
    for name in fixtures_v.CASES:
        row = game_v.run(p,name)
        audit = audit_v.verify(p,row)
        replay = game_v.replay(p,row)
        check(audit==replay==row["hash"],"V_REPLAY")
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
    summary = dict(transitions=sum(len(r["trace"]) for r in episodes),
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
                   profile=source_v.PROFILE,graph_hash=p.dp.graph.hash,population=len(lineage),
                   completed=sum(bool(r["closing_tip"]) for r in lineage),
                   blocked_samples=sum(not r["closing_tip"] for r in lineage),
                   samples=len(samples),battles=len(battles),decisions=len(events),
                   origins=len({r["origin"] for r in episodes}),parent_episodes=len(p.u_review["episodes"]),
                   parent_limits=len(p.u_review["issues"]),positive_cells=180,
                   losses=sum(n for _,n,c in losses),captives=sum(c for _,n,c in losses),
                   raw_draws=sum(len(t["raw"]) for b in battles for t in b["rolls"]),
                   composition_holds=p.parent["summary"]["composition_holds"],addendum="HOLD",
                   groups=len(groups),rule_ids=len(ids),references=len(evidence),limitations=len(issues),
                   holds_unresolved=len(archive["holds"]),gaps={r["id"]:r["blocked"] for r in p.gaps},
                   ledger="PASS",replay="PASS",land_rules="PARTIAL",victory="NOT_RUN",full="BLOCKED")
    return dict(format="land-repeated-duty/1",stage=NUM,parent=PARENT,profile=source_v.PROFILE,
                source_lock=archive["source_lock"],page_index=archive["page_index"],pins=archive["pins"],
                evidence=evidence,rights=archive["rights"],distribution="EXCLUDED",additional_build=source,
                readings=p.previous["readings"].copy(),strict="BLOCKED",holds=archive["holds"],rules_applied=0,engine_input=False,
                game_ready=False,new_approvals=0,new_applied=0,summary=summary,coverage=groups,issues=issues,
                lineage=lineage,gaps=p.gaps,samples=samples,episodes=episodes,
                addendum=p.parent["addendum"])


def build():
    return assemble(source_v.load())


def _verified(anchor):
    p = source_v.load()
    doc = assemble(p)
    store.verify(sys.modules[__name__],doc,anchor)
    return p,doc


def open_session(anchor,key):
    p,_ = _verified(anchor)
    return game_v.Session(p,key)


def views(doc):
    return {"summary.csv":store.csv_bytes(("id","node","version","tip"),
            [(r["id"],r["node"],r["version"],r["tip"]) for r in doc["samples"]])}
