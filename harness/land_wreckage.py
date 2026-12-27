"""CW. Replay every preceding armor contact and audit recovery point by point."""
from collections import Counter
from hashlib import sha256
from itertools import product
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_garrison import chart_sources
from land_mixed import _read
from land_siting import archive
from land import engine,wreckage as w
from land.kernel import canonical,digest,require
from tests_land.test_wreckage import shop

_A = "8a8a684d39c4adc8932c80e769e458bedb665eb8876eebd0a4ab71b4d92c8879"
_B = "dcd6afc2aa9a095b2463ac7e85ade83d6201fbf36802cc58d4e8e82025cc37f4"
_CV = "b62f001f39282158addfd48dd09053ae1fbf7d362e0bab2647ea5df07cb4d752"


def _lookup(r,side,nation,mode,die):
    col = "field" if mode=="FIELD" else "all" if side=="CW" else nation
    index = die+int(mode=="TEMP")
    return index,r["chart"][col][index-1]


def inputs():
    x,y = [_read("p2-cw/"+k,p) for k,p in (("first",_A),("second",_B))]
    require(x["reader"]=="first" and y["reader"]=="second"
            and canonical(x["values"])==canonical(y["values"]),"CW_READINGS")
    a,b = x["values"],y["values"]
    checks = []
    for side,nation,mode,die in product(("CW","AX"),("DE","IT","CW"),
                                       ("FIELD","TEMP","MAJOR"),range(1,b["faces"]+1)):
        if mode=="FIELD" and (side,nation) not in (("CW","CW"),("AX","DE")):
            continue
        expected = _lookup(b,side,nation,mode,die)
        require(w.result(a,side,nation,mode,die)==expected,"CW_COLUMN")
        checks.append([side,nation,mode,die,*expected])
    return a,b,digest([chart_sources(),_A,_B,_CV]),checks


def _plan(i,units,items,a,proof):
    v = dict(network=[],rules=a,proof=proof,minor="PLUS",relocation="PRINTED",
             sites={},teams={},windows=[])
    info,plan = {},{}
    for j,k in enumerate(sorted(items)):
        side = "CW" if units[k]["side"]=="AX" else "AX"
        start = "entry"+k
        at = units[k]["at"]
        path = ["one"+k,"two"+k,"shop"+k]
        dst = path[-1]
        v["network"].append([start,at,1])
        v["network"].extend([x,y,n] for x,y,n in zip([at]+path,path,[4,3,3]))
        info[k] = ["CW" if k=="c" else "IT" if i%2 else "DE","type"+k]
        mode = "TEMP" if (i+j)%4<2 else "MAJOR"
        v["sites"][dst] = dict(mode=mode,owner=side,fuel=100,stores=100)
        v["windows"].append(dict(mode="ENTRY",start=start,at=at,side=side,os=1,
                                 blocked=[],protected=False))
        plan[k] = side,path,(i+j)%5<2,mode
    v["windows"] += [shop(2,side) for side,_,tow,_ in plan.values() if tow]
    v["windows"] += [shop(3,side) for side,_,_,_ in plan.values()]
    return info,v,plan


def _recover(i,cp,a,b,proof,stats):
    parent = digest(cp)
    state = engine.restore(cp,expected=parent).state
    if state["phase"]!="DONE":
        try:
            w.from_battle(cp,{},{},expected=digest([cp,{},{}]))
        except ValueError as exc:
            require(str(exc)=="CW_FINAL" and state["phase"]=="UNRESOLVED","CW_REFUSAL")
            stats.update(denied=1)
            return [i,parent,"BLOCKED"]
        raise ValueError("CW_LEAK")
    items = state["wrecks"]
    info,v,plan = _plan(i,state["units"],items,a,proof)
    h = w.from_battle(cp,info,v,expected=digest([cp,info,v]))

    def act(side,op,*args):
        h.submit(str(h.version),h.version,side,op,list(args))

    for k,(side,path,tow,_) in plan.items():
        m = h.state["markers"][k]
        require(m["at"]==state["units"][k]["at"] and m["qty"]==items[k]
                and m["owner"]==state["units"][k]["side"],"CW_TRANSFER")
        act(side,"TAKE",[] if tow else path)
    for k,(side,path,tow,_) in plan.items():
        if tow:
            act(side,"TOW",k,path,None)
            act(side,"END_TOW")
            require(h.candidates(side)==[["RESOLVE",[]]],"CW_LOCK")
            act(side,"RESOLVE")
            stats.update(tows=1)
    cursor = 0
    results = []
    for k,(side,path,_,mode) in plan.items():
        n = items[k]
        act(side,"END_TOW")
        act(side,"BOOK",k,n,None)
        before = h.state["sites"][path[-1]]
        require(before["fuel"]==100-b["fuel"]*n and before["stores"]==100-b["stores"]*n
                and h.record()["cursor"]==cursor,"CW_PREPAY")
        act(side,"RESOLVE")
        cp2 = h.checkpoint()
        outcomes = Counter()
        faces = b["faces"]
        for draw in cp2["record"]["events"][-1]["draws"]:
            byte = sha256(f'land/v1/{cp2["seed"]}/{cursor}'.encode()).digest()[0]
            keep = byte<256-256%faces
            require(draw==dict(index=cursor,raw=byte,faces=faces,accepted=keep),"CW_RANDOM")
            cursor += 1
            if keep:
                index,tag = _lookup(b,side,info[k][0],mode,byte%faces+1)
                results.append([k,index,tag])
                outcomes[tag] += 1
        s = h.state
        lots = [r for r in s["released"] if r["key"]==k]
        require(sum(outcomes.values())==n and len(lots)==outcomes["R"]
                and all([r["nation"],r["model"]]==info[k] and r["owner"]==side for r in lots)
                and s["discarded"].get(k,0)==outcomes["J"] and s["markers"][k]["qty"]==outcomes["-"]
                and s["sites"][path[-1]]==before,"CW_BALANCE")
        stats.update(attempts=n,ready=outcomes["R"],junk=outcomes["J"],left=outcomes["-"])
    require(h.state["phase"]=="DONE" and h.record()["cursor"]==cursor
            and results==[[r["key"],r["index"],r["result"]] for r in h.state["attempts"]]
            and engine.restore(cp2,expected=digest(cp2)).state==h.state,"CW_REPLAY")
    stats.update(continued=1,draws=cursor,commands=h.version)
    return [i,parent,info,cp2]


def run():
    a,b,proof,checks = inputs()
    stats = Counter()
    records = [checks]
    for i,cp in enumerate(archive("CV",_CV)[1:]):
        records.append(_recover(i,cp,a,b,proof,stats))
    require(stats["continued"]+stats["denied"]==len(records)-1
            and stats["attempts"]==stats["ready"]+stats["junk"]+stats["left"],"CW_COHORT")
    return dict(anchor=digest(records),checks=len(checks),strict_grants=0,**stats),records
