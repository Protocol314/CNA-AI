"""Private §10.31 / §15.24–25 shared-origin fixture. Stop at III.G.3.f."""
from copy import deepcopy
from dataclasses import replace

import allocation
import audit_d
import board
from board import require, token
import bridge
import combat
import costs
from custody import digest
import duty
import phase
import points

PROFILE = "DEV-LAND-SPLIT"
G = combat.G
POS = (("o",0,0),("x",1,0),("y",0,1),("join",1,1),("z",2,1),("end",3,1))
ORDERS = (("x","ASSAULT"),("y","ASSAULT"))


def fixture(dpack,*,seed=17,name="split",support=True,gun=True,screen=False,tiles=None):
    require(type(seed) is int and 0<=seed<2**63 and token(name)
            and all(type(v) is bool for v in (support,gun,screen)),"SPLIT_IDENTITY")
    shape = tuple(board.Tile(*row) for row in POS)
    require(tiles is None or tiles==shape,"SPLIT_BOARD")
    grid = board.Board(shape,())
    require(all(grid.adjacent(a,b) for a,b in (("o","x"),("o","y"),("x","y"))),"SPLIT_FAN")
    line = ("a","s") if support else ("a",)
    guns = ("g",) if gun else ()
    units = [board.Unit(k,"AX","o",points.Account(18),defense=0 if k=="g" else 12)
             for k in line+guns]
    for k,at in (("b","x"),("c","y"),("t","join")):
        if k!="t" or screen:
            units.append(board.Unit(k,"CW",at,points.Account(18),defense=12,
                                     size="brigade",stack=3 if k=="t" else 2))
    traits = tuple(allocation.Trait("g",1,"gun",barrage=dpack.table["divisor"])
                   if u.key=="g" else allocation.Trait(u.key,12) for u in units)
    seg = board.ready(grid,board.Segment(tuple(units)),dpack.movement)
    seg = board.finish(grid,seg,"AX",dpack.movement)
    rows = duty.assess(grid,seg,"AX",dpack.movement,guns=guns,eligible=line)
    # Earlier all-or-nothing policy blocked overlapping pools. Require a
    # positive share of a at each ordered hex. s remains an optional addition.
    require(seg.obligations==("b","c") and len(rows)==2 and all(
        d.blocked==("UNRESOLVED_MULTIPLE_TARGETS",) and d.required==line
        and not d.forced and d.waived==guns and d.target==h and d.projectors==(k,)
        for d,(h,k) in zip(rows,(("x","b"),("y","c")))),"UNRESOLVED_SPLIT_DUTY")
    duties = tuple(replace(d,blocked=(),required=("a",)) for d in rows)
    orders = duty.declare(duties,"AX",ORDERS)
    cursor = phase.Cursor(1,node=G,os=1,holder="AX",first="AX",active="AX",cycle=1,organized=7)
    state_hash = digest([combat.plain(cursor),combat.plain(seg),
                         *([combat.plain(r) for r in group] for group in (orders,traits,duties)),
                         dpack.rates["attack"]])
    tip = digest([PROFILE,dpack.graph.hash,name,seed,[combat.plain(t) for t in shape],state_hash])
    return bridge.Start(name,tip,state_hash,seed,grid,cursor,seg,traits,orders,duties)


def _attack(own,left,sx,sy):
    if sx is None:
        sx = 12 if "s" in own else 0
    require(all(type(n) is int for n in (left,sx,sy)) and 0<left<12 and min(sx,sy)>=0
            and sx+sy<=(12 if "s" in own else 0),"SPLIT_AMOUNT")
    rows = [["a","x","CLOSE",left],["a","y","CLOSE",12-left]]
    if "s" in own:
        rows.extend(["s",h,"CLOSE" if h else "WITHHOLD",n]
                    for h,n in (("x",sx),("y",sy),("",12-sx-sy)) if n)
    if "g" in own:
        rows.append(["g","","WITHHOLD",1])
    return sorted(rows)


def _defense(own,pinned):
    return [[k,"","WITHHOLD",12] if k=="t" or k in pinned else [k,h,"CLOSE",12]
            for k,h in (("b","x"),("c","y"),("t","join")) if k in own]


