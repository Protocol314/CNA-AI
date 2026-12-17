"""AC single writer. Keep AB eligibility and costs outside the three extensions."""
from copy import deepcopy
from threading import RLock

import after_u
import board
from custody import check,digest
import duty_ac
import escape_z
import game_ab
import game_x
import game_y
import game_z
import lift_ab
import maneuver_z
import motion_ab
import phase
import posts_w
import recovery_ac
import repair_ac
from scenarios_ac import CASES,opening
import wear_ab
from window_k import _same


class Session(game_ab.Session):
    def __init__(self,p,key):
        self._base,self._state,self._camp,a = opening(p,key,wear_ab,recovery_ac,duty_ac,repair_ac)
        self._cursor = phase.Cursor(1,"III.G.1",os=2,holder=a,first=a,active=a,cycle=1,organized=7)
        self._p,self._rules,self._lock = p,p.dp.movement,RLock()
        self._events,self._ids,self._tip = [],set(),digest(self._base)
        self._trace,self._menu,self._window,self._resume = (),{},"MOVE",""
        game_x.totals(self._state)

    def _response(self,actor,op,args):
        s,q,r = self._state,self._camp,self._rules
        used = s["reacted" if op=="REACT" else "retired"]
        out = maneuver_z.step(s,q,r,actor,op,args,pending=s["responders"],used=used,pinned=s["pinned"])
        motion_ab.moved_target(out,args[0])
        wear_ab.travel(out,s,r,op,[args])
        recovery_ac.travel(out,s,q,r,op,[args])
        if op=="RETREAT":
            self._settle(out,"RETREAT")
        escape_z.admit(out,s,q,r)
        game_z._entry(out,s,actor,[args],op)
        if out["pending"]:
            check(next(self._offers(out,actor),None) is not None,"UNRESOLVED_INTAKE")
        out["reacted" if op=="REACT" else "retired"].append(args[0])
        out["responses"].append([self.version,actor,op,args])
        return out

    def _step(self,s,actor,args):
        out = motion_ab.step(s,self._camp,self._rules,actor,args)
        duty_ac.moved(out,s,self._rules,args[0])
        recovery_ac.travel(out,s,self._camp,self._rules,"MOVE",[[args[0],[args[1]]]])
        game_z._entry(out,s,actor,[[args[0],[args[1]]]],"MOVE")
        if out["pending"]:
            check(next(self._offers(out,actor),None) is not None,"UNRESOLVED_INTAKE")
        return out

    def _settle(self,s,phase):
        wear_ab.settle(s,self._base["seed"],phase)
        recovery_ac.settle(s)
        lift_ab.reconcile(s,self._rules,phase)
        duty_ac.reconcile(s,self._rules)

    def _choices(self,actor):
        check(type(actor) is str and actor in board.SIDES,"ACTOR")
        w = self._window
        if w in ("TOW","REPAIR"):
            if actor==self._cursor.active:
                yield "END_"+w,[]
                module = recovery_ac if w=="TOW" else repair_ac
                for args in module.options(self._state,self._camp,self._rules,actor):
                    yield w,args
            return
        yield from super()._choices(actor)

    def observe(self,actor):
        with self._lock:
            v = super().observe(actor)
            s = self._state
            v["foot"] = {k:n for k,n in s["foot"].items() if k in v["units"]}
            v["released"] = [e.copy() for e in s["released"] if e["side"]==actor]
            rep = s["repair"]
            v["available"] = [e.copy() for e in rep["returns"] if e["side"]==actor]
            if self._window in ("TOW","REPAIR") and actor==self._cursor.active:
                v["markers"] = []
                for i,m in enumerate(s["recovery"]["markers"]):
                    n = m["amount"]-rep["fixed"].get(str(i),0)
                    if n and m["owner"]==actor:
                        v["markers"].append([i,dict(m,amount=n)])
                v["stock"] = deepcopy(rep["stock"][actor])
            return v

    def _projected(self,actor,op,args):
        before,q,r,c = self._state,self._camp,self._rules,self._cursor
        check(self.version<180,"AC_LIMIT")
        if op=="TOW":
            recovery_ac.step(before,q,r,actor,args)
        elif op=="END_TOW":
            recovery_ac.finish(before,actor)
            self._advance("ACK")
            check(self._cursor.node=="III.K.2","AC_REPAIR_PHASE")
            self._window = "REPAIR"
        elif op=="REPAIR":
            repair_ac.step(before,q,r,actor,args,self._base["seed"])
        elif op=="END_REPAIR":
            repair_ac.finish(before,actor)
            self._advance("ACK","SKIP" if actor in c.engaged else "PASS")
            if actor==c.first:
                self._advance("SWAP","ACK","NEXT")
                before["eligible"] = sorted(k for k,u in before["units"].items()
                                            if u["side"]!=actor and k not in before["guards"])
                game_z.reset_front(before)
                self._window = "MOVE"
            else:
                self._advance("OS3")
                self._state = after_u.close(lift_ab.restore(before),r)
                wear_ab.close(self._state)
                self._window = "DONE"
        elif op=="ESCORT":
            game_z.Session._apply(self,actor,op,args)
            recovery_ac.travel(self._state,before,q,r,op,[[k,[args[2]]] for k in sorted(args[1])])
        elif op=="CLAIM":
            s = self._state = deepcopy(before)
            turn = s["rounds"][-1]
            turn["claims"][actor] = args
            if len(turn["claims"])==2:
                s = self._state = game_z.settle(s,q,r,before)
                motion_ab.check_retreat(s,before,q,r,turn["route"])
                wear_ab.travel(s,before,r,"ROUTE",turn["route"])
                recovery_ac.travel(s,before,q,r,"ROUTE",turn["route"])
                self._settle(s,"ROUTE")
                self._menu = {}
                self._resume_or_wait("REPEAT" if len(s["resolved"])==len(s["plan"]) else "FIGHT")
            if self._window=="REPEAT":
                self._state["pinned"] = []
            game_x.totals(self._state)
        else:
            super()._projected(actor,op,args)
            if op=="BARRAGE" and self._window=="WITHDRAW":
                duty_ac.reconcile(self._state,r)
                duty_ac.release(self._state,c.active)


