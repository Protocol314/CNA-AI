"""Deterministic control flow for private structural fixtures only."""
from dataclasses import asdict, dataclass, replace
from types import MappingProxyType
import re
from threading import RLock

from custody import check, digest

PROFILE = "DEV-LAND-TRACE"
OPPOSITE = {"AX":"CW", "CW":"AX"}
BOTH = ("AX","CW")


class BudgetExceeded(ValueError):
    """Stop observation without inventing an in-game result."""


@dataclass(frozen=True, slots=True)
class Cursor:
    gt: int
    node: str = "I"
    version: int = 0
    os: int = 0
    holder: str = ""
    first: str = ""
    active: str = ""
    cycle: int = 0
    organized: int = 0
    engaged: tuple[str,...] = ()

    @property
    def cp_scope(self):
        return (self.gt,self.os) if self.os else None


@dataclass(frozen=True, slots=True)
class Edge:
    choice: str
    target: str
    guard: str
    effect: str


GUARDS = {
    "ALWAYS": lambda s: True,
    "OPENING": lambda s: s.gt == 1 and s.version == 0,
    "PENDING1": lambda s: not s.organized & 1,
    "PENDING2": lambda s: not s.organized & 2,
    "PENDING3": lambda s: not s.organized & 4,
    "COMPLETE": lambda s: s.organized == 7,
    "RAIL": lambda s: s.active == "CW",
    "NO_RAIL": lambda s: s.active == "AX",
    "ENGAGED": lambda s: s.active in s.engaged,
    "CLEAR": lambda s: s.active not in s.engaged,
    "LEADING": lambda s: s.active == s.first,
    "AFTER1": lambda s: s.active != s.first and s.os == 1,
    "AFTER2": lambda s: s.active != s.first and s.os == 2,
    "AFTER3": lambda s: s.active != s.first and s.os == 3,
    "MORE": lambda s: s.gt < 111,
    "LAST": lambda s: s.gt == 111,
}


def record(s, side):
    return replace(s, engaged=tuple(sorted({*s.engaged,side})))


# No accounting entries or combat outcomes are produced. An engagement marker
# is a supplied structural fact scoped to a side and the entire operations stage.
EFFECTS = {
    "KEEP": lambda s: s,
    "AX": lambda s: replace(s,holder="AX"),
    "CW": lambda s: replace(s,holder="CW"),
    "STAGE": lambda s: replace(s,os=s.os+1,organized=0,engaged=()),
    "FIRST": lambda s: replace(s,first=s.holder),
    "SECOND": lambda s: replace(s,first=OPPOSITE[s.holder]),
    "MARK1": lambda s: replace(s,organized=s.organized | 1),
    "MARK2": lambda s: replace(s,organized=s.organized | 2),
    "MARK3": lambda s: replace(s,organized=s.organized | 4),
    "START": lambda s: replace(s,active=s.first,cycle=1),
    "ENGAGED": lambda s: record(s,s.active),
    "RESPONSE": lambda s: record(s,OPPOSITE[s.active]),
    "BOTH": lambda s: replace(s,engaged=BOTH),
    "CYCLE": lambda s: replace(s,cycle=s.cycle+1),
    "SWAP": lambda s: replace(s,active=OPPOSITE[s.active],cycle=1),
    "CLOSE": lambda s: replace(s,first="",active="",cycle=0),
    "TURN": lambda s: Cursor(s.gt+1),
}
ROLES = {
    "HOLDER": lambda s: (s.holder,),
    "ACTIVE": lambda s: (s.active,),
    "OTHER": lambda s: (OPPOSITE[s.active],),
    "BOTH": lambda s: BOTH,
    "CW": lambda s: ("CW",),
    "FIXTURE": lambda s: ("FIXTURE",),
    "STOP": lambda s: (),
    "AUTO": lambda s: ("ENGINE",),
}


