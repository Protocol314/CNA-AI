"""P2-C extension of the sealed single-writer movement session."""
from copy import deepcopy
from dataclasses import asdict, dataclass, replace
from fractions import Fraction
from hashlib import sha256
from struct import pack

import alternatives
import board
from board import require
from custody import digest
import duty
import engine
import wear

PROFILE = "DEV-LAND-DUTY"
STREAM = "CNA-AI/wear/sha256-byte/v1"
CHECK = "III.G.2"
COMBAT = "III.G.3"


@dataclass(frozen=True, slots=True)
class Case:
    setup: engine.Setup
    stocks: tuple = ()
    eligible: tuple = ()
    guns: tuple = ()
    weather: str = "normal"
    support: tuple = ()
    unable: tuple = ()
    depot: str = ""


@dataclass(frozen=True, slots=True)
class Stop:
    unit: str
    origin: str
    at: str
    bp: Fraction
    near: bool


@dataclass(frozen=True, slots=True)
class Marker:
    unit: str
    at: str
    amount: int
    version: int


@dataclass(frozen=True, slots=True)
class Allocation:
    unit: str
    origin: str
    at: str
    amount: int


@dataclass(frozen=True, slots=True)
class State(engine.State):
    stocks: tuple = ()
    markers: tuple = ()
    waiting: tuple = ()
    wear_index: int = 0
    journey: Stop | None = None
    stops: tuple = ()
    checked: bool = False
    forced: tuple = ()
    departed: tuple = ()
    arrivals: tuple = ()
    duties: tuple = ()
    methods: tuple = ()
    orders: tuple = ()
    hold: str = ""


def draw(seed, index, count):
    """Two ordered faces. Keep rejected bytes as part of the audit trail."""
    require(type(seed) is int and 0<=seed<2**63 and type(index) is int and 0<=index<2**64
            and type(count) is int and count in (0,2), "WEAR_STREAM")
    dice, samples = [], []
    for _ in range(count):
        for _ in range(64):
            require(index+1 < 2**64,"WEAR_CURSOR")
            raw = sha256(STREAM.encode("ascii")+b"\0"+pack(">QQ",seed,index)).digest()[0]
            samples.append(dict(index=index,raw=raw,accepted=raw<252))
            index += 1
            if raw<252:
                dice.append(raw%6+1)
                break
        else:
            raise ValueError("WEAR_DRAW_LIMIT")
    return index, tuple(dice), samples


def pack_rows(items):
    return [engine.plain(asdict(x)) for x in items]


def _verify_draw(seed,start,end,count,dice,draws):
    prefix = (STREAM+"\0").encode()+seed.to_bytes(8,"big")
    faces = []
    require(type(end) is int and type(draws) is list and type(dice) is tuple
            and end==start+len(draws) and len(draws)<=count*64,"WEAR_DRAW_RECORD")
    for i,item in enumerate(draws,start):
        raw = int(sha256(prefix+i.to_bytes(8,"big")).hexdigest()[:2],16)
        require(len(faces)<count and digest(item)==digest(dict(index=i,raw=raw,accepted=raw<252)),
                "WEAR_DRAW_RECORD")
        if raw<252:
            faces.append(raw%6+1)
    require(len(faces)==count and digest(faces)==digest(dice),"WEAR_DRAW_RESULT")


def _origin_rule(grid, seg, u, rules):
    """§21.41. Only clear lines on a complete short corridor are decided."""
    for enemy in seg.units:
        if (enemy.side==u.side or not enemy.combat or enemy.size not in ("brigade","division")):
            continue
        a, b = grid.tiles[u.at], grid.tiles[enemy.at]
        distance = board.distance(a,b)
        if distance>2:
            continue
        if distance==1:
            require(not grid.edge(a.key,b.key).obstacle,"UNRESOLVED_ORIGIN_EDGE")
            return True
        via = [k for k in grid.tiles if grid.adjacent(a.key,k) and grid.adjacent(k,b.key)]
        # A bent distance-two path has two possible intervening cells.
        require(len(via)==1 and (a.q==b.q or a.r==b.r or a.q+a.r==b.q+b.r),
                "UNRESOLVED_ORIGIN_PATH")
        mid = via[0]
        if any(x.side==u.side and x.at==mid for x in seg.units):
            continue
        if board.zone(grid,seg,enemy.side,mid,rules):
            continue
        require(not grid.edge(a.key,mid).obstacle and not grid.edge(mid,b.key).obstacle
                and grid.tiles[mid].land=="clear", "UNRESOLVED_ORIGIN_TERRAIN")
        return True
    return False


