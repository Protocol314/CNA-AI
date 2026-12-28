"""P2-O evidence for development adjudication and isolated guard sessions."""
from pathlib import Path
import sys

import audit_o
import escort_o
import fates_o
import audit_guard_o
import custody as store
from custody import check,digest
import game_o
import source_o


NUM = "P2-O"
BASE = Path(__file__).resolve().parent
LOCAL = source_o.LOCAL
DEST = LOCAL/"review-002"
PARENT = source_o.PARENT
CONTENT = "600ccd6a88669f25bb820dc5fcaa68b71762acecc970c45af02192d178d0e5a3"
TABLES = ("coverage","issues","lineage","gaps","samples","episodes","escorts","fates")
SAMPLES = (1,13,16,171,178,220,329)
GROUPS = (
    ("source","source_o","5.2 6.14 17.4 28.17",
     "test_source_boundary test_original_rejection_is_atomic"),
    ("resume","game_o","5.2 6.14 8.23 10.31 15.22 15.23 15.24 15.81",
     "test_independent_replay_and_order test_sensitive_mode_is_bound test_source_boundary"),
    ("round","battle_o","6.22 6.27 11.32 15.16 15.53 15.63 15.83 17.27",
     "test_signed_half test_residual_loss test_largest_remainder_conservation test_sensitive_mode_is_bound"),
    ("surrender","battle_o","3.1 11.25 15.16 15.22 15.24 15.85 15.86 15.88 17.25 17.26 28.11",
     "test_whole_survivors_not_copayers test_rehashed_combat_forgery"),
    ("comparison","check_battle_o","6.27 15.53 15.63 15.83 17.25 17.27",
     "test_independent_replay_and_order test_independent_quota_domain"),
    ("replay","audit_o","5.2 6.14 15.22 15.83 17.25 28.11",
     "test_independent_replay_and_order test_rehashed_combat_forgery"),
    ("escort","guard_o","28.11 28.12 28.13 28.14 28.17 28.21 28.22 28.23",
     "test_exact_json_schema_and_snapshot_isolation test_transfer_scope_and_stationary_thresholds test_per_donor_accounting_and_return test_sep_056_capacity_edges_and_uncovered_exit_before_moving test_guard_ownership_after_arrival_and_cumulative_allowance test_remote_guards_after_abandonment_and_ordered_escape_lots test_occupation_control_and_friendly_cover test_reverse_side_and_phase_enforcement test_reject_tampering_before_work test_invalid_source_never_issues_points"),
    ("custody","escort_o","28.13 28.14 28.17 28.21 28.22 28.23 28.24",
     "test_guard_independent_replay test_guard_camp_excess_and_march test_guard_private_atomic_window"),
    ("escape","escape_o","28.23 28.24 28.25",
     "test_impossible_history_is_rejected test_release_radius_and_delayed_credit test_escape_holes_and_direction test_escape_water_exhaustion_and_reentry test_no_contact_and_city test_equal_recovery_sites_and_invalid_inputs"),
    ("calendar","fates_o","28.23 28.24 28.25",
     "test_escape_snapshot_isolation test_external_events_and_tamper test_release_radius_and_delayed_credit"),
    ("guard_audit","check_guard_o","28.13 28.14 28.17 28.21 28.22 28.23",
     "test_guard_independent_replay test_guard_camp_excess_and_march test_rehashed_guard_forgery"),
    ("escape_audit","check_escape_o","28.23 28.24 28.25",
     "test_external_events_and_tamper test_escape_holes_and_direction test_escape_water_exhaustion_and_reentry"),
    ("events","audit_guard_o","28.17 28.22 28.23 28.24 28.25",
     "test_guard_independent_replay test_external_events_and_tamper test_rehashed_guard_forgery"),
)

