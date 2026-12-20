"""BS. Price reviewed terrain in isolation and vary synthetic feeder links."""
from collections import Counter
from copy import deepcopy
from fractions import Fraction
from itertools import product
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_absence import decisions, _BB
from land_junctions import read
from land_siting import archive
from land_terrain import _tables
from land_victory import settings
from land import junctions, passages, relief
from land.kernel import digest, require
from tests_land.test_victory import unit


_BI = "ed435f6040972c3de97d93a1f499d659fed69085508e92eebcd86aa99e366159"
_BJ = "e5c6fd3cdd5823702c5b15c96750e22ab7a210fda6b516f57fe40f41a3643469"


def _prices():
    rules,_ = _tables()
    before = {r["id"]:r for r in archive("BI",_BI)}
    more = {r["key"]:r for r in archive("BJ",_BJ)[1:]}
    for k,x,src,_,_ in read():
        prev = before[k]
        require(prev["previous"] == digest(src) and prev["observed"] == [x.first,x.second]
                and prev["reason"] == x.reason,"BS_PREVIOUS")
        if not x.reason:
            ways = [(x.stops[i],x.stops[-1-i],"") for i in (0,-1)]
        elif k in more:
            a,b = more[k]["readings"]
            require(passages.segments(x,a,b) == more[k]["sides"],"BS_DETAILS")
            ways = [(u,v,way) for checks in more[k]["checks"]
                    for side,motor,u,v,way,_ in checks if motor and side == "AX"]
        else:
            require(x.reason == "OUTSIDE","BS_MISSING")
            continue
        for u,v,way in ways:
            try:
                if not x.reason:
                    cp,bp = junctions.cross(x,rules,"AX",True,u,kind="light_truck")
                else:
                    cp,bp = passages.step(x,a,b,rules,"AX",True,u,v,way=way,kind="light_truck")
            except ValueError as exc:
                require(str(exc).startswith(("UNRESOLVED_BJ_","ILLEGAL_")),"BS_STEP")
                rate = str(exc)
            else:
                rate = [str(cp),str(bp)]
            yield [k,u,v,way,rate]


def _case(c,proof,gt,force,price):
    change = dict(network="n",units=force)
    return dict(gt=gt,proof=proof,complete=True,stages=[[deepcopy(change)] for _ in range(3)],
                close=change,nets={"n":dict(config=c,tariffs=[["base","dump",price]])})


def _try(v):
    return relief.review(v,expected=digest(v))


def run():
    proof = digest([decisions(["D15"]),_BB,_BI,_BJ])
    baseline = archive("BB",_BB)[0]
    require(baseline == settings(),"BS_BB")
    r = baseline["rules"]
    sites = [k for area in baseline["goals"] for k in area]
    forces = {k:unit(k) for k in sites}
    records = [[proof,baseline]]
    gaps = 0
    for site,i in product(sites,range(3)):
        v = _case(baseline,proof,1,forces,0)
        v["stages"][i].insert(0,deepcopy(v["close"]))
        del v["stages"][i][0]["units"][site]
        result = _try(v)
        require(result["status"] == "CONTINUE" and not result["held"],"BS_GAP")
        records.append([v,result])
        gaps += 1
    rates,denied = Counter(),Counter()
    seen = set()
    for edge in _prices():
        require(tuple(edge[:4]) not in seen,"BS_DUPLICATE")
        seen.add(tuple(edge[:4]))
        records.append(edge)
        charge = edge[-1]
        if type(charge) is str:
            denied[charge] += 1
        else:
            rates[charge[0]] += 1
    trials = Counter()
    for key,(limit,delta,feeder) in product(sorted(rates),product(("ax","cw"),(-1,0,1),(0,1,None))):
        # The test connector pays the remaining margin. No assertion that
        # the actual seam is adjacent to a goal, a dump or a feeder.
        c = deepcopy(baseline)
        step = Fraction(key)
        scale = c["scale"] = step.denominator
        margin = r[limit]*scale+delta-step.numerator
        require(margin >= 0,"BS_MARGIN")
        n = c["network"]
        n["sites"].append("approach")
        target = sites[0] if limit == "ax" else "probe"
        n["truck"] = [e for e in n["truck"] if e[0] != target]
        n["truck"].extend([[target,"approach",margin],["approach","dump",step.numerator]])
        gt,units = (1,forces) if limit == "ax" else (r["first"],{"x":unit(target)})
        v = _case(c,proof,gt,units,feeder)
        result = _try(v)
        if delta <= 0 and (feeder is None or feeder+delta > 0):
            expected = "UNRESOLVED"
        elif limit == "ax":
            expected = "AX" if delta <= 0 else "CONTINUE"
        else:
            expected = "CW" if delta > 0 else "CONTINUE"
        require(result["status"] == expected and not result["approved"],"BS_THRESHOLD")
        trials[expected] += 1
        records.append([key,v,result])
    require(sum(rates.values())+sum(denied.values()) == len(seen) == 466 and
            sum(trials.values()) == 18*len(rates),"BS_CENSUS")
    return dict(quoted=sum(rates.values()),distinct=len(rates),gaps=gaps,
                illegal=sum(n for k,n in denied.items() if k.startswith("ILLEGAL_")),
                unpriced=sum(n for k,n in denied.items() if k.startswith("UNRESOLVED_")),
                thresholds=dict(trials),actual_routes=0,strict_grants=0,anchor=digest(records)),records


if __name__ == "__main__":
    print(json.dumps(run()[0],sort_keys=True))
