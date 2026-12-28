"""P2-Z. One writer from the first III.G.1 through both sides of OS2."""
from copy import deepcopy
from fractions import Fraction
from threading import RLock

import escape_z
import maneuver_z
import battle_z
import game_y
import board
import convoy_w
from custody import check,digest
import game_x
import move_v
import phase
import points
import posts_w
import roster_r
import routes_x
from scenarios_z import CASES,opening
from window_k import _same


def _entry(s,before,actor,orders,op):
    escape_z.entry(s,before,actor,orders)
    for i,old in enumerate(before["lots"]):
        if old["phase"]=="FREE" and s["lots"][i]["phase"]=="WAIT":
            s["rescues"].append([len(s["segments"]),actor,op,i,old["at"],old["active"]])


def settle(s,q,rules,before):
    turn = s["rounds"][-1]
    units,b = s["units"],turn["battle"]
    attacker,target,side = turn["attacker"],turn["target"],turn["side"]
    losses = {k:(n,c) for rows in turn["claims"].values() for k,n,c in rows}
    for alias,k in turn["aliases"].items():
        u = units[k]
        n,c = losses.get(k,(0,0))
        s["ledger"][k][1] += n
        s["ledger"][k][2] += c
        u["toe"] -= n
        if not u["toe"]:
            del units[k]
            if k in s["guards"]:
                s["fallen"][k] = s["guards"].pop(k)["donor"]
            continue
        role = "AX" if alias=="r" else "CW"
        u.update(spent=str(int(u["spent"])+b["charges"][alias]-b["refunds"][alias]),
                 cohesion=b["paid_levels"][alias]-b["penalty"][role])
        check(u["cohesion"]>rules["collapse"],"UNRESOLVED_COLLAPSE")
        if k not in s["guards"]:
            roster_r._rank(u)
    check(units,"UNRESOLVED_EMPTY_BOARD")
    for label in ("engaged","contact"):
        s[label] = [e for e in s[label] if set(e)<=units.keys()]
    s["eligible"] = sorted(set(s["eligible"])&units.keys())
    if turn["route"]:
        s = routes_x.travel(s,q,rules,turn["route"])
        units = s["units"]
    defenders = [k for k,u in units.items() if u["at"]==target]
    if attacker in units:
        pairs = {(attacker,j) if side=="AX" else (j,attacker) for j in defenders}
        tied = set(map(tuple,s["engaged"]))
        if len(b["surrender"])==2 or (b["result"] and b["result"]["engaged"]):
            tied.update(pairs)
        s["engaged"] = list(map(list,sorted(tied)))
        s["contact"] = list(map(list,sorted((set(map(tuple,s["contact"]))|pairs)-tied)))
        if not defenders:
            u = units[attacker]
            a = points.Account(u["cpa"],u["cohesion"],Fraction(u["spent"]))
            u["cohesion"] = points.recover(a,rules,vacated=True).cohesion
            s["awards"].append([s["segments"][-1]["cycle"],target,attacker,a.cohesion,u["cohesion"]])
    if not defenders:
        s["opened"].append(target)
    s["resolved"].append(target)
    convoy_w.settle(s,q,rules)
    escape_z.admit(s,before,q,rules)
    for h,_ in s["plan"][len(s["resolved"]):]:
        check(sum(u["at"]==h for u in units.values())<=4,"UNRESOLVED_DEFENDERS")
    if turn["route"]:
        _entry(s,before,posts_w.opposite(side),turn["route"],"ROUTE")
    posts_w.register(s,before)
    return s


def _fits_front(s,plan,losses):
    """Keep only claims with room for surviving arrivals at later targets."""
    dead = {k for k,n,_ in losses if n==s["units"][k]["toe"]}
    for h,_ in s["plan"][len(s["resolved"])+1:]:
        occupants = sum(u["at"]==h for u in s["units"].values())
        arriving = sum(bool(path) and path[-1]==h and k not in dead for k,path in plan)
        if arriving and all(k in s["retired"] for k,u in s["units"].items() if u["at"]==h):
            return False
        if occupants+arriving>4:
            return False
    # A declared path alone cannot capture a lot. Forecast only the
    # survivors of this exact owner allocation against pre-existing lots.
    free = {lot["at"] for lot in s["lots"] if lot["phase"]=="FREE"}
    if any(not free.isdisjoint(path) for _,path in plan):
        positions = {k:u.copy() for k,u in s["units"].items() if k not in dead}
        for k,path in plan:
            if k in positions and path:
                positions[k]["at"] = path[-1]
        draft = s|dict(units=positions)
        actor = posts_w.opposite(s["rounds"][-1]["side"])
        try:
            escape_z.entry(draft,s,actor,plan)
        except ValueError as exc:
            if str(exc).startswith("UNRESOLVED_"):
                return False
            raise
    return True


