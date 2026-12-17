"""Private, versioned review of P2-Z development scenarios."""
from pathlib import Path
import sys

import audit_z
import custody as store
from custody import check,digest
import scenarios_z
import game_z
import source_z

NUM = "P2-Z"
BASE = Path(__file__).resolve().parent
LOCAL = source_z.LOCAL
DEST = LOCAL/"review-001"
PARENT = source_z.PARENT
CONTENT = "136b82dd26e7b952802b28e28fc30ed2a81a6371282bdec177f7c8c4b5ca974c"
TABLES = ("coverage","issues","lineage","gaps","samples","episodes")
GROUPS = (
    ("source","source_z","5.2 8.17 28.22","test_source test_stage_closure"),
    ("reaction","maneuver_z","8.17 8.51 8.52 8.53 8.54 8.55 8.56 10.26 28.22",
     "test_trigger_precontrol test_reaction_bounds test_reaction_control test_reaction test_resume_once "
     "test_chained_response test_response_menu"),
    ("voluntary","maneuver_z","8.64 8.65 8.66 8.67 8.68 13.1 13.21 13.22 13.23 13.24 13.25 13.26 13.27 13.28",
     "test_withdraw test_retreat_breakoff test_retreat_radius test_retreat_control_stop test_chained_response"),
    ("vacancy","game_z","6.24 8.22 8.23 10.24 10.26 10.31",
     "test_response_vacancy test_next_vacancy test_resume_once"),
    ("battle","battle_z","9.35 11.24 11.25 11.27 13.28 15.12 15.14 15.21 15.29 15.82 15.83 15.87",
     "test_combined test_layered_cost test_all_arrivals"),
    ("posting","game_z","13.28 28.11 28.12 28.13 28.22 28.23 28.24 28.25",
     "test_guard_abandon test_escape_after_guard test_intake_barrier test_formation_barrier test_release_once test_release_tie"),
    ("walk","escape_z","10.26 28.17 28.22 28.23 28.24 28.25",
     "test_walk_budget test_walk_live test_walk_authority test_walk_no_contact test_walk_coverage test_walk_mirror "
     "test_walk_reissue test_walk_input test_walk test_budget_carries test_escape_after_guard"),
    ("contact","escape_z","28.22 28.23 28.24 28.25",
     "test_reverse_contact test_reverse_occupied test_reverse_mixed test_reverse_survivors test_reverse_entry test_rescue_kinds"),
    ("reader","check_maneuver_z","8.17 8.53 13.22 13.28 28.22",
     "test_response_menu test_trigger_precontrol test_guard_abandon test_replay"),
    ("journal","audit_z","5.2 8.51 13.28 15.29 28.24 28.25",
     "test_replay test_forged test_truncation test_stage_closure test_single_writer test_observation"),
)
LIMITS = (
    ("START","5.2","Y inputs and synthetic continuations. OS2 only"),
    ("CYCLE","8.22","Four segments per side, three clear steps per ordinary line or response"),
    ("FRONT","10.31","Two targets, one line per attack. Four defenders. No attacks from or into supply or extension hexes"),
    ("GUARD","28.22","Q guard reaction exception. No guard-only offensive duty"),
    ("MOTOR","8.53","Motorized response accounts only. Ordinary and forced motorized travel blocked"),
    ("PIN","13.1","No artillery resolution or advance declaration of a pin in this profile"),
    ("ARRIVAL","15.14","Exclude same-segment post-assault arrivals from rating. All previously committed fallback blocked"),
    ("DEBIT","11.24","Gross defense cost before refund. Previous net cost offsets the new bill"),
    ("ROUTE","15.82","Clear terrain routes to E/N, no more than 4096 vectors"),
    ("ROUND","15.83","LOW tie and S loss allocation. No extrapolation of missing cells"),
    ("GAIN","6.24","Sole surrender vacancy gain retained from DEV"),
    ("FRIEND","28.24","Friendly reverse contact at rest enters WAIT in development only"),
    ("TRANSIT","28.25","Through movement without an arriving survivor unresolved"),
    ("MIXED","28.25","No automatic recapture for previously occupied hexes. Other mergers blocked"),
    ("PATH","28.24","No entry into enemy-occupied or uncovered controlled hexes, no city contacts in this profile"),
    ("WAIT","28.24","No water accounting, monthly replacement, training, supply or vehicles"),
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
    refs = set(p.y_review["evidence"])|{"land-rules:14","land-rules:15","land-rules:17",
             "land-rules:18","land-rules:21","land-rules:40","errata-1979-09:1","errata-1979-09:2"}
    refs.update("land-rules:"+str(r["page"]) for r in archive["rules"] if r["rule_id"] in ids)
    evidence = store.evidence(store.pages(),sorted(refs))
    episodes,samples = [],[]
    for name in scenarios_z.CASES:
        row = game_z.run(p,name)
        audit = audit_z.verify(p,row)
        replay = game_z.replay(p,row)
        check(audit==replay==row["hash"],"Z_REPLAY")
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
    openings = [scenarios_z.opening(p,row["id"])[1] for row in episodes]
    turns = [t for s in states for t in s["rounds"][s["offset"]:]]
    battles = [t["battle"] for t in turns]
    claims = [entry for t in turns for plan in t["claims"].values() for entry in plan]
    segments = [z for s in states for z in s["segments"]]
    batches = [e["args"] for row in episodes for e in row["commands"] if e["action"]=="TRANSFER"]
    recaptured = [s["receipts"][k] for s,opening in zip(states,openings,strict=True)
                  for k in s["receipts"].keys()-opening["receipts"].keys() if s["receipts"][k]["exit"]>=0]
    summary = dict(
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
                   profile=source_z.PROFILE,graph_hash=p.dp.graph.hash,population=len(lineage),
                   completed=sum(bool(r["closing_tip"]) for r in lineage),
                   blocked_samples=sum(not r["closing_tip"] for r in lineage),
                   samples=len(samples),battles=len(battles),decisions=len(events),
                   origins=len({r["origin"] for r in episodes}),parent_episodes=len(p.y_review["episodes"]),
                   parent_limits=len(p.y_review["issues"]),positive_cells=180,
                   losses=sum(n for _,n,c in claims),captives=sum(c for _,n,c in claims),
                   raw_draws=sum(len(t["raw"]) for b in battles for t in b["rolls"]),
                   composition_holds=p.parent["summary"]["composition_holds"],addendum="HOLD",
                   groups=len(groups),rule_ids=len(ids),references=len(evidence),limitations=len(issues),
                   holds_unresolved=len(archive["holds"]),gaps={r["id"]:r["blocked"] for r in p.gaps},
                   ledger="PASS",replay="PASS",land_rules="PARTIAL",victory="NOT_RUN",full="BLOCKED")
    return dict(format="land-response/1",stage=NUM,parent=PARENT,profile=source_z.PROFILE,
                source_lock=archive["source_lock"],page_index=archive["page_index"],pins=archive["pins"],
                evidence=evidence,rights=archive["rights"],distribution="EXCLUDED",additional_build=source,
                readings=p.previous["readings"].copy(),strict="BLOCKED",holds=archive["holds"],rules_applied=0,engine_input=False,
                game_ready=False,new_approvals=0,new_applied=0,summary=summary,coverage=groups,issues=issues,
                lineage=lineage,gaps=p.gaps,samples=samples,episodes=episodes,
                addendum=p.parent["addendum"])


def build():
    return assemble(source_z.load())


def _verified(anchor):
    p = source_z.load()
    doc = assemble(p)
    store.verify(sys.modules[__name__],doc,anchor)
    return p,doc


def open_session(anchor,key):
    p,_ = _verified(anchor)
    return game_z.Session(p,key)


def views(doc):
    return {"summary.csv":store.csv_bytes(("id","node","version","tip"),
            [(r["id"],r["node"],r["version"],r["tip"]) for r in doc["samples"]])}