class Session(engine.Session):
    def __init__(self, config, case, *, profile=PROFILE, budget=engine.LIMIT):
        require(profile==PROFILE and type(case) is Case, "PROFILE")
        super().__init__(config.graph,config.movement,case.setup,budget=budget)
        self._case = case
        self._wear = deepcopy(config.wear)
        self._limits = deepcopy(config.endpoints)
        by_key = {u.key:u for u in case.setup.units}
        needed = {u.key for u in by_key.values() if u.motor and u.kind!="motorcycle"}
        require(len(by_key)<=128 and len(self._board.tiles)<=512,"FIXTURE_SIZE")
        require(type(case.stocks) is tuple and all(type(v) is wear.Stock and v.ready>0
                and v.checked==-1 for v in case.stocks)
                and len(needed)==len(case.stocks) and {v.key for v in case.stocks}==needed,
                "STOCK_ROSTER")
        require(case.weather in ("normal","hot") and not any(t.rain for t in case.setup.tiles),
                "UNRESOLVED_WEATHER")
        for keys in (case.eligible,case.guns):
            require(type(keys) is tuple and all(board.token(k) and k in by_key for k in keys)
                    and len(keys)==len(set(keys)), "FACTS")
        require(not set(case.eligible).intersection(case.guns), "FACTS")
        alternatives.validate(case,self._board)
        for stock in case.stocks:
            u = by_key[stock.key]
            require(not (u.attached or u.parent or u.engaged or u.reserve or u.fighting or
                         any(v.parent==u.key for v in by_key.values())) and
                    u.kind in ("line","motor_recon","light_truck") and u.defense%stock.ready==0
                    and stock.kind=={"line":"rated","motor_recon":"recon","light_truck":"truck"}[u.kind],
                    "UNRESOLVED_STOCK_CLASS")
            wear.plan(stock,Fraction(),self._wear,weather=case.weather)
        self._state = State(self._state.cursor,self._state.segment,stocks=case.stocks)
        self._tip = digest([PROFILE,config.graph.hash,digest(self._rules),digest(self._wear),digest(self._limits),
                            engine.plain(asdict(case)),self._state.digest()])

    def _window(self,s):
        # P2-B asks for a provisional window inside its pure transition.
        if type(s) is not State:
            return super()._window(s)
        if s.hold:
            return "BLOCKED", ()
        if s.cursor.node==CHECK:
            if not s.checked:
                return "ENGINE", ("CHECK",)
            if s.waiting:
                who = s.waiting[0].unit
                return next(u.side for u in self._setup.units if u.key==who), ("PLACE",)
            return "JOINT", ("ACK",)
        if s.cursor.node==COMBAT and any(x.required for x in s.duties):
            if any("WITHDRAW" in permitted for _,permitted in s.methods):
                return s.cursor.active, ("WITHDRAW",)
            return s.cursor.active, ("DECLARE",)
        return super()._window(s)

    def legal_steps(self,actor):
        with self._lock:
            result = []
            for key,to,way in super().legal_steps(actor):
                action = "REACT" if self._state.cursor.node=="REACT" else "MOVE"
                args = (dict(unit=key,path=[[to,way]]) if action=="REACT" else
                        dict(unit=key,to=to,way=way))
                try:
                    self._step(self._state,self._tip,"probe",actor,action,args)
                except ValueError:
                    continue
                result.append((key,to,way))
            return tuple(result)

    @staticmethod
    def _arguments(action,args):
        if action=="WITHDRAW":
            require(args.keys()=={"path"} and type(args["path"]) is list
                    and 0<len(args["path"])<=128 and all(board.token(k) for k in args["path"]),
                    "WITHDRAW_SCHEMA")
            return {"path":args["path"][:]}
        if action=="DECLARE":
            require(args.keys()=={"orders"} and type(args["orders"]) is list and
                    0<len(args["orders"])<=128 and all(type(x) is list and len(x)==2
                    and all(board.token(y) for y in x) for x in args["orders"]), "ORDER_SCHEMA")
            return {"orders":[pair[:] for pair in args["orders"]]}
        if action=="PLACE":
            require(args.keys()=={"unit","origin_count"} and board.token(args["unit"])
                    and type(args["origin_count"]) is int,"PLACE_SCHEMA")
            return args.copy()
        return engine.Session._arguments(action,args)

    def _journeys(self, old, new, action, args):
        """Save each cessation once, including several stops by one reactor."""
        stops = list(old.stops)
        trip = old.journey
        forced = old.forced
        arrivals = old.arrivals
        if action=="DONE" or (action=="MOVE" and trip and args["unit"]!=trip.unit):
            if trip:
                stops.append(trip)
            trip = None
        if action in ("MOVE","REACT"):
            key = args["unit"]
            before, after = old.segment.unit(key), new.segment.unit(key)
            if action=="MOVE" and key not in old.segment.moved and not board.zone(
                    self._board,old.segment,before.side,before.at,self._rules):
                arrivals += (key,)
            if args.get("assault"):
                target = old.segment.unit(args["assault"])
                forced += ((key,target.key,target.at),)
            if before.motor and before.kind!="motorcycle":
                if action=="MOVE" and trip:
                    stop = replace(trip,at=after.at,bp=after.breakdown)
                else:
                    near = _origin_rule(self._board,old.segment,before,self._rules)
                    stop = Stop(key,before.at,after.at,after.breakdown,near)
                if action=="REACT" or key in new.segment.stopped:
                    stops.append(stop)
                    if action=="MOVE":
                        trip = None
                else:
                    trip = stop
        departed = old.departed
        if action=="REACT" and any(e==args["unit"] for _,e,_ in forced):
            departed += (args["unit"],)
        return replace(new,journey=trip,stops=tuple(stops),forced=forced,departed=departed,arrivals=arrivals)

    def _check(self, s):
        require(not (s.journey or s.checked or s.waiting or s.segment.pending), "STOP_ORDER")
        stocks = {x.key:x for x in s.stocks}
        seg = s.segment
        seen = {}
        index = s.wear_index
        records, pending, markers = [], [], list(s.markers)
        for trip in s.stops:
            stock = stocks[trip.unit]
            require(stock.ready>0,"UNRESOLVED_REPEATED_STOP")
            u = seg.unit(trip.unit)
            plan = wear.plan(stock,trip.bp,self._wear,weather=self._case.weather)
            key = (trip.at,stock.kind,stock.bar,plan.raw)
            require(seen.get(key,u.key)==u.key,"UNRESOLVED_GROUP_ALLOCATION")
            require(not any(x.key!=u.key and x.at==trip.at and x.motor
                            and x.kind!="motorcycle" for x in seg.units),"UNRESOLVED_STACK_ALLOCATION")
            seen[key] = u.key
            start = index
            index,dice,draws = draw(self._setup.seed,index,plan.dice_count)
            _verify_draw(self._setup.seed,start,index,plan.dice_count,dice,draws)
            result = wear.resolve(plan,dice,self._wear)
            stocks[u.key] = result.stock
            records.append(dict(stop=engine.plain(asdict(trip)),raw=plan.raw,column=plan.column,
                                before=asdict(stock),after=asdict(result.stock),percent=result.percent,
                                broken=result.broken,stream=STREAM,start=start,end=index,
                                draws=draws,dice=list(dice)))
            if result.broken:
                initial = next(x.ready for x in self._case.stocks if x.key==u.key)
                require(not result.stock.ready or result.stock.ready*2>=initial,
                        "UNRESOLVED_SHELL")
                if trip.near and trip.origin!=trip.at:
                    pending.append(Allocation(u.key,trip.origin,trip.at,result.broken))
                else:
                    markers.append(Marker(u.key,trip.at,result.broken,s.cursor.version))
                # Synthetic homogeneous counters carry a per-point defense and
                # a fixed stacking class while any of their points remain.
                defense = u.defense//stock.ready*result.stock.ready
                if result.stock.ready:
                    seg = seg.update(replace(u,defense=defense))
                else:
                    seg = replace(seg,units=tuple(x for x in seg.units if x.key!=u.key))
        # B recorded pre-check pressure. Reproject from the surviving counters.
        require(seg.units,"UNRESOLVED_EMPTY_BOARD")
        seg = board.finish(self._board,replace(seg,obligations=()),s.cursor.active,self._rules)
        seg = replace(seg,obligations=(),advance=s.segment.advance)
        return replace(s,segment=seg,stocks=tuple(stocks.values()),markers=tuple(markers),
                       waiting=tuple(pending),wear_index=index,checked=True,stops=()),records

    def _place(self,s,args):
        item = s.waiting[0]
        n = args["origin_count"]
        require(args["unit"]==item.unit and (item.amount+1)//2<=n<=item.amount,"ORIGIN_COUNT")
        markers = tuple(Marker(item.unit,at,count,s.cursor.version)
                        for at,count in ((item.origin,n),(item.at,item.amount-n)) if count)
        return replace(s,waiting=s.waiting[1:],markers=s.markers+markers)

    def _assess(self,s):
        side = s.cursor.active
        here = {u.key:u for u in s.segment.units}
        live = {k for k,u in here.items() if u.side==side}
        for key, enemy, hex_id in s.forced:
            if key not in live or enemy not in here or enemy in s.departed or here[enemy].at!=hex_id:
                return replace(s,hold="UNRESOLVED_PRIOR_DECLARATION")
        rows = duty.assess(self._board,s.segment,side,self._rules,
                           forced=tuple((k,e) for k,e,_ in s.forced),
                           guns=tuple(k for k in self._case.guns if k in live),
                           eligible=tuple(k for k in (*self._case.eligible,*self._case.unable) if k in live))
        methods,hold = alternatives.options(self._case,self._board,s.segment,rows,self._limits,self._rules)
        orders = ()
        if not hold and not any(r.required for r in rows):
            orders = duty.declare(rows,side,())
        targets = {key for r in rows if r.required or r.blocked for key in r.projectors}
        targets.update(k for _,k,_ in s.forced)
        result = replace(s,duties=rows,methods=methods,orders=orders,hold=hold,checked=False,
                         segment=replace(s.segment,obligations=tuple(sorted(targets))))
        if any("WITHDRAW" in m for _,m in methods) and not alternatives.possible(
                result,self._case,self._board,self._limits,self._rules):
            return replace(result,hold="UNRESOLVED_RETREAT_ROUTE",methods=())
        return result

    def _substep(self,s,tip,cmd,actor,action,args):
        c = s.cursor
        checks = []
        costs = []
        result = s
        if action=="CHECK":
            try:
                result,checks = self._check(s)
            except ValueError as exc:
                if not str(exc).startswith("UNRESOLVED_"):
                    raise
                result = replace(s,hold=str(exc))
        elif action=="PLACE":
            result = self._place(s,args)
        elif action=="WITHDRAW":
            result,costs = alternatives.withdraw(s,args["path"],self._case,self._board,self._limits,self._rules)
        else:
            orders = alternatives.declare(s,tuple(map(tuple,args["orders"])),self._case,
                                          self._board,self._limits,self._rules)
            result = replace(s,orders=orders,hold="COMBAT_HANDOFF")
        result = replace(result,cursor=replace(c,version=c.version+1))
        event = dict(sample=self._setup.name,command_id=cmd,version=c.version,actor=actor,
                     action=action,args=args,choice="",gt=c.gt,os=c.os,cycle=c.cycle,
                     holder=c.holder,first=c.first,active=c.active,node=c.node,target=c.node,
                     before=s.digest(),previous=tip,closed=False,before_units=engine.balances(s.segment),
                     costs=costs,lost=[],rng=None,pending=[],detachment=None)
        return result,event,checks

    def _step(self,s,tip,cmd,actor,action,args):
        require(s.cursor.version<self._budget,"BUDGET")
        if action in ("CHECK","PLACE","DECLARE","WITHDRAW"):
            nxt,event,checks = self._substep(s,tip,cmd,actor,action,args)
        else:
            checks = []
            base,event = super()._step(s,tip,cmd,actor,action,args)
            nxt = replace(s,cursor=base.cursor,segment=base.segment,index=base.index)
            if action in ("MOVE","DONE","REACT"):
                nxt = self._journeys(s,nxt,action,args)
                if any(x.key in event["lost"] for x in s.stocks):
                    nxt = replace(nxt,hold="UNRESOLVED_SURRENDER_STOCK")
            if s.cursor.node==CHECK:
                require(s.checked and not s.waiting and action=="ACK","MISSING_CHECK")
                try:
                    nxt = self._assess(nxt)
                except ValueError as exc:
                    if not str(exc).startswith("UNRESOLVED_"):
                        raise
                    nxt = replace(nxt,hold=str(exc))
            if s.cursor.node==COMBAT:
                require(not any(x.required or x.blocked for x in s.duties),"DUTY_REMAINS")
                nxt = replace(nxt,duties=(),orders=(),forced=(),departed=(),methods=(),arrivals=())
        for mark in nxt.markers:
            side = next(u.side for u in self._setup.units if u.key==mark.unit)
            entered = any(s.segment.unit(step["unit"]).side!=side and
                          self._board.adjacent(step["to"],mark.at) for step in event["costs"])
            if entered or any(u.side!=side and u.at==mark.at for u in nxt.segment.units):
                nxt = replace(nxt,hold="UNRESOLVED_MARKER_CAPTURE")
                break
        if event["closed"]:
            require(not (nxt.waiting or nxt.stops or nxt.journey or nxt.forced or nxt.duties),
                    "OPEN_MOVEMENT")
            nxt = replace(nxt,stocks=tuple(wear.reset(v) for v in nxt.stocks))
        for old,current in zip(self._case.stocks,nxt.stocks,strict=True):
            missing = sum(x.amount for x in (*nxt.markers,*nxt.waiting) if x.unit==old.key)
            require(current.key==old.key and current.ready+missing==old.ready,"POINT_BALANCE")
        self._window(nxt)
        event.pop("hash",None)
        event.update(after=nxt.digest(),after_units=engine.balances(nxt.segment),
                     obligations=list(nxt.segment.obligations),checks=checks,hold=nxt.hold,
                     duties=pack_rows(nxt.duties),orders=pack_rows(nxt.orders),methods=engine.plain(nxt.methods),
                     forced=engine.plain(nxt.forced),departed=list(nxt.departed),
                     additions=pack_rows(nxt.markers[len(s.markers):]),waiting=pack_rows(nxt.waiting),
                     stock=pack_rows(nxt.stocks),wear_index=nxt.wear_index)
        event["hash"] = digest(event)
        return nxt,event


def replay(config,case,rows):
    """A handoff, an unresolved boundary or one turn is an exact replay endpoint."""
    require(type(rows) is list and 0<len(rows)<=engine.LIMIT and
            all(type(r) is dict and {"command_id","actor","action","version","args","node"}<=r.keys()
                for r in rows),"INCOMPLETE")
    s = Session(config,case)
    pos = 0
    while pos<len(rows):
        batch = s.auto_advance()
        if not batch:
            x = rows[pos]
            batch = [s.submit(x["command_id"],x["version"],x["actor"],x["action"],x["args"])]
        require(digest(batch)==digest(rows[pos:pos+len(batch)]),"REPLAY")
        pos += len(batch)
        if s.state.hold or batch[-1]["node"]=="VI":
            require(pos==len(rows),"EXTRA")
            return s.tip
    raise ValueError("INCOMPLETE")