class Graph:
    """Compile an authenticated plan. Reject dangling edges and dead components."""

    def __init__(self, nodes, edges):
        roles = {n["id"]:n["owner"] for n in nodes}
        check(len(roles)==len(nodes) and set(roles.values()) <= ROLES.keys(), "ROLES")
        check(roles.get("I")=="FIXTURE" and roles.get("LIMIT")=="STOP", "BOUNDARIES")
        adjacency = {k:[] for k in roles}
        parents = {k:set() for k in roles}
        seen = set()
        for row in edges:
            src = row["source"]
            e = Edge(row["choice"],row["target"],row["guard"],row["effect"])
            check(src in roles and e.target in roles and e.guard in GUARDS and
                  e.effect in EFFECTS and e.choice and (src,e.choice,e.guard) not in seen, "EDGE")
            seen.add((src,e.choice,e.guard))
            adjacency[src].append(e)
            parents[e.target].add(src)
        check(all(bool(v)==(roles[k]!="STOP") for k,v in adjacency.items()), "SINK")
        for start,links in (("I",{k:{e.target for e in es} for k,es in adjacency.items()}),
                            ("LIMIT",parents)):
            reached, pending = set(), [start]
            while pending:
                key = pending.pop()
                if key not in reached:
                    reached.add(key)
                    pending.extend(links[key]-reached)
            check(reached==roles.keys(), "UNREACHABLE")
        self.nodes = MappingProxyType(roles)
        self.edges = MappingProxyType({k:tuple(v) for k,v in adjacency.items()})
        self.hash = digest([PROFILE,nodes,edges])

    def options(self, state):
        role = self.nodes[state.node]
        enabled = {}
        for edge in self.edges[state.node]:
            if GUARDS[edge.guard](state):
                check(edge.choice not in enabled, "AMBIGUOUS")
                enabled[edge.choice] = edge
        check(enabled or role=="STOP", "NO_TRANSITION")
        if set(enabled) in ({"ADVANCE"},{"SKIP"}):
            role = "AUTO"
        actors = ROLES[role](state)
        check("" not in actors and (role!="AUTO" or len(enabled)==1), "OWNER")
        return actors,enabled


class Session:
    """Single writer. A command is a fixture acknowledgement, never a game order."""

    def __init__(self, graph, *, gt=1, profile=PROFILE, budget=2048, sample="local"):
        check(profile==PROFILE and type(gt) is int and 1<=gt<=111, "PROFILE")
        check(type(budget) is int and 1<=budget<=2048, "BUDGET")
        check(type(sample) is str and re.fullmatch("[a-z0-9-]{1,40}",sample), "SAMPLE")
        self._graph, self._state = graph, Cursor(gt)
        self._lock = RLock()
        self._seen = set()
        self._sample, self._budget = sample,budget
        self._tip = digest([sample,graph.hash,asdict(self._state)])

    @property
    def state(self):
        with self._lock:
            return self._state

    @property
    def tip(self):
        with self._lock:
            return self._tip

    def window(self):
        actors,enabled = self._graph.options(self.state)
        return actors,tuple(enabled)

    def submit(self, command_id, expected_version, actors, choice):
        with self._lock:
            check(type(command_id) is str and re.fullmatch("[A-Za-z0-9_-]{1,64}",command_id)
                  and command_id not in self._seen, "COMMAND_ID")
            check(type(expected_version) is int and expected_version==self._state.version, "STALE")
            allowed,enabled = self._graph.options(self._state)
            check(type(actors) is tuple and all(type(a) is str for a in actors)
                  and allowed and allowed!=("ENGINE",) and actors==allowed, "ACTOR")
            check(type(choice) is str and choice in enabled, "CHOICE")
            nxt,event = self._step(self._state,self._tip,command_id,actors,enabled[choice])
            self._seen.add(command_id)
            self._state,self._tip = nxt,event["hash"]
            return event

    def auto_advance(self):
        with self._lock:
            # Stage a whole automatic chain before publishing any state.
            s,tip = self._state,self._tip
            events = []
            while True:
                actors,enabled = self._graph.options(s)
                if actors!=("ENGINE",):
                    self._state,self._tip = s,tip
                    return events
                s,event = self._step(s,tip,f"@{s.version}",actors,next(iter(enabled.values())))
                tip = event["hash"]
                events.append(event)

    def _step(self, s, tip, token, actors, edge):
        if s.version >= self._budget:
            raise BudgetExceeded("TRACE_STOPPED")
        nxt = replace(EFFECTS[edge.effect](s),node=edge.target,version=s.version+1)
        self._graph.options(nxt)
        event = dict(sample=self._sample,version=s.version,node=s.node,gt=s.gt,os=s.os,
                     holder=s.holder,first=s.first,active=s.active,cycle=s.cycle,
                     command_id=token,actors=list(actors),choice=edge.choice,target=nxt.node,
                     before=digest(asdict(s)),after=digest(asdict(nxt)),previous=tip)
        event["hash"] = digest(event)
        return nxt,event
