"""CV. One contact per experiment. Cross-check owner allocations without the solver."""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_catalog import LOCAL,_raw,index
from land_mixed import _read
from land_fire_lanes import inputs as fire_readings
from land import armor_loss as m,engine
from land.kernel import canonical,digest,require
from tests_land.test_armor_loss import duel,unit

_A = "8260972c3ce7d37232dc4c016fe6f6ab6f90b286499e15daa436ea50a8fdfa12"
_B = "0e644f0ae0d33cec4add83cc736bc349ce4d15d7c68a6781e81b6235abcee2b0"
_AUDIT = "19e3e4fc529a4427380864a4a2106e11f4c7c07cfe370e4d773e8d3776d89bb9"


def inputs():
    x,y = [_read("p2-cv/"+k,p) for k,p in (("first",_A),("second",_B))]
    require(x["reader"]=="first" and y["reader"]=="second"
            and canonical(x["values"])==canonical(y["values"]),"CV_READINGS")
    note = y["values"]
    require(note["tank_only"] and note["body_vulnerable"] and not note["errata_vulnerable"]
            and not note["prior_cap"] and note["errata_cap"],"CV_VARIANTS")
    links = {q["id"]:q for q in map(json.loads,
             _raw(LOCAL/"p2-a/review-001/links-001.jsonl",_AUDIT).splitlines())}
    current,review = index("register",13),index("dispositions",13)
    for k,tag,case in (("SEP-025-1","SUPPORTED","14.47"),("SEP-026-1","SPLIT","14.48")):
        require(links[k]["index_case"]==case and links[k]["base"]=="land-rules:22"
                and links[k]["source"]=="errata-1979-09:1" and not links[k]["applied_private"]
                and current[k]["status"]==tag==links[k]["status"] and not current[k]["applied"]
                and review[k]["population"]=="UNAPPROVED","CV_APPROVAL")
    scene,foot,ref = fire_readings()
    scene["scene"]["assault"] = {"c":"b"}
    rules = {k:x["values"][k] for k in ("vulnerable","loss_limit","boost")}
    proof = digest([scene["scene"]["proof"],_A,_B,_AUDIT])
    return scene,rules,proof,note,foot,ref


def _enumerate(slots,damage,budget):
    possible = {}
    for claim in product(*(range(n+1) for n,_,_ in slots.values())):
        mass = 0
        total = 0
        for n,(_,p,half) in zip(claim,slots.values(),strict=True):
            total += p*n
            mass += n*half
        if mass<=budget:
            possible[claim] = total
    need = min(damage,max(possible.values()))
    result = set()
    for claim,total in possible.items():
        if total<need:
            continue
        if all(not n or total-p<need for n,(_,p,_) in zip(claim,slots.values(),strict=True)):
            result.add(tuple(sorted(zip(slots,claim,strict=True))))
    return result


def _vector(data):
    return {tuple(sorted(x.items())) for x in data}


def _matrices():
    stats = Counter()
    vectors = []
    for a,b,c,limit,damage in product(range(1,4),range(1,4),range(1,4),range(4),range(19)):
        pool = {"h":[2,a,True],"i":[2,b,True],"t":[2,c,False]}
        expected = _enumerate(pool,damage,limit)
        actual = m.options(damage,{k:v[:2] for k,v in pool.items()},{"h","i"},limit)
        require(expected==_vector(actual) and len(expected)==len(actual),"CV_ENUMERATE")
        vectors.append([a,b,c,limit,damage,digest(actual)])
        stats.update(pools=1,vectors=len(actual))
    return vectors,stats


def _scene(config,kind,edition):
    context,rules,proof,*_ = config
    w = duel() | dict(context=context,proof=proof,rules=rules,edition=edition)
    w["units"]["a"].update(anti=19)
    w["units"]["c"].update(anti=21)
    if kind=="mixed":
        w["units"]["h"] = unit("AX","halftrack",haul=2,armor=1)
        w["plans"]["AX"]["fire"]["h"] = [0,3]
        w["used"] = 1
    if kind=="sp":
        w["units"]["a"].update(kind="sp",vuln=1)
    if kind=="halftrack":
        w["units"]["a"].update(kind=kind,haul=2,armor=1)
        w["used"] = 1
    if kind=="arrived":
        w["units"]["a"].update(arrived=True)
        w["plans"]["AX"]["fire"]["a"] = [0,0]
    return w


