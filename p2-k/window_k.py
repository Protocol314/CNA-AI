"""Structural GT1/OS1 handoff for the quiet P2-K development fixture.

The host authenticates a closed AX segment and certifies a quiet CW cycle
with no outstanding duty. Acknowledging the weather window supplies no roll.
Unresolved P2-A references and domain holds remain blocked for strict play.
This is not a board transition. The host closes accounts once on HANDOFF /
OS2, never on SWAP, then opens the next stage at IV / NEXT (§§5.2, 6.14).
"""
from dataclasses import asdict,replace

from custody import check
import phase


GRAPH_HASH = "67bbc0d17e74c23fd6bc2a07678835983720a23dded468f4f79951decfe32d6a"
QUIET = {"III.G.1":"DONE","III.G.3.c":"PASS","III.G.3.e":"NONE",
         "III.G.3.f":"NONE","REPEAT":"END","III.L":"PASS","III.A":"FIRST","III.C":"ONE"}

_START = phase.Cursor(1,"III.H",0,1,"AX","AX","AX",1,7,("AX",))
_OPEN = phase.Cursor(1,"III.C.1",0,2,"AX","AX","",0,1,())


def _entry(graph,cursor,expected):
    check(type(graph) is phase.Graph and graph.hash==GRAPH_HASH,"WINDOW_GRAPH")
    check(type(cursor) is phase.Cursor and type(cursor.engaged) is tuple and
          all(type(n) is int for n in (cursor.gt,cursor.os,cursor.cycle,cursor.version,
                                       cursor.organized)) and cursor.version>=0
          and replace(cursor,version=0)==expected,"WINDOW_CURSOR")


def _step(graph,cursor):
    actors,options = graph.options(cursor)
    # Forced SKIP (AX) and voluntary PASS (CW) share III.L.
    choice = next(iter(options)) if len(options)==1 else QUIET.get(cursor.node)
    check(choice in options,"WINDOW_CHOICE")
    edge = options[choice]
    after = replace(phase.EFFECTS[edge.effect](cursor),node=edge.target,version=cursor.version+1)
    graph.options(after)
    event = dict(node=cursor.node,choice=choice,target=after.node,actors=list(actors),
                 version=after.version,after=asdict(after)|{"engaged":list(after.engaged)})
    return after,event


def trace(graph,cursor):
    """Emit the complete structural trace, stopping *before* the joint III.C.1 ACK."""
    _entry(graph,cursor,_START)
    rows = []
    while cursor.node!="III.C.1":
        check(len(rows)<len(_ROUTE),"WINDOW_LIMIT")
        cursor,row = _step(graph,cursor)
        rows.append(row)
    check(len(rows)==len(_ROUTE),"WINDOW_LENGTH")
    _entry(graph,cursor,_OPEN)
    return rows


def finish(graph,cursor):
    """Return one edge, called only after the host has locked both sides' choices."""
    _entry(graph,cursor,_OPEN)
    check(cursor.version>=len(_ROUTE),"WINDOW_VERSION")
    after,event = _step(graph,cursor)
    check(event["actors"]==["AX","CW"] and event["choice"]=="ACK"
          and after==replace(cursor,node="III.C",version=cursor.version+1),"WINDOW_ACK")
    return event


# A second description of the expected owners and script. Even legal
# alternatives such as PATROL or SECOND do not reproduce this experiment.
_AX,_CW,_BOTH,_AUTO = ("AX",),("CW",),("AX","CW"),("ENGINE",)
_ROUTE = (
    ("III.H","ACK",_AX),
    ("III.K","NEXT",_AUTO),
    ("III.K.1","ACK",_AX),
    ("III.K.2","ACK",_AX),
    ("III.L","SKIP",_AUTO),
    ("HANDOFF","SWAP",_AUTO),
    ("III.F","ACK",_CW),
    ("III.G","NEXT",_AUTO),
    ("III.G.1","DONE",_CW),
    ("III.G.2","ACK",_BOTH),
    ("III.G.3","NEXT",_AUTO),
    ("III.G.3.a","ACK",_BOTH),
    ("III.G.3.b","ACK",_BOTH),
    ("RESOLVE","NEXT",_AUTO),
    ("III.G.3.c","PASS",_AX),
    ("III.G.3.d","ACK",_BOTH),
    ("III.G.3.e","NONE",_BOTH),
    ("III.G.3.f","NONE",_CW),
    ("III.G.4","ACK",_CW),
    ("REPEAT","END",_CW),
    ("III.H","ACK",_CW),
    ("III.J","ACK",_CW),
    ("III.K","NEXT",_AUTO),
    ("III.K.1","ACK",_CW),
    ("III.K.2","ACK",_CW),
    ("III.L","PASS",_CW),
    ("HANDOFF","OS2",_AUTO),
    ("IV","NEXT",_AUTO),
    ("III.A","FIRST",_AX),
    ("III.B","ACK",_AX),
    ("III.C","ONE",("FIXTURE",)),
)


