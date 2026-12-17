"""Single-writer guard windows on a frozen P camp and a host-owned AX step."""
from copy import deepcopy
from threading import RLock

import board
from custody import check,digest
import escape_o
import guard_q
import pursuit
from source_q import PARENT,PROFILE
from window_k import _same


def _start(p,ident,origin,plan):
    check(board.token(ident) and type(origin) is str and origin in ("joined","arrival","three","leave")
          and type(plan) is str and plan in ("REST","NEAR","PIN","FAR"),"WATCH_SOURCE")
    camp, = [c for c in p.parent["camps"] if c["id"]==origin]
    check(camp["hash"]==digest({k:v for k,v in camp.items() if k!="hash"}),"CAMP_HASH")
    rules = p.dp.movement
    s = guard_q.initial(camp["state"],rules)
    # Local contact fixture, never an amendment to the campaign roster.
    at = "N" if plan in ("REST","FAR") else "n2"
    s["units"]["r"] = dict(side="AX",at=at,assault=1,defense=1,stack=1,size="battalion",
                             toe=10,maximum=10,lost=0,captured=0,spent="0",cohesion=0,engaged=[])
    s["line"]["r"] = 10
    guard_q._inspect(s,rules)
    return dict(id=ident,profile=PROFILE,parent=PARENT,origin=origin,receipt=camp["hash"],
                plan=plan,initial=digest(s)),s


def _total(s,lots):
    groups = s["groups"].values()
    assigned = sum(d["assigned"] for d in s["detail"].values())
    line = sum(s["line"][k] for k,u in s["units"].items() if u["side"]==s["captor"])
    counts = dict(initial=sum(g["initial"] for g in groups),held=sum(g["held"] for g in groups),
                  active=sum(l["active"] for l in lots),waiting=sum(l["waiting"] for l in lots),
                  assigned=assigned,detached=len(s["detail"])-assigned,line=line)
    check(len(lots)==len(s["escapes"]) and counts["initial"]==sum(counts[k] for k in ("held","active","waiting"))
          and line+len(s["detail"])==sum(u["toe"] for u in s["units"].values()
                                        if u["side"]==s["captor"]),"WATCH_BALANCE")
    return counts


def _enemy(s,rules,plan,lots):
    grid,seg,_ = guard_q._inspect(s,rules)
    end = "n2" if plan=="FAR" else "n1"
    check(end not in s["sites"] and not any(z["active"] for z in lots),"UNRESOLVED_INTERCEPT")
    pinned = ""
    if plan=="PIN":
        here = s["detail"].get("g1",{}).get("at")
        check(here and grid.adjacent(here,end),"ASSAULT_TARGET")
        pinned = "detail1"
    moved = board.move(grid,seg,"AX","r",end,rules,assault=pinned)
    check(not (moved.pending or moved.surrendered),"UNRESOLVED_TRIGGER")
    foe = moved.unit("r")
    s = deepcopy(s)
    s["units"]["r"].update(at=foe.at,spent=str(foe.account.spent),cohesion=foe.account.cohesion)
    guard_q._inspect(s,rules)
    return s