def _plans(action,actor,own,pinned):
    if action=="ASSIGN":
        if actor=="CW":
            yield _defense(own,pinned)
        else:
            for n in (6,1,11,2,10,3,9,4,8,5,7):
                for x,y in (((12,0),(0,12),(6,6),(0,0)) if "s" in own else ((0,0),)):
                    yield _attack(own,n,x,y)
    elif action=="POSITION" and "g" in own:
        yield [["g","BACK"]]
    else:
        yield []
        if action=="BARRAGE" and "g" in own:
            for k in ("b","c"):
                yield [["g",k,1]]


def _validate(start,s,actor,action,rows,rules):
    context = start.grid,s.segment,start.traits,actor
    own = {u.key for u in s.segment.units if u.side==actor}
    require(all(r[0] in own for r in rows),"NOT_OWNED")
    if action=="POSITION":
        require(all(r[1]=="BACK" for r in rows),"SPLIT_POSITION")
        return allocation.positions(*context,rows)
    if action=="BARRAGE":
        return allocation.barrage(*context,s.stance,rows)
    chosen = allocation.assign(*context,"AX",s.stance,rows,pinned=s.pinned)
    if actor=="AX":
        require([(h,r) for k,h,r,_ in chosen if k=="a"]==[("x","CLOSE"),("y","CLOSE")]
                and allocation.probe(start.traits,chosen)==ORDERS,"SPLIT_ORDERS")
    else:
        require(list(map(list,chosen))==_defense(own,s.pinned),"SPLIT_DEFENSE")
    for k,_,role,_ in chosen:
        if role!="WITHHOLD":
            points.validate_activity(s.segment.unit(k).account,rules,
                                     "ATTACK" if actor=="AX" else "DEFEND")
    return chosen


class Session(combat.Session):
    def __init__(self,dpack,start):
        require(type(start) is bridge.Start and type(start.grid) is board.Board
                and type(start.segment) is board.Segment and type(start.segment.units) is tuple
                and all(type(u) is board.Unit for u in start.segment.units),"SPLIT_START")
        keys = {u.key for u in start.segment.units}
        pinned = fixture(dpack,seed=start.seed,name=start.parent,support="s" in keys,
                         gun="g" in keys,screen="t" in keys)
        require(replace(start,grid=pinned.grid)==pinned and start.grid.tiles==pinned.grid.tiles
                and not start.grid.links,"SPLIT_START")
        super().__init__(replace(dpack,starts={start.parent:pinned}),start.parent,start.parent)
        self._raw.update(profile=PROFILE,tiles=[combat.plain(t) for t in pinned.grid.tiles.values()])
        self._tip = digest(self._raw)

    def window(self):
        actors,actions = super().window()
        return actors,("PASS",) if "RETREAT" in actions else actions

    def candidates(self,actor,limit=16):
        with self._lock:
            require(type(limit) is int and 1<=limit<=128,"LIMIT")
            view = self.observe(actor)
            if not view["actions"]:
                return []
            action, = view["actions"]
            own = view["own"]
            pinned = {k for k,u in own.items() if u["pinned"]}
            return [dict(action=action,args=r) for r in _plans(action,actor,own,pinned)][:limit]

    def submit(self,cmd,version,actor,action,args):
        with self._lock:
            if action=="PASS":
                return super().submit(cmd,version,actor,action,args)
            require(token(cmd) and type(version) is int and version==self.version,"VERSION")
            actors,actions = self.window()
            require(type(actor) is str and actor in board.SIDES and actor in actors
                    and type(action) is str and action in actions,"WINDOW")
            require((actor,cmd) not in self._used,"DUPLICATE")
            rows = combat._normalize(action,args)
            s = self._state
            plan = _validate(self._start,s,actor,action,rows,self._pack.movement)
            if s.waiting:
                combined = tuple(sorted(s.waiting[0][1]+plan))
                field = combat.JOINT[s.cursor.node][1]
                nxt = replace(s,waiting=(),**{field:combined})
                if action=="ASSIGN":
                    nxt = replace(nxt,probes=ORDERS)
                    quotes = costs.quote(s.segment,"AX",combat._facts(self._start,nxt),
                                         self._pack.rates,before=self._start.segment)
                    nxt = replace(nxt,quotes=quotes)
                choice = "ACK"
            else:
                nxt = replace(s,waiting=((actor,plan),))
                choice = ""
            self._commit(cmd,actor,action,rows,nxt,choice)
            return dict(id=cmd,version=self.version,action=action)


