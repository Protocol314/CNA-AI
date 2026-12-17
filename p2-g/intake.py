"""Assemble the bounded P2-G review without reopening a sealed directory."""
from pathlib import Path
import sys

import audit_g
import custody as store
from custody import check,digest
import play_g
import probe_g
import recover_g
import session_g
import source_g

NUM = "P2-G"
BASE = Path(__file__).resolve().parent
LOCAL = source_g.LOCAL
DEST = LOCAL/"review-001"
PARENT = source_g.PARENT
CONTENT = "64e2c2edf8b4ec2758dc5b7c4d81142e13b390fa41204ef2245ae5d877b8bcea"
TABLES = ("coverage","issues","lineage","gaps","samples","resumed","episodes","cycles","commands")
REOPEN = ("incoming","partial","probe")
GROUPS = (
    ("source","source_g","3.1 5.2 6.3 15.79 17.4",
     "test_provenance test_blocked_gaps test_archive_does_not_change_or_accept_different_roll"),
    ("release","reserve_g","5.2 18.11 18.12 18.13 18.14 18.15 18.21 18.23 18.24 18.25 18.26",
     "test_three_counters_four_release_windows_both_sides test_releasing_some_flips_all_remaining test_designate_only_active_owned_counters test_no_release_from_open_phase"),
    ("motion","reserve_g","6.14 8.11 8.17 8.23 10.26 18.22 18.23 18.24 18.25",
     "test_held_one_step_propagates_cost_and_stops test_stage_spending_limits_released_motion test_release_beyond_range_does_not_waive_own_contact_cost test_held_step_preserves_reaction_and_fractional_road_charges"),
    ("limits","check_reserve_g","6.22 18.23 18.24 18.26 21.24",
     "test_authorization_uses_precombat_spending_and_history test_earlier_charges_constrain_late_release_without_refund test_release_and_attack"),
    ("duty","multi_g","8.22 8.23 8.25 10.31 11.21 12.11 12.13 13.0 15.21 15.22 15.23 15.24 15.25 15.26",
     "test_two_stationary_duties_recomputed test_one_joint_window_for_both_targets test_no_cross_target_or_double_spend test_partial_or_reused_declaration_rejected"),
    ("targets","multi_g","5.2 11.24 11.25 15.22 15.23 15.24",
     "test_partition_and_active_order test_symmetric_joint_replay_and_reverse_order test_two_target_trace_tamper_and_truncation test_joint_targets"),
    ("cycle","play_g","8.21 8.22 8.23 8.24 8.25 8.63 8.67 8.68 10.24 15.81 15.82",
     "test_repeat_while_engaged test_series_persists_until_withdrawal test_prefix_invariant_and_budget"),
    ("cost","recover_g","6.12 6.14 6.24 6.3 11.0 11.21 11.22 11.23 11.24 11.25 11.26 11.27 13.21 13.28",
     "test_empty_target_charges_early_hex_only test_partial_withdrawal_posts_once_and_keeps_previous_costs test_no_vacancy_award_for_refusal test_rehashed_cost_and_recovery_forgeries"),
    ("probe","probe_g","5.2 9.26 9.28 10.31 11.21 11.23 15.22 15.25 15.26 15.28 15.52 15.53 15.91 15.93 15.94 15.96",
     "test_probe_disclosure test_probe_basic_and_final_are_separate test_disclosure_requires_verified_result test_probe_rehashed_changes"),
    ("results","audit_g","6.22 11.27 15.61 15.71 15.73 15.79 15.81 15.82 15.83 15.85 15.87 17.22 17.4",
     "test_rehashed_cycles test_joint_targets test_order_profile_boundaries test_series_persists_until_withdrawal"),
    ("seats","session_g","5.2 8.22 15.22 18.13 18.24",
     "test_seat_limits_and_replay test_policy_and_early_end test_single_writer_and_detached_observation"),
)

LIMITS = (
    ("COST","11.21","Passive cost recovered only within two sealed stops; strict interpretation open"),
    ("TIME","15.94","Delayed disclosure in one development probe; competing general timing remains"),
    ("TABLE","15.79","Unprinted defender interval"),
    ("MORALE","17.4","One missing ordered pair and levels outside the transcribed range"),
    ("RESERVE","18.24","Mixed roles, forced offense, attached and non-line reserves"),
    ("SHARED","15.24","Shared attackers, intersecting corridors, early departures or conflicting support"),
    ("LOOP","8.25","Maximum three follow-up combats for the fixed engaged pair"),
    ("STATE","8.23","No mixed terrain, live logistics, air, or opposing mobile reactions in these scripts"),
    ("ACCESS","5.2","Same-process bounded policy adapters, no competitive isolation"),
)
POLICIES = {"first":("reserve",("FIRST",)), "late":("reserve",("LATE",)),
            "dual":("dual",("WEST_FIRST",)), "series":("series",("AGAIN","AGAIN","AGAIN","WITHDRAW"))}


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


def policy(ctx,name):
    family,actions = POLICIES[name]
    host = session_g.Session(ctx,family)
    for i,op in enumerate(actions):
        seat = host.seat("CW" if op in ("WITHDRAW","REFUSE") else "AX")
        check(dict(action=op,args=[]) in seat.candidates(),"POLICY_CHOICE")
        seat.submit("g"+str(i),host.version,op,[])
    check(session_g.replay(ctx,family,host.events)==host.tip,"POLICY_REPLAY")
    return host.result(),dict(id=name,family=family,events=host.events,tip=host.tip)


def references(doc):
    return set(doc["evidence"])


