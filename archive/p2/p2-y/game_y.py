"""P2-Y. One writer from the first III.G.1 through both sides of OS2."""
from copy import deepcopy
from fractions import Fraction
from threading import RLock

import after_u
import arrival_y
import battle_y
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
from scenarios_y import CASES,opening
from window_k import _same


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
    for h,_ in s["plan"][len(s["resolved"]):]:
        check(sum(u["at"]==h for u in units.values())<=4,"UNRESOLVED_DEFENDERS")
    if turn["route"]:
        arrival_y.entry(s,before,posts_w.opposite(side),turn["route"])
    posts_w.register(s,before)
    return s


def _fits_front(s,plan,losses):
    """Keep only claims with room for surviving arrivals at later targets."""
    dead = {k for k,n,_ in losses if n==s["units"][k]["toe"]}
    for h,_ in s["plan"][len(s["resolved"])+1:]:
        occupants = sum(u["at"]==h for u in s["units"].values())
        arriving = sum(bool(path) and path[-1]==h and k not in dead for k,path in plan)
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
            arrival_y.entry(draft,s,actor,plan)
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
        menu = battle_y.route(p,draft,plan)["CW"]
    except ValueError as exc:
        if str(exc).startswith("UNRESOLVED_"):
            return False
        raise
    return any(_fits_front(s,plan,[(t["aliases"][k],n,c) for k,n,c in rows]) for rows in menu)


def reset_front(s):
    s.update(report={},plan=[],resolved=[],paid={})


class Session(game_x.Session):
    def __init__(self,p,key):
        self._base,self._state,self._camp,a = opening(p,key)
        self._cursor = phase.Cursor(1,"III.G.1",os=2,holder=a,first=a,active=a,cycle=1,organized=7)
        self._p,self._rules,self._lock = p,p.dp.movement,RLock()
        self._events,self._ids,self._tip = [],set(),digest(self._base)
        self._trace,self._menu,self._window,self._resume = (),{},"MOVE",""
        game_x.totals(self._state)

    def _options(self,actor):
        check(type(actor) is str and actor in board.SIDES,"ACTOR")
        s,q,r,c = self._state,self._camp,self._rules,self._cursor
        if self._window=="ROUTE":
            if actor!=c.active:
                t = s["rounds"][-1]
                for path in routes_x.options(s,q,r,c.active,t["attacker"],t["target"],
                                              t["battle"]["result"]["retreat"],("E","N")):
                    if _possible(self._p,s,path):
                        yield "ROUTE",path
            return
        if self._window=="MOVE" and actor==c.active:
            try:
                endpoint = move_v.finish(s,q,r,actor)
                endpoint["report"] = game_x.report(endpoint,q,r,actor)
                if next(game_x.declarations(endpoint,q,r,actor),None) is not None:
                    yield "STOP",[]
            except ValueError as exc:
                if not str(exc).startswith("UNRESOLVED_"):
                    raise
            for args in move_v.options(s,q,r,actor):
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
        arrival_y.entry(out,s,actor,plan)
        if out["pending"]:
            check(next(self._offers(out,out["pending"][0]["owner"]),None) is not None,
                  "UNRESOLVED_INTAKE")
        return out

    def observe(self,actor):
        with self._lock:
            v = super().observe(actor)
            v["cycle"] = self._cursor.cycle
            if actor==self._cursor.active and self._window=="MOVE":
                v.update(eligible=self._state["eligible"].copy(),opened=self._state["opened"].copy())
            return v

    def _handoff(self,s,c):
        a = c.active
        self._advance("ACK")
        if a=="CW":
            self._advance("ACK")
        self._advance("NEXT","ACK","ACK","SKIP" if a in c.engaged else "PASS")
        if a==c.first:
            self._advance("SWAP","ACK","NEXT")
            s["eligible"] = sorted(k for k,u in s["units"].items() if u["side"]!=a and k not in s["guards"])
            reset_front(s)
            self._window = "MOVE"
        else:
            self._advance("OS3")
            self._state = after_u.close(s,self._rules)
            self._window = "DONE"

    def _apply(self,actor,op,args):
        before,q,r,c = self._state,self._camp,self._rules,self._cursor
        check(self.version<180,"Y_LIMIT")
        s = self._state = deepcopy(before)
        if op in ("MOVE","ESCORT"):
            self._state = self._entry_step(before,actor,op,args)
            self._resume_or_wait(self._window)
        elif op=="STOP":
            s = self._state = move_v.finish(s,q,r,actor)
            s["report"] = game_x.report(s,q,r,actor)
            check(next(game_x.declarations(s,q,r,actor),None) is not None,"UNRESOLVED_ASSIGNMENT")
            s["segments"].append(dict(side=actor,cycle=c.cycle,walk=before["walk"],report=s["report"],
                                     start=len(s["rounds"]),plan=[],paid={},resolved=[],vacancies=[],
                                     eligible=s["eligible"].copy()))
            self._advance("DONE","ACK","NEXT","ACK","ACK","NEXT","PASS")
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
            self._menu = battle_y.roll(self._p,s,q,actor,self._base["seed"])
            result = s["rounds"][-1]["battle"]["result"]
            self._window = "ROUTE" if result and result["retreat"] else "CLAIM"
        elif op=="ROUTE":
            self._menu = battle_y.route(self._p,s,args)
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
                s.update(eligible=[],opened=[])
                self._window = "CONVOY"
        else:
            check(op=="PASS" and not s["pending"] and c.node=="III.H","Y_CLOCK")
            self._handoff(s,c)
        game_x.totals(self._state)

    def result(self):
        with self._lock:
            check(self._window=="DONE" and self._cursor.node=="V","Y_PENDING")
            return super().result()