def run(dpack,start,*,reverse=False,left=6,support_left=None,support_right=0,barrage_at=""):
    require(type(reverse) is bool and barrage_at in ("","b","c"),"SPLIT_SCRIPT")
    s = Session(dpack,start)
    for i in range(7):
        s.auto_advance()
        actors,actions = s.window()
        actor = actors[-1 if reverse else 0]
        seat = s.seat(actor)
        action, = actions
        args = seat.candidates()[0]["args"]
        if actor=="AX" and action=="ASSIGN":
            args = _attack(seat.observe()["own"],left,support_left,support_right)
        if actor=="AX" and action=="BARRAGE" and barrage_at:
            args = [["g",barrage_at,1]]
        seat.submit("split"+str(i),s.version,action,args)
    s.auto_advance()
    require(s.state.hold in ("CLOSE_HANDOFF","NO_DEFENSE_HANDOFF"),"SPLIT_HANDOFF")
    return s


def replay(dpack,start,raw,events):
    s = Session(dpack,start)
    require(type(raw) is dict and digest(raw)==s.tip and type(events) is list and len(events)==10,
            "SPLIT_GENESIS")
    for row in events:
        require(type(row) is dict and not s.state.hold,"SPLIT_TRACE")
        if not s.auto_advance():
            s.submit(row.get("id"),s.version,row.get("actor"),row.get("action"),row.get("args"))
        require(digest(s.events[-1])==digest(row),"SPLIT_DIVERGENCE")
    return s.tip