LIMITS = (
    ("TIE","6.27","No authoritative direction for exact signed halves. Both endpoints are DEV"),
    ("QUOTA","15.83","Integer remainder priority and choice among equally close allocations are DEV"),
    ("WHOLE","17.25","DEV converts all live infantry of affected counters. Other mixed cases held"),
    ("FOLLOW","15.24","No active attacker after earlier removal"),
    ("STANDING","28.17","Small stationary lot coverage interpreted as one guard in DEV"),
    ("ROSTER","28.22","Guard source must retain a live point. Combat and reaction of guards deferred"),
    ("MERGE","28.14","Isolated groups only. No shared camps or prior occupancy"),
    ("TIED_SITE","28.24","Nearest friendly recovery at equal minimum CP is unresolved"),
    ("TIME","28.24","External stage, city and month receipts only. Distant arrivals use DEV wait"),
    ("WATER","28.15","Stores, water source and logistics are not integrated"),
    ("DEPART","28.16","Departure points and automatic removal outside this fixture"),
    ("RETURN","28.25","Recaptured pool awaits a separate custody order"),
    ("TERRAIN","28.26","Only clear ground. No deliberate exposure or deep desert profile"),
    ("CREDIT","6.3","DEV refunds CP after morale and retains incurred DP. No retroactive ruling"),
    ("MIXED","15.88","Individual defender threshold within a higher combined level"),
    ("BASIC","17.26","Other basic ratings, mixed formations or reversed exceptional ratio"),
    ("MATERIAL","17.55","Voluntary surrender involving equipment and destruction choices"),
    ("FRACTION","15.83","Individual fractional shortfall and unequal remainders"),
    ("CAUSAL","9.35","Travel made possible by its own additional loss"),
    ("MOVER","8.23","Multiple active movers, extended paths, reactions or renewed movement after a quiet segment"),
    ("TARGET","15.25","Withheld shares, probes or more targets"),
    ("SUPPLY","11.21","Fresh ammunition assumed, inventory not charged"),
    ("RETREAT","15.82","Voluntary AX alternatives to the standing order"),
    ("VACANCY","6.24","Vacancy RP after surrender, disabled survivors or continuing through vacancy"),
    ("WEATHER","5.2","Scripted acknowledgments including weather, transport and reorganization"),
    ("COMPOSITION","9.26","Twelve inherited brigade claims with unknown child records"),
    ("RECREATE","19.62","ADD-13 stays on hold"),
    ("PIN","15.29","SEP-033-1 remains on hold"),
    ("TABLE","15.79","Unprinted defender interval"),
    ("MORALE","17.4","Missing pair, unsupported levels"),
    ("ACCESS","5.2","Single process seats"),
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
    refs = set(p.parent["evidence"])|{"land-rules:5","land-rules:22","land-rules:13","land-rules:14","land-rules:15",
                                      "land-rules:18","land-rules:19","land-rules:23","land-rules:24",
                                      "land-rules:25","land-rules:26","land-rules:27","land-rules:28","land-rules:40",
                                      "charts-shared:1","charts-shared:5","errata-1979-09:2"}
    refs.update("land-rules:"+str(r["page"]) for r in archive["rules"] if r["rule_id"] in ids)
    evidence = store.evidence(store.pages(),sorted(refs))
    episodes,samples = [],[]
    for i,m in ((i,m) for i in SAMPLES for m in ("LOW","HIGH")):
        row = game_o.run(p,i,m)
        name = row["id"]
        audit = audit_o.verify(p,row)
        replay = game_o.replay(p,row)
        end = row["closing"]["cursor"]
        check(audit==replay==row["hash"] and end["node"]=="III.C" and end["os"]==2,"END")
        samples.append(dict(id=name,origin=row["source"],tip=row["hash"],audit_tip=audit,
                            replay_tip=replay,node=end["node"],version=end["version"],
                            last_state=digest(row["closing"])))
        episodes.append(row)
    escorts = [escort_o.run(p,key) for key in escort_o.CASES]
    for r in escorts:
        check(escort_o.replay(p,r)==audit_guard_o.verify(p,r)==r["hash"],"ESCORT")
    fates = fates_o.examples(escorts)
    for r in fates:
        check(audit_guard_o.fate(r,escorts)==r["hash"],"FATE")
    files = sorted([*BASE.glob("*.py"),*(BASE/"tests").glob("test_*.py")])
    source = {f.relative_to(BASE).as_posix():store.sha(f.read_bytes()) for f in files
              if f.name not in ("intake.py","cli.py","test_review.py")}
    lineage = p.parent["lineage"]
    rounds = [r for e in episodes for r in e["rounds"]]
    combats = [c for r in rounds for c in r["combats"]]
    summary = dict(profile=source_o.PROFILE,graph_hash=p.dp.graph.hash,population=len(lineage),
                   completed=sum(bool(r["closing_tip"]) for r in lineage),
                   blocked_samples=sum(not r["closing_tip"] for r in lineage),
                   samples=len(samples),interruptions=len(p.halted),escorts=len(escorts),fates=len(fates),
                   guard_commands=sum(len(r["commands"]) for r in escorts),
                   guard_effects=sum(len(r["events"]) for r in fates),
                   escape_lots=sum(len(r["lots"]) for r in escorts),
                   surrender=sum(bool(c["battle"]["surrender"]) for c in combats),
                   refunds=sum(sum(c["battle"]["refunds"].values()) for c in combats),
                   converged=sum(len(c["info"]["origins"])>1 for c in combats),
                   split=sum(len({k for c in r["combats"] for k in c["info"]["attackers"]})<
                             sum(len(c["info"]["attackers"]) for c in r["combats"]) for r in rounds),
                   battles=len(combats),repeats=len(rounds),
                   origins=len(p.sources),steps=sum(len(r["moves"]) for r in rounds),
                   multi=sum(len(r["targets"])>1 for r in rounds),
                   shared=sum(bool(c["info"]["prepaid"]) for c in combats),
                   combat_excess=sum(sum(c["battle"]["overage"].values()) for c in combats),
                   extension=list(p.extra),decisions=sum(len(e["commands"]) for e in episodes),
                   raw_draws=sum(len(t["raw"]) for c in combats for t in c["battle"]["rolls"]),
                   phase_edges=sum(len(e["tail"])+1 for e in episodes)+sum(len(r["edges"]) for r in rounds),
                   losses=sum(sum(c["battle"]["due"].values()) for c in combats),
                   captives=sum(sum(c["battle"]["captured"].values()) for c in combats),
                   composition_holds=p.parent["summary"]["composition_holds"],addendum="HOLD",
                   groups=len(groups),rule_ids=len(ids),references=len(evidence),limitations=len(issues),
                   holds_unresolved=len(archive["holds"]),gaps={r["id"]:r["blocked"] for r in p.gaps},
                   ledger="PASS",replay="PASS",land_rules="PARTIAL",victory="NOT_RUN",full="BLOCKED")
    return dict(format="land-custody/1",stage=NUM,parent=PARENT,profile=source_o.PROFILE,
                source_lock=archive["source_lock"],page_index=archive["page_index"],pins=archive["pins"],
                evidence=evidence,rights=archive["rights"],distribution="EXCLUDED",additional_build=source,
                readings={},strict="BLOCKED",holds=archive["holds"],rules_applied=0,engine_input=False,
                game_ready=False,new_approvals=0,new_applied=0,summary=summary,coverage=groups,issues=issues,
                lineage=lineage,gaps=p.gaps,samples=samples,episodes=episodes,escorts=escorts,fates=fates,
                addendum=p.parent["addendum"])


def build():
    return assemble(source_o.load())


def open_session(anchor,number,mode="LOW"):
    p = source_o.load()
    store.verify(sys.modules[__name__],assemble(p),anchor)
    return game_o.resume(p,number,mode)


def open_escort(anchor,key,ident):
    p = source_o.load()
    store.verify(sys.modules[__name__],assemble(p),anchor)
    return escort_o.Escort(p,key,ident)


def views(doc):
    return {"summary.csv":store.csv_bytes(("id","node","version","tip"),
            [(r["id"],r["node"],r["version"],r["tip"]) for r in doc["samples"]])}
