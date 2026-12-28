"""P2-D single-writer combat window for the sealed P2-C handoffs."""
from copy import deepcopy
from dataclasses import asdict, dataclass, replace
from threading import RLock

import allocation
import barrage
import board
from board import require, token
import bridge
import costs
from custody import digest
import engine
import fallback
import offers
import phase
import points

PROFILE = "DEV-LAND-ASSIGN"
G = "III.G.3"
JOINT = {G+".a":("POSITION","stance"), G+".b":("BARRAGE","barrage"),
         G+".d":("ASSIGN","assignments")}
AUTO = {G:"NEXT","RESOLVE":"RESOLVE",G+".e":"NONE",G+".f":"NONE"}


@dataclass(frozen=True,slots=True)
class State:
    cursor: phase.Cursor
    segment: board.Segment
    waiting: tuple = ()
    stance: tuple = ()
    barrage: tuple = ()
    pinned: tuple = ()
    spent: tuple = ()
    assignments: tuple = ()
    probes: tuple = ()
    quotes: tuple = ()
    settled: bool = False
    index: int = 0
    hold: str = ""


def plain(obj):
    return engine.plain(asdict(obj))


def _normalize(action,args):
    require(type(args) is list and len(args)<=128, "ROWS")
    if action=="RETREAT":
        require(args and all(type(r) is list and len(r)==2 and token(r[0])
                and type(r[1]) is list and 0<len(r[1])<=128 and all(map(token,r[1]))
                for r in args), "RETREAT_SCHEMA")
        return tuple((k,tuple(path)) for k,path in args)
    if action=="PASS":
        require(not args,"PASS_SCHEMA")
        return ()
    width = {"POSITION":2,"BARRAGE":3,"ASSIGN":4}[action]
    require(all(type(row) is list and len(row)==width and
                all(type(x) in (str,int) for x in row) for row in args), "ROW_SCHEMA")
    return tuple(map(tuple,args))


def _facts(start,s):
    early = start.segment.unit
    kind = "HOLD_OFF" if start.orders[0].kind=="HOLD_OFF" else "BARRAGE"
    facts = {costs.Fact(kind,early(k).at,early(t).at) for k,t,_ in s.barrage}
    modes = dict(s.probes)
    for k,target,role,_ in s.assignments:
        u = s.segment.unit(k)
        if u.side==s.cursor.active and role!="WITHHOLD":
            facts.add(costs.Fact("ANTI" if role=="ANTI" else modes[target],u.at,target))
    return tuple(sorted(facts,key=lambda f:(f.kind,f.origin,f.target)))


def _occupied(seg,order):
    return any(u.side!=order.side and u.at==order.target for u in seg.units)


def _validate(pack,start,s,actor,action,rows):
    context = (start.grid,s.segment,start.traits,actor)
    active = s.cursor.active
    order, = start.orders
    if action=="POSITION":
        return allocation.positions(*context,rows)
    if action=="BARRAGE":
        chosen = allocation.barrage(*context,s.stance,rows)
        strength = barrage.strengths(start,chosen,pack.table)
        if actor==active and order.kind=="HOLD_OFF":
            targets = {u.key for u in s.segment.units if u.at==order.target}
            require(set(strength)<=targets and {k for k,_,_ in chosen}==set(order.units)
                    and sum(strength.values())>=len(targets), "HOLD_OFF_REQUIRED")
        return chosen
    chosen = allocation.assign(*context,active,s.stance,rows,pinned=s.pinned,spent=s.spent)
    for k,_,role,_ in chosen:
        if role!="WITHHOLD":
            points.validate_activity(s.segment.unit(k).account,pack.movement,
                                     "ATTACK" if actor==active else "DEFEND")
    if actor==active:
        if order.kind=="HOLD_OFF" or not _occupied(s.segment,order):
            require(all(role=="WITHHOLD" for _,_,role,_ in chosen), "UNRESOLVED_EXTRA_COMBAT")
        else:
            committed = {k for k,h,role,_ in chosen if h==order.target and role=="CLOSE"}
            require(set(order.units)<=committed,"DECLARED_TARGET_REQUIRED")
    return chosen


def _classify(pack,start,s):
    # Called only after both sides have independently locked valid allocations.
    attacking = tuple(row for row in s.assignments if s.segment.unit(row[0]).side==s.cursor.active)
    s = replace(s,probes=allocation.probe(start.traits,attacking))
    quotes = costs.quote(s.segment,s.cursor.active,_facts(start,s),pack.rates,before=start.segment)
    order, = start.orders
    hold = ""
    if s.probes and any(role=="ANTI" for _,_,role,_ in s.assignments):
        hold = "ANTI_HANDOFF"
    elif order.kind=="ASSAULT" and not _occupied(s.segment,order):
        hold = "UNRESOLVED_VACATED"
    return replace(s,quotes=quotes,hold=hold)


