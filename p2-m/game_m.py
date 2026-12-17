"""Fork P2-L at a real repeat decision. Preserve the command and phase clocks."""
from dataclasses import replace
from fractions import Fraction
from itertools import permutations,product
from threading import RLock

import battle_m
import board
from custody import check,digest
from fixtures_i import LAYOUT
import game_l
import move_m
import points
from source_m import PROFILE
from stage_k import cursor
import window_k
import window_m


def restore(grid,units,rules):
    live = []
    for k,u in units.items():
        near = any(v["side"]!=u["side"] and board.distance(grid.tiles[u["at"]],grid.tiles[v["at"]])
                   <=rules["repeat_radius"] for v in units.values())
        live.append(board.Unit(k,u["side"],u["at"],
                    points.Account(18,u["cohesion"],Fraction(u["spent"])),size=u["size"],
                    stack=u["stack"],defense=u["toe"],engaged=tuple(u["engaged"]),repeat=near))
    return board.ready(grid,board.Segment(tuple(live)),rules)


def _sync(units,seg):
    return {u.key:units[u.key]|dict(spent=str(u.account.spent),cohesion=u.account.cohesion,
             at=u.at,engaged=list(u.engaged)) for u in seg.units}


def parties(combats,units):
    return tuple((a,d) for c in combats for a in c["info"]["attackers"]
                 for d in c["info"]["defenders"] if a in units and d in units)


def assignments(units,report,targets):
    """Full counters, one target per unit, at most one origin per target."""
    eligible = {k:[t for t in targets if u["at"] in report["origins"][t]]
                for k,u in sorted(units.items()) if u["side"]=="CW"}
    keys = [k for k,options in eligible.items() if options]
    plans = []
    for selected in product(*(eligible[k] for k in keys)):
        if set(selected)!=set(targets):
            continue
        by_target = {t:{units[k]["at"] for k,v in zip(keys,selected) if v==t} for t in targets}
        if all(len(s)==1 for s in by_target.values()):
            plans.append([[k,t,"CLOSE",units[k]["toe"]] for k,t in zip(keys,selected)])
    defenders = [[k,u["at"],"CLOSE",u["toe"]] for k,u in sorted(units.items())
                 if u["side"]=="AX" and u["at"] in targets]
    return {"CW":plans,"AX":[defenders]}


def declarations(units,report):
    required = set(report["mandatory"])
    available = sorted(report["origins"])
    return [list(plan) for n in range(len(available),len(required)-1,-1)
            for plan in permutations(available,n) if required<=set(plan)
            and assignments(units,report,plan)["CW"]]


