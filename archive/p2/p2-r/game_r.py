"""Versioned, single-writer guard defense and handoff. One bounded combat per fork."""
from copy import copy,deepcopy
from threading import RLock

import battle_r
import board
from custody import check,digest
import escape_o
import roster_r
from source_r import PARENT,PROFILE
from window_k import _same


class Session:
    def __init__(self,p,ident,origin,seed):
        check(board.token(ident) and type(seed) is int and 0<=seed<=65535,"GUARD_PROFILE")
        self._p,self._lock,self._rules = p,RLock(),p.dp.movement
        self._camp = deepcopy(roster_r.source(p,origin))
        self._state = roster_r.initial(self._camp,self._rules)
        self._base = dict(id=ident,profile=PROFILE,parent=PARENT,origin=origin,
                          receipt=self._camp["hash"],seed=seed,initial=digest(self._state))
        self._tip = digest(self._base)
        self._events,self._ids,self._moved,self._closed = [],set(),set(),set()
        self._target,self._battle,self._menu,self._claims = "",None,{},{}
        self._grid = escape_o._grid(self._camp["state"]["layout"])
        if self._camp["plan"]=="PIN":
            self._window,self._report = "WITHDRAW",None
        else:
            self._declare(False)

    def _declare(self,withdrew):
        self._report = roster_r.report(self._state,self._camp,self._rules,withdrew)
        self._window = "DECLARE"

    @property
    def version(self):
        with self._lock:
            return len(self._events)

    @property
    def tip(self):
        with self._lock:
            return self._tip

    def _posts(self):
        yield "END",[]
        for k,g in sorted(self._state["guards"].items()):
            if k in self._closed:
                continue
            at = self._state["units"][k]["at"]
            moves = [("RETURN",[k])]
            moves.extend(("POST",[k,v]) for v in sorted(self._state["groups"]))
            if k not in self._moved:
                moves.extend(("MOVE",[k,h]) for h in sorted(self._grid.tiles) if self._grid.adjacent(at,h))
            for op,args in moves:
                try:
                    self._redeploy(op,args)
                except ValueError:
                    continue
                yield op,args

    def _redeploy(self,op,args):
        return roster_r.redeploy(self._state,self._camp,self._rules,self._target,op,args)

    def _options(self,actor):
        check(type(actor) is str and actor in board.SIDES,"ACTOR")
        if self._window=="WITHDRAW" and actor=="CW":
            yield "STAY",[]
            for h in sorted(self._grid.tiles):
                args = ["g1",[h]]
                try:
                    roster_r.initial(self._camp,self._rules,args)
                except ValueError:
                    continue
                yield "RETREAT",args
        if self._window=="DECLARE" and actor=="AX":
            if self._report["mandatory"]:
                yield "DECLARE",self._report["mandatory"]
            else:
                yield "DECLARE",[]
                for h in self._report["optional"]:
                    yield "DECLARE",[h]
        if self._window=="ROUTE" and actor=="CW":
            for path in roster_r.routes(self._state,self._camp,self._rules,self._target,self._battle):
                yield "ROUTE",list(path)
        if self._window=="CLAIM" and actor not in self._claims:
            for choice in self._menu[actor]:
                yield "CLAIM",choice
        if self._window=="REDEPLOY" and actor=="CW":
            yield from self._posts()

    def candidates(self,actor):
        with self._lock:
            return [dict(action=a,args=deepcopy(v)) for a,v in self._options(actor)]

    def observe(self,actor):
        with self._lock:
            menu = self.candidates(actor)
            s = self._state
            view = dict(window=self._window,version=self.version,
                        actions=sorted({e["action"] for e in menu}),
                        units={k:u for k,u in s["units"].items() if u["side"]==actor})
            if self._window=="DECLARE" and actor=="AX":
                view.update(self._report)
            if actor=="CW":
                view.update(guards=s["guards"],groups=s["groups"],sites=s["sites"])
            if self._window=="ROUTE" and actor=="CW":
                view.update(target=self._target,required=self._battle["result"]["retreat"])
            if self._window=="CLAIM":
                view.update(target=self._target,due=self._battle["due"][actor],
                            captured=self._battle["captured"][actor])
            return deepcopy(view)

    def _apply(self,actor,op,args):
        if op in ("STAY","RETREAT"):
            if op=="RETREAT":
                self._state = roster_r.initial(self._camp,self._rules,args)
            self._declare(op=="RETREAT")
        elif op=="DECLARE":
            if not args:
                self._window = "REDEPLOY"
                return
            self._target, = args
            s = self._state
            self._battle,self._menu = battle_r.roll(self._p,self._base["seed"],s["index"],s["units"],self._target)
            self._state = s|dict(index=self._battle["index_end"])
            self._window = "ROUTE" if (self._battle["result"] or {}).get("retreat") else "CLAIM"
        elif op=="ROUTE":
            self._battle,self._menu = battle_r.route(self._p,self._state["units"],self._target,self._battle,args)
            self._window = "CLAIM"
        elif op=="CLAIM":
            self._claims = self._claims|{actor:args}
            if len(self._claims)==2:
                self._state = roster_r.post(self._state,self._camp,self._rules,self._target,
                                             self._battle,self._claims)
                self._window = "REDEPLOY"
        elif op=="END":
            self._window = "DONE"
        else:
            self._state = self._redeploy(op,args)
            if op=="MOVE":
                self._moved = self._moved|{args[0]}
            else:
                self._closed = self._closed|{args[0]}

    def submit(self,cmd,version,actor,action,args):
        with self._lock:
            check(type(version) is int and version==self.version,"VERSION")
            check(board.token(cmd) and cmd not in self._ids,"COMMAND")
            check(type(action) is str and type(args) is list,"MOVE_FIELDS")
            choice = next((v for a,v in self._options(actor) if a==action and _same(args,v)),None)
            check(choice is not None,"CHOICE")
            draft = copy(self)
            draft._apply(actor,action,choice)
            event = dict(id=cmd,version=version,actor=actor,action=action,args=choice,
                         window=self._window,prev=self._tip,state=digest(draft._state))
            event["hash"] = draft._tip = digest(event)
            draft._ids,draft._events = self._ids|{cmd},self._events+[event]
            self.__dict__.update(draft.__dict__)
            return dict(id=cmd,version=self.version,action=action)

    def result(self):
        with self._lock:
            check(self._window=="DONE","COMBAT_PENDING")
            row = self._base|dict(commands=self._events,state=self._state,report=self._report,
                                  target=self._target,battle=self._battle,claims=self._claims,
                                  totals=roster_r.totals(self._state,self._camp))
            return deepcopy(row)|dict(hash=digest(row))


