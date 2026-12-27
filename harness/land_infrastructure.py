"""CO. Apply two independent construction readings to synthetic work orders."""
from collections import Counter
from copy import deepcopy
from itertools import product
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_mixed import _read
from land_siting import sources
from land import engine, infrastructure
from land.kernel import canonical, digest, require
from tests_land.test_infrastructure import center, proposal, send, track

_PINS = ("19c75b8274e7686af11c551abed755734c4c4171d1f0d9c68f8e5ce2ec156a07",
         "8e39e8e81bd7d20f2fe887ffe0bb63cfeff3b334c170338f5ff13f65b7695f38")


def inputs():
    pins = sources()
    a,b = [_read("p2-co/"+k,pin) for k,pin in zip(("first","second"),_PINS,strict=True)]
    require(a["reader"]=="first" and b["reader"]=="second"
            and canonical(a["values"])==canonical(b["values"]),"CO_READERS")
    return a["values"],b["values"],digest([pins,list(_PINS)])


def _fixture(kind,width,variant,rules,proof):
    if kind in ("rail","rail_joint"):
        v = track()
    elif kind in ("road","rail_repair"):
        v = proposal()
        v["targets"]["go"] = list("abc"[:width])
    else:
        v = center()
    v.update(proof=proof,rules=rules,basis=variant)
    p = v["setup"]
    if kind=="rail_joint":
        p["workers"]["b"] = deepcopy(p["workers"]["a"])
        p["jobs"]["go"]["crew"].append("b")
    elif kind=="rail_repair":
        p["jobs"]["go"]["kind"] = "rail"
        for key in "abc":
            p["sites"][key]["rail"] = "damaged"
    elif kind=="facility_repair":
        p["sites"]["a"].update(terrain="city",facility=True,facility_damaged=True,
                               facility_major=True,city_restored=True,control="AX")
    elif kind=="dismantle":
        p["sites"]["a"].update(facility=True,control="AX")
        p["jobs"]["go"]["kind"] = "dismantle"
    for site in p["sites"].values():
        site.update(fuel=501,stores=501,water=501)
    return v


def _trial(case,values,proof):
    kind,width,variant,event = case
    rules,reference = values
    compare = reference["variants"]
    missing = (variant=="COMMON" and compare["TEXT"][kind]!=compare["CHART"][kind]
               or width>1 and event=="hot")
    rate = compare["CHART" if variant=="CHART" else "TEXT"][kind]
    duration,stores,fuel = rate
    delay = (2 if event in ("rain","sand") else int(event in ("pin","cp")))
    steps = duration+delay
    v = _fixture(kind,width,variant,rules,proof)
    p = v["setup"]
    windows = [dict(weather=dict.fromkeys(p["sites"],"hot" if event=="hot" else "normal"),
                    events={}) for _ in range(steps+1)]
    p["windows"] = windows
    if delay:
        windows[0]["events"]["a"] = {"pin":True} if event=="pin" else {"cp":1}
    if delay==2:
        windows[1]["weather"] = dict.fromkeys(p["sites"],event)
    h = engine.Engine(infrastructure.name,infrastructure.opening(v,expected=digest(v)),7)
    if missing:
        require(h.candidates("CW")==[["CLOSE",[]]],"CO_AGREEMENT")
        return [list(case),"HOLD",h.checkpoint()]
    tile = p["sites"]["a"]
    for i in range(steps):
        send(h,"START" if i==0 else "CONTINUE","go")
        state = h.observe("CW")
        require(state["sites"]["a"]["stores"]==tile["stores"]-width*stores
                and state["sites"]["a"]["fuel"]==tile["fuel"]-fuel
                and state["sites"]["a"]["water"]==tile["water"]-
                    (i+1)*reference["hot"]*int(event=="hot")
                and state["dismantling"]==(["a"] if kind=="dismantle" else []),"CO_STOCK")
        send(h,"CLOSE")
        require(h.state["base"]["current"]["go"]["progress"]==max(0,i+1-delay),"CO_DELAY")
        send(h,"OPEN")
        require(bool(h.observe("CW")["current"])==(i+1<steps),"CO_FINISH")
    expected = deepcopy(p["sites"])
    if kind in ("road","rail","rail_joint","rail_repair"):
        for key in v["targets"]["go"]:
            expected[key]["road" if kind=="road" else "rail"] = "intact"
        if kind in ("rail","rail_joint"):
            expected["b"]["railhead"] = True
    else:
        expected["a"].update(facility=kind!="dismantle",facility_damaged=False)
    expected["a"]["stores"] -= width*stores
    expected["a"]["fuel"] -= fuel
    expected["a"]["water"] -= steps*reference["hot"]*int(event=="hot")
    if kind=="dismantle":
        for k,n in reference["returns"].items():
            expected["a"][k] += n
    cp = h.checkpoint()
    require(h.observe("CW")["sites"]==expected and not h.candidates("AX")
            and not h.disposition().strict and engine.restore(cp,expected=digest(cp)).record()
            ==h.record(),"CO_REPLAY")
    return [list(case),"BUILT",cp]


def run():
    a,b,proof = inputs()
    records = []
    for k in sorted(a["variants"]["TEXT"]):
        spans = [1,2,3] if k in ("road","rail_repair") else [1]
        for w,basis,event in product(spans,("TEXT","CHART","COMMON"),
                                      ("normal","pin","cp","rain","sand","hot")):
            records.append(_trial((k,w,basis,event),(a,b),proof))
    result = Counter(r[1] for r in records)
    comparisons = sum(case[1]>1 and status=="BUILT" for case,status,cp in records)
    return dict(anchor=digest(records),trials=len(records),status=dict(result),multiple=comparisons,
                commands=sum(len(cp["record"]["events"]) for _,_,cp in records),
                strict_grants=0),records
