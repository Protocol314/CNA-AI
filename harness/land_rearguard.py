"""BV. Test privately priced arrival outcomes and verify owner loss sets."""
from collections import Counter
from fractions import Fraction
from itertools import combinations, product
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_disengage import limits, Stream
from land_fallback import _BC
from land_siting import archive
from land_terrain import _tables
from land import rearguard, orders
from land.kernel import SIDES, digest, require
from tests_land.test_rearguard import force


_BU = "b66b2326e46f39ac925af52b28bfa1e5be56e80be0f9fff8a282cfe3f9d38f65"


def _reference(toe,base,missing,pct,up):
    """Enumerate all optimal remainder recipients, including ties, then losses."""
    first = sum(toe)*base
    numerator = [n*m*pct for n,m in zip(toe,missing,strict=True)]
    def rounded(x):
        return -(-x//100) if up else x//100
    due = rounded(first+sum(numerator))
    lower = [[0]*len(toe)]
    if len(set(missing)) != 1:
        floors = [x//100 for x in numerator]
        count = due-rounded(first)-sum(floors)
        awards = list(combinations(range(len(toe)),count))
        scores = [sum(numerator[k]%100 for k in w) for w in awards]
        lower = [[n+int(i in w) for i,n in enumerate(floors)]
                 for w,score in zip(awards,scores,strict=True) if score == max(scores)]
    return {r for r in product(*(range(1+min(due,n)) for n in toe))
            if sum(r) == due and any(all(x >= y for x,y in zip(r,v,strict=True)) for v in lower)}


def _check(pct):
    cases = []
    for toe in ([1,2,3],[5,5,5],[7,9,11],[1,10],[10,1]):
        keys = list("xyz"[:len(toe)])
        amounts = dict(zip(keys,toe,strict=True))
        for steps,up,rate in product(product(range(4),repeat=len(toe)),(True,False),(0,7,33)):
            missed = dict(zip(keys,steps,strict=True))
            expected = _reference(toe,rate,steps,pct,up)
            rows = list(rearguard.allocations(amounts,rate,missed,pct,up))
            require(len(rows) == len(expected) and expected ==
                    {tuple(row.get(k,0) for k in keys) for row in rows},"BV_DISTRIBUTION")
            cases.append([toe,list(steps),rate,up,len(rows),digest(rows)])
    return cases


def _sample(first,shape,mode,combat,price):
    c = force(shape,first)
    c.update(limits())
    spec = c["config"]["spec"]
    spec["combat"] = combat
    spec["terrain"]["terrain"]["clear"][0] = price
    other = orders._other(first)
    stream = Stream(rearguard.name,rearguard.opening(**c),0)
    send = stream.send
    h = stream.game
    send("AX","FIRST",first)
    send("AX","DETERMINE")
    send(first,"START")
    send(first,"FINISH_MOVES")
    for k,at in zip("rst",shape):
        if at != "d":
            send(other,"RETIRE",k,["d"] if at == "e" else ["e","d"])
    send(other,"STAY")
    send(first,"COMMIT","l","d")
    state = send(first,"ASSAULT","l","d")
    q = state["contest"]
    require(not state["reason"] and q["automatic"] == ("d" not in shape)
            and h.record()["cursor"] == (2 if q["automatic"] else 6),"BV_DICE")
    ds = q["defenders"]
    required = q["result"]["retreat"]
    table = combat["tables"]["close"]
    if q["automatic"]:
        require(required == table["no_defense_retreat"],"BV_DISTANCE")
    else:
        require(q["differential"]["raw_d"] == shape.count("d")*10,"BV_EXCLUSION")
    paths = {k:list("efg"[:required if mode == "full" or mode == "split" and k != "r" else 0])
             for k in ds}
    send(other,"ROUTES",paths)
    candidates = [a[0] for op,a in h.candidates(other) if op == "CASUALTIES"]
    baseline = _reference([10]*len(ds),q["result"]["loss_d"],[required-len(paths[k]) for k in ds],
                          table["refused_percent"],False)
    require(len(candidates) == len(baseline) and
            {tuple(r.get(k,0) for k in ds) for r in candidates} == baseline,"BV_MENU")
    pick = min(candidates,key=lambda v:max(v.values(),default=0))
    after = send(other,"CASUALTIES",pick)
    require(not after["reason"] and after["node"] == "III.G.4","BV_SETTLED")
    for k in ds:
        before = state["turn"]["units"][k]
        paid = Fraction(before["spent"])+combat["rates"]["defend"]+price*len(paths[k])
        require(after["stats"][k]["toe"] == 10-pick.get(k,0)
                and after["losses"][k] == pick.get(k,0)
                and after["turn"]["units"][k]["spent"] == str(paid)
                and after["positions"][k]["at"] == (paths[k] or ["d"])[-1]
                and after["stats"][k]["ready"][2] == 5-int(k in q["contributors"]),
                "BV_RECEIPT")
        if q["automatic"]:
            require(after["turn"]["units"][k]["cohesion"] ==
                    before["cohesion"]-table["no_defense_dp"],"BV_AUTOMATIC")
    require(("d" in after["vacated"]) == all(paths.values()),"BV_VACANCY")
    send(first,"LOCK")
    for actor,op in ((first,"END"),(first,"HANDOFF"),(other,"START"),(other,"FINISH_MOVES")):
        send(actor,op)
    if mode != "full":
        # The former attacker retires on the return portion. No compulsory
        # front may be silently skipped just because its earlier attack ended.
        send(first,"RETIRE","l",["b"])
    send(first,"STAY")
    if h.state["node"] == "III.G.3.d":
        require(not h.state["contest"]["mandatory"],"BV_RETURN_CONTACT")
        send(other,"DECLINE")
    send(other,"END")
    send(other,"HANDOFF")
    require(h.state["status"] == "OS_COMPLETE" and not h.state["contact"] and
            not h.state["engaged"],"BV_HANDOFF")
    return stream.finish(mode) | dict(automatic=q["automatic"],selection=pick)


def run():
    old = archive("BU",_BU)
    require(any(e["choice"] == "RETREAT" for r in old for e in r["trace"]),"BV_PREVIOUS")
    combat = archive("BC",_BC)[2]["bundle"]["start"]["config"]["spec"]["combat"]
    price = _tables()[0]["terrain"]["clear"][0]
    checks = _check(combat["tables"]["close"]["refused_percent"])
    runs = [_sample(side,shape,case,combat,price) for side in SIDES for shape in ("e","ef","ed","edf")
            for case in ("full","remain","split") if case != "split" or len(shape) > 1]
    records = [[_BU,_BC,checks],*runs]
    return dict(scenarios=len(runs),automatic=sum(x["automatic"] for x in runs),
                outcomes=dict(Counter(r["status"] for r in runs)),distributions=len(checks),
                split=sum(r["label"]=="split" for r in runs),
                commands=sum(len(x["bundle"]["record"]["events"]) for x in runs),
                strict_grants=0,anchor=digest(records)),records


if __name__ == "__main__":
    print(json.dumps(run()[0],sort_keys=True))