def _slots(kind,note,body):
    if kind=="sp":
        return {"0a":[2,2+note["vulnerable"]*body,False],"1a":[2,2+int(body),False]}
    if kind=="arrived":
        return {"2a":[4,2,False]}
    if kind=="halftrack":
        return {"0a":[2,note["boost"],True],"1a":[2,note["boost"],True]}
    p = {"0a":[2,2,False],"1a":[2,2,False]}
    if kind=="mixed":
        p["1h"] = [3,1,True]
    return p

def _volley(config,kind,seed,edition):
    v = _scene(config,kind,edition)
    _,_,_,note,foot,ref = config
    h = engine.Engine(m.name,m.opening(v,expected=digest(v)),seed)
    for j in (("CW","AX") if seed%2 else ("AX","CW")):
        h.submit(j,h.version,j,"PLAN",["fire"])
    draws = h.record()["events"][1]["draws"]
    dice = []
    for i,d in enumerate(draws):
        byte = sha256(f"land/v1/{seed}/{i}".encode()).digest()[0]
        keep = byte<252
        require(d==dict(index=i,raw=byte,faces=6,accepted=keep),"CV_RANDOM")
        if keep:
            dice.append(byte%6)
    require(len(dice)==(2 if kind=="arrived" else 4),"CV_SIZE")
    def damage(i):
        x,y = dice[i:i+2]
        return ref[4][max(0,3*x+y//2+(0 if i else foot["row"]))]
    cost = {"AX":7 if kind=="arrived" else 3,"CW":1}
    require(h.state["ammo"]==cost,"CV_COST")
    claims = {}
    for body in (True,False):
        slots = _slots(kind,note,body)
        cap = 99 if body else note["loss_limit"]-v["used"]
        claims[body] = _enumerate(slots,damage(0),cap)
    expected = claims[edition=="BODY"]
    held = edition=="COMMON" and claims[False]!=claims[True]
    if held:
        require(h.state["phase"]=="UNRESOLVED" and h.state["reason"]=="UNRESOLVED_CV_EDITION"
                and h.state["units"]==v["units"] and not h.state["wrecks"]
                and not h.candidates("CW") and not h.candidates("AX"),"CV_AMENDMENT")
    else:
        cw = _enumerate({"0c":[2,2,False],"1c":[2,2,False]},
                        0 if kind=="arrived" else damage(2),0)
        require(_vector(h.state["menus"]["AX"])==expected and _vector(h.state["menus"]["CW"])==cw,
                "CV_OPTIONS")
        for side in ("AX","CW"):
            menu = h.candidates(side)
            op,args = menu[seed%len(menu)]
            h.submit(side+"loss",h.version,side,op,args)
        s = h.state
        wrecks,trucks = {},{}
        for key,u in v["units"].items():
            claim = s["claims"][u["side"]]
            lost = sum(value for slot,value in claim.items() if slot[1:]==key)
            require(s["units"][key]["toe"]+lost==u["toe"],"CV_COUNT")
            if lost and u["kind"]=="tank":
                wrecks[key] = lost
            if lost and u["kind"]=="halftrack":
                trucks[key] = u["haul"]*lost
        require(s["phase"]=="DONE" and (s["wrecks"],s["trucks"])==(wrecks,trucks),"CV_MARKERS")
    cp = h.checkpoint()
    require(engine.restore(cp,expected=digest(cp)).state==h.state,"CV_REPLAY")
    stats = dict(sessions=1,held=int(held),commands=h.version,draws=len(draws),
                 wrecks=sum(h.state["wrecks"].values()),trucks=sum(h.state["trucks"].values()))
    return cp,stats


def run():
    config = inputs()
    vectors,stats = _matrices()
    records = [vectors]
    held = Counter()
    for kind,seed in product(("tank","halftrack","mixed","sp","arrived"),range(18)):
        traces = []
        for edition in ("BODY","ERRATA","COMMON"):
            cp,observed = _volley(config,kind,seed,edition)
            stats.update(observed)
            if observed["held"]:
                held[kind] += 1
            records.append(cp)
            traces.append(cp["record"]["events"][1]["draws"])
        require(traces[0]==traces[1]==traces[2],"CV_SAME_PAIR")
    require(held.keys()=={"halftrack","mixed","sp"},"CV_SPLITS")
    return dict(anchor=digest(records),disputes=dict(held),strict_grants=0,**stats),records