class Session(game_l.Session):
    def __init__(self,p,ident,name,depth):
        check(board.token(ident) and type(name) is str and name in p.sources
              and type(depth) is int and 1<=depth<=3,"FORK")
        self._p,self._lock = p,RLock()
        self._grid = board.Board(tuple(board.Tile(*r) for r in LAYOUT),())
        row,self._seed = p.sources[name]
        prev = row["rounds"][depth-1]
        self._base = dict(id=ident,profile=PROFILE,name=name,depth=depth,source=row["hash"])
        self._tip = digest([PROFILE,ident,name,depth,row["hash"]])
        self._start = cursor(prev["edges"][9]["after"])
        check(self._start.node=="REPEAT" and self._start.cycle==depth,"FORK_CURSOR")
        self._initial = self._start.version
        self._units,self._removed = prev["units"],prev["removed"]
        self._index = prev["battle"]["index_end"]
        self._seg = restore(self._grid,self._units,p.dp.movement)
        self._participants = parties([prev],self._units)
        self._rounds,self._events,self._used = [],[],set()
        self._final = None
        self._window("REPEAT",self._start)

    @property
    def version(self):
        with self._lock:
            return self._initial+len(self._events)

    def _travel(self,orders):
        return move_m.travel(self._grid,self._seg,self._p.dp.movement,orders,
                             participants=self._participants)

    def _moves(self):
        # Bounded local manoeuvres. Actual stop, cost and geometry use the live board.
        result = [[]]
        for k in move_m.may_move(self._grid,self._seg,self._p.dp.movement):
            origin = self._units[k]["at"]
            for first in sorted(self._grid.tiles):
                if not self._grid.adjacent(origin,first):
                    continue
                paths = [[first]]+[[first,end] for end in sorted(self._grid.tiles)
                                    if end!=origin and self._grid.adjacent(first,end)]
                for path in paths:
                    order = [[k,path]]
                    try:
                        seg,_ = self._travel(order)
                        report = move_m.assess(self._grid,seg,self._p.dp.movement)
                        if declarations(_sync(self._units,seg),report):
                            result.append(order)
                    except ValueError as exc:
                        if str(exc) not in ("ENEMY_OCCUPIED","ZOC_TO_ZOC","NOT_MOBILE",
                                             "STACK_CAPACITY","COMPANY_CAPACITY","UNRESOLVED_COLLAPSE"):
                            raise
        return result

    def _offers(self,actor):
        check(type(actor) is str and actor in board.SIDES,"ACTOR")
        if self._final or actor in self._locks:
            return []
        if self._stage in ("REPEAT","MOVE","DECLARE") and actor!="CW":
            return []
        if self._stage=="REPEAT":
            again = len(self._rounds)<32 and (not self._rounds or self._rounds[-1]["targets"])
            return ([("AGAIN",[])] if again else [])+[("END",[])]
        if self._stage=="MOVE":
            return [("MOVE",orders) for orders in self._moves()]
        if self._stage=="DECLARE":
            return [("DECLARE",plan) for plan in declarations(self._units,self._report)]
        if self._stage=="ASSIGN":
            return [("ASSIGN",x) for x in assignments(self._units,self._report,self._targets)[actor]]
        return super()._offers(actor)

    def observe(self,actor):
        with self._lock:
            view = super().observe(actor)
            view["graph_version"] = self._cursor.version
            if self._stage=="CLAIM":
                view["target"] = self._info["target"]
            elif self._stage=="ASSIGN":
                view["targets"] = self._targets.copy()
            elif self._stage=="DECLARE" and actor=="CW":
                view["optional"] = self._report["optional"].copy()
            return view

    def _resolve(self):
        # Locks for both targets exist before the first roll. An origin's
        # invoice covers all its occupants, including a later participant.
        target = self._targets[len(self._combats)]
        chosen = lambda side: [k for k,t,_,_ in self._assignment[side] if t==target]
        attackers,defenders = chosen("CW"),chosen("AX")
        origin = self._units[attackers[0]]["at"]
        earlier = any(r["info"]["origin"]==origin for r in self._combats)
        paid = sorted(k for k,v in self._units.items() if v["at"]==origin) if earlier else []
        self._info = dict(origin=origin,target=target,attackers=attackers,
                          defenders=defenders,prepaid=paid)
        self._battle,self._menu = battle_m.roll(self._p,self._seed,self._index,self._seg,
                                               self._units,self._info)
        self._index = self._battle["index_end"]
        self._window("CLAIM",cursor(self._edges[10]["after"]))

    def _settled(self):
        row = dict(orders=self._orders,moves=self._steps,report=self._report,
                   targets=self._targets,combats=self._combats,edges=self._edges)
        self._rounds = self._rounds+[row]
        self._participants = parties(self._combats,self._units)
        self._start = cursor(self._edges[-1]["after"])
        check(not self._seg.obligations,"DUTY")
        self._window("REPEAT",self._start)

    def _close(self):
        self._tail = window_m.end(self._p.dp.graph,self._start)
        self._before = dict(units=self._units,removed=self._removed)
        seg = self._seg
        for e in self._tail:
            if (e["node"],e["choice"])==("HANDOFF","OS2"):
                seg = board.end_stage(seg,self._p.dp.movement)
                seg = replace(seg,units=tuple(replace(u,engaged=()) for u in seg.units))
            elif (e["node"],e["choice"])==("IV","NEXT"):
                seg = board.begin_stage(self._grid,seg)
        self._seg = board.ready(self._grid,seg,self._p.dp.movement)
        self._units = _sync(self._units,seg)
        self._window("ORGANIZE",cursor(self._tail[-1]["after"]))

    def _process(self,e):
        action,args = e["action"],e["args"]
        if action=="END":
            self._close()
        elif action=="AGAIN":
            self._edges = window_m.edges(self._p.dp.graph,self._start,True)
            self._window("MOVE",cursor(self._edges[1]["after"]))
        elif action=="MOVE":
            self._orders = args
            self._seg,self._steps = self._travel(args)
            self._units = _sync(self._units,self._seg)
            self._report = self._info = move_m.assess(self._grid,self._seg,self._p.dp.movement)
            self._window("DECLARE",cursor(self._edges[3]["after"]))
        elif action=="DECLARE":
            self._targets,self._combats = args,[]
            if not args:
                self._edges = window_m.edges(self._p.dp.graph,self._start,False)
                self._settled()
            else:
                self._window("ASSIGN",cursor(self._edges[8]["after"]))
        elif action=="ORGANIZE":
            super()._process(e)
        else:
            self._locks = self._locks|{e["actor"]:args}
            if len(self._locks)<2:
                return
            if action=="ASSIGN":
                self._assignment = self._locks
                self._resolve()
            else:
                old = self._seg
                self._seg,self._units,self._removed = battle_m.post(
                    self._p,self._grid,old,self._units,self._removed,self._info,self._battle,self._locks)
                remaining = tuple(k for k in old.obligations if k not in self._info["defenders"])
                self._seg = replace(self._seg,obligations=remaining)
                detail = dict(info=self._info,battle=self._battle,claims=self._locks,
                              units=self._units,removed=self._removed)
                self._combats = self._combats+[detail]
                if len(self._combats)<len(self._targets):
                    self._resolve()
                else:
                    self._settled()


