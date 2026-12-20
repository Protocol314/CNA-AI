"""BG. Inspect future §48 insertion points in an already authenticated §5 trace.

A port is a dependency, never an inferred delivery, permission or order.
Multiple dependencies on a single edge form an unordered set. The projection
counts opportunities even when a particular asset is absent.
"""
from collections import Counter
from dataclasses import dataclass, field
from types import MappingProxyType

from .kernel import SIDES, integer, require


@dataclass(frozen=True, slots=True)
class Port:
    key: str
    node: str
    locator: str
    systems: tuple
    inputs: str
    outputs: str
    empty: str = ""
    target: str = ""
    writer: str = field(default="ENGINE",init=False)
    status: str = field(default="UNRESOLVED",init=False)


_L, _S, _A, _B = ("P2",), ("P2","P3"), ("P2","P4"), ("P2","P3","P4")
PORTS = (
    Port("INITIATIVE","I","48.I",_L,"scenario date","winner",target="II"),
    Port("STRATEGIC","I","48.II",_B,"bases fuel aircraft","mission reservations","AIR","II"),
    Port("CONVOY_PLAN","II","48.III.A",_B,"cargo ships capacity","sealed plans","SEA_PLAN"),
    Port("CONVOY_RESULT","II.A","48.III.B",_B,"plans interdiction","inbound losses","CONVOY"),
    Port("WEEKLY","II.B","48.IV",_S,"stock calendar","weekly balance"),
    Port("FIRST","III.A","48.V.A",_L,"initiative","order"),
    Port("WEATHER","III.B","48.V.B",_B,"area date","conditions"),
    Port("WATER","III.B","48.V.C.1",_S,"water units prisoners","water ledger"),
    Port("SUPPLY","III.B","48.V.C.3",_S,"period dues","shortage history"),
    Port("ISSUE","III.B","48.V.C.6",_B,"depots transport","assigned loads"),
    Port("COAST","III.B","48.V.C.7",_S,"coastal cargo","timing review"),
    Port("REORGANIZE","III.C.1","48.V.C.2",_S,"roster attachments","dated strength","REORGANIZE"),
    Port("WORKS","III.C.2.b","48.V.C.4",_B,"materials work teams","capacity age","WORKS"),
    Port("TRAINING","III.C.3.b","48.V.C.5",_S,"formation stock","readiness","TRAINING"),
    Port("ARRIVALS","III.D","48.V.D",_B,"inbound schedule","placed or delayed","SCHEDULE"),
    Port("FLEET","III.E","48.V.E",_B,"ships ports damage","availability","FLEET"),
    Port("TACTICAL","III.E.2","48.V.F",_B,"weather mission slots","support reservations","AIR"),
    Port("RESERVE","III.F","48.V.G",_S,"eligible forces","reserved capacity"),
    Port("MOVEMENT","III.G.1","48.V.H",_B,"route load fuel","movement ledger"),
    Port("REACTION","REACT","48.V.H",_B,"contacts fuel","response ledger"),
    Port("BREAKDOWN","III.G.2","48.V.H",_S,"wear load","stranded assets"),
    Port("FIRE","III.G.3.a","48.V.H",_B,"targets support ammunition","fire costs"),
    Port("CLOSE","III.G.3.f","48.V.H",_B,"assault supply","casualties captures"),
    Port("RELEASE","III.G.4","48.V.H",_S,"reserve status","remaining capacity"),
    Port("TRUCK","III.H","48.V.J",_S,"cargo escorts guards","loads fuel custody","TRUCK_TRANSPORT"),
    Port("RAIL","III.J","48.V.K",_S,"train bookings","capacity issued","RAIL"),
    Port("TOW","III.K.1","48.V.L",_S,"wrecks tow capacity","recovery ledger","TOW"),
    Port("REPAIR","III.K.2","48.V.L",_S,"workshops parts","repair queue","REPAIR"),
    Port("PATROL","III.L","48.V.M",_B,"engagement fuel","eligibility review","PATROL"),
    Port("TURNOVER","HANDOFF","48.V-VII",_B,"owner phase","next owner"),
    Port("AIR_RETURN","HANDOFF","48.VIII",_B,"missions bases","returns maintenance",target="VI"),
    Port("OUTCOME","VI","48.IX",_B,"supply occupancy losses","turn result"),
)


def idle():
    return frozenset(p.empty for p in PORTS if p.empty)


def require_live(key):
    """Reject a request to execute an unimplemented combined dependency."""
    require(type(key) is str and any(p.key == key for p in PORTS),"BG_PORT")
    raise ValueError("UNRESOLVED_BG_"+key)