def replay(p,row):
    try:
        h = Session(p,row["id"])
        for e in row["commands"]:
            h.submit(e["id"],e["version"],e["actor"],e["action"],e["args"])
        check(_same(h.result(),row),"AC_REPLAY")
        return row["hash"]
    except (KeyError,AttributeError,IndexError,TypeError,StopIteration,RecursionError) as exc:
        raise ValueError("AC_SCHEMA") from exc



def send(h,side,op,args=None):
    return h.submit("ac"+str(h.version),h.version,side,op,args if args is not None else [])



def play(h,*,reverse=False,until="DONE",swap_fire=False):
    key = h._base["id"]
    spec = CASES[key]
    route = spec["route"]
    while h._window!=until:
        c,w,s = h._cursor,h._window,h._state
        check(w!="DONE","AC_NO_WINDOW")
        a,d = c.active,posts_w.opposite(c.active)
        first = a==c.first
        start = first and c.cycle==1
        actor,op,args = a,w,[]
        if w=="MOVE":
            index = sum(len(path)-1 for path in s["walk"].values())
            if start and index<len(spec["moves"]):
                args = list(spec["moves"][index])
            elif not first and key=="footMove" and not index:
                args = ["b","e2"]
            elif first and c.cycle==2 and key=="footReact" and not index:
                args = ["a","e1"]
            elif first and c.cycle==2 and spec["parent_ab"]=="wearLift" and index<3:
                args = ["a",("x","w","s")[index]]
            elif first and c.cycle==3 and key in ("footLimit","footAcross") and index<(1 if key=="footAcross" else 2):
                args = ["a",("w","x")[index]]
            elif first and c.cycle==4 and key=="footAcross" and not index:
                args = ["a","x"]
            elif key=="captureField" and not index and (not first or c.cycle==2):
                args = ["a","w"] if first else ["b","n1"]
            elif not first and key=="handoff" and not index:
                args = ["c","e1"]
            elif first and key=="cycles" and c.cycle>1 and not index:
                args = ["a","e"+str(c.cycle-1)]
            else:
                op = "STOP"
        elif w=="BARRAGE":
            actor = next(x for x in ((d,a) if swap_fire else (a,d)) if x not in s["barrage_orders"])
            if start:
                args = [[src,k,spec["points"]] for src,k in spec["fire"] if s["support"][src]["side"]==actor]
        elif w in ("REACT","WITHDRAW"):
            actor = d
            reacting = w=="REACT"
            seq = spec["react" if reacting else "retire"] if start else ()
            if first and c.cycle==2 and key=="cycles" and reacting:
                seq = (("b","E"),)
            index = len(s["reacted" if reacting else "retired"])
            if key=="continue" and reacting and s["reacted"]:
                seq = ()
            elif key=="continue" and reacting:
                index = sum(e[2]=="REACT" for e in s["responses"])
            if index<len(seq):
                k,*path = seq[index]
                op,args = ("REACT" if reacting else "RETREAT"),[k,path]
            else:
                op = "RESUME" if reacting else "STAY"
        elif w=="DECLARE":
            choices = [v["args"] for v in h.candidates(a)]
            if start and route in ("lineIn","guardIn","allIn"):
                args = next(x for x in choices if x and x[0]==["x","a"])
            elif (start and spec["attack"]) or (first and c.cycle==2 and key in ("follow","chain","chainCW")):
                args = next(x for x in choices if x)
            else:
                args = choices[0]
        elif w=="LOCK":
            actor = d
        elif w=="ROUTE":
            if start and route in ("pinOut","motorOut"):
                actor = d
                unit = "b" if route=="pinOut" else "c"
                args = next(o["args"] for o in h.candidates(d) if dict(o["args"])[unit])
            else:
                actor,args = d,game_y._path(h,d,route if start else "stand")
        elif w=="CLAIM":
            t = s["rounds"][-1]
            actor = next(x for x in ((d,a) if reverse else (a,d)) if x not in t["claims"])
            args = h.candidates(actor)[0]["args"]
        elif w=="TRANSFER":
            actor = s["pending"][0]["owner"]
            args = h.candidates(actor)[0]["args"]
        elif w=="REPEAT":
            op = "AGAIN" if c.cycle<spec["repeat" if first else "reply"] else "FINISH"
        elif w=="TOW":
            choices = [o["args"] for o in h.candidates(actor) if o["action"]=="TOW"]
            if spec["partial"] and first and not s["recovery"]["tows"]:
                args = next(o for o in choices if o[1]==spec["partial"])
            elif spec["tow"] and choices:
                args = max(choices,key=lambda x:len(x[2]))
            else:
                op = "END_TOW"
        elif w=="REPAIR":
            choices = [o["args"] for o in h.candidates(actor) if o["action"]=="REPAIR"
                       and o["args"][2]==spec["fix"] and (not spec["limit"] or o["args"][3]==spec["limit"])]
            if choices:
                args = max(choices,key=lambda x:x[3])
            else:
                op = "END_REPAIR"
        elif w=="CONVOY":
            op = "PASS"
        send(h,actor,op,args)
    return h.result() if until=="DONE" else h


def run(p,key,**options):
    return play(Session(p,key),**options)
