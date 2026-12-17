"""Authoritative P2-AB OS2 writer on the sealed AA custody and battle graph."""
from copy import copy,deepcopy

import after_u
import lift_ab
import recovery_ab
from threading import RLock

import barrage_ab
import battle_ab
import battle_z
import board
from custody import check,digest
import escape_z
import game_x
import game_y
import game_z
import maneuver_z
import motion_ab
import move_v
import phase
import posts_w
import routes_x
from scenarios_ab import CASES,HOLDS,opening
import wear_ab
from window_k import _same


class Session(game_z.Session):
    def __init__(self,p,key):
        self._base,self._state,self._camp,a = opening(p,key,wear_ab,recovery_ab)
        self._cursor = phase.Cursor(1,"III.G.1",os=2,holder=a,first=a,active=a,cycle=1,organized=7)
        self._p,self._rules,self._lock = p,p.dp.movement,RLock()
        self._events,self._ids,self._tip = [],set(),digest(self._base)
        self._trace,self._menu,self._window,self._resume = (),{},"MOVE",""
        game_x.totals(self._state)

    def _offers(self,s,actor):
        for args,out in super()._offers(s,actor):
            if args[1]!="FORM" or args[2] not in s["fire_cost"] and args[2] not in s["transport"]:
                yield args,out

    def _response(self,actor,op,args):
        s,q,r = self._state,self._camp,self._rules
        used = s["reacted" if op=="REACT" else "retired"]
        out = maneuver_z.step(s,q,r,actor,op,args,pending=s["responders"],used=used,pinned=s["pinned"])
        motion_ab.moved_target(out,args[0])
        wear_ab.travel(out,s,r,op,[args])
        recovery_ab.travel(out,s,q,r,op,[args])
        if op=="RETREAT":
            self._settle(out,"RETREAT")
        escape_z.admit(out,s,q,r)
        game_z._entry(out,s,actor,[args],op)
        if out["pending"]:
            check(next(self._offers(out,actor),None) is not None,"UNRESOLVED_INTAKE")
        out["reacted" if op=="REACT" else "retired"].append(args[0])
        out["responses"].append([self.version,actor,op,args])
        return out

    def _orders(self,s):
        for plan in super()._orders(s):
            if any(k in s["pinned"] for _,k in plan):
                continue
            if any([at,k] not in plan for k,_,at in s["pledges"]):
                continue
            for h,_ in plan:
                members = {k for k,u in s["units"].items() if u["at"]==h}
                tied = set(s["pinned"])
                if members<=tied:
                    if len(plan)!=1 or members.intersection(s["guards"]) or members.intersection(s["retired"]):
                        break
                elif members<=tied|set(s["retired"]) and members.intersection(s["fire_cost"]):
                    break
            else:
                yield plan

    def _step(self,s,actor,args):
        out = motion_ab.step(s,self._camp,self._rules,actor,args)
        recovery_ab.travel(out,s,self._camp,self._rules,"MOVE",[[args[0],[args[1]]]])
        game_z._entry(out,s,actor,[[args[0],[args[1]]]],"MOVE")
        if out["pending"]:
            check(next(self._offers(out,actor),None) is not None,"UNRESOLVED_INTAKE")
        return out

    def _settle(self,s,phase):
        wear_ab.settle(s,self._base["seed"],phase)
        recovery_ab.settle(s)
        lift_ab.reconcile(s,self._rules,phase)

    def _options(self,actor):
        draft = copy(self)
        draft._state = lift_ab.project(self._state)
        yield from draft._choices(actor)

    def _choices(self,actor):
        check(type(actor) is str and actor in board.SIDES,"ACTOR")
        s,q,r,c = self._state,self._camp,self._rules,self._cursor
        if self._window=="TOW":
            if actor==c.active:
                yield "END_TOW",[]
                for args in recovery_ab.options(s,q,r,actor):
                    yield "TOW",args
            return
        if self._window=="BARRAGE":
            for args in barrage_ab.options(s,q,r,actor):
                yield "BARRAGE",args
            return
        if self._window=="MOVE":
            if actor==c.active:
                try:
                    move_v.finish(s,q,r,actor)
                    yield "STOP",[]
                except ValueError as exc:
                    if not str(exc).startswith("UNRESOLVED_"):
                        raise
                for args in motion_ab.candidates(s,q,r,actor):
                    try:
                        self._step(s,actor,args)
                    except ValueError:
                        continue
                    yield "MOVE",args
            return
        if self._window in ("REACT","WITHDRAW"):
            if actor==c.active:
                return
            reacting = self._window=="REACT"
            if reacting:
                yield "RESUME",[]
            else:
                try:
                    draft = s|dict(report=motion_ab.report(s,q,r,c.active))
                    if next(self._orders(draft),None) is not None:
                        yield "STAY",[]
                except ValueError as exc:
                    if not str(exc).startswith("UNRESOLVED_"):
                        raise
            op = "REACT" if reacting else "RETREAT"
            used = s["reacted" if reacting else "retired"]
            for args in maneuver_z.options(s,q,r,actor,op,pending=s["responders"],used=used,pinned=s["pinned"]):
                if not wear_ab.available(s,args[0]):
                    continue
                if not reacting and args[0] not in s["segments"][-1]["withdraw_pool"]:
                    continue
                try:
                    self._response(actor,op,args)
                except ValueError as exc:
                    if str(exc).startswith("UNRESOLVED_"):
                        continue
                    raise
                yield op,args
            return
        if self._window=="ROUTE":
            if actor!=c.active:
                t = s["rounds"][-1]
                for path in routes_x.options(s,q,r,c.active,t["attacker"],t["target"],
                                              t["battle"]["result"]["retreat"],("E","N")):
                    if any(steps and not wear_ab.available(s,k) for k,steps in path):
                        continue
                    if battle_ab.possible(self._p,s,path):
                        yield "ROUTE",path
            return
        yield from super()._options(actor)

    def observe(self,actor):
        with self._lock:
            v = super().observe(actor)
            s = self._state
            v["mobility"] = {k:dict(ready=x["ready"],bp=x["bp"]) for k,x in s["wear"]["stocks"].items()
                             if k in v["units"]}
            if self._window=="BARRAGE":
                v["submitted"] = actor in s["barrage_orders"]
                v["support"] = {k:card.copy() for k,card in s["support"].items() if card["side"]==actor}
            v["transport"] = {k:item.copy() for k,item in s["transport"].items() if k in v["units"]}
            if self._window=="TOW" and actor==self._cursor.active:
                v["markers"] = [[i,m.copy()] for i,m in enumerate(s["recovery"]["markers"])
                                if m["owner"]==actor]
                v["facilities"] = s["recovery"]["facilities"][actor].copy()
            v["pinned"] = [k for k in s["pinned"] if k in v["units"]]
            return v

    def _handoff(self,s,c):
        self._advance("ACK")
        if c.active=="CW":
            self._advance("ACK")
        self._advance("NEXT")
        check(self._cursor.node=="III.K.1","AB_TOW_PHASE")
        self._window = "TOW"

    def _apply(self,actor,op,args):
        self._state = lift_ab.project(self._state)
        self._projected(actor,op,args)
        if self._window!="DONE":
            lift_ab.restore(self._state)

    def _projected(self,actor,op,args):
        before,q,r,c = self._state,self._camp,self._rules,self._cursor
        check(self.version<180,"AB_LIMIT")
        if op=="TOW":
            recovery_ab.step(before,q,r,actor,args)
            return
        if op=="END_TOW":
            recovery_ab.finish(before,actor)
            self._advance("ACK","ACK","SKIP" if actor in c.engaged else "PASS")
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
            return
        if op=="ROUTE":
            self._menu = battle_ab.route(self._p,before,args)
            self._window = "CLAIM"
            return
        if op not in ("MOVE","STOP","BARRAGE","STAY","FIGHT","CLAIM"):
            super()._apply(actor,op,args)
            s = self._state
            if self._window=="REPEAT":
                s["pinned"] = []
            if op in ("FINISH","AGAIN"):
                s.update(pledges=[],lapsed=[],fire_cost={},pinned=[])
            if op=="ESCORT":
                recovery_ab.travel(s,before,q,r,op,[[k,[args[2]]] for k in sorted(args[1])])
            return
        s = self._state = deepcopy(before)
        seed = self._base["seed"]
        if op=="MOVE":
            s = self._state = self._step(before,actor,args)
            if s["responders"]:
                self._advance("CONTACT")
                self._window = "REACT"
            self._resume_or_wait(self._window)
        elif op=="STOP":
            s = self._state = move_v.finish(s,q,r,actor)
            self._advance("DONE")
            self._settle(s,"III.G.2")
            s["segments"].append(dict(side=actor,cycle=c.cycle,walk=before["walk"],
                                     start=len(s["rounds"]),plan=[],paid={},resolved=[],vacancies=[],
                                     eligible=s["eligible"].copy()))
            self._advance("ACK","NEXT","ACK")
            self._window = "BARRAGE"
        elif op=="BARRAGE":
            s = self._state = barrage_ab.step(before,q,r,actor,args,seed)
            if not s["barrage_orders"]:
                self._advance("ACK","NEXT")
                battle_ab.barrage_cost(s,self._p,c.active)
                lift_ab.reconcile(s,r,"BARRAGE")
                grid,seg = move_v._position(s,q,r,c.active)
                s["adjacent_start"] = sorted(u.key for u in seg.units if u.side!=c.active and
                    any(v.side==c.active and grid.adjacent(u.at,v.at) for v in seg.units))
                s["segments"][-1]["withdraw_pool"] = sorted(u.key for u in seg.units if u.side!=c.active)
                self._window = "WITHDRAW"
        elif op=="STAY":
            s["report"] = motion_ab.report(s,q,r,c.active)
            s["opened"] = sorted(set(s["vacated"])-{u["at"] for u in s["units"].values()})
            s["segments"][-1].update(report=s["report"],retired=s["retired"].copy(),
                                     vacated=s["opened"].copy(),pledges=s["pledges"],lapsed=s["lapsed"],
                                     pinned=s["pinned"])
            self._advance("RETREAT" if s["retired"] else "PASS")
            self._window = "DECLARE"
        elif op=="FIGHT":
            self._menu = battle_ab.roll(self._p,s,q,actor,seed)
            result = s["rounds"][-1]["battle"]["result"]
            self._window = "ROUTE" if result and result["retreat"] else "CLAIM"
        else:
            turn = s["rounds"][-1]
            turn["claims"][actor] = args
            if len(turn["claims"])==2:
                s = self._state = game_z.settle(s,q,r,before)
                motion_ab.check_retreat(s,before,q,r,turn["route"])
                wear_ab.travel(s,before,r,"ROUTE",turn["route"])
                recovery_ab.travel(s,before,q,r,"ROUTE",turn["route"])
                self._settle(s,"ROUTE")
                self._menu = {}
                self._resume_or_wait("REPEAT" if len(s["resolved"])==len(s["plan"]) else "FIGHT")
        if self._window=="REPEAT":
            self._state["pinned"] = []
        game_x.totals(self._state)


