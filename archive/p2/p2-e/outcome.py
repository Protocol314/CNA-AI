"""P2-E combat resolution. A command is always applied to a private copy."""
from copy import deepcopy
from dataclasses import asdict, replace
from hashlib import sha256
from struct import pack
from threading import RLock

import armored
import board
from board import require, token
import clash
from custody import digest
import damage
import engine
import gateway
import phase

STREAM = b"CNA-AI/land-result/sha256-byte/v1\0"
AUTO = {"ANTI","ANTI_APPLY","CLOSE","SETTLE"}


def draw(seed,index,count):
    require(type(seed) is int and 0<=seed<2**63 and type(index) is int and
            0<=index<2**64-256 and type(count) is int and count in (1,2),"STREAM")
    faces,raw = [],[]
    for _ in range(256):
        byte = sha256(STREAM+pack(">QQ",seed,index)).digest()[0]
        index += 1
        raw.append(byte)
        if byte<252:
            faces.append(byte%6+1)
        if len(faces)==count:
            return index,faces,raw
    raise ValueError("DRAW_LIMIT")


def _roll(start,s,rolls,label,count=2):
    index,faces,raw = draw(start.raw["seed"],s["index"],count)
    rolls.append(dict(label=label,index=s["index"],faces=faces,raw=raw))
    s["index"] = index
    return tuple(faces)


def _roles(start):
    return tuple(map(tuple,start.raw["initial"]["assignments"]))


def _plan(p,start):
    raw = start.raw
    protection = tuple((k,v["protection"]) for k,v in raw["initial"]["units"].items()
                       if v["protection"])
    return armored.plan(start.grid,start.segment,start.traits,"AX",_roles(start),protection,p.anti,
                        pinned=tuple(raw["initial"]["pinned"]),spent=tuple(raw["spent"]),
                        stance=tuple(map(tuple,raw["stance"])))


def _hits(p,start,s):
    return armored.resolve(_plan(p,start),tuple(map(tuple,s["anti_dice"])),p.anti)


def _begin_anti(p,start,s,rolls):
    for f in _plan(p,start):
        if f.pool:
            s["anti_dice"].append(list(_roll(start,s,rolls,"ANTI_"+f.side)))
    for h in _hits(p,start,s):
        if h.fire.pool:
            keys = {row[0] for row in h.fire.pool}
            require(len(keys)==1,"UNRESOLVED_POOL")
            s["damage"][keys.pop()] = h.damage
    s["phase"] = "ANTI_DECISION"


def _anti_choices(p,start,s):
    requests = {}
    for h in _hits(p,start,s):
        if h.fire.redirect!=-1:
            requests[h.fire.side] = "DECLINE"
        if h.damage:
            owner = phase.OPPOSITE[h.fire.side]
            require(owner not in requests,"UNRESOLVED_COMBINED")
            requests[owner] = "REMOVE"
    return requests


def _finish_anti(p,start,s):
    losses = []
    declines = []
    for side,action in _anti_choices(p,start,s).items():
        rows = s["pending"][side]
        if action=="DECLINE":
            declines.append((side,start.raw["target"],0))
        else:
            losses.extend(map(tuple,rows))
    hits = _hits(p,start,s)
    result = armored.apply(hits,_roles(start),tuple(losses),tuple(declines))
    require(not result.credits,"UNRESOLVED_REDIRECT")
    for m in result.markers:
        u = s["units"][m.key]
        u["armor"] += m.amount
        u["toe"] -= m.amount
    s.update(assignments=engine.plain(result.assignments),anti_losses=engine.plain(sorted(losses)),
             markers=[asdict(m) for m in result.markers],pending={},phase="CLOSE")
    sides = {h.fire.side for h in hits}
    return "BOTH" if len(sides)==2 else "ACTIVE" if "AX" in sides else "OTHER"


def _morale(p,start,s,rolls,side):
    # In this profile any possible combat debit is within CPA and all relevant
    # counters have the same cohesion. No circular refund assumption.
    maximum = p.rates["attack" if side=="AX" else "defend"]
    for k in damage.close_shares(s,side):
        u = start.segment.unit(k)
        require(u.account.spent+maximum<=u.account.cpa and not u.account.cohesion,
                "UNRESOLVED_MORALE_ROW")
    pair = _roll(start,s,rolls,"MORALE_"+side)
    b = p.second
    mod = b["morale_zero"].get(str(10*pair[0]+pair[1]),0)
    return min(b["max_morale"],max(b["min_morale"],start.raw["base_morale"][side]+mod))


