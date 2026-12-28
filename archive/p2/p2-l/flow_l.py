"""GT1/OS1 CW required-assault branch, §§5.2, 6.14, 8.22, 10.31, 16.17.

The host validates the board, costs, repeat eligibility and duty. Each
portion starts at the host's current version. These structural events
neither create a combat result nor discharge a duty. The prior unresolved
holds and scripted acknowledgements, including weather, remain in force.
"""
from dataclasses import asdict,replace

from custody import check
import phase
import window_k


# The authenticated K fixtures share both the AX handoff and the early
# combat windows. In this branch CW participates at III.G.3.f, so its
# patrol decision later becomes a mandatory engine SKIP.
_PREFIX = window_k._ROUTE[:9]
_COMMON = window_k._ROUTE[9:17]+(
    ("III.G.3.f","ASSAULT",("CW",)),
    ("III.G.4","ACK",("CW",)),
)
_SCRIPTS = {
    "prefix":_PREFIX,
    "quiet":window_k._ROUTE[9:],
    "again":_COMMON+(("REPEAT","AGAIN",("CW",)),)+_PREFIX[-2:],
    "end":_COMMON+(("REPEAT","END",("CW",)),),
    "tail":window_k._ROUTE[20:25]+(("III.L","SKIP",("ENGINE",)),)+window_k._ROUTE[26:],
}
_FINAL = {"prefix":"III.G.2","again":"III.G.2","end":"III.H",
          "tail":"III.C.1","quiet":"III.C.1"}


def _entry(graph,cursor,kind):
    check(type(kind) is str and kind in _SCRIPTS,"FLOW_KIND")
    check(type(cursor) is phase.Cursor and type(cursor.cycle) is int and cursor.cycle>=1,
          "FLOW_CYCLE")
    expected = window_k._START
    if kind!="prefix":
        check(kind!="quiet" or cursor.cycle==1,"FLOW_QUIET_CYCLE")
        initial = kind!="tail" and cursor.cycle==1
        expected = replace(expected,node="III.H" if kind=="tail" else "III.G.2",
                           active="CW",cycle=cursor.cycle,engaged=("AX",) if initial else phase.BOTH)
    window_k._entry(graph,cursor,expected)


def _portion(graph,cursor,kind):
    _entry(graph,cursor,kind)
    rows = []
    for _ in _SCRIPTS[kind]:
        if kind in ("again","end") and cursor.node in ("III.G.3.f","REPEAT"):
            actors,enabled = graph.options(cursor)
            choice = "ASSAULT" if cursor.node=="III.G.3.f" else kind.upper()
            check(choice in enabled and actors==("CW",),"FLOW_CHOICE")
            edge = enabled[choice]
            after = replace(phase.EFFECTS[edge.effect](cursor),
                            node=edge.target,version=cursor.version+1)
            graph.options(after)
            row = dict(node=cursor.node,choice=choice,target=edge.target,actors=list(actors),
                       version=after.version,after=asdict(after)|{"engaged":list(after.engaged)})
        else:
            after,row = window_k._step(graph,cursor)
        rows.append(row)
        cursor = after
    check(cursor.node==_FINAL[kind],"FLOW_END")
    return rows


def prefix(graph,initial_cursor):
    """Stop at III.G.2 before committing any CW duty or combat decision."""
    return _portion(graph,initial_cursor,"prefix")


def round_edges(graph,cursor,repeat):
    """After host submissions, take one CW assault through the repeat choice."""
    check(type(repeat) is bool,"FLOW_REPEAT")
    return _portion(graph,cursor,"again" if repeat else "end")


def quiet(graph,cursor):
    """Complete the K suffix only when the host certifies no CW duty.

    This separate branch never inserts an assault or alters unit-level
    engagement links. Its first edge is the joint III.G.2 acknowledgment.
    """
    return _portion(graph,cursor,"quiet")


def tail(graph,cursor):
    """Stop before the first joint reorganization acknowledgment of OS2."""
    return _portion(graph,cursor,"tail")


def _effect(cursor,choice):
    """Reconstruct expected effects without calling the transition engine."""
    if cursor.node=="HANDOFF":
        if choice=="SWAP":
            return "SWAP",dict(active="CW",cycle=1)
        return "CLOSE",dict(first="",active="",cycle=0)
    if cursor.node=="III.G.3.f" and choice=="ASSAULT":
        return "ENGAGED",dict(engaged=("AX","CW"))
    if cursor.node=="REPEAT" and choice=="AGAIN":
        return "CYCLE",dict(cycle=cursor.cycle+1)
    if cursor.node=="IV":
        return "STAGE",dict(os=2,organized=0,engaged=())
    if cursor.node=="III.A":
        return "FIRST",dict(first="AX")
    if cursor.node=="III.C":
        return "MARK1",dict(organized=1)
    return "KEEP",{}


def audit(graph,cursor,kind,events):
    """Check a contiguous portion, returning the reconstructed final cursor.

    The host supplies the post-command cursor before each round. No command
    gaps are permitted inside any portion. The auditor reads graph data
    independently of options(), production effects and logged after-states.
    """
    _entry(graph,cursor,kind)
    script = _SCRIPTS[kind]
    check(type(events) is list and len(events)==len(script),"FLOW_LENGTH")
    for i,(node,choice,actors) in enumerate(script):
        check(cursor.node==node,"FLOW_NODE")
        target = script[i+1][0] if i+1<len(script) else _FINAL[kind]
        effect,updates = _effect(cursor,choice)
        window_k._check_edge(graph,cursor,actors,choice,target,effect)
        cursor = replace(cursor,node=target,version=cursor.version+1,**updates)
        expected = dict(node=node,choice=choice,actors=list(actors),target=target,
                        version=cursor.version,after=asdict(cursor)|{"engaged":list(cursor.engaged)})
        check(window_k._same(events[i],expected),f"FLOW_EVENT_{i}")
    return cursor
