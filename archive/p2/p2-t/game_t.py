"""Continue a sealed S receipt through one convoy and the next assault window."""
from collections import Counter
from copy import deepcopy
from threading import RLock

import battle_t
import board
from custody import check,digest
import escort_t
import escape_o
import game_r
import intake_t
import roster_r
from source_t import PARENT,PROFILE
from window_k import _same


EPISODES = "899535302553c509329ce6e2263c4588719b9b29eb5575c7303d4edaf5ff39fc"


def _balance(s,q,donors):
    losses = list(s["losses"].items())+list(s.get("fresh",{}).items())
    issued = {k:u["toe"] for k,u in q["state"]["units"].items()}
    accounts = Counter(issued)
    owners = donors|{k:g["donor"] for k,g in s["guards"].items()}
    for k,u in s["units"].items():
        accounts[owners.get(k,k)] -= u["toe"]
    for k,(n,c) in losses:
        check(0<=c<=n and n>0,"DEBIT")
        accounts[owners.get(k,k)] -= n
    check(not any(accounts.values()),"DONOR_TOTAL")
    initial = sum(g["initial"] for g in s["groups"].values())
    held = sum(g["held"] for g in s["groups"].values())
    active = sum(l["active"] for l in s["lots"])
    waiting = sum(l["waiting"] for l in s["lots"])
    taken = sum(c for _,(_,c) in losses)
    incoming = sum(c for _,c in s.get("fresh",{}).values())
    check(initial==sum(g["initial"] for g in q["state"]["groups"].values())+taken
          and held+active+waiting==initial,"CAPTIVE_TOTAL")
    check(incoming==sum(g["initial"] for k,g in s["groups"].items() if k.startswith("again"))
          and not intake_t.pending(s),"REPEAT_TOTAL")
    return dict(initial=initial,held=held,active=active,waiting=waiting,lost=sum(n for _,(n,_) in losses),
                captured=taken,new_captives=incoming,guards=len(s["guards"]),
                assigned=sum(d["assigned"] for d in s["guards"].values()),
                live=sum(u["toe"] for u in s["units"].values()))