def _close(p,start,s,rolls):
    a,x = damage.strength(s,"AX")
    d,y = damage.strength(s,"CW")
    require(a,"UNRESOLVED_NO_ATTACKER")
    if not d:
        # §15.29 mandates movement and disorganization, not a percentage roll.
        result = clash.Result(0,0,False,False,False,p.close["no_defense_retreat"])
        s["steps"] = result.retreat
    else:
        shift = _morale(p,start,s,rolls,"AX")-_morale(p,start,s,rolls,"CW")
        diff = clash.calculate(a,d,x,y,p.close,morale=shift)
        s["differential"] = asdict(diff)
        left = _roll(start,s,rolls,"CLOSE_AX")
        right = _roll(start,s,rolls,"CLOSE_CW")
        try:
            result = clash.resolve(diff,left,right,p.close,corrected=True)
        except ValueError as exc:
            if str(exc)!="UNRESOLVED_CRT_GAP":
                raise
            s.update(hold="UNRESOLVED_TABLE_GAP",phase="BLOCKED")
            return
        for side,flag in (("AX",result.capt_a),("CW",result.capt_d)):
            if flag:
                s["capture_dice"][side] = _roll(start,s,rolls,"CAPTURE_"+side,1)[0]
    s["result"] = asdict(result)
    s["quotes"] = damage.quotes(p,start,s)
    if None in s["quotes"].values():
        s.update(hold="UNRESOLVED_BARRAGE_CP",phase="BLOCKED")
    else:
        s["phase"] = "DISTANCE" if d and result.retreat else "LOSSES"


def _requests(p,start,s):
    if s["phase"]=="ANTI_DECISION":
        return _anti_choices(p,start,s)
    if s["phase"]=="DISTANCE":
        return {"CW":"DISTANCE"}
    if s["phase"]=="LOSSES":
        return {k:"CLAIM" for k in board.SIDES if damage.owed(s,k,p.close)[0]}
    return {}


def _next(p,start,s):
    if s["hold"]:
        return {}
    if s["phase"] in AUTO:
        return {"ENGINE":s["phase"]}
    requests = _requests(p,start,s)
    remaining = {k:v for k,v in requests.items() if k not in s["pending"]}
    if not remaining:
        return {"ENGINE":"ANTI_APPLY" if s["phase"]=="ANTI_DECISION" else "SETTLE"}
    return remaining


def _accept(p,start,s,actor,action,args):
    require(type(args) is list and len(args)<=32,"ARGS")
    if action=="DISTANCE":
        require(len(args)==1 and type(args[0]) is int and 0<=args[0]<=s["result"]["retreat"],
                "DISTANCE")
        s.update(steps=args[0],phase="LOSSES")
        return
    if action=="DECLINE":
        require(not args,"UNRESOLVED_ANTI_REDIRECT")
    else:
        width = 3 if action=="CLAIM" else 4
        own = {k for k,u in s["units"].items() if u["side"]==actor}
        require(args and all(type(row) is list and len(row)==width and token(row[0])
                and row[0] in own for row in args),"OWNER")
        if action=="CLAIM":
            damage.validate(s,actor,args,p.close)
        else:
            hits = tuple(h for h in _hits(p,start,s) if h.damage and h.fire.side!=actor)
            require(hits,"NO_HIT")
            armored.apply(hits,_roles(start),tuple(map(tuple,args)),())
    s["pending"][actor] = deepcopy(args)


def _divide(total,bounds):
    """All feasible allocations in this small, fixed, single-target corpus."""
    if not bounds:
        if total==0:
            yield ()
        return
    for n in range(max(0,total-sum(bounds[1:])),min(bounds[0],total)+1):
        for rest in _divide(total-n,bounds[1:]):
            yield (n,*rest)