class Watch:
    def __init__(self,p,ident,origin,plan):
        self._base,self._state = _start(p,ident,origin,plan)
        self._rules,self._lock,self._tip = p.dp.movement,RLock(),digest(self._base)
        self._window,self._events,self._lots = "OWN",[],[]
        self._ids,self._used,self._opened = set(),set(),()

    @property
    def version(self):
        with self._lock:
            return len(self._events)

    def observe(self,actor):
        with self._lock:
            check(type(actor) is str and actor=="CW","WATCH_ACTOR")
            s = self._state
            return deepcopy(dict(window=self._window,version=self.version,groups=s["groups"],
                                 sites=s["sites"],detail=s["detail"],
                                 line={k:n for k,n in s["line"].items() if k!="r"}))

    def _apply(self,action,args):
        s,lots,opened = self._state,self._lots,self._opened
        phase,rules,plan = self._window,self._rules,self._base["plan"]
        check(phase!="DONE" and type(action) is str and type(args) is list,"WATCH_WINDOW")
        if action=="CLOSE":
            check(not args,"CLOSE_ARGS")
            if phase=="OWN" and plan!="REST":
                s = _enemy(s,rules,plan,lots)
                phase = "REACTION"
            else:
                phase = "WITHDRAW" if phase=="REACTION" else "DONE"
            return s,lots,opened,phase,set()
        menu = {"OWN":("MOVE","ESCORT","RETURN"),"REACTION":("REACT",),"WITHDRAW":("RETREAT",)}
        check(action in menu[phase] and args and board.token(args[0]),"WATCH_ACTION")
        key = args[0]
        guard = s["detail"].get(key)
        check(guard or action=="ESCORT","WATCH_GUARD")
        moving = {k for k,v in s["detail"].items() if v["assigned"] and v["group"]==key} if (
            action=="ESCORT") else {key} if action!="RETURN" else set()
        check(not (moving & self._used),"WATCH_USED")
        if action!="RETURN":
            check(len(args)==2 and type(args[1]) is list and 1<=len(args[1])<=2,"WATCH_PATH")
        grid,before,price = guard_q._inspect(s,rules)
        pinned = plan=="PIN" and key=="g1"
        trigger = None
        if phase=="REACTION":
            trigger = dict(enemy="r",origin="N" if plan=="FAR" else "n2",assault=pinned)
        elif phase=="WITHDRAW":
            check(grid.adjacent(guard["at"],s["units"]["r"]["at"]),"WATCH_RANGE")
            trigger = dict(pinned=pinned)
        s = guard_q.step(s,"CW",action,args,rules,trigger=trigger)
        for item in s["escapes"][len(lots):]:
            lot = escape_o.start(s["layout"],price,[s["units"]["r"]["at"]],item["at"],item["count"])
            lots = lots+[lot]
        if phase!="OWN":
            after = guard_q._inspect(s,rules)[1]
            opened = pursuit.prepare(grid,before,after,"AX",rules,prior=opened).advance
        elif plan!="REST":
            # The fixed enemy step must remain legal at the end of this window.
            _enemy(s,rules,plan,lots)
        _total(s,lots)
        return s,lots,opened,phase,self._used|moving

    def candidates(self,actor):
        with self._lock:
            view = self.observe(actor)
            if self._window=="DONE":
                return []
            grid = escape_o._grid(self._state["layout"])
            moves = [("CLOSE",[])]
            def paths(op,key,at):
                for h in sorted(grid.tiles):
                    if grid.adjacent(at,h):
                        moves.append((op,[key,[h]]))
                        moves.extend((op,[key,[h,j]]) for j in sorted(grid.tiles)
                                     if j!=at and grid.adjacent(h,j))
            op = {"OWN":"MOVE","REACTION":"REACT","WITHDRAW":"RETREAT"}[self._window]
            for k,g in sorted(view["detail"].items()):
                if k not in self._used:
                    paths(op,k,g["at"])
                if self._window=="OWN":
                    moves.append(("RETURN",[k]))
            if self._window=="OWN":
                for k,g in sorted(view["groups"].items()):
                    paths("ESCORT",k,g["at"])
            menu = []
            for op,args in moves:
                try:
                    self._apply(op,args)
                except ValueError:
                    continue
                menu.append(dict(action=op,args=args))
            return menu

    def submit(self,cmd,version,actor,action,args):
        with self._lock:
            check(type(version) is int and version==self.version,"VERSION")
            check(type(actor) is str and actor=="CW","WATCH_ACTOR")
            check(board.token(cmd) and cmd not in self._ids,"COMMAND")
            args = deepcopy(args)
            s,lots,opened,phase,used = self._apply(action,args)
            event = dict(id=cmd,version=version,actor=actor,action=action,args=args,
                         window=self._window,prev=self._tip,state=digest([s,lots,list(opened)]))
            event["hash"] = digest(event)
            self._state,self._lots,self._opened,self._window,self._used = s,lots,opened,phase,used
            self._events.append(event)
            self._ids.add(cmd)
            self._tip = event["hash"]
            return dict(id=cmd,version=self.version,action=action)

    def result(self):
        with self._lock:
            check(self._window=="DONE","WATCH_PENDING")
            row = self._base|dict(commands=self._events,state=self._state,lots=self._lots,
                                  opened=list(self._opened),totals=_total(self._state,self._lots))
            return deepcopy(row)|dict(hash=digest(row))


C = ("CLOSE",[])
R = ("REACT",["g1",["w"]])
T = ("RETREAT",["g1",["w"]])
M = ("MOVE",["g1",["w"]])
E = ("ESCORT",["a",["n1"]])
CASES = {
    "remain":("joined","REST",[C]),
    "march":("joined","REST",[M,C]),
    "reserves":("arrival","REST",[M,C]),
    "return":("arrival","REST",[("MOVE",["g1",["x"]]),("RETURN",["g1"]),C]),
    "react":("joined","NEAR",[C,R,C,C]),
    "withdraw":("joined","NEAR",[C,C,T,C]),
    "pin":("joined","PIN",[C,C,C]),
    "shared":("arrival","NEAR",[C,R,C,C]),
    "column":("arrival","REST",[("ESCORT",["f",["n1","n2"]]),C]),
    "release":("three","FAR",[E,C,("REACT",["g1",["u"]]),C,C]),
    "retire":("three","FAR",[E,C,C,("RETREAT",["g1",["x"]]),C]),
    "partial":("arrival","FAR",[("ESCORT",["f",["n1"]]),C,("REACT",["g1",["u"]]),C,C]),
    "vacate":("arrival","FAR",[("ESCORT",["f",["n1"]]),C]+
              [("REACT",["g"+str(i),["u"]]) for i in range(1,5)]+[C,C]),
    "separate":("leave","NEAR",[C,R,C,("RETREAT",["g2",["s"]]),C]),
    "reduced":("arrival","REST",[M,("ESCORT",["f",["n1"]]),C]),
}


def run(p,key):
    origin,plan,orders = CASES[key]
    host = Watch(p,key,origin,plan)
    for i,(op,args) in enumerate(orders):
        host.submit("q"+str(i),i,"CW",op,args)
    return host.result()


def replay(p,row):
    try:
        host = Watch(p,*(row[k] for k in ("id","origin","plan")))
        for e in row["commands"]:
            host.submit(e["id"],e["version"],e["actor"],e["action"],e["args"])
        check(_same(row,host.result()),"WATCH_REPLAY")
        return row["hash"]
    except (AttributeError,TypeError,IndexError,KeyError,RecursionError) as exc:
        raise ValueError("WATCH_SCHEMA") from exc