class Seat:
    """Host binds one actor. This adapter is not a process isolation boundary."""
    __slots__ = ("__session","__actor")

    def __init__(self,session,actor):
        require(type(actor) is str and actor in board.SIDES,"SEAT")
        self.__session = session
        self.__actor = actor

    def observe(self):
        return self.__session.observe(self.__actor)

    def candidates(self,limit=16):
        return self.__session.candidates(self.__actor,limit)

    def submit(self,cmd,version,action,args):
        return self.__session.submit(cmd,version,self.__actor,action,args)


class Session:
    """Trusted host. Only observe and submit are intended for bound seat adapters."""

    def __init__(self,pack,parent,sample):
        require(token(parent) and parent in pack.starts and token(sample),"HANDOFF")
        self._lock = RLock()
        self._pack = pack
        self._start = start = pack.starts[parent]
        self._state = State(start.cursor,start.segment)
        self._events = []
        self._used = set()
        self._raw = dict(id=sample,profile=PROFILE,parent=parent,anchor=bridge.PARENT,
                         graph_hash=pack.graph.hash,readings=bridge.PINS.copy(),
                         parent_tip=start.tip,parent_state=start.state_hash,seed=start.seed,
                         traits=[plain(t) for t in start.traits],orders=[plain(o) for o in start.orders],
                         duties=[plain(d) for d in start.duties],initial=plain(self._state),
                         movement=deepcopy(pack.movement))
        self._tip = digest(self._raw)

    def raw(self):
        return deepcopy(self._raw)

    def seat(self,actor):
        return Seat(self,actor)

    @property
    def state(self):
        with self._lock:
            return self._state

    @property
    def version(self):
        return self.state.cursor.version

    @property
    def tip(self):
        with self._lock:
            return self._tip

    @property
    def events(self):
        with self._lock:
            return deepcopy(self._events)

    def window(self):
        with self._lock:
            s = self._state
            if s.hold:
                return (),()
            node = s.cursor.node
            actors,_ = self._pack.graph.options(s.cursor)
            if node in JOINT:
                return tuple(a for a in actors if a not in dict(s.waiting)),(JOINT[node][0],)
            if node==G+".c":
                return actors,("PASS","RETREAT")
            require(node in AUTO,"OUTSIDE_SEGMENT")
            return ("ENGINE",),(AUTO[node],)

    def observe(self,actor):
        with self._lock:
            require(type(actor) is str and actor in board.SIDES,"SEAT")
            s = self._state
            actors,actions = self.window()
            own = {t.key:dict(at=s.segment.unit(t.key).at,card=plain(t),
                              account=plain(s.segment.unit(t.key).account),
                              pinned=t.key in s.pinned,retreated=t.key in s.spent,
                              position=dict(s.stance).get(t.key))
                   for t in self._start.traits if s.segment.unit(t.key).side==actor}
            # This profile supplies synthetic public target names and locations.
            targets = {u.key:u.at for u in s.segment.units if u.side!=actor}
            return dict(version=s.cursor.version,node=s.cursor.node,own=own,targets=targets,
                        actions=list(actions) if actor in actors else [],
                        submitted=actor in dict(s.waiting),closed=bool(s.hold),
                        orders=[plain(d) for d in self._start.orders if d.side==actor])

    def candidates(self,actor,limit=16):
        """Bounded examples, not exhaustive. Does not read the other submission."""
        with self._lock:
            require(type(limit) is int and 1<=limit<=128,"LIMIT")
            view = self.observe(actor)
            out = []
            for action,rows in offers.propose(view,self._start.grid):
                try:
                    if action=="RETREAT":
                        self._retreat(actor,rows)
                    elif action!="PASS":
                        _validate(self._pack,self._start,self._state,actor,action,rows)
                except ValueError:
                    continue
                out.append(dict(action=action,args=engine.plain(rows)))
                if len(out)==limit:
                    break
            return out

    def _retreat(self,actor,rows):
        return fallback.move(self._start.grid,self._state.segment,actor,rows,
                             self._pack.movement,self._pack.retreat_limit,
                             pinned=self._state.pinned)

    def docket(self):
        """Host-only per-hex handoff. Occupants include withheld counters.

        No target receives a result, differential or automatic reallocation
        here. Inactive defense shares are retained for the audit.
        """
        with self._lock:
            s = self._state
            if not s.hold:
                return []
            packets = []
            for order in self._start.orders:
                h = order.target
                roster = sorted(u.key for u in s.segment.units if u.at==h and u.side!=order.side)
                assigned = [[k,r,n] for k,t,r,n in s.assignments if t==h]
                packets.append(dict(target=h,declared=order.kind,status=s.hold,
                                    occupants=roster,mode=dict(s.probes).get(h),
                                    attack=[row for row in assigned if row[0] not in roster],
                                    defense=[row for row in assigned if row[0] in roster]))
            return packets

    def submit(self,cmd,version,actor,action,args):
        with self._lock:
            require(token(cmd) and type(version) is int and version==self.version,"VERSION")
            actors,actions = self.window()
            require(type(actor) is str and actor in board.SIDES and actor in actors
                    and type(action) is str and action in actions,"WINDOW")
            require((actor,cmd) not in self._used,"DUPLICATE")
            rows = _normalize(action,args)
            s = self._state
            # Reject unknown and opposing sources identically before checking
            # private class, TOE pool, orders or availability.
            own = {u.key for u in s.segment.units if u.side==actor}
            require(all(row[0] in own for row in rows),"NOT_OWNED")
            if s.cursor.node in JOINT:
                plan = _validate(self._pack,self._start,s,actor,action,rows)
                if not s.waiting:
                    nxt = replace(s,waiting=((actor,plan),))
                    choice = ""
                else:
                    combined = tuple(sorted(s.waiting[0][1]+plan))
                    nxt = replace(s,waiting=(),**{JOINT[s.cursor.node][1]:combined})
                    if action=="ASSIGN":
                        nxt = _classify(self._pack,self._start,nxt)
                    choice = "ACK"
                charges = ()
            else:
                nxt,choice,charges = s,action,()
                if action=="RETREAT":
                    seg,charges = self._retreat(actor,rows)
                    nxt = replace(s,segment=seg,spent=tuple(sorted(k for k,_ in rows)))
            self._commit(cmd,actor,action,rows,nxt,choice,charges=charges)
            return dict(id=cmd,version=self.version,action=action)

    def _auto(self,action):
        s,start,p = self._state,self._start,self._pack
        nxt,rolls = s,()
        if action=="RESOLVE":
            index,pins,rolls = barrage.resolve(start,s.barrage,p.table,s.index)
            nxt = replace(s,index=index,pinned=pins)
        elif s.cursor.node==G+".e":
            if s.probes:
                small = any(mode=="PROBE" for _,mode in s.probes)
                defended = {h for k,h,r,_ in s.assignments if r=="CLOSE"
                            and s.segment.unit(k).side!=s.cursor.active}
                empty = any(h not in defended for h,_ in s.probes)
                nxt = replace(s,hold="UNRESOLVED_PROBE_TIME02" if small else
                              "NO_DEFENSE_HANDOFF" if empty else "CLOSE_HANDOFF")
        elif s.cursor.node==G+".f":
            require(start.orders[0].kind=="HOLD_OFF" and not s.probes and not s.settled
                    and s.barrage and s.quotes,"UNRESOLVED_SEGMENT")
            seg = costs.settle(s.segment,s.cursor.active,_facts(start,s),p.rates,p.movement,
                               before=start.segment)
            nxt = replace(s,segment=replace(seg,obligations=()),pinned=(),settled=True,
                          hold="SEGMENT_COMPLETE")
        choice = "NEXT" if action=="RESOLVE" else action
        self._commit(f"auto{self.version}","ENGINE",action,(),nxt,choice,rolls=rolls)

    def auto_advance(self):
        """Single writer drains only mandated transitions, never a player choice."""
        with self._lock:
            offset = len(self._events)
            while True:
                actors,actions = self.window()
                if actors!=("ENGINE",):
                    return deepcopy(self._events[offset:])
                require(len(self._events)-offset<2,"AUTO_LIMIT")
                self._auto(actions[0])

    def _commit(self,cmd,actor,action,rows,nxt,choice,*,rolls=(),charges=()):
        c = self._state.cursor
        owners,options = self._pack.graph.options(c)
        if choice:
            require(choice in options and options[choice].effect=="KEEP","GRAPH_EDGE")
            edge = options[choice]
            cursor = replace(phase.EFFECTS[edge.effect](c),node=edge.target,version=c.version+1)
        else:
            require(c.node in JOINT and owners==board.SIDES and nxt.waiting,"JOINT")
            cursor = replace(c,version=c.version+1)
        nxt = replace(nxt,cursor=cursor)
        state = plain(nxt)
        event = dict(sample=self._raw["id"],prev=self._tip,before=digest(plain(self._state)),
                     after=digest(state),state=state,version=cursor.version,actor=actor,id=cmd,
                     action=action,args=engine.plain(rows),node=c.node,choice=choice,
                     target=cursor.node,rolls=list(rolls),charges=list(charges))
        event["hash"] = digest(event)
        self._used.add((actor,cmd))
        self._events.append(event)
        self._state,self._tip = nxt,event["hash"]


def replay(pack,raw,events):
    require(type(raw) is dict and type(events) is list and events,"REPLAY")
    s = Session(pack,raw.get("parent"),raw.get("id"))
    require(digest(raw)==s.tip,"REPLAY_START")
    index = 0
    while index<len(events):
        require(not s.state.hold,"EXTRA_EVENT")
        fresh = s.auto_advance()
        if not fresh:
            row = events[index]
            require(type(row) is dict,"REPLAY_ROW")
            s.submit(row.get("id"),s.version,row.get("actor"),row.get("action"),row.get("args"))
            fresh = [s.events[-1]]
        require(digest(events[index:index+len(fresh)])==digest(fresh),"REPLAY_DIVERGENCE")
        index += len(fresh)
    require(index==len(events) and s.state.hold and not s.state.waiting,"REPLAY_TRUNCATED")
    return s.tip