class Session(game_r.Session):
    """Inherit the R locked, copy-on-submit journal. No direct S state input."""
    def __init__(self,p,ident,origin):
        check(board.token(ident) and board.token(origin) and
              digest(p.previous["episodes"])==EPISODES,"CONVOY_ORIGIN")
        row, = [r for r in p.previous["episodes"] if r["id"]==origin]
        self._p,self._rules,self._lock = p,p.dp.movement,RLock()
        self._camp = deepcopy(roster_r.source(p,row["origin"]))
        self._state = deepcopy(row["state"])
        self._grid = escape_o._grid(self._camp["state"]["layout"])
        self._seed = row["seed"]
        self._base = dict(id=ident,profile=PROFILE,parent=PARENT,origin=origin,
                          receipt=row["hash"],initial=digest(self._state))
        self._tip = digest(self._base)
        self._ids,self._events = set(),[]
        self._window,self._target,self._battle = "TRANSIT","",None
        self._claims,self._menu,self._retired = {},{},[]
        owners = list(self._state.get("intake",{}))
        check(len(owners)<=1,"CONVOY_BATCH")
        self._actor = owners[0] if owners else "CW"
        self._donors = {k:d["donor"] for k,d in self._camp["state"]["detail"].items()}

    def _offers(self,actor):
        return intake_t.offers(self._state,self._camp,self._rules,self._target,actor)

    def _options(self,actor):
        check(type(actor) is str and actor in board.SIDES,"ACTOR")
        s,q,rules = self._state,self._camp,self._rules
        if self._window=="TRANSIT" and actor==self._actor:
            yield "PASS",[]
            counts = Counter(e["action"] for e in self._events)
            for action,args in escort_t.options(s,q,rules,actor):
                if counts[action] < (1 if action=="RELIEVE" else 4):
                    yield action,args
        elif self._window=="WITHDRAW" and actor=="CW":
            yield "STAY",[]
            for args,_ in battle_t.withdrawals(s,q,rules):
                yield "RETIRE",args
        elif self._window=="DECLARE" and actor=="AX":
            yield "DECLARE",[]
            for h in battle_t.targets(s,q,rules):
                yield "DECLARE",[h]
        elif self._window=="ROUTE" and actor=="CW":
            for plan in battle_t.plans(s,q,rules,self._target,self._battle):
                yield "ROUTE",plan
        elif self._window=="CLAIM" and actor not in self._claims:
            for claim in self._menu[actor]:
                yield "CLAIM",claim
        elif self._window=="TRANSFER":
            for args,_ in self._offers(actor):
                yield "TRANSFER",args
        elif self._window=="CLOSE" and actor=="CW":
            yield "END",[]

    def observe(self,actor):
        with self._lock:
            actions = sorted({a for a,_ in self._options(actor)})
            s = self._state
            units = {k:u for k,u in s["units"].items() if u["side"]==actor}
            groups = {k:g for k,g in s["groups"].items() if (k in ("newAX","againAX"))==(actor=="AX")}
            occupied = {g["at"] for g in groups.values() if g["held"]}
            view = dict(window=self._window,version=self.version,actions=actions,units=units,groups=groups,
                        guards={k:d for k,d in s["guards"].items() if k in units},
                        sites={h:v for h,v in s["sites"].items() if h in occupied})
            if self._window in ("CLAIM","ROUTE") and actor=="CW":
                view["invoice_ids"] = {k:v for k,v in battle_t.ALIAS.items() if k in units}
            if self._window=="ROUTE" and actor=="CW":
                view.update(target=self._target,required=self._battle["result"]["retreat"])
            if self._window=="CLAIM":
                view.update(target=self._target,due=self._battle["due"][actor],
                            captured=self._battle["captured"][actor])
            return deepcopy(view)

    def _apply(self,actor,op,args):
        s,q,rules = self._state,self._camp,self._rules
        if op in ("ESCORT","RELIEVE"):
            self._state = escort_t.step(s,q,rules,actor,op,args)
        elif op=="PASS":
            self._window = "WITHDRAW"
        elif op in ("RETIRE","STAY"):
            if op=="RETIRE":
                self._retired = args[0]
                self._state = next(out for a,out in battle_t.withdrawals(s,q,rules) if _same(a,args))
            self._donors = self._donors|{k:d["donor"] for k,d in s["guards"].items()}
            self._window = "DECLARE"
        elif op=="DECLARE":
            if not args:
                self._window = "CLOSE"
                return
            self._target, = args
            self._battle,self._menu = battle_t.roll(self._p,s,self._seed,self._target,self._retired)
            self._state = s|dict(index=self._battle["index_end"])
            self._window = "ROUTE" if (self._battle["result"] or {}).get("retreat") else "CLAIM"
        elif op=="ROUTE":
            self._battle,self._menu = battle_t.route(self._p,s,self._target,self._battle,args)
            self._window = "CLAIM"
        elif op=="CLAIM":
            self._claims = self._claims|{actor:args}
            if len(self._claims)==2:
                self._state = battle_t.post(s,q,rules,self._target,self._battle,self._claims)
                self._window = "TRANSFER" if intake_t.pending(self._state) else "CLOSE"
        elif op=="TRANSFER":
            self._state = next(out for a,out in self._offers(actor) if _same(a,args))
            if not intake_t.pending(self._state):
                self._window = "CLOSE"
        else:
            check(op=="END","CLOSE")
            _balance(s,q,self._donors)
            self._window = "DONE"

    def result(self):
        with self._lock:
            check(self._window=="DONE","CONVOY_PENDING")
            row = self._base|dict(commands=self._events,state=self._state,target=self._target,
                                  battle=self._battle,claims=self._claims,retired=self._retired,
                                  totals=_balance(self._state,self._camp,self._donors))
            return deepcopy(row)|dict(hash=digest(row))