def _possible(p,s,plan):
    if _fits_front(s,plan,()) and not any(lot["phase"]=="FREE" and
            any(lot["at"] in path for k,path in plan) for lot in s["lots"]):
        return True
    # Only a loss-dependent arrival needs repricing during enumeration.
    # The existing roll stays on a private copy and never moves the RNG.
    t = s["rounds"][-1]
    draft = {"units":s["units"],"rounds":[deepcopy(t)]}
    try:
        menu = battle_z.route(p,draft,plan)["CW"]
    except ValueError as exc:
        if str(exc).startswith("UNRESOLVED_"):
            return False
        raise
    return any(_fits_front(s,plan,[(t["aliases"][k],n,c) for k,n,c in rows]) for rows in menu)


def reset_front(s):
    s.update(report={},plan=[],resolved=[],paid={},retired=[],adjacent_start=[],vacated=[])


class Session(game_x.Session):
    def __init__(self,p,key):
        self._base,self._state,self._camp,a = opening(p,key)
        self._cursor = phase.Cursor(1,"III.G.1",os=2,holder=a,first=a,active=a,cycle=1,organized=7)
        self._p,self._rules,self._lock = p,p.dp.movement,RLock()
        self._events,self._ids,self._tip = [],set(),digest(self._base)
        self._trace,self._menu,self._window,self._resume = (),{},"MOVE",""
        game_x.totals(self._state)

    def _response(self,actor,op,args):
        s,q,r = self._state,self._camp,self._rules
        used = s["reacted" if op=="REACT" else "retired"]
        out = maneuver_z.step(s,q,r,actor,op,args,pending=s["responders"],used=used)
        escape_z.admit(out,s,q,r)
        _entry(out,s,actor,[args],op)
        if out["pending"]:
            check(next(self._offers(out,actor),None) is not None,"UNRESOLVED_INTAKE")
        out["reacted" if op=="REACT" else "retired"].append(args[0])
        out["responses"].append([self.version,actor,op,args])
        return out

    def _orders(self,s):
        for plan in game_x.declarations(s,self._camp,self._rules,self._cursor.active):
            if all({h,s["units"][k]["at"]}.isdisjoint({"N","E","west","far","rear"})
                   and sum(u["at"]==h for u in s["units"].values())<=4 for h,k in plan):
                yield plan

    def _options(self,actor):
        check(type(actor) is str and actor in board.SIDES,"ACTOR")
        s,q,r,c = self._state,self._camp,self._rules,self._cursor
        if self._window=="DECLARE":
            if actor==c.active:
                for args in self._orders(s):
                    yield "DECLARE",args
            return
        if self._window in ("REACT","WITHDRAW"):
            if actor==c.active:
                return
            reacting = self._window=="REACT"
            if reacting:
                yield "RESUME",[]
            else:
                try:
                    draft = s|dict(report=game_x.report(s,q,r,c.active))
                    if next(self._orders(draft),None) is not None:
                        yield "STAY",[]
                except ValueError as exc:
                    if not str(exc).startswith("UNRESOLVED_"):
                        raise
            op = "REACT" if reacting else "RETREAT"
            used = s["reacted" if reacting else "retired"]
            for args in maneuver_z.options(s,q,r,actor,op,pending=s["responders"],used=used):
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
        if self._window=="CONVOY" and actor==c.active:
            for args in escape_z.options(s,q,r,actor):
                yield "WALK",args
        if self._window=="ROUTE":
            if actor!=c.active:
                t = s["rounds"][-1]
                for path in routes_x.options(s,q,r,c.active,t["attacker"],t["target"],
                                              t["battle"]["result"]["retreat"],("E","N")):
                    if any(k in s["motorized"] and steps for k,steps in path):
                        continue
                    if _possible(self._p,s,path):
                        yield "ROUTE",path
            return
        if self._window=="MOVE" and actor==c.active:
            try:
                move_v.finish(s,q,r,actor)
                yield "STOP",[]
            except ValueError as exc:
                if not str(exc).startswith("UNRESOLVED_"):
                    raise
            for args in move_v.options(s,q,r,actor):
                if args[0] in s["motorized"]:
                    continue
                try:
                    self._entry_step(s,actor,"MOVE",args)
                except ValueError as exc:
                    if not str(exc).startswith("UNRESOLVED_"):
                        raise
                    continue
                yield "MOVE",args
            return
        for op,args in super()._options(actor):
            if op=="CLAIM" and actor!=c.active and not _fits_front(s,s["rounds"][-1]["route"],args):
                continue
            if op=="ESCORT":
                try:
                    self._entry_step(s,actor,op,args)
                except ValueError as exc:
                    if not str(exc).startswith("UNRESOLVED_"):
                        raise
                    continue
            yield op,args
        if self._window=="REPEAT" and actor==c.active and c.cycle<4 and s["eligible"]:
            yield "AGAIN",[]

    def _entry_step(self,s,actor,op,args):
        if op=="MOVE":
            out = move_v.step(s,self._camp,self._rules,actor,*args)
            plan = [[args[0],[args[1]]]]
        else:
            out = convoy_w.step(s,self._camp,self._rules,actor,op,args)
            plan = [[k,[args[2]]] for k in sorted(args[1])]
        escape_z.admit(out,s,self._camp,self._rules)
        _entry(out,s,actor,plan,op)
        out["vacated"] = sorted(set(out["vacated"])-{u["at"] for u in out["units"].values()})
        if out["pending"]:
            check(next(self._offers(out,out["pending"][0]["owner"]),None) is not None,
                  "UNRESOLVED_INTAKE")
        return out

    def observe(self,actor):
        with self._lock:
            s = self._state
            v = super().observe(actor)
            v["cycle"] = self._cursor.cycle
            if actor==self._cursor.active and self._window=="MOVE":
                v.update(eligible=self._state["eligible"].copy(),opened=self._state["opened"].copy())
            if self._window=="CONVOY" and actor==self._cursor.active:
                v["escapees"] = [dict(index=i,at=lot["at"],count=lot["active"],
                    spent=lot["spent"]+(0 if lot["stages"] else s["escapes"][i]["spent"]))
                    for i,lot in enumerate(s["lots"]) if lot["phase"]=="FREE"
                    and s["owners"][s["escapes"][i]["id"]]!=actor]
            return v

    _handoff = game_y.Session._handoff

    def _apply(self,actor,op,args):
        before,q,r,c = self._state,self._camp,self._rules,self._cursor
        check(self.version<180,"Z_LIMIT")
        s = self._state = deepcopy(before)
        if op in ("MOVE","ESCORT"):
            s = self._state = self._entry_step(before,actor,op,args)
            if op=="MOVE":
                s["responders"] = maneuver_z.triggers(before,s,q,r,args[0])
                if s["responders"]:
                    self._advance("CONTACT")
                    self._window = "REACT"
            self._resume_or_wait(self._window)
        elif op in ("REACT","RETREAT"):
            self._state = self._response(actor,op,args)
            self._resume_or_wait(self._window)
        elif op=="RESUME":
            self._advance("REACT" if s["reacted"] else "PASS")
            s.update(responders=[],reacted=[])
            self._window = "MOVE"
        elif op=="WALK":
            s = self._state = escape_z.step(before,q,r,actor,args)
            i,h = args
            s["walks"].append([actor,i,h,s["lots"][i]["phase"]])
        elif op=="STOP":
            s = self._state = move_v.finish(s,q,r,actor)
            grid,seg = move_v._position(s,q,r,actor)
            s["adjacent_start"] = sorted(u.key for u in seg.units if u.side!=actor and
                any(v.side==actor and grid.adjacent(u.at,v.at) for v in seg.units))
            s["segments"].append(dict(side=actor,cycle=c.cycle,walk=before["walk"],
                                     withdraw_pool=sorted(u.key for u in seg.units if u.side!=actor),
                                     start=len(s["rounds"]),plan=[],paid={},resolved=[],vacancies=[],
                                     eligible=s["eligible"].copy()))
            self._advance("DONE","ACK","NEXT","ACK","ACK","NEXT")
            self._window = "WITHDRAW"
        elif op=="STAY":
            s["report"] = game_x.report(s,q,r,c.active)
            s["opened"] = sorted(set(s["vacated"])-{u["at"] for u in s["units"].values()})
            s["segments"][-1].update(report=s["report"],retired=s["retired"].copy(),
                                     vacated=s["opened"].copy())
            self._advance("RETREAT" if s["retired"] else "PASS")
            self._window = "DECLARE"
        elif op=="DECLARE":
            s["plan"] = args
            if args:
                self._window = "LOCK"
            else:
                self._advance("ACK","NONE","NONE","ACK")
                self._window = "REPEAT"
        elif op=="LOCK":
            self._advance("ACK","NONE")
            self._window = "FIGHT"
        elif op=="FIGHT":
            self._menu = battle_z.roll(self._p,s,q,actor,self._base["seed"])
            result = s["rounds"][-1]["battle"]["result"]
            self._window = "ROUTE" if result and result["retreat"] else "CLAIM"
        elif op=="ROUTE":
            self._menu = battle_z.route(self._p,s,args)
            self._window = "CLAIM"
        elif op=="CLAIM":
            claims = s["rounds"][-1]["claims"]
            claims[actor] = args
            if len(claims)==2:
                self._state = settle(s,q,r,before)
                self._menu = {}
                done = len(self._state["resolved"])==len(s["plan"])
                self._resume_or_wait("REPEAT" if done else "FIGHT")
        elif op=="TRANSFER":
            self._state = next(out for a,out in self._offers(s,actor) if _same(a,args))
            if self._resume=="WITHDRAW" and args[1]=="FORM" and args[2] in s["retired"]:
                self._state["retired"].append("d"+s["pending"][0]["group"])
            escape_z.admit(self._state,before,q,r)
            self._resume_or_wait(self._resume)
        elif op in ("FINISH","AGAIN"):
            s["segments"][-1].update(plan=s["plan"],paid=s["paid"],resolved=s["resolved"],
                                     vacancies=s["opened"].copy())
            if op=="AGAIN":
                self._advance("AGAIN","NEXT")
                reset_front(s)
                self._window = "MOVE"
            else:
                self._advance("END")
                s.update(eligible=[],opened=[],retired=[],adjacent_start=[],vacated=[])
                self._window = "CONVOY"
        else:
            check(op=="PASS" and not s["pending"] and c.node=="III.H","Z_CLOCK")
            self._handoff(s,c)
        game_x.totals(self._state)

    def result(self):
        with self._lock:
            check(self._window=="DONE" and self._cursor.node=="V","Z_PENDING")
            return super().result()