def replay(p,row):
    try:
        h = Session(p,row["id"])
        for e in row["commands"]:
            h.submit(e["id"],e["version"],e["actor"],e["action"],e["args"])
        check(_same(h.result(),row),"Y_REPLAY")
        return row["hash"]
    except (KeyError,AttributeError,IndexError,TypeError,StopIteration,RecursionError) as exc:
        raise ValueError("Y_SCHEMA") from exc



def send(h,side,op,args=None):
    return h.submit("y"+str(h.version),h.version,side,op,args if args is not None else [])

def _path(h,d,policy):
    t = h._state["rounds"][-1]
    options = [v["args"] for v in h.candidates(d)]
    if t["target"]=="x" and policy in ("guardIn","lineIn","lineLoss","lastIn","allIn"):
        movers = {"lineIn":{"b"},"guardIn":{"g2"},"lineLoss":{"b"},"lastIn":{"g2"},
                  "allIn":set(t["aliases"].values())-{t["attacker"]}}[policy]
        return next(row for row in options if all(path==(["n1"] if k in movers else []) for k,path in row))
    return game_x.select_path(options,policy if policy in ("split","partial") else "stand")


def play(h,*,reverse=False,until="DONE"):
    """Deterministic DEV driver. Decisions are submitted through the same writer."""
    origin,left,right,escort = CASES[h._base["id"]]
    while h._window!=until:
        c,w,s = h._cursor,h._window,h._state
        check(w!="DONE","Y_NO_WINDOW")
        a = c.active
        d = posts_w.opposite(a)
        script = left if a==c.first else right
        policy = script[c.cycle-1]
        actor,op,args = a,w,[]
        if w=="MOVE":
            if not s["moved"] and policy in ("advance","walk"):
                op,args = "MOVE",["a","e1" if policy=="advance" else "x"]
            else:
                op = "STOP"
        elif w=="DECLARE":
            choices = [v["args"] for v in h.candidates(a)]
            if policy in ("guardIn","lineIn","lineLoss","lastIn","allIn"):
                args = next(x for x in choices if x[0]==["x","a"])
            else:
                if policy in ("force","take"):
                    args = next(x for x in choices if x and (policy!="take" or x[0][0]=="n1"))
                else:
                    args = choices[-1 if policy=="back" else 0]
        elif w=="LOCK":
            actor = d
        elif w=="ROUTE":
            actor,args = d,_path(h,d,policy)
        elif w=="CLAIM":
            t = s["rounds"][-1]
            actor = next(x for x in ((d,a) if reverse else (a,d)) if x not in t["claims"])
            plans = [v["args"] for v in h.candidates(actor)]
            alternate = (policy=="lastIn" and t["target"]=="x" or
                         policy=="lineLoss" and t["target"]=="n1")
            args = plans[-1 if alternate else 0]
        elif w=="TRANSFER":
            actor = s["pending"][0]["owner"]
            args = h.candidates(actor)[0]["args"]
        elif w=="REPEAT":
            op = "AGAIN" if c.cycle<len(script) else "FINISH"
        elif w=="CONVOY":
            op = "PASS"
            if escort=="first" and c.first==a and not any(e["action"]=="ESCORT" for e in h._events):
                op = "ESCORT"
                args = next(x["args"] for x in h.candidates(a) if x["action"]==op)
        send(h,actor,op,args)
    return h.result() if until=="DONE" else h


def run(p,key,*,reverse=False,until="DONE"):
    return play(Session(p,key),reverse=reverse,until=until)