def play(host,target="",*,orders=(),retire=None,route=0,claim=0,receive=0,reverse=False):
    def send(actor,action,args):
        host.submit("t"+str(host.version),host.version,actor,action,args)
    for op,args in orders:
        send(host._actor,op,args)
    send(host._actor,"PASS",[])
    send("CW","RETIRE" if retire else "STAY",retire or [])
    send("AX","DECLARE",[target] if target else [])
    if host._window=="ROUTE":
        args = host.candidates("CW")[route]["args"] if type(route) is int else route
        send("CW","ROUTE",args)
    if target:
        for side in (("CW","AX") if reverse else ("AX","CW")):
            send(side,"CLAIM",host.candidates(side)[claim if side=="CW" else 0]["args"])
        for actor in ("AX","CW"):
            if host._window=="TRANSFER" and (choices:=host.candidates(actor)):
                send(actor,"TRANSFER",choices[receive]["args"])
    send("CW","END",[])
    return host.result()


def replay(p,row):
    try:
        host = Session(p,row["id"],row["origin"])
        for e in row["commands"]:
            host.submit(e["id"],e["version"],e["actor"],e["action"],e["args"])
        check(_same(row,host.result()),"CONVOY_REPLAY")
        return row["hash"]
    except (KeyError,AttributeError,TypeError,IndexError,RecursionError) as exc:
        raise ValueError("CONVOY_SCHEMA") from exc


# Each tuple binds S receipt, optional target, and owner choices.
CASES = {
    "none":("quiet","",{}),
    "engaged":("mixed","x",{}),
    "contact":("arrival","x",{}),
    "automatic":("branch","n2",dict(retire=[["g1"],"n2"],route=-1)),
    "hold":("branch","n2",dict(retire=[["g1"],"n2"])),
    "short":("branch","n2",dict(retire=[["g1"],"n2"],route=1)),
    "exposed":("line","e1",dict(retire=[["b"],"e1"])),
    "escortStand":("line","e1",dict(retire=[["b"],"e1"],orders=[("ESCORT",["newAX",["dAX"],"n2"])])),
    "shared":("share","x",dict(orders=[("ESCORT",["newCW",["g3"],"w"]),
                                     ("RELIEVE",["newCW","g3","g1"])])),
    "vacate":("share","x",dict(orders=[("ESCORT",["newCW",["g3","g4","g5"],"s"])])),
    "relief":("two","x",dict(orders=[("RELIEVE",["newAX","dAX","r"]),
                                   ("ESCORT",["newAX",["hAX"],"n2"])])),
    "march":("two","",dict(orders=[("ESCORT",["newAX",["dAX"],h]) for h in ("e1","e2","E","e2")])),
    "join":("column","n2",{}),
    "second":("column","n2",dict(receive=-1,reverse=True)),
    "fresh":("partial","n1",{}),
    "sentryLost":("mixedTransfer","x",{}),
    "saved":("mixedTransfer","x",dict(orders=[("ESCORT",["newCW",["g1"],"w"])],
                                           retire=[["b","c"],"x"],route=-1)),
    "split":("mixedTransfer","x",dict(orders=[("ESCORT",["newCW",["g1"],"w"])],
                                       retire=[["b","c"],"x"],route=1)),
    "twoStay":("mixedTransfer","x",dict(orders=[("ESCORT",["newCW",["g1"],"w"])],
                                         retire=[["b","c"],"x"])),
    "replacement":("mixedPost","x",dict(orders=[("RELIEVE",["newCW","g1","b"])],claim=-1)),
    "detached":("mixedPost","x",dict(orders=[("RELIEVE",["newCW","g1","b"])],claim=0)),
    "capture":("standing","n2",dict(claim=-1)),
    "reduced":("mixedBulk","u",dict(claim=-1)),
    "exited":("lost","x",{}),
    "continuation":("two","u",dict(route=-1)),
    "mixed":("line","x",dict(retire=[["c"],"x"])),
    "retired":("mixedPost","e1",dict(retire=[["b","g1"],"e1"])),
    "field":("many","u",dict(orders=[("ESCORT",["newAX",["dAX"],"e1"])])),
}


def sample(p,key):
    check(type(key) is str and key in CASES,"CONVOY_SAMPLE")
    return Session(p,key,CASES[key][0])


def run(p,key):
    return play(sample(p,key),CASES[key][1],**CASES[key][2])