def replay(p,row):
    try:
        h = Session(p,row["id"])
        for e in row["commands"]:
            h.submit(e["id"],e["version"],e["actor"],e["action"],e["args"])
        check(_same(h.result(),row),"AB_REPLAY")
        return row["hash"]
    except (KeyError,AttributeError,IndexError,TypeError,StopIteration,RecursionError) as exc:
        raise ValueError("AB_SCHEMA") from exc



def send(h,side,op,args=None):
    return h.submit("ab"+str(h.version),h.version,side,op,args if args is not None else [])



def play(h,*,reverse=False,until="DONE",swap_fire=False):
    key = h._base["id"]
    spec = CASES.get(key) or HOLDS[key]
    route = spec["route"]
    while h._window!=until:
        c,w,s = h._cursor,h._window,h._state
        check(w!="DONE","AB_NO_WINDOW")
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
            elif first and c.cycle==2 and key=="wearLift" and index<3:
                args = ["a",("x","w","s")[index]]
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
            if spec["tow"] and choices:
                args = max(choices,key=lambda x:len(x[1]))
            else:
                op = "END_TOW"
        elif w=="CONVOY":
            op = "PASS"
        send(h,actor,op,args)
    return h.result() if until=="DONE" else h


def run(p,key,**options):
    return play(Session(p,key),**options)
