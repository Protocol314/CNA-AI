"""Small invented private game-counter cases. No campaign state or combat results."""
from dataclasses import replace

import board
from board import Unit, Tile, Link, require
from crossing import Case, Session
from engine import Setup
from points import Account
from wear import Stock

NAMES = ("column","reaction","react-stop","contact","split","pledge","waiver","unknown",
         "shift","relocated","exhaust","fraction","both","support","thin","withdraw")


def data(name):
    require(name in NAMES,"SAMPLE")
    tiles = tuple(Tile(f"h{i}",i,0) for i in range(7)) + (Tile("bend",1,1),)
    links = (Link("h0","h1",way="road"),) if name=="fraction" else ()
    seed = {"contact":6, "split":15, "exhaust":15, "reaction":14, "shift":0}.get(name,0)
    a = Unit("a","AX","h0",Account(24),motor=True,defense=12)
    b = Unit("b","CW","h2",Account(18),size="brigade",stack=2,defense=12)
    if name in ("support","thin"):
        # Fixed verified fixture capacities before combat. No side may submit a value.
        a = replace(a,motor=False,account=Account(8))
        b = replace(b,size="battalion",stack=1,defense=6)
        extra = replace(b,key="b2")
        g = Unit("g","AX","bend",Account(8))
        return Case(Setup(name,seed,1,tiles,links,(a,b,extra,g)),eligible=("a",),
                    guns=("g",),support=(("g","h2",20 if name=="support" else 10),))
    if name=="withdraw":
        tiles += (Tile("open",0,1),Tile("rear",-1,2),Tile("exit",-1,3),Tile("depot",-1,4))
        a = replace(a,motor=False,account=Account(6))
        return Case(Setup(name,seed,1,tiles,links,(a,b)),unable=("a",),depot="depot")
    if name in ("column","fraction","both"):
        b = replace(b,at="h3",size="battalion",stack=1)
    if name in ("pledge","reaction","relocated"):
        b = replace(b,size="battalion",stack=1)
    if name in ("waiver","shift","relocated"):
        a = replace(a,motor=False,account=Account(8))
    if name in ("reaction","react-stop","relocated","shift","both"):
        b = replace(b,motor=True,defense=10,size="battalion")
    if name=="exhaust":
        a = replace(a,defense=1)
    if name=="both":
        b = replace(b,at="h6")
    stocks = tuple(Stock(u.key,"rated",0,u.defense) for u in (a,b) if u.motor)
    eligible = () if name in ("unknown","waiver") else ("a","b")
    return Case(Setup(name,seed,2 if name=="both" else 1,tiles,links,(a,b)),
                stocks,eligible,("a",) if name=="waiver" else (),
                "hot" if name=="both" else "normal")


def select(s):
    c = s.state.cursor
    actor,options = s.window()
    require(actor not in ("ENGINE","BLOCKED","LIMIT") and options,"WINDOW")
    name = s._setup.name
    action,args = options[0],{}
    if c.node=="III.A":
        action = "FIRST" if c.holder=="AX" else "SECOND"
    if c.node=="III.G.1":
        action = "DONE"
        if actor=="AX" and (c.os==1 or name=="both"):
            to = {1:"h1",2:"h2",3:"h1"}[c.cycle]
            if "a" not in s.state.segment.moved:
                action,args = "MOVE",dict(unit="a",to=to)
                if name in ("pledge","relocated"):
                    args["assault"] = "b"
                if name=="fraction":
                    args["way"] = "road"
                if name=="both":
                    args["to"] = "h1" if c.os%2 else "h0"
        if actor=="CW" and name=="both" and not s.state.segment.moved:
            action,args = "MOVE",dict(unit="b",to="h5" if c.os%2 else "h6")
    if c.node=="REACT":
        path = [["h3",""],["h4",""]] if name in ("reaction","react-stop") else [["bend",""]]
        action,args = "REACT",dict(unit="b",path=path)
    if c.node=="REPEAT":
        action = "AGAIN" if (name=="column" and actor=="AX" and c.os==1 and c.cycle<3) else "END"
    if action=="PLACE":
        item = s.state.waiting[0]
        args = dict(unit=item.unit,origin_count=(item.amount+1)//2)
    if action=="DECLARE":
        method = "HOLD_OFF" if name=="support" else "ASSAULT"
        args = dict(orders=[[r.target,method] for r in s.state.duties if r.required])
    if action=="WITHDRAW":
        args = dict(path=["open","rear","exit"])
    return s.submit(f"c{s.version}",s.version,actor,action,args)


def run(config,case):
    s = Session(config,case)
    events = []
    while True:
        events.extend(s.auto_advance())
        if s.state.hold or (events and events[-1]["node"]=="VI"):
            break
        events.append(select(s))
        if s.state.hold:
            break
    return events,s