# Project only the structural adjacency of §5. Choice legality and actors
# must also have passed the original graph verifier before counting a run.
def _adjacency():
    paths = (
        "I I II II.A II.B III III.A III.B III.C III.D III.E III.E.1 III.E.2 III.F III.G III.G.1",
        "IV III.A", "V III.A", "III.C III.C.1 III.C",
        "III.C III.C.2 III.C.2.a III.C.2.b III.C", "III.C III.C.3 III.C.3.a III.C.3.b III.C",
        "III.G.1 REACT III.G.1 III.G.2 III.G.3 III.G.3.a III.G.3.b RESOLVE III.G.3.c III.G.3.d",
        "III.G.3.d III.G.3.e III.G.3.f III.G.4 REPEAT III.H III.J III.K III.K.1 III.K.2 III.L HANDOFF",
        "REPEAT III.G", "III.H III.K", "HANDOFF III.F", "HANDOFF IV", "HANDOFF V",
        "HANDOFF VI LIMIT", "VI I",
    )
    return frozenset((a,b) for path in paths for a,b in zip(path.split(),path.split()[1:]))


LINKS = _adjacency()
_PORTS = MappingProxyType({k:tuple(p for p in PORTS if p.node == k) for k,_ in LINKS})
_BEFORE = {"I","II","II.A","II.B","III"}
_JOINT = {"IV","V","VI","III.A","III.B","III.D","III.E","III.E.1","III.E.2"}


def _edge(e):
    require(type(e) is dict and all(type(e.get(k)) is str for k in ("node","target","active"))
            and (e["node"],e["target"]) in LINKS and integer(e.get("gt"),1) and e["gt"] <= 111
            and integer(e.get("os")) and e["os"] <= 3 and integer(e.get("cycle")), "BG_EDGE")
    a,b,side,os = e["node"],e["target"],e["active"],e["os"]
    joint = a in _BEFORE or a in _JOINT or a.startswith("III.C")
    require((os == 0) == (a in _BEFORE) and (a not in ("IV","V","VI") or
            os == {"IV":1,"V":2,"VI":3}[a]) and ((not side and not e["cycle"]) if joint
            else (side in SIDES and e["cycle"] > 0)), "BG_CLOCK")
    if a == "HANDOFF":
        require(b in ("III.F",("IV","V","VI")[os-1]),"BG_HANDOFF")
    if a in ("III.H","III.J"):
        require((a == "III.J" or b == "III.J") == (side == "CW"),"BG_RAIL")
    if a == "VI":
        require((b == "LIMIT") == (e["gt"] == 111),"BG_LIMIT")


def _turn(rows):
    count = Counter(r["key"] for r in rows)
    for k in ("INITIATIVE","STRATEGIC","CONVOY_PLAN","CONVOY_RESULT","WEEKLY","AIR_RETURN","OUTCOME"):
        require(count[k] == 1,"BG_WEEK_"+k)
    for os in range(1,4):
        part = [r for r in rows if r["os"] == os]
        freq = Counter(r["key"] for r in part)
        for k in ("FIRST","WEATHER","WATER","SUPPLY","ISSUE","COAST","REORGANIZE","WORKS",
                  "TRAINING","ARRIVALS","FLEET","TACTICAL","RAIL"):
            require(freq[k] == 1,"BG_ONCE_"+k)
        for k in ("RESERVE","TRUCK","TOW","REPAIR","PATROL","TURNOVER"):
            require(sorted(r["active"] for r in part if r["key"] == k) == list(SIDES),"BG_SIDE_"+k)
        for side in SIDES:
            n = Counter(r["key"] for r in part if r["active"] == side)
            require(n["MOVEMENT"] == n["REACTION"] + n["BREAKDOWN"]
                    and n["BREAKDOWN"] == n["FIRE"] == n["CLOSE"] == n["RELEASE"] > 0, "BG_LOOP")


def project(events, *, whole=False):
    """Give the occurrence of each dependency in one GT or a fragment of it."""
    require(type(events) is list and events and type(whole) is bool,"BG_TRACE")
    out,previous,lead = [],None,""
    for i,e in enumerate(events):
        _edge(e)
        if previous:
            require(previous["target"] == e["node"] and previous["gt"] == e["gt"]
                    and previous["node"] != "VI" and previous["os"] +
                    int(previous["node"] in ("III","IV","V")) == e["os"],"BG_CHAIN")
            if e["node"] == "III.F":
                require(e["cycle"] == 1 and e["active"] != previous["active"],"BG_EXCHANGE")
                if previous["node"] == "III.E.2":
                    lead = e["active"]
            elif e["active"]:
                again = previous["node"] == "REPEAT" and e["node"] == "III.G"
                require(e["active"] == previous["active"] and
                        e["cycle"] == previous["cycle"] + int(again),"BG_CYCLE")
        if lead and e["node"] == "HANDOFF":
            require((e["active"] == lead) == (e["target"] == "III.F"),"BG_PORTION")
        responder = ("CW" if e["active"] == "AX" else "AX") if e["node"] == "REACT" else ""
        for port in _PORTS[e["node"]]:
            if not port.target or port.target == e["target"]:
                out.append(dict(key=port.key,index=i,gt=e["gt"],os=e["os"],
                                active=e["active"],cycle=e["cycle"],responder=responder))
        previous = e
    if whole:
        require(events[0]["node"] == "I" and previous["node"] == "VI","BG_INCOMPLETE")
        _turn(out)
    return out
