"""A finite post-combat window over a certified board. No client can write state."""
from copy import deepcopy
from dataclasses import asdict, replace
from threading import RLock

import board
from board import require,token
import chain_f
import crossing
from custody import digest
import gateway
import phase
import pursuit
import renew
import wear


def _wear(pack,start,s):
    seg = gateway.segment(s["segment"])
    u = seg.unit("a")
    origin = s["trip"]
    s.update(checked=True,trip="")
    if not (origin and u.motor):
        return []
    stock, = (wear.Stock(**row) for row in s["stocks"])
    require(stock.key==u.key and stock.ready==s["toe"][u.key]==u.defense,"WEAR_STATE")
    plan = wear.plan(stock,u.breakdown,pack.wear)
    index = s["wear_index"]
    end,dice,draws = crossing.draw(start.raw["seed"],index,plan.dice_count)
    result = wear.resolve(plan,dice,pack.wear)
    require(result.stock.ready,"UNRESOLVED_EMPTY_COUNTER")
    if result.broken:
        # The origin test uses the position before the mover's first step.
        initial = gateway.segment(start.raw["initial"]["segment"])
        near = crossing._origin_rule(start.grid,initial,initial.unit(u.key),pack.movement)
        if near and u.at!=origin:
            s["pending_marker"] = [origin,u.at,result.broken]
        else:
            s["markers"].append(dict(unit=u.key,at=u.at,amount=result.broken,version=s["cursor"]["version"]))
        s["toe"][u.key] -= result.broken
        s["segment"] = chain_f.plain(seg.update(replace(u,defense=result.stock.ready)))
    s.update(stocks=[asdict(result.stock)],wear_index=end)
    return [dict(raw=plan.raw,column=plan.column,start=index,end=end,draws=draws,dice=list(dice),
                 broken=result.broken,percent=result.percent)]


def _window(s):
    if s["hold"]:
        return "",()
    match s["cursor"]["node"]:
        case "III.G.4":
            return "AX",("RELEASE",)
        case "REPEAT":
            more = any(u["side"]=="AX" and u["repeat"] for u in s["segment"]["units"])
            return "AX",("END","AGAIN") if more else ("END",)
        case "III.G":
            return "ENGINE",("NEXT",)
        case "III.G.1":
            return "AX",("MOVE","DONE") if s["steps"]<4 else ("DONE",)
        case "III.G.2":
            if not s["checked"]:
                return "ENGINE",("CHECK",)
            if s["pending_marker"]:
                return "AX",("PLACE",)
            return "JOINT",("ACK",)
        case "III.G.3":
            return "AX",("DECLARE",)
    raise ValueError("OUTSIDE_CYCLE")


