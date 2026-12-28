"""Independent one-turn, noncompetitive samples on an invented closed strip."""
from dataclasses import replace
from board import Link,Tile,Unit,require
from engine import Session,Setup
from points import Account


NAMES = ("opening","tie","crossing","attached","last")


def data(name):
    require(name in NAMES,"SAMPLE")
    tiles = tuple(Tile(f"h{i}",i,0,land="rough" if i==8 else "clear") for i in range(10))
    links = (Link("h6","h7",way="road"),Link("h7","h8","down","track"),
             Link("h8","h9",way="rail"))
    gt,seed = {"opening":(1,7),"tie":(2,2),"crossing":(43,0),"attached":(91,3),"last":(111,9)}[name]
    a = Unit("a","AX","h0",Account(6 if name=="crossing" else 8,-2),german=name=="crossing")
    b = Unit("b","CW","h2",Account(20),motor=True)
    idle = Unit("idle","CW","h9",Account(8,-7,training=name=="last"))
    if name=="attached":
        b = replace(b,parent="group",assigned=True,attached=True)
        group = Unit("group","CW","h2",Account(15),motor=True,size="brigade",remaining_size="brigade")
        return Setup(name,seed,gt,tiles,links,(a,b,group))
    return Setup(name,seed,gt,tiles,links,(a,b,idle),"h0" if name=="last" else "")


def select(s,events,*,walk=False):
    actor,options = s.window()
    c = s.state.cursor
    seg = s.state.segment
    attached = any(u.key=="group" for u in seg.units)
    require(actor not in ("ENGINE","BLOCKED","LIMIT") and options,"UNAVAILABLE")
    action,args = options[0],{}
    if c.node=="III.A":
        first = "CW" if c.os==2 else "AX"
        action = "FIRST" if c.holder==first else "SECOND"
    if c.node=="III.G.1":
        action = "DONE"
        u = seg.unit("a" if actor=="AX" else "b")
        if attached:
            if walk and c.os==1 and actor=="AX" and u.at=="h0":
                action,args = "MOVE",dict(unit="a",to="h1")
        elif walk and c.os==1:
            if actor=="AX":
                next_hex = {(1,"h0"):"h1",(1,"h1"):"h2",(2,"h2"):"h3",(2,"h3"):"h4"}.get((c.cycle,u.at))
                if next_hex:
                    action,args = "MOVE",dict(unit="a",to=next_hex)
            elif u.at=="h5":
                action,args = "MOVE",dict(unit="b",to="h6")
        elif walk and c.os==2 and actor=="CW" and u.at in ("h6","h7"):
            to,way = ("h7","road") if u.at=="h6" else ("h8","track")
            action,args = "MOVE",dict(unit="b",to=to,way=way)
    if c.node=="REACT":
        path = {"h2":[["h3",""],["h4",""]],"h4":[["h5",""]]}.get(seg.unit("b").at)
        action,args = ("REACT",dict(unit="b",path=path)) if path and "b" in seg.pending else ("PASS",{})
    if c.node=="REPEAT":
        action = "AGAIN" if walk and not attached and c.os==1 and actor=="AX" and c.cycle==1 else "END"
    if c.node=="III.J" and c.os==3 and walk and not attached and not seg.trains:
        action,args = "RAIL",dict(units=["b"],path=["h9"])
    events.append(s.submit(f"cmd-{s.version}",s.version,actor,action,args))


def until_move(s):
    events = []
    while True:
        events.extend(s.auto_advance())
        if s.state.cursor.node=="III.G.1":
            return events
        select(s,events)


def run(graph,rules,setup):
    s = Session(graph,rules,setup)
    events = []
    while True:
        events.extend(s.auto_advance())
        if events and events[-1]["node"]=="VI":
            break
        select(s,events,walk=True)
    require(s.state.cursor.node==("LIMIT" if setup.gt==111 else "I"),"STOP")
    return events
