"""One writer for repeated line movement, compulsory assaults and recovery."""
from copy import deepcopy
from threading import RLock

import after_u
import battle_v
import board
from custody import check,digest
import fixtures_v as fixtures
import game_r
import game_u
import move_v
import phase
from source_v import PARENT,PROFILE
from window_k import _same


def _inherit(p):
    row, = [x for x in p.u_review["episodes"] if x["id"]=="pressure"]
    host = game_u.sample(p,"pressure")
    for e in row["commands"][:9]:
        host.submit(e["id"],e["version"],e["actor"],e["action"],e["args"])
    prefix = row["commands"][8]
    check(prefix["hash"]==host.tip and prefix["state"]==digest(host._state)
          and host._cursor.node=="III.G.1" and host._cursor.cycle==3,"V_PREFIX")
    return host._state,host.tip,host._cursor


def _legal(s,report,side):
    forced = report["mandatory"]
    check(len(forced)<=1,"UNRESOLVED_MULTIPLE_DUTY")
    if not forced:
        yield []
    for h in forced or report["optional"]:
        if all(s["units"][edge[1 if side=="AX" else 0]]["at"]==h for edge in s["engaged"]):
            yield [h]


class Session(game_r.Session):
    _advance = game_u.Session._advance

    def __init__(self,p,ident):
        check(type(ident) is str and ident in fixtures.INPUTS,"V_SAMPLE")
        origin,seed,policy,*_ = fixtures.INPUTS[ident]
        self._p,self._lock,self._rules = p,RLock(),p.dp.movement
        self._camp = {"state":{"layout":fixtures.layout(p)}}
        if origin=="pressure":
            state,prefix,self._cursor = _inherit(p)
            check(seed==18,"V_STREAM")
        else:
            state,prefix = fixtures.synthetic(p,origin)
            self._cursor = phase.Cursor(1,"III.G.1",os=1,holder="AX",first="AX",active="AX",
                                        cycle=1,organized=7)
        self._state = fixtures.initialize(state)
        self._base = dict(id=ident,profile=PROFILE,parent=PARENT,origin=origin,seed=seed,
                          policy=policy,initial=digest(self._state),prefix=prefix,graph=p.dp.graph.hash)
        self._events,self._ids,self._tip = [],set(),digest(self._base)
        self._window,self._trace,self._menu = "MOVE",(),{}

    def _options(self,actor):
        check(type(actor) is str and actor in board.SIDES,"ACTOR")
        c,w,s,q,r = self._cursor,self._window,self._state,self._camp,self._rules
        if w=="CLAIM":
            if actor not in s["rounds"][-1]["claims"]:
                for args in self._menu[actor]:
                    yield "CLAIM",args
        elif actor==c.active:
            if w=="MOVE":
                try:
                    status = move_v.report(s,q,r,actor)
                    if next(_legal(s,status,actor),None) is not None:
                        yield "STOP",[]
                except ValueError as exc:
                    if not str(exc).startswith("UNRESOLVED_"):
                        raise
                for args in move_v.options(s,q,r,actor):
                    yield "MOVE",args
            elif w=="DECLARE":
                for args in _legal(s,s["rounds"][-1]["report"],actor):
                    yield "DECLARE",args
            elif w=="REPEAT":
                if sum(turn['side']==actor for turn in s['rounds'])<4 and s["eligible"]:
                    yield "AGAIN",[]
                yield "FINISH",[]
            elif w=="CONVOY":
                yield "PASS",[]

    def observe(self,actor):
        with self._lock:
            options = self.candidates(actor)
            s,c = self._state,self._cursor
            own = {k:deepcopy(u) for k,u in s["units"].items() if u["side"]==actor}
            view = dict(version=self.version,phase=c.node,window=self._window,cycle=c.cycle,
                        active=c.active,units=own,candidates=options,
                        eligible=sorted(own.keys()&set(s["eligible"])),
                        engaged=sorted({k for pair in s["engaged"] for k in pair if k in own}),
                        contact=sorted({k for pair in s["contact"] for k in pair if k in own}))
            if self._window=="MOVE" and actor==c.active:
                view["opened"] = list(s["opened"])
            elif self._window=="DECLARE" and actor==c.active:
                view.update(deepcopy(s["rounds"][-1]["report"]))
            elif self._window=="CLAIM":
                fight = s["rounds"][-1]
                role = fight["roles"][actor]
                view.update(target=fight["target"],due=fight["battle"]["due"][role],
                            captured=fight["battle"]["captured"][role])
            return view

    def _apply(self,actor,op,args):
        c,s,q,r = self._cursor,self._state,self._camp,self._rules
        if op=="MOVE":
            self._state = move_v.step(s,q,r,actor,*args)
        elif op=="STOP":
            out = move_v.finish(s,q,r,actor)
            out["rounds"].append(dict(side=actor,cycle=c.cycle,walk=s["walk"],
                                      report=move_v.report(out,q,r,actor),target="",battle=None))
            self._state = out
            self._advance("DONE","ACK","NEXT","ACK","ACK","NEXT","PASS")
            self._window = "DECLARE"
        elif op=="DECLARE":
            self._advance("ACK","NONE")
            if not args:
                self._advance("NONE","ACK")
                self._window = "REPEAT"
                return
            data,self._menu = battle_v.prepare(self._p,s,q,actor,args[0],self._base["seed"])
            self._state = deepcopy(s)
            who = [side for side,role in data["roles"].items() if role in data["battle"]["surrender"]]
            self._state["rounds"][-1].update(data,target=args[0],surrendered=sorted(who))
            self._state["index"] = data["battle"]["index_end"]
            self._window = "CLAIM"
        elif op=="CLAIM":
            out = deepcopy(s)
            claims = out["rounds"][-1]["claims"]
            claims[actor] = args
            if len(claims)==2:
                out = battle_v.settle(out,r,self._base["policy"])
                check(out["units"],"UNRESOLVED_EMPTY_BOARD")
                self._advance("ASSAULT","ACK")
                self._window,self._menu = "REPEAT",{}
            self._state = out
        elif op=="AGAIN":
            self._advance("AGAIN","NEXT")
            self._window = "MOVE"
        elif op=="FINISH":
            self._advance("END")
            self._state = s|dict(opened=[],eligible=[])
            self._window = "CONVOY"
        else:
            check(op=="PASS" and c.node=="III.H","V_CLOCK")
            self._advance("ACK")
            if actor=="CW":
                self._advance("ACK")
            self._advance("NEXT","ACK","ACK","SKIP" if actor in c.engaged else "PASS")
            if actor=="AX":
                self._advance("SWAP","ACK","NEXT")
                keys = sorted(k for k,u in s["units"].items() if u["side"]=="CW" and k not in s["guards"])
                self._state = s|dict(eligible=keys)
                self._window = "MOVE"
            else:
                self._advance("OS2")
                fixtures.check_balance(s)
                self._state = after_u.close(s,r)
                self._window = "DONE"

    def result(self):
        with self._lock:
            check(self._window=="DONE","V_PENDING")
            row = self._base|dict(commands=self._events,state=self._state,
                                  trace=list(self._trace),boundary=self._cursor.node)
            return deepcopy(row)|dict(hash=digest(row))