def _choices(pack,start,s):
    _,actions = _window(s)
    result = []
    rules,grid = pack.movement,start.grid
    seg = gateway.segment(s["segment"])
    for action in actions:
        if action=="MOVE":
            # The supporting counter is static for this developer scenario.
            options = [r for r in pursuit.options(grid,seg,"AX",rules,contact=tuple(s["contacts"]))
                       if r[0] in start.raw["eligible"]]
        elif action=="PLACE":
            n = s["pending_marker"][2]
            options = [[str(i)] for i in range((n+1)//2,n+1)]
        elif action=="DECLARE":
            required,optional = renew.options(grid,seg,"AX",rules,eligible=tuple(start.raw["eligible"]),
                                              guns=tuple(start.raw["guns"]))
            options = [list(required)]+[[k] for k in optional]
        else:
            options = [[]]
        result.extend(dict(action=action,args=row) for row in options)
    return result


def _event(pack,start,old,tip,cmd,actor,action,args):
    s = deepcopy(old)
    c = chain_f.cursor(old["cursor"])
    seg = gateway.segment(s["segment"])
    rules,grid = pack.movement,start.grid
    charges,checks = [],[]
    choice = action
    if action=="RELEASE":
        require(not any(u.reserve for u in seg.units),"UNRESOLVED_RESERVE")
        choice = "ACK"
    elif action=="END":
        s["segment"]["advance"] = []
        s["hold"] = "PHASE_END"
    elif action=="MOVE":
        key,to,way = args
        seg,entry = pursuit.move(grid,seg,"AX",key,to,rules,way=way,contact=tuple(s["contacts"]))
        require(not seg.pending,"UNRESOLVED_REACTION")
        charges.append(entry)
        s.update(trip=s["trip"] or entry["origin"],steps=s["steps"]+1,segment=chain_f.plain(seg),
                 contacts=[k for k in s["contacts"] if k!=key])
        choice = ""
    elif action=="DONE":
        s["segment"] = chain_f.plain(pursuit.finish(grid,seg,"AX",rules))
    elif action=="CHECK":
        checks = _wear(pack,start,s)
        choice = ""
    elif action=="PLACE":
        origin,at,n = s["pending_marker"]
        amount = int(args[0])
        s["markers"].extend(dict(unit="a",at=h,amount=m,version=c.version)
                            for h,m in ((origin,amount),(at,n-amount)) if m)
        s["pending_marker"] = []
        choice = ""
    elif action=="DECLARE":
        orders = renew.declare(grid,seg,"AX",rules,tuple(args),eligible=tuple(start.raw["eligible"]),
                               guns=tuple(start.raw["guns"]))
        s.update(orders=[chain_f.plain(o) for o in orders],
                 hold="RENEWAL_HANDOFF" if orders else "NO_ASSAULT")
        choice = ""
    elif action not in ("NEXT","AGAIN","ACK"):
        raise ValueError("ACTION")
    owners,edges = pack.graph.options(c)
    if choice:
        require(choice in edges and (actor in owners or actor=="JOINT" and owners==board.SIDES),"GRAPH")
        edge = edges[choice]
        c = replace(phase.EFFECTS[edge.effect](c),node=edge.target)
    s["cursor"] = chain_f.plain(replace(c,version=c.version+1))
    event = dict(sample=start.raw["id"],prev=tip,before=digest(old),after=digest(s),state=s,
                 version=c.version+1,id=cmd,actor=actor,action=action,args=args,choice=choice,
                 node=old["cursor"]["node"],target=c.node,charges=charges,checks=checks)
    event["hash"] = digest(event)
    return event


class Seat:
    __slots__ = ("__host","__side")

    def __init__(self,host,side):
        require(type(side) is str and side in board.SIDES,"SIDE")
        self.__host,self.__side = host,side

    def observe(self):
        return self.__host.observe(self.__side)

    def candidates(self):
        return self.observe()["candidates"]

    def submit(self,cmd,version,action,args):
        return self.__host.submit(cmd,version,self.__side,action,args)


class Session:
    """One writer per run. A JOINT acknowledgement belongs to the host only."""
    def __init__(self,pack,name):
        require(token(name) and name in pack.starts,"PARENT")
        self._lock = RLock()
        self._pack,self._start = pack,pack.starts[name]
        self._state = deepcopy(self._start.raw["initial"])
        self._tip = digest(self._start.raw)
        self._events,self._ids = [],set()

    @property
    def state(self):
        with self._lock:
            return deepcopy(self._state)

    @property
    def version(self):
        with self._lock:
            return self._state["cursor"]["version"]

    @property
    def events(self):
        with self._lock:
            return deepcopy(self._events)

    @property
    def tip(self):
        with self._lock:
            return self._tip

    def raw(self):
        return deepcopy(self._start.raw)

    def window(self):
        with self._lock:
            return _window(self._state)

    def observe(self,side):
        with self._lock:
            require(type(side) is str and side in board.SIDES,"SIDE")
            actor,_ = self.window()
            s = self._state
            own = {u["key"]:dict(at=u["at"],toe=s["toe"][u["key"]],account=u["account"],
                                 engaged=bool(u["engaged"]),
                                 contact=u["key"] in s["contacts"] if side=="AX" else None,
                                 repeat=u["repeat"]) for u in s["segment"]["units"] if u["side"]==side}
            return deepcopy(dict(own=own,node=s["cursor"]["node"],version=self.version,
                                 cycle=s["cursor"]["cycle"],closed=bool(s["hold"]),
                                 advance=s["segment"]["advance"] if side=="AX" else [],
                                 candidates=_choices(self._pack,self._start,s) if side==actor else []))

    def seat(self,side):
        return Seat(self,side)

    def _commit(self,event):
        self._ids.add((event["actor"],event["id"]))
        self._state,self._tip = event["state"],event["hash"]
        self._events.append(event)

    def submit(self,cmd,version,actor,action,args):
        with self._lock:
            require(token(cmd) and type(version) is int and version==self.version,"COMMAND")
            require(type(actor) is str and actor in (*board.SIDES,"JOINT") and
                    actor==self.window()[0] and (actor,cmd) not in self._ids,"AUTHORITY")
            require(type(args) is list and len(args)<=3 and type(action) is str,"ARGS")
            args = args.copy()
            require(all(type(x) is str and len(x)<=40 for x in args),"ARGS")
            require(dict(action=action,args=args) in _choices(self._pack,self._start,self._state),"ORDER")
            e = _event(self._pack,self._start,self._state,self.tip,cmd,actor,action,args)
            self._commit(e)
            return dict(id=cmd,version=self.version,action=action)

    def auto_advance(self):
        with self._lock:
            if self.window()[0]!="ENGINE":
                return []
            e = _event(self._pack,self._start,self._state,self.tip,"auto"+str(self.version),
                       "ENGINE",self.window()[1][0],[])
            self._commit(e)
            return [deepcopy(e)]


def replay(pack,raw,trace):
    require(type(raw) is dict and type(trace) is list and 0<len(trace)<=16,"TRACE")
    s = Session(pack,raw.get("id"))
    require(s.tip==digest(raw),"GENESIS")
    for row in trace:
        require(type(row) is dict and not s.state["hold"],"EXTRA")
        if not s.auto_advance():
            s.submit(row.get("id"),s.version,row.get("actor"),row.get("action"),row.get("args"))
        require(s.tip==row.get("hash") and digest(row)==digest(s._events[-1]),"DIVERGED")
    require(s.state["hold"],"TRUNCATED")
    return s.tip