def assemble(ctx):
    p = ctx.pack
    archive = p.archive
    groups,issues = coverage(archive)
    ids = {k for g in groups for k in g["rule_ids"]}
    refs = set(ctx.f["evidence"])|set(p.dpack.rates["refs"])|{"land-rules:12","charts-shared:4","charts-shared:5"}
    refs.update("land-rules:"+str(r["page"]) for r in archive["rules"] if r["rule_id"] in ids)
    evidence = store.evidence(store.pages(),sorted(refs))
    samples,resumed,episodes,cycles,commands = [],[],[],[],[]
    gaps = probe_g.gaps(ctx)
    for name in (*REOPEN,*play_g.NAMES):
        if name in REOPEN:
            if name=="probe":
                row = probe_g.run(ctx)
                proof = probe_g.Disclosure(ctx).commit(row)
                check(probe_g.run(ctx)==row,"PROBE_REPLAY")
            else:
                row = recover_g.run(p,ctx.d,ctx.e,name)
                proof = recover_g.verify(ctx.d,ctx.e,name,row,p.second)
                check(recover_g.run(p,ctx.d,ctx.e,name)==row,"COST_REPLAY")
            resumed.append(row)
            kind,origin = "RESUMED",row["parent_tip"]
        else:
            row = play_g.run(ctx,name)
            proof = audit_g.verify(ctx,row)
            if name in POLICIES:
                rerun,entry = policy(ctx,name)
                check(rerun==row,"MACRO_REPLAY")
                commands.append(entry)
            else:
                check(play_g.run(ctx,name)==row,"REPLAY")
            kind,origin = ("BRANCH" if name in ("engaged","series") else "SYNTHETIC"),row["origin"]
            episodes.append({k:v for k,v in row.items() if k!="cycles"})
            cycles.extend(dict(x,id=name,sequence=i) for i,x in enumerate(row["cycles"],1))
        closing = row["closing"]
        check(proof==row["hash"] and closing["cursor"]["node"]=="III.H","END")
        samples.append(dict(id=name,kind=kind,origin=origin,tip=proof,replay_tip=proof,audit_tip=proof,
                            node="III.H",last_state=digest(closing),version=closing["cursor"]["version"],
                            cycle=closing["cursor"]["cycle"]))
    outcomes = [e for c in cycles for e in c["results"]]
    draws = [r for x in resumed for r in x.get("rolls",[])]
    draws.extend(r for o in outcomes for r in o["result"]["rolls"])
    index = {r["id"]:r["tip"] for r in samples if r["kind"]=="RESUMED"}
    inherited = {r["id"]:r["closing_tip"] for r in ctx.f["samples"]}
    lineage = [dict(id=r["id"],parent_tip=r["tip"],source_stop=r["source_stop"],
                    status="INHERITED" if r["admitted"] else "DEV_RESUMED" if r["id"] in index else "UNRESOLVED",
                    closing_tip=inherited.get(r["id"],index.get(r["id"],""))) for r in ctx.f["lineage"]]
    check({r["id"] for r in lineage if not r["closing_tip"]}=={"missing"},"POPULATION")
    files = sorted([*BASE.glob("*.py"),*(BASE/"tests").glob("test_*.py")])
    source = {f.relative_to(BASE).as_posix():store.sha(f.read_bytes()) for f in files
              if f.name not in ("intake.py","cli.py","test_review.py")}
    summary = dict(profile=source_g.PROFILE,graph_hash=p.graph.hash,population=len(lineage),
                   inherited=len(inherited),resumed=len(resumed),completed=sum(bool(r["closing_tip"]) for r in lineage),
                   blocked_samples=sum(not r["closing_tip"] for r in lineage),samples=len(samples),
                   extensions=len(episodes),cycles=len(cycles),follow_up_combats=len(outcomes),
                   distinct_follow_up_results=len({digest(o) for o in outcomes}),
                   prefixes=sum(len(x["prefix"]) for x in cycles),
                   assignments=sum(len(x["assignment"]) for x in cycles),
                   policy_events=sum(len(x["events"]) for x in commands),raw_draws=sum(len(r["raw"]) for r in draws),
                   groups=len(groups),rule_ids=len(ids),references=len(evidence),limitations=len(issues),
                   holds_unresolved=len(archive["holds"]),gaps={r["id"]:r["blocked"] for r in gaps},
                   ledger="PASS",replay="PASS",land_rules="PARTIAL",victory="NOT_RUN",full="BLOCKED")
    return dict(format="land-extended/1",stage=NUM,parent=PARENT,profile=source_g.PROFILE,
                source_lock=archive["source_lock"],page_index=archive["page_index"],pins=archive["pins"],
                evidence=evidence,rights=archive["rights"],distribution="EXCLUDED",additional_build=source,
                readings={},strict="BLOCKED",holds=archive["holds"],rules_applied=0,engine_input=False,
                game_ready=False,new_approvals=0,new_applied=0,summary=summary,coverage=groups,issues=issues,
                lineage=lineage,gaps=gaps,samples=samples,resumed=resumed,episodes=episodes,cycles=cycles,
                commands=commands)


def build():
    return assemble(source_g.load())


def open_session(anchor,family):
    ctx = source_g.load()
    store.verify(sys.modules[__name__],assemble(ctx),anchor)
    return session_g.Session(ctx,family)


def views(doc):
    return {"summary.csv":store.csv_bytes(("id","kind","node","cycle","version","tip"),
            [(r["id"],r["kind"],r["node"],r["cycle"],r["version"],r["tip"]) for r in doc["samples"]])}