def replay(p,row):
    try:
        host = Session(p,row["id"])
        for e in row["commands"]:
            host.submit(e["id"],e["version"],e["actor"],e["action"],e["args"])
        check(_same(host.result(),row),"V_REPLAY")
        return row["hash"]
    except (KeyError,AttributeError,TypeError,IndexError,RecursionError) as exc:
        raise ValueError("V_SCHEMA") from exc


def run(p,key):
    h = Session(p,key)
    def send(actor,op,args):
        h.submit("v"+str(h.version),h.version,actor,op,args)

    for side,segments in zip(("AX","CW"),fixtures.INPUTS[key][3:]):
        for i,(moves,goal,choice) in enumerate(segments):
            if i:
                send(side,"AGAIN",[])
            for unit,steps in moves:
                for at in steps:
                    send(side,"MOVE",[unit,at])
            send(side,"STOP",[])
            duty = h._state["rounds"][-1]["report"]["mandatory"]
            send(side,"DECLARE",duty if not goal else [goal])
            if h._window=="CLAIM":
                for who in (("CW","AX") if choice<0 else ("AX","CW")):
                    menu = h.candidates(who)
                    send(who,"CLAIM",menu[choice if choice else len(menu)//2]["args"])
        send(side,"FINISH",[])
        send(side,"PASS",[])
    return h.result()
