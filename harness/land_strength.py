"""CC. Worked examples, raw-strength lattice and mixed-fire replay."""
from collections import Counter
from fractions import Fraction
from itertools import product
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_catalog import LOCAL,_raw,index
from land_garrison import chart_sources
from land_mixed import _read, tables
from land_siting import archive
from land import encounter,engine,gunnery,strength as cc,transition_audit
from land.kernel import SIDES,canonical,digest,require
from tests_land.test_encounter import mixed,send


_BP = "5844c81336dfcef0a558fb874fb25957289d2772da637e147fe51cd0fbe20f7a"
_A = "fed61d5b9e9a06d9babcdf37c0330a9187078d5f7cb1229bfd6793f7dafdc66b"
_B = "9b5f8be8619a3b64dc5bbc45c2dc8b7700436abaf4d17cfdb80dfb908fa5f088"


def source():
    proof = chart_sources()
    for k,part in (("land-rules","LandGameRules"),("errata-1979-09","ERR")):
        chart, = (LOCAL/"originals").rglob("*"+part+"*.pdf")
        proof[k] = index("sources",13)[k]["sha256"]
        _raw(chart,proof[k])
    a,b = [_read("p2-cc/"+k,pin) for k,pin in zip(("first","second"),(_A,_B),strict=True)]
    require(a["reader"] == "first" and b["reader"] == "second"
            and canonical(a["values"]) == canonical(b["values"]),"CC_TRANSCRIPTION")
    result = archive("BP",_BP)
    hold = index("register",13)
    require(not hold["SEP-023-1"]["applied"] and hold["SEP-028-1"]["applied"]
            and not result[0]["registry"]["SEP-023-1"] and result[0]["registry"]["SEP-028-1"]
            and hold["SEP-023-1"]["status"] == "HOLD","CC_CONFLICT")
    return a["values"],digest([proof,_BP,_A,_B])


def _grid(v,t):
    alternate = _read("p2-e/reading-B","10c5975009f9b0b55d8157164807d6f424fd0f78fa2b20405dbb3d418f11abf3")
    b = _read("p2-d/second","a89aadfb46a2712d35a2286c80f45bae752db6a24c54150aa4c73a74528da219")
    d = v["factor"]
    a,f = t["anti"],t["barrage"]
    faces = a["faces"]
    checks = Counter()
    outputs = []
    pairs = list(product(range(1,faces+1),repeat=2))
    require(f["faces"] == faces and a["divisor"] == f["divisor"] == d,"CC_FACES")
    for k in ("ANTI","BARRAGE"):
        cols = alternate["anti_by_power"] if k == "ANTI" else b["line"]["none_last_by_points"]
        for n in range(1 if k=="ANTI" else d//2,d*len(cols)+d//2):
            actual = cc.strength(k,n,d,policy="CONTEXT")
            require(actual == int(Fraction(n,d)+Fraction(1,2)),"CC_INDEPENDENT")
            batch = []
            for j,(x,y) in enumerate(pairs):
                if k == "BARRAGE":
                    hit = gunnery.barrage(f,actual*d,[x,y])
                    require(hit == ("NONE" if 10*x+y <= cols[actual-1] else "PIN"),"CC_LINE")
                    batch.append(hit)
                    checks["barrage"] += 1
                else:
                    for active in (False,True):
                        hit = gunnery.anti(a,actual*d if actual else n,[x,y],active)
                        require(hit == cols[min(actual,len(cols)-1)][max(0,j//2-int(active))],"CC_DAMAGE")
                        if 2*n == d:
                            try:
                                gunnery.anti(a,n,[x,y],active)
                            except ValueError as exc:
                                require(str(exc) == "UNRESOLVED_ANTI_ROUNDING","CC_HISTORICAL")
                            else:
                                raise ValueError("CC_UNSEALED")
                            checks["prior_half"] += 1
                        batch.append(hit)
                        checks["anti"] += 1
            outputs.append([k,n,actual,digest(batch)])
    for x,y in product(range(1,2*d+2),repeat=2):
        diff = encounter.clash["calculate"](x,y,"battalion","battalion",t["close"])
        left,right = [cc.strength("CLOSE",n,d,policy="CONTEXT",other=m) for n,m in ((x,y),(y,x))]
        require([left,right] == [diff.actual_a,diff.actual_d] and left-right == diff.basic,"CC_PAIR")
        outputs.append(["CLOSE",x,y,left,right])
        checks["close"] += 1
    return dict(checks),outputs


def _exercise(v,t,seed,policy):
    units = mixed()["units"]
    d = v["factor"]
    for u in units.values():
        if u["gun"]:
            u["gun"] = d//2+seed%(4*d)
        if u["anti"]:
            u["anti"] = d//2
    state = cc.opening(units=units,active=SIDES[seed%2],tables=t,
                       reading=v,expected=digest(v),policy=policy)
    game = engine.Engine(cc.name,state,seed)
    for _ in range(40):
        if game.state["phase"] in ("BLOCKED","DONE"):
            break
        for side in SIDES:
            menu = game.candidates(side)
            if not menu:
                continue
            op,args = menu[0]
            if op == "FIRE":
                args = [side+"g",encounter.foe(side)+"i"]
            if op == "ASSIGN":
                k = args[0]
                args = [k,1,2] if k.endswith("t") else [k,0,2]
            if op == "ABSORB":
                args = max(menu,key=lambda r:r[1][0].get("1"+side+"t",0))[1]
            send(game,side,op,*args)
            break
        else:
            raise ValueError("CC_STALLED")
    s = game.state
    cp = game.checkpoint()
    require(engine.restore(cp,expected=digest(cp)).state == s and
            not any(game.candidates(side) for side in SIDES) and not game.disposition().strict,
            "CC_REPLAY")
    n,_ = transition_audit._random(seed,cp["record"]["events"])
    require(n == cp["record"]["cursor"],"CC_RANDOM")
    if policy == "COMMON":
        require(s["reason"] == "UNRESOLVED_CC_OPERATOR" and not n,"CC_HOLD")
    else:
        require(s["phase"] == "DONE" or s["phase"] == "BLOCKED" and
                s["reason"] in ("UNRESOLVED_AK_EMPTY_CLOSE","UNRESOLVED_CRT_GAP"),"CC_END")
        for k,_,raw,actual in s["power"]:
            expected = int(Fraction(raw,d)+Fraction(1,2))
            if k == "CLOSE" and max(s["points"].values()) < d:
                expected = raw
            require(expected == actual,"CC_CHECK_VALUE")
    return dict(bundle=cp,reason=s["reason"],phase=s["phase"],powers=s["power"])


def run():
    v,proof = source()
    fitting = cc.calibrate(v,expected=digest(v))
    t = tables()
    checks,grid = _grid(v,t)
    trials = [_exercise(v,t,seed,policy) for seed in range(4*v["factor"])
              for policy in ("COMMON","CONTEXT")]
    result = Counter(r["reason"] or r["phase"] for r in trials)
    require(result["DONE"] and result["UNRESOLVED_CC_OPERATOR"] == len(trials)//2,"CC_SAMPLE")
    records = [dict(proof=proof,examples=fitting,checks=checks,grid=grid),*trials]
    return dict(examples=fitting["references"],matches=fitting["matches"],checks=checks,
                records=len(trials),results=dict(result),commands=sum(
                    len(r["bundle"]["record"]["events"]) for r in trials),strict_grants=0,
                anchor=digest(records)),records


if __name__ == "__main__":
    print(json.dumps(run()[0],sort_keys=True))
