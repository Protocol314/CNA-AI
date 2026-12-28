"""Versioned synthetic inputs. No seat-provided seeds, accounts or clocks."""
from copy import deepcopy

from custody import check,digest

# Initial cohesion, initial CP spent and positions at III.G.1. Cohesion
# boundary cases exercise surrender at declaration, not a voluntary release.
FORMATIONS = {
    "line": (0,0,0,0,"w","w","x","x"),
    "march": (0,0,0,0,"E","E","x","x"),
    "counter": (0,0,0,0,"x","x","E","E"),
    "wings": (0,0,0,0,"w","s","x","x"),
    "tired": (0,0,17,15,"w","w","x","x"),
    "defender": (0,-17,0,0,"w","w","x","x"),
    "cap": (8,-17,0,0,"w","w","x","x"),
    "attacker": (-17,0,0,0,"w","w","x","x"),
    "both": (-17,-17,0,0,"w","w","x","x"),
    "morale": (0,-10,0,0,"w","w","x","x"),
    "idle": (-7,-4,0,0,"E","E","x","x"),
    "reverse": (-17,0,0,0,"x","x","E","E"),
    "walk": (0,0,0,0,"E","E","N","N"),
    "gap": (0,-4,0,0,"w","w","x","x"),
    "drain": (0,-14,0,18,"w","w","x","x"),
    "weak": (0,0,0,0,"w","w","x","x"),
}
PROFILE = "DEV-LAND-REPEATED-DUTY"


def layout(p):
    return deepcopy(p.parent["camps"][0]["state"]["layout"])


def synthetic(p,origin):
    ax,cw,x,y,*sites = FORMATIONS[origin]
    units = {}
    for k,at in zip("apbc",sites):
        first = k in "ap"
        toe = 5 if origin=="weak" and not first else 10
        units[k] = dict(side="AX" if first else "CW",at=at,toe=toe,maximum=10,
                        spent=str(x if first else y),cohesion=ax if first else cw,
                        cpa=18,assault=1,defense=1,stack=1,size="battalion")
    if origin=="drain":
        units["reserve"] = units["a"]|dict(at="N",cohesion=-6)
    state = dict(units=units,engaged=[],contact=[],awards=[],index=0,opened=[],
                 guards={},groups={},sites={},lots=[],escapes=[],losses={})
    return state,digest([origin,layout(p),state])


def initialize(s):
    s = deepcopy(s)
    s.update(eligible=sorted(k for k,u in s["units"].items() if u["side"]=="AX"
                             and k not in s["guards"]),moved=[],stopped=[],walk={},
             ledger={k:[u["toe"],0,0] for k,u in s["units"].items()},rounds=[])
    return s


def check_balance(s):
    for k,(start,lost,prisoners) in s["ledger"].items():
        left = s["units"].get(k,{}).get("toe",0)
        check(0<=prisoners<=lost<=start and left+lost==start,"V_STRENGTH")
    check(s["units"].keys()<=s["ledger"].keys(),"V_ADDITION")

# Per side: segments of ordered paths, optional target, loss allocation policy.
def segment(*paths,target="",choice=0):
    return paths,target,choice


REST = [segment()]
PAIR = [segment(),segment()]
MARCH = [segment(("a",["e2","e1"]),("p",["e2","e1"]))]
COUNTER = [segment(("b",["e2","e1"]),("c",["e2","e1"]))]
TAKE = [segment(),segment(("a",["x"]))]

CASES = {
    "duty": ("line",1,"GAIN",PAIR,PAIR),
    "pressure": ("pressure",18,"GAIN",REST,REST),
    "gain": ("defender",1,"GAIN",TAKE,REST),
    "hold": ("defender",1,"HOLD",TAKE,REST),
    "reverse": ("reverse",1,"GAIN",REST,COUNTER+[segment(("b",["x"]))]),
    "both": ("both",1,"GAIN",REST,REST),
    "attacker": ("attacker",1,"GAIN",REST,REST),
    "cap": ("cap",1,"GAIN",REST,REST),
    "march": ("march",1,"GAIN",MARCH,PAIR),
    "counter": ("counter",1,"GAIN",REST,COUNTER+REST),
    "wings": ("wings",1,"GAIN",REST,REST),
    "tired": ("tired",1,"GAIN",PAIR,REST),
    "weak": ("weak",1,"GAIN",PAIR,REST),
    "idle": ("idle",1,"GAIN",REST,REST),
    "table": ("morale",10,"GAIN",TAKE,REST),
    "drain": ("drain",1,"GAIN",TAKE,REST),
    "reverseHold": ("reverse",1,"HOLD",REST,COUNTER+[segment(("b",["x"]))]),
    "pressure2": ("pressure",18,"GAIN",PAIR,REST),
    "advance": ("pressure",18,"GAIN",PAIR+[segment(("r",["n1"]))],REST),
    "advanceHold": ("pressure",18,"HOLD",PAIR+[segment(("r",["n1"]))],REST),
    "pressureExit": ("pressure",18,"GAIN",[segment(("r",["e2","E"]))],REST),
    "walk": ("walk",1,"GAIN",[segment(("a",["e2","e1","x"]))],
                             [segment(("b",["n2","n1"]))]),
    "release": ("march",5,"GAIN",MARCH+[segment(("a",["e2","E"]))],REST),
    "separate": ("counter",5,"GAIN",REST,COUNTER+[segment(("b",["e2","E"]))]),
    "optional": ("weak",1,"GAIN",[segment(),segment(target="x")],REST),
    "right": ("line",5,"GAIN",[segment(choice=-1)],REST),
    "eight": ("line",5,"GAIN",PAIR+PAIR,PAIR+PAIR),
    "morale": ("morale",1,"GAIN",REST,REST),
}

BLOCKS = {"gap": ("gap",17,"GAIN",REST,REST)}
INPUTS = CASES|BLOCKS