# A script is a source checkpoint followed by (mover, path, target order, allocation index).
W = ("","","w",0)
BOTH = ("","","ws",0)
CASES = {
    "over": ("duty",3,[W]),
    "deep": ("duty",3,[W,W]),
    "discount": ("capture",3,[W,W,W]),
    "defend": ("stand",3,[W,W]),
    "double": ("links",3,[("","","sw",0)]*2),
    "split": ("links",1,[BOTH]),
    "reverse": ("links",1,[("","","sw",1)]),
    "flank": ("links",1,[("b","u","ws",0)]),
    "again": ("links",1,[BOTH,BOTH]),
    "return": ("capture",1,[("c","n1 u","w",0)]),
    "leave": ("duty",3,[("b","n1","",0)]),
    "shell": ("penalty",1,[BOTH]),
    "contact": ("stand",1,[("c","u","w",0)]),
    "late": ("links",3,[BOTH]),
    "moved": ("links",2,[("c","u","sw",0)]),
}


def session(p,name):
    check(type(name) is str and name in CASES,"SCRIPT_NAME")
    return Session(p,name,*CASES[name][:2])


def play(host,script,*,reverse=False,last=False):
    check(type(reverse) is type(last) is bool,"SCRIPT")
    owners = ("CW","AX") if reverse else ("AX","CW")
    def send(actor,action,args=None,index=0):
        if args is None:
            choices = host.candidates(actor)
            check(choices and index<len(choices) and choices[index]["action"]==action,"SCRIPT_ORDER")
            args = choices[index]["args"]
        host.submit("m"+str(host.version),host.version,actor,action,args)
    for mover,path,targets,assignment in script:
        send("CW","AGAIN",[])
        send("CW","MOVE",[[mover,path.split()]] if mover else [])
        send("CW","DECLARE",list(targets))
        if targets:
            for actor in owners:
                send(actor,"ASSIGN",index=assignment if actor=="CW" else 0)
            for _ in targets:
                for actor in owners:
                    send(actor,"CLAIM",index=-1 if last else 0)
    send("CW","END",[])
    for actor in owners:
        send(actor,"ORGANIZE",[])
    return host.result()


def run(p,name,**options):
    return play(session(p,name),CASES[name][2],**options)


def replay(p,row):
    try:
        host = Session(p,row["id"],row["name"],row["depth"])
        for e in row["commands"]:
            host.submit(e["id"],e["version"],e["actor"],e["action"],e["args"])
        result = host.result()
        check(window_k._same(row,result),"REPLAY")
        return result["hash"]
    except (KeyError,IndexError,TypeError,AttributeError,RecursionError) as exc:
        raise ValueError("SCHEMA") from exc


STOPS = {"price":("late",BOTH,"UNRESOLVED_DEFENSE_PRICE"),
         "surrender":("deep",W,"UNRESOLVED_SURRENDER")}


def stop(p,key,base):
    """Resume the live REPEAT rather than the archived stage-close suffix."""
    parent,script,reason = STOPS[key]
    check(base["id"]==parent and base["rounds"],"STOP_PARENT")
    s = session(p,parent)
    for e in base["commands"][:-3]:
        s.submit(e["id"],e["version"],e["actor"],e["action"],e["args"])
    check(s._stage=="REPEAT" and s._rounds==base["rounds"],"STOP_RESUME")
    for action,args in (("AGAIN",[]),("MOVE",[]),("DECLARE",list(script[2]))):
        s.submit("m"+str(s.version),s.version,"CW",action,args)
    s.submit("m"+str(s.version),s.version,"AX",**s.candidates("AX")[0])
    rejected = s.candidates("CW")[0]
    stamp = lambda: digest([s._units,s._removed,s._locks,s._events,s._tip,s._index,s.version])
    before = stamp()
    try:
        s.submit("m"+str(s.version),s.version,"CW",**rejected)
    except ValueError as exc:
        check(str(exc)==reason and before==stamp(),"STOP_ATOMIC")
    else:
        raise ValueError("UNEXPECTED_RELEASE")
    row = dict(id=key,source=base["hash"],parent=parent,status="UNRESOLVED",reason=reason,
               node=s._cursor.node,index=s._index,commands=s._events[-4:],rejected=rejected,
               version=s.version,tip=s.tip,unchanged=before)
    return row|dict(hash=digest(row))
