"""BU. Re-run BT with explicit passes, then take paid alternative withdrawals."""
from fractions import Fraction
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_operations import trace
from land_siting import archive
from land_mixed import _read
from land_terrain import _tables
from land import disengage, engine, orders
from land.kernel import SIDES, digest, require
from tests_land.test_operations import prepare


_BT = "0a86f41b4fee7589741803cfdced49f893b577d53616819310dd140df31ac824"


def limits():
    first = _read("p2-d/cases","7a52641b1c3ad138aa786d161118d3322b258c2490f86d45f8e32b05c561b6ea")
    second = _read("p2-d/second","a89aadfb46a2712d35a2286c80f45bae752db6a24c54150aa4c73a74528da219")
    rules,_ = _tables()
    for k in ("retreat_limit","eligibility_floor"):
        require(digest(first[k]) == digest(second[k]),"BU_LIMIT_READING")
    require(first["eligibility_floor"] == rules["collapse"],"BU_COLLAPSE")
    return dict(radius=rules["repeat_radius"],reach=3,cap=first["retreat_limit"])


class Stream:
    """Capture graph entry and exit separately from the receipt's RNG."""
    def __init__(self,domain,start,seed):
        self.game = engine.Engine(domain,start,seed)
        self.actions = self.game.state["via"]
        self.bounds = []

    def send(self,who,op,*args):
        h = self.game
        h.submit("event"+str(h.version),h.version,who,op,list(args))
        s = h.state
        self.actions.extend(s["via"])
        self.bounds.append([s["node"],len(self.actions)])
        return s

    def finish(self,label):
        bundle = self.game.checkpoint()
        s = self.game.state
        require(engine.restore(bundle,expected=digest(bundle)).state == s,"BU_REPLAY")
        events = trace(self.actions)
        require(all(events[n-1]["target"] == k for k,n in self.bounds),"BU_TRANSITIONS")
        return dict(bundle=bundle,trace=events,steps=self.bounds,status=s["status"],
                    reason=s["reason"],label=label)


def _stay(row,params):
    cp = row["bundle"]
    frozen = engine.restore(cp,expected=digest(cp)).state
    base = cp["start"]
    start = disengage.opening(config=base["config"],sinks=base["sinks"],**params)
    run = Stream(disengage.name,start,cp["seed"])
    for event in cp["record"]["events"]:
        actor = event["actor"]
        s = run.send(actor,event["action"],*event["args"])
        require(run.game.record()["events"][-1]["draws"] == event["draws"],"BU_PREFIX_DRAWS")
        if s["node"] == "III.G.3.c":
            run.send(orders._other(actor),"STAY")
            require(not run.game.record()["events"][-1]["draws"],"BU_REROLL")
    r = run.finish("pass")
    require(r["trace"] == row["trace"] and
            all(run.game.state[k] == v for k,v in frozen.items() if k != "via"),"BU_OLD")
    return r | {"previous":digest(cp)}


def _trial(params,active,near,count):
    # Keep the supplied clear foot tariff and §13 cap. All other setup,
    # weather, physical pieces and capacities are explicit test controls.
    rates,_ = _tables()
    c = prepare(ax="c" if near else "a",cw="d" if near else "f")
    r = c["spec"]["terrain"]
    r["terrain"]["clear"][0] = rates["terrain"]["clear"][0]
    r["zoc_stack"] = rates["zoc_stack"]
    game = Stream(disengage.name,disengage.opening(config=c,sinks={},**params),count)
    h = game.game
    game.send("AX","FIRST",active)
    game.send("AX","DETERMINE")
    game.send(active,"START")
    attacker,defender = ("l","r") if active == "AX" else ("r","l")
    other = orders._other(active)
    prior = (game.send(active,"ATTACK",attacker,defender) if near else
             game.send(active,"FINISH_MOVES"))
    if near:
        path = list("efg" if active == "AX" else "ba")
    else:
        path = list("edc" if active == "AX" else "bcd")
    tariff = Fraction(rates["terrain"]["clear"][0])
    expected = near or count == 1 or tariff*count <= params["cap"]
    path = path[:count]
    args = [defender,path]
    require((["RETIRE",args] in h.candidates(other)) == expected,"BU_APPLICABILITY")
    if expected:
        after = game.send(other,"RETIRE",*args)
        require(after["positions"][defender]["at"] == path[-1] and
                Fraction(after["turn"]["units"][defender]["spent"]) == tariff*count,
                "BU_TRAVEL")
    else:
        before = h.checkpoint()
        try:
            game.send(other,"RETIRE",*args)
        except ValueError as exc:
            require(str(exc) == "ILLEGAL_ORDER" and before == h.checkpoint(),"BU_REJECT")
        else:
            raise AssertionError("BU_OVER_LIMIT")
    done = game.send(other,"STAY")
    require(done["stats"] == prior["stats"] and not done["participated"]
            and not done["pending"] and done["node"] == "REPEAT"
            and done["turn"]["units"][attacker] == prior["turn"]["units"][attacker],"BU_CLEAR")
    if near and expected:
        game.send(active,"AGAIN")
        target = prior["positions"][defender]["at"]
        game.send(active,"MARCH",attacker,[[target,""]])
        require(h.state["vacated"] == [] and
                Fraction(h.state["turn"]["units"][attacker]["spent"]) == tariff,"BU_VACATED")
        game.send(active,"FINISH_MOVES")
        game.send(other,"STAY")
    for actor,op in ((active,"END"),(active,"HANDOFF"),(other,"START"),
                     (other,"FINISH_MOVES"),(active,"STAY"),(other,"END"),(other,"HANDOFF")):
        game.send(actor,op)
    require(h.state["status"] == "OS_COMPLETE" and h.record()["cursor"] == 2,"BU_CLOSE")
    return game.finish("near" if near else "far") | dict(requested=args,accepted=expected)


def run():
    params = limits()
    cohort = [_stay(row,params) for row in archive("BT",_BT)]
    extra = [_trial(params,side,near,n) for side in SIDES for near in (True,False)
             for n in range(1,3 if near and side == "CW" else 4)]
    edges = [e for r in extra for e in r["trace"] if e["node"] == "III.G.3.c"
             and e["choice"] == "RETREAT" and e["target"] == "III.G.3.d"]
    require(len(cohort) == 12 and len(extra) == 11 and
            len(edges) == sum(r["accepted"] for r in extra) and
            {e["active"] for e in edges} == set(SIDES),"BU_COUNT")
    records = cohort+extra
    return dict(compatible=len(cohort),extra=len(extra),retirements=len(edges),
                excess=len(extra)-len(edges),paid_entries=sum(r["label"]=="near" for r in extra),
                commands=sum(len(r["bundle"]["record"]["events"]) for r in records),
                complete=sum(r["status"]=="OS_COMPLETE" for r in records),strict_grants=0,
                anchor=digest(records)),records


if __name__ == "__main__":
    print(json.dumps(run()[0],sort_keys=True))
