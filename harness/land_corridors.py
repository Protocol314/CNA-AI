"""CI. Rebuild every same-row corridor and reconcile per-leg and running charges."""
from collections import Counter
from fractions import Fraction
from itertools import product
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_junctions import read
from land_passages import _BASE
from land_shoreline import _BJ, readings
from land_siting import archive
from land_terrain import _tables
from land import corridors as ci, engine
from land.kernel import SIDES, canonical, digest, require


_CH = "f13eca5c9755d389738c868b91786208fc69d694c133d3aec0144a6187ff40ba"


def _rows():
    first,second = readings()
    simple = {r["id"]:r for r in archive("BI",_BASE)}
    special = {r["key"]:r for r in archive("BJ",_BJ)[1:]}
    final = {(r["key"],r["index"]):r for r in archive("CH",_CH)}
    for k,x,src,_,_ in read():
        old = simple[k]
        require(old["observed"] == [x.first,x.second] and old["previous"] == digest(src)
                and old["reason"] == x.reason,"CI_PRIOR")
        previous = special.get(k,{}).get("readings")
        route = ci.compile_row(x,previous,first.get(k),second.get(k))
        costs = {}
        if k in special:
            row = special[k]
            for i,edge in enumerate(row["sides"]):
                if edge["reason"]:
                    item = final[k,i]
                    require(item["prior"] == edge and
                            item["observations"] == [first[k],second[k]],"CI_DETAIL")
                    for side,motor,back,way,result in item["checks"]:
                        costs[i,side,motor,back,way] = result
                else:
                    for side,motor,start,end,way,result in row["checks"][i]:
                        require({start,end} == {edge["start"],edge["end"]},"CI_DIR")
                        costs[i,side,motor,start==edge["end"],way] = result
        yield k,route,old,costs


def _price(old,costs,side,motor,back,ways,mode,road):
    if not costs:
        name = old["stops"][-1 if back else 0]
        v, = [r[3:] for r in old["charges"] if r[:3]==[side,motor,name]]
        return v[0] if len(v)==1 else v
    cp = bp = Fraction()
    for i,way in enumerate(ways):
        j = len(ways)-1-i if back else i
        result = costs[j,side,motor,back,way]
        if result == "UNRESOLVED_SALT_ROAD":
            if mode == "NOTE":
                return "ILLEGAL_SALT"
            if mode == "TEXT":
                result = road
        if type(result) is str:
            return result
        cp += Fraction(result[0])
        bp += Fraction(result[1])
    return [str(cp),str(bp)]


def _case(route,rules,side,motor,back,ways,mode,expected,seq):
    built = [True if r["link"]=="road" else None for r in route["legs"]]
    start = ci.opening(route,expected=digest(route),rules=rules,side=side,motor=motor,
                       mode=mode,built=built,slots=route["scope"]=="SLOT",
                       reverse=back,limit=100)
    h = engine.Engine(ci.name,start,seq)
    other = SIDES[1-SIDES.index(side)]
    failure = None
    for way in ways:
        require(h.observe(other) == {"version":h.version} and not h.candidates(other),
                "CI_TURN")
        if ["CROSS",[way]] not in h.candidates(side):
            failure = h.state["denied"][way]
            break
        h.submit("move"+str(h.version),h.version,side,"CROSS",[way])
    cp = h.checkpoint()
    s = h.state
    actual = failure or [s["spent"],s["wear"]]
    require(expected == actual and (s["phase"]=="DONE") == (failure is None)
            and not h.disposition().strict and cp["record"]["cursor"] == 0
            and canonical(engine.restore(cp,expected=digest(cp)).state)==canonical(s),
            "CI_RESULT")
    return dict(side=side,motor=motor,reverse=back,mode=mode,choices=list(ways),
                result=actual,accepted=h.version,phase=s["phase"],seed=seq,record=cp["record"])


def run():
    source,chart = _tables()
    rules = {k:source[k] for k in ("terrain","crossing","salt_allowed","desert_excluded",
                                    "road","track_factor","dev_d10")}
    road = chart[12][2:4]
    records = []
    kinds,totals,denials = Counter(),Counter(),Counter()
    commands = active = seq = candidates = 0
    for k,route,old,costs in _rows():
        kinds[route["scope"]] += 1
        legs = route["legs"]
        trials = []
        if legs:
            require(len(legs)==1+int(k[2:])%2,"CI_PARITY")
            active += 1
            options = [("",r["link"]) if r["link"] else ("",) for r in legs]
            if costs:
                for j,choices in enumerate(options):
                    require({key[-1] for key in costs if key[0]==j}==set(choices),"CI_CHOICES")
            for side,motor,back in product(SIDES,(False,True),(False,True)):
                for ways in product(*options[::(-1 if back else 1)]):
                    args = old,costs,side,motor,back,ways
                    modes = ["AGREE"]
                    if _price(*args,"AGREE",road) == "UNRESOLVED_SALT_ROAD":
                        modes.extend(["TEXT","NOTE"])
                        candidates += 1
                    for mode in modes:
                        seq += 1
                        expected = _price(*args,mode,road)
                        t = _case(route,rules,side,motor,back,ways,mode,expected,seq)
                        commands += t["accepted"]
                        totals[t["phase"]] += 1
                        if type(expected) is str:
                            denials[expected] += 1
                        trials.append(t)
        else:
            try:
                ci.opening(route,expected=digest(route),rules=rules,side="AX",motor=False,
                           mode="AGREE",built=[],slots=True,reverse=False,limit=100)
            except ValueError as e:
                require(str(e)=="UNRESOLVED_CI_CROSSING","CI_DENIAL")
            else:
                raise ValueError("CI_LEAK")
        records.append(dict(key=k,route=route,trials=trials))
    require(len({r["key"] for r in records})==len(records)==240
            and candidates and seq==sum(totals.values()),"CI_CENSUS")
    return dict(rows=len(records),scopes=dict(kinds),through=active,
                trials=seq,commands=commands,outcomes=dict(totals),rejected=dict(denials),
                salt_pairs=candidates,strict_grants=0,anchor=digest(records)),records
