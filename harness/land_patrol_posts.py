"""CA. Replay each stopped patrol with unresolved and explicit site policies."""
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_campaign import Walk
from land_field_campaign import _BX, Calendar
from land_mixed import _read
from land_siting import archive
from land import engine, patrol_posts as posts, transition_audit
from land.kernel import SIDES,digest,require


_BZ = "c52eacc67dee7315d045b6ae01c437e1fdb9388d72e0208e940ac9f717a575b3"


def limits():
    a = _read("p2-ca/review","2f76cdfa50310bf8f0fffa643839d720edfdaa75f3061eb96ffad886c6f8685c")
    b = _read("p2-ca/check","a5682861496143cdd52763bd2a034b0cb6e84bf2ed1664e85a1a80335bd4b72b")
    require(a["reader"] == "review" and b["reader"] == "check" and a["values"] == b["values"],
            "CA_TRANSCRIPTION")
    return a["values"]


def _plan(cp,policy,rates):
    s = cp["start"]
    return dict(config=s["config"],weapons=s["weapons"],sinks=s["sinks"],scouts=s["scouts"],
                **s["retreat_rules"],detention=rates | dict(policy=policy,infantry=sorted(s["positions"]),
                                                             stock=dict.fromkeys(SIDES,20)))


def _exercise(old,prefix,policy,rates):
    cp = old["bundle"]
    prior = prefix["bundle"]
    require(digest(prior) == old["prior"] and cp["seed"] == prior["seed"],"CA_INPUT")
    baseline = engine.restore(cp,expected=digest(cp)).state
    require(baseline["reason"] == "UNRESOLVED_BZ_CUSTODY","CA_STOPPED")
    c = _plan(cp,policy,rates)
    sim = Walk(posts,posts.opening(**c),cp["seed"])
    actor_at = {p["side"]:p["at"] for p in sim.s["positions"].values()}
    require(len(actor_at) == len(sim.s["positions"]) == 2,"CA_CLOSED_SAMPLE")
    for cmd in prior["record"]["events"]:
        if sim.s["status"] != "RUNNING":
            break
        if cmd["action"] == "CLOSE_PATROL":
            for _ in range(len(sim.s["pending_posts"])):
                who = sim.s["pending_posts"][0]["captor"]
                (action,args), = sim.game.candidates(who)
                require(action in ("DETAIL","SHARE"),"CA_SELECTION")
                sim.send(who,action,*args)
                require(not sim.game.record()["events"][-1]["draws"],"CA_RNG")
        sim.send(cmd["actor"],cmd["action"],*cmd["args"])
        require(sim.game.record()["events"][-1]["draws"] == cmd["draws"],"CA_REPLAY_DRAWS")
    if policy == "EVIDENCE":
        require(sim.s["reason"] == "UNRESOLVED_CA_LOCATION" and not sim.s["interned"] and
                not sim.s["watch"] and sim.s["pending_posts"],"CA_HYPOTHESIS")
    else:
        expected = engine.restore(prior,expected=digest(prior)).state
        s = sim.s
        require(s["status"] == "RUNNING" and s["completed"] == 1 and not s["meals"] and
                all(s[k] == expected[k] for k in ("losses","stores","turn","positions")) and
                s["previous_reports"] == expected["intel"],"CA_CLOSE")
        lots = s["interned"]
        require(expected["custody"] == [{k:r[k] for k in ("source","captor","count")} for r in lots]
                and all(actor_at[r["captor"]] == r["at"] for r in lots),"CA_OWNERS")
        counts = Counter(r["captor"] for r in lots)
        require(len(counts) == len(s["watch"]) and all(
                u["toe"]+int(k in s["watch"]) == expected["stats"][k]["toe"]
                for k,u in s["stats"].items()),"CA_POPULATION")
        for i,who in enumerate(("CW","AX","CW"),1):
            Calendar.quiet(sim,who)
            require(sim.s["status"] == "RUNNING" and sim.s["interned"] == lots and
                    sim.s["losses"] == s["losses"] and sim.s["stats"] == s["stats"]
                    and all(sim.s["subsistence"][k] == 20 - i*rates["cost"]*
                            (-(-counts[k]//rates["group"])) for k in SIDES),"CA_NEXT")
    package = sim.game.checkpoint()
    require(engine.restore(package,expected=digest(package)).state == sim.s,"CA_REPLAY")
    cursor,accepted = transition_audit._random(cp["seed"],package["record"]["events"])
    require(package["record"]["cursor"] == cursor,"CA_CURSOR")
    return dict(bundle=package,prior=digest(cp),status=sim.s["status"],reason=sim.s["reason"],
                former=old["prior"],policy=policy,completed=sim.s["completed"],accepted=accepted,
                postings=len(sim.s["watch"]),lots=len(sim.s["interned"]),care=len(sim.s["meals"]),
                turns=sim.turns,tail=sim.path)


def run():
    rates = limits()
    missing = [r for r in archive("BZ",_BZ) if r["stopped"] == "UNRESOLVED_BZ_CUSTODY"]
    base = {digest(r["bundle"]):r for r in archive("BX",_BX)}
    require(len(missing) == len({r["prior"] for r in missing}) == 18,"CA_COHORT")
    records = [_exercise(old,base[old["prior"]],policy,rates)
               for old in missing for policy in ("EVIDENCE","RETURN")]
    advanced = records[1::2]
    return dict(former=len(missing),blocked=dict(Counter(r["reason"] for r in records if r["reason"])),
                carried=sum(r["completed"] == 4 for r in advanced),
                assigned=sum(r["postings"] for r in advanced),prisoners=sum(r["lots"] for r in advanced),
                meals=sum(r["care"] for r in advanced),commands=sum(
                    len(r["bundle"]["record"]["events"]) for r in records),
                strict_grants=0,anchor=digest(records)),records


if __name__ == "__main__":
    print(json.dumps(run()[0],sort_keys=True))
