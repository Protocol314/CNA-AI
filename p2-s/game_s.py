"""P2-S, one versioned assault and transfer on an authenticated camp fork."""
from copy import deepcopy

import battle_s
import board
from custody import check,digest
import game_r
import roster_r
import roster_s
from source_s import PARENT,PROFILE
import transfer_s
from window_k import _same


class Session(game_r.Session):
    def __init__(self,p,ident,origin,seed):
        super().__init__(p,ident,origin,seed)
        self._base.update(parent=PARENT,profile=PROFILE)
        self._tip = digest(self._base)

    def _declare(self,withdrew):
        self._report = roster_s.report(self._state,self._camp,self._rules,withdrew)
        self._window = "DECLARE"

    def _offers(self,actor):
        return transfer_s.offers(self._state,self._camp,self._rules,self._target,actor)

    def _options(self,actor):
        check(type(actor) is str and actor in board.SIDES,"ACTOR")
        if self._window=="ROUTE":
            if actor=="CW":
                for plan in roster_s.routes(self._state,self._camp,self._rules,self._target,self._battle):
                    yield "ROUTE",plan
        elif self._window=="TRANSFER":
            for args,_ in self._offers(actor):
                yield "TRANSFER",args
        elif self._window=="REDEPLOY" and "intake" in self._state:
            if actor=="CW":
                yield "END",[]
        else:
            yield from super()._options(actor)

    def observe(self,actor):
        with self._lock:
            view = super().observe(actor)
            # The actor needs eligible hexes, never the identities of arrivals.
            view.pop("arrivals",None)
            s = self._state
            if "intake" in s:
                groups = {k:g for k,g in s["groups"].items() if (k=="newAX")== (actor=="AX")}
                held = {g["at"] for g in groups.values() if g["held"]}
                view.update(groups=groups,guards={k:d for k,d in s["guards"].items() if k in view["units"]},
                            sites={k:v for k,v in s["sites"].items() if k in held})
            if self._window=="TRANSFER" and view["actions"]:
                view["incoming"] = sum(transfer_s._batch(s,actor).values())
            return deepcopy(view)

    def _apply(self,actor,op,args):
        s = self._state
        if op=="DECLARE" and args:
            self._target, = args
            retired = tuple(self._report["arrivals"].get(self._target,()))
            self._battle,self._menu = battle_s.roll(self._p,self._base["seed"],s["index"],
                                                   s["units"],self._target,retired)
            self._state = s|dict(index=self._battle["index_end"])
            self._window = "ROUTE" if (self._battle["result"] or {}).get("retreat") else "CLAIM"
        elif op=="ROUTE":
            self._battle,self._menu = battle_s.route(self._p,s["units"],self._target,self._battle,dict(args))
            self._window = "CLAIM"
        elif op=="CLAIM":
            self._claims = self._claims|{actor:args}
            if len(self._claims)==2:
                self._state = roster_s.post(s,self._camp,self._rules,self._target,self._battle,self._claims)
                self._window = "TRANSFER" if transfer_s.pending(self._state) else "REDEPLOY"
        elif op=="TRANSFER":
            self._state = next(after for order,after in self._offers(actor) if _same(order,args))
            if not transfer_s.pending(self._state):
                self._window = "REDEPLOY"
        else:
            super()._apply(actor,op,args)

    def result(self):
        with self._lock:
            check(self._window=="DONE","COMBAT_PENDING")
            row = self._base|dict(commands=self._events,state=self._state,report=self._report,
                                  target=self._target,battle=self._battle,claims=self._claims,
                                  totals=transfer_s.totals(self._state,self._camp))
            return deepcopy(row)|dict(hash=digest(row))


def play(host,target="",*,retreat="",paths=None,claim=0,orders=(),reverse=False,receive=0):
    def send(actor,action,args):
        host.submit("s"+str(host.version),host.version,actor,action,args)
    if host._window=="WITHDRAW":
        send("CW","RETREAT" if retreat else "STAY",["g1",[retreat]] if retreat else [])
    send("AX","DECLARE",[target] if target else [])
    if host._window=="ROUTE":
        keys = sorted(k for k,u in host._state["units"].items() if u["at"]==target)
        paths = paths if paths is not None else {k:[] for k in keys}
        send("CW","ROUTE",[[k,paths[k]] for k in sorted(paths)])
    else:
        check(paths is None,"NO_RETREAT")
    if target:
        for side in (("CW","AX") if reverse else ("AX","CW")):
            choices = host.candidates(side)
            send(side,"CLAIM",choices[claim if side=="CW" else 0]["args"])
    for side in ("AX","CW"):
        if host._window=="TRANSFER" and (choices:=host.candidates(side)):
            if type(receive) is str:
                args = next(x["args"] for x in choices if x["args"][1]==receive)
            else:
                args = choices[receive]["args"]
            send(side,"TRANSFER",args)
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


CASES = {
    "mixed":("pin",18,"x",dict(retreat="x")),
    "arrival":("pin",18,"x",dict(retreat="x",claim=-1,reverse=True)),
    "mixedSplit":("pin",9,"x",dict(retreat="x",paths={"b":[],"g1":["w"]})),
    "mixedPost":("pin",3,"x",dict(retreat="x")),
    "mixedEscape":("pin",3,"x",dict(retreat="x",receive="ESCAPE")),
    "mixedBulk":("pin",49,"x",dict(retreat="x",receive="FORM")),
    "mixedTransfer":("pin",145,"x",dict(retreat="x",paths={"b":["w"],"g1":[]})),
    "other":("pin",1,"u",dict(retreat="x")),
    "line":("pin",32,"u",{}),
    "captured":("pin",32,"u",dict(claim=-1)),
    "two":("pin",241,"u",dict(claim=-1)),
    "lost":("pin",32,"u",dict(claim=-1,receive="ESCAPE")),
    "leaving":("shared",1,"u",dict(paths={"c":[],"g2":[],"g3":["w"],"g4":["w"],"g5":[]})),
    "remaining":("shared",32,"u",dict(claim=-1)),
    "many":("shared",241,"u",dict(claim=-1)),
    "partial":("partial",1,"n1",dict(paths={"g2":["x","w"],"g3":["u","w"],"g4":[]})),
    "separate":("partial",2,"n1",dict(paths={"g2":["x"],"g3":["u"],"g4":[]})),
    "branch":("column",1,"n2",dict(paths={"g1":["n1"],"g2":["n1","x"],"g3":["n1","u"],"g4":[]})),
    "clear":("column",1,"n2",dict(paths={"g1":["n1"],"g2":["n1","x"],"g3":["n1","u"],"g4":["n1"]})),
    "standing":("column",1,"n2",{}),
    "together":("column",1,"n2",dict(paths={k:["n1","u"] for k in ("g1","g2","g3","g4")})),
    "column":("column",30,"n2",{}),
    "changed":("column",114,"n2",dict(paths={"g1":[],"g2":["n1"],"g3":["n1"],"g4":[]})),
    "refusalCapture":("column",114,"n2",{}),
    "share":("separate",3,"x",{}),
    "post":("separate",3,"x",dict(receive="POST")),
    "reform":("reserves",1,"",dict(orders=[("MOVE",["g1","x"]),("RETURN",["g1"])])),
    "quiet":("remain",0,"",{}),
}


def sample(p,key):
    check(type(key) is str and key in CASES,"GUARD_SAMPLE")
    return Session(p,key,*CASES[key][:2])


def run(p,key):
    host = sample(p,key)
    return play(host,CASES[key][2],**CASES[key][3])