def replay(p,row):
    try:
        h = Session(p,row["id"])
        for e in row["commands"]:
            h.submit(e["id"],e["version"],e["actor"],e["action"],e["args"])
        check(_same(h.result(),row),"Z_REPLAY")
        return row["hash"]
    except (KeyError,AttributeError,IndexError,TypeError,StopIteration,RecursionError) as exc:
        raise ValueError("Z_SCHEMA") from exc



def send(h,side,op,args=None):
    return h.submit("z"+str(h.version),h.version,side,op,args if args is not None else [])

def play(h,*,reverse=False,until="DONE"):
    key = h._base["id"]
    origin,move,reactions,retreats,cycles,route,convoy = CASES[key]
    while h._window!=until:
        c,w,s = h._cursor,h._window,h._state
        check(w!="DONE","Z_NO_WINDOW")
        a,d = c.active,posts_w.opposite(c.active)
        first = a==c.first
        start = first and c.cycle==1
        actor,op,args = a,w,[]
        if w=="MOVE":
            if start and move and not s["moved"]:
                args = list(move)
            elif start and key=="pursue" and s["units"]["a"]["at"]=="x":
                args = ["a","e1"]
            elif not first and key=="caught" and not s["moved"]:
                args = ["b","x"]
            elif first and c.cycle==2 and route=="advance" and not s["moved"]:
                args = ["a","x"]
            else:
                op = "STOP"
        elif w in ("REACT","WITHDRAW"):
            actor = d
            reacting = w=="REACT"
            seq = reactions if reacting else retreats
            if key=="pursue" and reacting and s["units"]["a"]["at"]=="e1":
                seq = (("b","E"),)
            index = len(s["reacted" if reacting else "retired"])
            if start and index<len(seq):
                k,*path = seq[index]
                op,args = ("REACT" if reacting else "RETREAT"),[k,path]
            else:
                op = "RESUME" if reacting else "STAY"
        elif w=="DECLARE":
            choices = [v["args"] for v in h.candidates(a)]
            if start and route in ("lineIn","guardIn","allIn"):
                args = next(x for x in choices if x and x[0]==["x","a"])
            elif (start and route=="force") or (first and c.cycle==2 and key in ("flow","flowCW","fresh")):
                args = next(x for x in choices if x)
            else:
                args = choices[0]
        elif w=="LOCK":
            actor = d
        elif w=="ROUTE":
            actor,args = d,game_y._path(h,d,route if start else "stand")
        elif w=="CLAIM":
            t = s["rounds"][-1]
            actor = next(x for x in ((d,a) if reverse else (a,d)) if x not in t["claims"])
            args = h.candidates(actor)[0]["args"]
        elif w=="TRANSFER":
            actor = s["pending"][0]["owner"]
            args = h.candidates(actor)[0]["args"]
        elif w=="REPEAT":
            limit = cycles if first or key in ("flow","flowCW","stretch") else 1
            op = "AGAIN" if c.cycle<limit else "FINISH"
        elif w=="CONVOY":
            op = "PASS"
            if first and convoy:
                action = "WALK" if convoy=="walk" else "ESCORT"
                if action=="WALK" or not any(e["action"]==action for e in h._events):
                    orders = [v["args"] for v in h.candidates(actor) if v["action"]==action]
                    if orders:
                        op,args = action,orders[0]
        send(h,actor,op,args)
    return h.result() if until=="DONE" else h


def run(p,key,*,reverse=False,until="DONE"):
    return play(Session(p,key),reverse=reverse,until=until)