class _Audit(audit_d._Audit):
    """Separate B reading, independently reconstructed plans, RNG and ledger."""
    def __init__(self,raw,second):
        self.sample,self.prev,self.ids = raw["id"],digest(raw),set()
        self.seed,self.b = raw["seed"],second
        self.s = deepcopy(raw["initial"])
        self.seg,self.cursor = self.s["segment"],self.s["cursor"]
        self.units = {v["key"]:v for v in self.seg["units"]}
        self.cards = {v["key"]:v for v in raw["traits"]}
        require(raw["profile"]==PROFILE and self.sample==raw["parent"] and token(self.sample)
                and type(self.seed) is int and 0<=self.seed<2**63,"SPLIT_GENESIS")
        eq = audit_d._equal
        eq(self.cursor,dict(gt=1,node=G,version=0,os=1,holder="AX",first="AX",active="AX",
                            cycle=1,organized=7,engaged=[]),"cursor")
        eq(raw["tiles"],[dict(key=k,q=q,r=r,land="clear",rain=False,mine="",west=False)
                        for k,q,r in POS],"tiles")
        require({"a","b","c"}<=self.units.keys()<=set("abcgst")
                and len(self.units)==len(self.seg["units"])==len(raw["traits"])
                and self.cards.keys()==self.units.keys(),"SPLIT_ROSTER")
        eq(self.seg["obligations"],["b","c"],"obligations")
        loc = dict(a="o",s="o",g="o",b="x",c="y",t="join")
        for k,u in self.units.items():
            ax = loc[k]=="o"
            require(u["side"]==("AX" if ax else "CW") and u["at"]==loc[k]
                    and u["kind"]=="line" and u["combat"] is True and u["repeat"] is True
                    and not any(u[v] for v in ("assigned","attached","engaged","motor",
                                                "parent","reserve","fighting","building"))
                    and u["defense"]==(0 if k=="g" else 12)
                    and u["stack"]==(1 if ax else 3 if k=="t" else 2)
                    and u["size"]==("battalion" if ax else "brigade"),"SPLIT_UNIT")
            eq(u["account"],dict(cpa=18,cohesion=0,training=False,spent="0"),"account")
            eq(self.cards[k],dict(key=k,toe=1 if k=="g" else 12,kind="gun" if k=="g" else "line",
                                 barrage=second["line"]["divisor"] if k=="g" else 0,anti=0,
                                 assault=1,defense=1,ammo=True,italian=False),"card")
        eq(raw["orders"],[dict(side="AX",target=h,kind="ASSAULT",units=["a"])
                          for h in ("x","y")],"orders")
        group = sorted(self.units.keys() & {"a","s","g"})
        eq(raw["duties"],[dict(side="AX",target=h,projectors=[k],affected=group,required=["a"],
                                waived=["g"] if "g" in group else [],forced=[],blocked=[])
                          for h,k in (("x","b"),("y","c"))],"duties")
        for k in ("pending","moved","stopped","advance","vacated","railed","rail_start",
                  "surrendered","trains"):
            eq(self.seg[k],[],k)
        eq(self.seg["current"],"","current")
        expected = digest([self.cursor,self.seg,raw["orders"],raw["traits"],raw["duties"],
                           second["costs"]["attack"]])
        eq(raw["parent_state"],expected,"state")
        eq(raw["parent_tip"],digest([PROFILE,raw["graph_hash"],self.sample,self.seed,
                                     raw["tiles"],expected]),"tip")
        for k in ("waiting","stance","barrage","pinned","spent","assignments","probes","quotes"):
            eq(self.s[k],[],k)
        eq(self.s["index"],0,"rng")
        eq(self.s["hold"],"","hold")
        eq(self.s["settled"],False,"settled")

    def verify_rows(self,actor,action,rows):
        own = {k for k,u in self.units.items() if u["side"]==actor}
        if action=="POSITION":
            audit_d._equal(rows,[["g","BACK"]] if "g" in own else [],"position")
        elif action=="BARRAGE":
            if rows:
                require("g" in own and len(rows)==1 and rows[0][1] in ("b","c"),"barrage")
                audit_d._equal(rows,[["g",rows[0][1],1]],"support")
        elif actor=="CW":
            expected = [[k,"","WITHHOLD",12] if k=="t" or k in self.s["pinned"]
                        else [k,self.units[k]["at"],"CLOSE",12] for k in sorted(own)]
            audit_d._equal(sorted(rows),expected,"defense")
        else:
            remaining = {k:self.cards[k]["toe"] for k in own}
            seen = set()
            for k,h,role,n in rows:
                require(k in own and (k,h) not in seen and type(n) is int and n>0,"share")
                require((k!="g" and role=="CLOSE" and h in ("x","y")) or
                        (k!="a" and role=="WITHHOLD" and h==""),"assignment")
                remaining[k] -= n
                seen.add((k,h))
            require(not any(remaining.values()) and {("a","x"),("a","y")}<=seen,"coverage")

    def classify(self):
        rates = self.b["costs"]
        incoming = {target for _,target,_ in self.s["barrage"]}
        self.s["probes"] = [["x","ASSAULT"],["y","ASSAULT"]]
        self.s["quotes"] = [dict(unit=k,cp=rates["attack"] if k in ("a","s","g") else
                                 rates["defend"] if k in incoming else None)
                            for k in sorted(self.units) if k!="t"]

    def retreat(self,rows):
        raise ValueError("UNRESOLVED_SPLIT_RETREAT")

    def engine(self,node):
        if node==G+".e":
            self.s["hold"] = "NO_DEFENSE_HANDOFF" if self.s["pinned"] else "CLOSE_HANDOFF"
            return []
        return super().engine(node)


def audit(raw,events,second):
    try:
        require(type(events) is list and len(events)==10,"SPLIT_LENGTH")
        verifier = _Audit(raw,second)
        for event in events:
            verifier.visit(event)
        require(verifier.s["hold"] and not verifier.s["waiting"],"SPLIT_INCOMPLETE")
        return verifier.prev
    except (TypeError,KeyError,IndexError,AttributeError,ArithmeticError,RecursionError) as exc:
        raise ValueError("SPLIT_SCHEMA") from exc