def play(host,target="",*,retreat="",route=(),claim=0,orders=(),reverse=False):
    def send(actor,action,args):
        host.submit("r"+str(host.version),host.version,actor,action,args)
    if host._window=="WITHDRAW":
        send("CW","RETREAT" if retreat else "STAY",["g1",[retreat]] if retreat else [])
    send("AX","DECLARE",[target] if target else [])
    if host._window=="ROUTE":
        send("CW","ROUTE",list(route))
    else:
        check(not route,"NO_RETREAT")
    if target:
        for side in (("CW","AX") if reverse else ("AX","CW")):
            choices = host.candidates(side)
            send(side,"CLAIM",choices[claim if side=="CW" else 0]["args"])
    for op,args in orders:
        send("CW",op,args)
    send("CW","END",[])
    return host.result()


def replay(p,row):
    try:
        host = Session(p,row["id"],row["origin"],row["seed"])
        for e in row["commands"]:
            host.submit(e["id"],e["version"],e["actor"],e["action"],e["args"])
        check(_same(row,host.result()),"GUARD_REPLAY")
        return row["hash"]
    except (KeyError,TypeError,IndexError,AttributeError,RecursionError) as exc:
        raise ValueError("GUARD_SCHEMA") from exc


# origin, initial stream seed, optional target, owner choices
CASES = {
    "held":("pin",32,"u",{}),
    "captured":("pin",32,"u",dict(claim=-1)),
    "contact":("pin",1,"u",dict(orders=[("MOVE",["g1","w"])])),
    "bound":("pin",5,"u",{}),
    "escape":("pin",1,"",dict(retreat="w")),
    "excluded":("pin",1,"u",dict(retreat="x")),
    "withdrawn":("pin",0,"u",dict(route=["w"])),
    "remaining":("shared",32,"u",dict(claim=-1)),
    "replace":("shared",1,"",dict(orders=[("MOVE",["g1","u"]),("POST",["g1","p"])])),
    "relief":("shared",1,"",dict(orders=[("POST",["g2","p"])])),
    "release":("partial",1,"n1",dict(route=["x","w"])),
    "post":("partial",1,"n1",dict(orders=[("POST",["g1","p"])])),
    "column":("column",30,"n2",{}),
    "last":("column",30,"n2",dict(claim=-1,reverse=True)),
    "refuse":("column",1,"n2",{}),
    "short":("column",1,"n2",dict(route=["n1"])),
    "full":("column",1,"n2",dict(route=["n1","u"])),
    "debt":("column",2,"n2",dict(orders=[("MOVE",["g1","n1"])])),
    "separate":("separate",1,"x",dict(claim=-1)),
    "vacant":("vacate",1,"",{}),
    "reoccupy":("vacate",1,"",dict(orders=[("MOVE",["g1","n1"])])),
    "return":("march",1,"",dict(orders=[("MOVE",["g1","u"]),("RETURN",["g1"])])),
    "reform":("reserves",1,"",dict(orders=[("MOVE",["g1","x"]),("RETURN",["g1"])])),
    "positive":("react",1,"x",{}),
    "quiet":("remain",0,"",{}),
}


def sample(p,key):
    check(type(key) is str and key in CASES,"GUARD_SAMPLE")
    return Session(p,key,*CASES[key][:2])


def run(p,key):
    host = sample(p,key)
    return play(host,CASES[key][2],**CASES[key][3])