def _same(got,want):
    """Enforce JSON types, including int versus bool and list versus tuple."""
    if type(got) is not type(want):
        return False
    if type(want) is dict:
        return got.keys()==want.keys() and all(_same(got[k],v) for k,v in want.items())
    if type(want) is list:
        return len(got)==len(want) and all(_same(x,y) for x,y in zip(got,want))
    return got==want


def _check_edge(graph,cursor,actors,choice,target,effect):
    """Read the pinned edge data directly. Check the guard against the prior cursor."""
    node = cursor.node
    role = graph.nodes.get(node)
    guard = "ALWAYS"
    if node=="III.H":
        guard = "RAIL" if cursor.active=="CW" else "NO_RAIL"
    elif node=="III.L":
        guard = "ENGAGED" if cursor.active in cursor.engaged else "CLEAR"
    elif node=="HANDOFF":
        guard = "LEADING" if cursor.active==cursor.first else f"AFTER{cursor.os}"
    elif node=="III.C":
        check(not cursor.organized & 1,"WINDOW_REPEATED_ORGANIZATION")
        guard = "PENDING1"
    if node=="III.L" and guard=="ENGAGED":
        check(role=="ACTIVE" and actors==_AUTO,"WINDOW_PATROL")
    elif node=="III.G.3.c":
        check(role=="OTHER" and cursor.active=="CW" and actors==_AX,"WINDOW_RESPONSE")
    elif node=="III.J":
        check(role=="CW" and actors==_CW,"WINDOW_RAIL")
    elif node in ("III.A","III.B"):
        check(role=="HOLDER" and actors==(cursor.holder,),"WINDOW_HOLDER")
    elif actors in (_AX,_CW):
        check(role=="ACTIVE" and actors==(cursor.active,),"WINDOW_ACTIVE")
    else:
        expected = {_AUTO:"AUTO",_BOTH:"BOTH",("FIXTURE",):"FIXTURE"}
        check(expected.get(actors)==role,"WINDOW_ROLE")
    applicable = [e for e in graph.edges.get(node,()) if e.choice==choice and e.guard==guard]
    check(len(applicable)==1 and applicable[0].effect==effect
          and applicable[0].target==target,"WINDOW_EDGE")


def audit(graph,cursor,events):
    """Reconstruct each edge from the opening and return the unacknowledged cursor.

    Logged after-states never drive a decision. Effects and seat assignments
    are checked independently from the production trace.
    """
    _entry(graph,cursor,_START)
    check(type(events) is list and len(events)==len(_ROUTE),"WINDOW_LENGTH")
    for i,(node,choice,actors) in enumerate(_ROUTE):
        target = _ROUTE[i+1][0] if i+1<len(_ROUTE) else "III.C.1"
        check(cursor.node==node,"WINDOW_NODE")
        effect,updates = "KEEP",{}
        if node=="HANDOFF":
            if choice=="SWAP":
                effect,updates = "SWAP",dict(active="CW",cycle=1)
            else:
                effect,updates = "CLOSE",dict(first="",active="",cycle=0)
        elif node=="IV":
            effect,updates = "STAGE",dict(os=2,organized=0,engaged=())
        elif node=="III.A":
            effect,updates = "FIRST",dict(first="AX")
        elif node=="III.C":
            effect,updates = "MARK1",dict(organized=1)
        _check_edge(graph,cursor,actors,choice,target,effect)
        cursor = replace(cursor,node=target,version=cursor.version+1,**updates)
        snapshot = asdict(cursor)
        snapshot["engaged"] = list(cursor.engaged)
        expected = dict(node=node,choice=choice,target=target,actors=list(actors),
                        version=cursor.version,after=snapshot)
        check(_same(events[i],expected),f"WINDOW_EVENT_{i}")
    _entry(graph,cursor,_OPEN)
    return cursor