class Seat:
    """Bound actor for host-managed clients. No claim of process isolation."""
    __slots__ = ("__actor","__host")

    def __init__(self,host,actor):
        require(type(actor) is str and actor in board.SIDES,"SIDE")
        self.__actor,self.__host = actor,host

    def observe(self):
        return self.__host.observe(self.__actor)

    def candidates(self):
        view = self.observe()
        action = view["action"]
        if action is None:
            return []
        if action=="DECLINE":
            return [[]]
        if action=="DISTANCE":
            return [[n] for n in range(view["maximum"]+1)]
        if action=="REMOVE":
            choices = [[]]
            for k,hits in view["damage"].items():
                rate = view["own"][k]["protection"]
                shares = [r for r in view["shares"] if r[0]==k and r[2]!="WITHHOLD"]
                required = min(sum(r[3] for r in shares),(hits+rate-1)//rate)
                choices = [prefix+[r[:3]+[n] for r,n in zip(shares,loss) if n]
                           for prefix in choices
                           for loss in _divide(required,[r[3] for r in shares])]
            return choices
        require(action=="CLAIM","WINDOW")
        shares = [r for r in view["shares"] if r[2]=="CLOSE"]
        return [[[r[0],n,c] for r,n,c in zip(shares,loss,taken) if n]
                for loss in _divide(view["loss"],[r[3] for r in shares])
                for taken in _divide(view["captured"],loss)]

    def submit(self,cmd,version,action,args):
        return self.__host.submit(cmd,version,self.__actor,action,args)


class Session:
    """Single host writer. Public seat methods return detached data only."""

    def __init__(self,p,name):
        require(token(name) and name in p.starts,"PARENT")
        self._lock = RLock()
        self._pack,self._start = p,p.starts[name]
        self._state = deepcopy(self._start.raw["initial"])
        self._events = []
        self._tip = digest(self._start.raw)
        self._ids = set()

    def raw(self):
        return deepcopy(self._start.raw)

    def seat(self,side):
        return Seat(self,side)

    @property
    def state(self):
        with self._lock:
            return deepcopy(self._state)

    @property
    def version(self):
        with self._lock:
            return self._state["cursor"]["version"]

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
            return _next(self._pack,self._start,self._state)

    def observe(self,side):
        with self._lock:
            require(type(side) is str and side in board.SIDES,"SIDE")
            s = self._state
            action = self.window().get(side)
            own = {k:v|{"engaged":bool(v["engaged"])} for k,v in s["units"].items() if v["side"]==side}
            view = dict(version=self.version,action=action,closed=bool(s["hold"]),own=own,
                        shares=[r for r in s["assignments"] if r[0] in own])
            if action=="REMOVE":
                view["damage"] = {k:v for k,v in s["damage"].items() if k in own}
            if action=="DISTANCE":
                view["maximum"] = s["result"]["retreat"]
            if action=="CLAIM":
                view["loss"],view["captured"] = damage.owed(s,side,self._pack.close)
            return deepcopy(view)

    def submit(self,cmd,version,actor,action,args):
        with self._lock:
            require(type(actor) is str and actor in board.SIDES and token(cmd)
                    and type(version) is int and version==self.version,"COMMAND")
            require(type(action) is str and self.window().get(actor)==action,"WINDOW")
            require((actor,cmd) not in self._ids,"DUPLICATE")
            require(type(args) is list and len(args)<=32,"ARGS")
            args = [r.copy() if type(r) is list else r for r in args.copy()]
            require(all(type(r) is int or type(r) is list and len(r)<=4 and
                        all(type(v) in (str,int) for v in r) for r in args),"SCALARS")
            s = deepcopy(self._state)
            _accept(self._pack,self._start,s,actor,action,args)
            self._commit(s,cmd,actor,action,args,"",[],[])
            return dict(id=cmd,version=self.version,action=action)

    def auto_advance(self):
        with self._lock:
            offset = len(self._events)
            while (action:=self.window().get("ENGINE")):
                require(len(self._events)-offset<5,"AUTO_LIMIT")
                s = deepcopy(self._state)
                p,start = self._pack,self._start
                rolls,charges,choice = [],[],""
                if action=="ANTI":
                    _begin_anti(p,start,s,rolls)
                elif action=="ANTI_APPLY":
                    choice = _finish_anti(p,start,s)
                elif action=="CLOSE":
                    _close(p,start,s,rolls)
                elif action=="SETTLE":
                    charges = damage.settle(p,start,s)
                    choice = "ASSAULT"
                else:
                    raise ValueError("INVALID_PHASE")
                self._commit(s,"auto"+str(self.version),"ENGINE",action,[],choice,rolls,charges)
            return deepcopy(self._events[offset:])

    def _commit(self,s,cmd,actor,action,args,choice,rolls,charges):
        old = self._state["cursor"]
        c = phase.Cursor(**(old|dict(engaged=tuple(old["engaged"]))))
        if choice:
            owners,options = self._pack.graph.options(c)
            require(choice in options and owners==(board.SIDES if choice!="ASSAULT" else ("AX",)),
                    "PHASE_EDGE")
            edge = options[choice]
            c = replace(phase.EFFECTS[edge.effect](c),node=edge.target)
        s["cursor"] = engine.plain(asdict(replace(c,version=self.version+1)))
        event = dict(sample=self._start.raw["id"],id=cmd,actor=actor,action=action,
                     args=deepcopy(args),version=self.version+1,node=old["node"],choice=choice,
                     target=c.node,rolls=rolls,charges=charges,prev=self._tip,before=digest(self._state),
                     after=digest(s),state=s)
        event["hash"] = digest(event)
        self._ids.add((actor,cmd))
        self._events.append(event)
        self._state,self._tip = s,event["hash"]


def replay(p,raw,events):
    require(type(raw) is dict and type(events) is list and events,"REPLAY")
    s = Session(p,raw.get("id"))
    require(s.tip==digest(raw),"GENESIS")
    i = 0
    while i<len(events):
        require(not s.state["hold"],"EXTRA")
        fresh = s.auto_advance()
        if not fresh:
            row = events[i]
            require(type(row) is dict,"EVENT")
            s.submit(row.get("id"),s.version,row.get("actor"),row.get("action"),row.get("args"))
            fresh = [s.events[-1]]
        require(digest(fresh)==digest(events[i:i+len(fresh)]),"REPLAY_STEP")
        i += len(fresh)
    require(s.state["hold"] and i==len(events),"TRUNCATED")
    return s.tip
