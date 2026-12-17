"""P2-X: fixed multi-target declaration, actual guard losses and intake barriers."""
from copy import deepcopy
from fractions import Fraction
from itertools import permutations,product
from threading import RLock

import battle_s
import board
import convoy_w
from custody import check,digest
import game_r
import game_u
import move_v
import phase
import points
import posts_w
import roster_r
import routes_x
from scenarios_x import CASES,opening
from window_k import _same


def report(s,q,rules,actor):
    grid,seg = move_v._position(s,q,rules,actor)
    lines = {u.at for u in seg.units if u.side==actor and u.key not in s["guards"]}
    mandatory = set()
    for u in seg.units:
        if u.side==actor:
            targets = board.zone(grid,seg,actor,u.at,rules)
            check(not targets or u.at in lines,"UNRESOLVED_GUARD_ONLY_DUTY")
            mandatory.update(seg.unit(k).at for k in targets)
    targets = {u.at for u in seg.units if u.side!=actor and any(grid.adjacent(h,u.at) for h in lines)}
    check(len(mandatory)<=2,"UNRESOLVED_MULTIPLE_DUTY")
    return dict(mandatory=sorted(mandatory),optional=sorted(targets-mandatory))


def declarations(s,q,rules,actor):
    grid,seg = move_v._position(s,q,rules,actor)
    duties = s["report"]["mandatory"]
    if not duties:
        yield []
    orders = permutations(duties) if duties else ((h,) for h in s["report"]["optional"])
    for targets in orders:
        available = [[u.key for u in seg.units if u.side==actor and u.key not in s["guards"]
                      and grid.adjacent(u.at,h) and all(seg.unit(k).at==h for k in u.engaged)]
                     for h in targets]
        for keys in product(*map(sorted,available)):
            if len(set(keys))==len(keys):
                yield [[h,k] for h,k in zip(targets,keys)]


def charge(s,at,rules,cp):
    if at in s["paid"]:
        return
    s["paid"][at] = sorted(k for k,u in s["units"].items() if u["at"]==at)
    for k in s["paid"][at]:
        u = s["units"][k]
        acct = points.Account(u["cpa"],u["cohesion"],Fraction(u["spent"]))
        points.validate_activity(acct,rules,"ATTACK")
        paid = points.spend(acct,Fraction(cp),rules,movement=False)
        check(not points.incapacitated(paid,rules),"UNRESOLVED_COLLAPSE")
        u.update(spent=str(paid.spent),cohesion=paid.cohesion)


def participants(s,turn):
    # The origin debit already includes the attacking line. S rates morale
    # on the paid level. Its nominal r invoice must never debit CP again.
    return {alias:s["units"][k]|(dict(side="AX",spent="0") if alias=="r" else dict(side="CW"))
            for alias,k in turn["aliases"].items()}


def roll(p,s,side,seed):
    target,k = s["plan"][len(s["resolved"])]
    charge(s,s["units"][k]["at"],p.dp.movement,p.dp.rates["attack"])
    keys = sorted(j for j,u in s["units"].items() if u["at"]==target)
    lines = [j for j in keys if j not in s["guards"]]
    details = [j for j in keys if j in s["guards"]]
    check(0<len(keys)<=4 and len(lines)<=2,"UNRESOLVED_GUARD_PROFILE")
    aliases = dict(zip("bc",lines),r=k)
    aliases.update({f"g{i}":g for i,g in enumerate(details,1)})
    turn = dict(side=side,target=target,attacker=k,aliases=aliases,claims={},route=[])
    b,menu = battle_s.roll(p,seed,s["index"],participants(s,turn),target)
    b["charges"]["r"] = 0
    turn["battle"] = b
    s["index"] = b["index_end"]
    s["rounds"].append(turn)
    return menu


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
        free = {lot["at"] for lot in s["lots"] if lot["phase"]=="FREE"}
        check(all(free.isdisjoint(path) for k,path in turn["route"] if k in units),
              "UNRESOLVED_RETREAT_ENTRY")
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
            s["awards"].append([1,target,attacker,a.cohesion,u["cohesion"]])
    if not defenders:
        s["opened"].append(target)
    s["resolved"].append(target)
    convoy_w.settle(s,q,rules)
    posts_w.register(s,before)
    return s


def totals(s):
    # W expects every non-returned issue to be alive. Project fallen details
    # to their own original strength while retaining the true issue history.
    issued,initial = s["issued"].copy(),s["initial_toe"].copy()
    for k,parent in s["fallen"].items():
        check(issued.pop(k)==parent and k not in s["guards"] and k not in s["returned"]
              and s["ledger"][k][:2]==[1,1],"X_FALLEN")
        initial[parent] -= 1
        initial[k] = 1
    return posts_w.totals(s|dict(issued=issued,initial_toe=initial))|dict(fallen=len(s["fallen"]))


class Session(game_r.Session):
    _advance = game_u.Session._advance

    def __init__(self,p,key):
        self._base,self._state,self._camp,a = opening(p,key)
        self._cursor = phase.Cursor(1,"III.G.1",os=2,holder=a,first=a,active=a,cycle=1,organized=7)
        self._p,self._rules,self._lock = p,p.dp.movement,RLock()
        self._events,self._ids,self._tip = [],set(),digest(self._base)
        self._trace,self._menu,self._window,self._resume = (),{},"MOVE",""
        totals(self._state)

    def _offers(self,s,actor):
        later = s["plan"][len(s["resolved"]):]
        for args,out in posts_w.offers(s,self._camp,self._rules,actor):
            if args[1]!="FORM" or all(args[2]!=k and s["units"][args[2]]["at"]!=h for h,k in later):
                yield args,out

    def _options(self,actor):
        check(type(actor) is str and actor in board.SIDES,"ACTOR")
        s,q,r,w,a = self._state,self._camp,self._rules,self._window,self._cursor.active
        if w=="TRANSFER":
            for args,_ in self._offers(s,actor):
                yield w,args
        elif w=="CLAIM":
            t = s["rounds"][-1]
            if actor not in t["claims"]:
                for rows in self._menu["AX" if actor==a else "CW"]:
                    yield w,sorted([t["aliases"][k],n,c] for k,n,c in rows)
        elif actor!=a:
            if w=="LOCK":
                yield w,[]
            elif w=="ROUTE":
                t = s["rounds"][-1]
                locked = tuple(h for h,_ in s["plan"][len(s["resolved"])+1:])
                for args in routes_x.options(s,q,r,a,t["attacker"],t["target"],
                                             t["battle"]["result"]["retreat"],("E","N"),locked):
                    yield w,args
        elif w=="MOVE":
            yield "STOP",[]
        elif w=="DECLARE":
            for args in declarations(s,q,r,a):
                yield w,args
        elif w=="FIGHT":
            yield w,[]
        elif w=="REPEAT":
            yield "FINISH",[]
        elif w=="CONVOY":
            yield "PASS",[]
            for op,args in convoy_w.options(s,q,r,a):
                if op=="ESCORT":
                    yield op,args

    def observe(self,actor):
        with self._lock:
            s,c = self._state,self._cursor
            own = {k:u for k,u in s["units"].items() if u["side"]==actor}
            view = dict(window=self._window,version=self.version,phase=c.node,active=c.active,
                        units=own,candidates=self.candidates(actor),
                        guards={k:g for k,g in s["guards"].items() if k in own},
                        groups={k:g for k,g in s["groups"].items() if s["owners"][k]==actor and g["held"]})
            if self._window=="DECLARE" and actor==c.active:
                view.update(s["report"])
            if s["plan"]:
                view["targets"] = [h for h,k in s["plan"][len(s["resolved"]):]]
            if self._window=="ROUTE" and actor!=c.active:
                view["required"] = s["rounds"][-1]["battle"]["result"]["retreat"]
            if self._window=="CLAIM":
                b = s["rounds"][-1]["battle"]
                role = "AX" if actor==c.active else "CW"
                view.update(due=b["due"][role],captured=b["captured"][role])
            if s["pending"] and s["pending"][0]["owner"]==actor:
                view["intake"] = {k:s["pending"][0][k] for k in ("group","origin","spent","count")}
            return deepcopy(view)

    def _resume_or_wait(self,after):
        s = self._state
        if s["pending"]:
            owner = s["pending"][0]["owner"]
            check(next(self._offers(s,owner),None) is not None,"UNRESOLVED_INTAKE")
            self._window,self._resume = "TRANSFER",after
        else:
            if after=="REPEAT":
                self._advance("ASSAULT","ACK")
            self._window,self._resume = after,""

    def _apply(self,actor,op,args):
        before,q,r = self._state,self._camp,self._rules
        check(self.version<48,"X_LIMIT")
        s = self._state = deepcopy(before)
        if op=="STOP":
            s["report"] = report(s,q,r,actor)
            check(next(declarations(s,q,r,actor),None) is not None,"UNRESOLVED_ASSIGNMENT")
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
            self._menu = roll(self._p,s,actor,self._base["seed"])
            result = s["rounds"][-1]["battle"]["result"]
            self._window = "ROUTE" if result and result["retreat"] else "CLAIM"
        elif op=="ROUTE":
            turn = s["rounds"][-1]
            turn["route"] = args
            paths = {alias:dict(args)[k] for alias,k in turn["aliases"].items() if alias!="r"}
            turn["battle"],self._menu = battle_s.route(self._p,participants(s,turn),turn["target"],
                                                       turn["battle"],paths)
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
        elif op=="FINISH":
            self._advance("END")
            s.update(eligible=[],opened=[])
            self._window = "CONVOY"
        elif op=="ESCORT":
            self._state = convoy_w.step(s,q,r,actor,op,args)
            posts_w.entry(self._state,s,actor,args[-1])
            self._resume_or_wait("CONVOY")
        else:
            check(op=="PASS" and not s["pending"],"X_CLOCK")
            self._advance("ACK")
            if actor=="CW":
                self._advance("ACK")
            self._advance("NEXT","ACK","ACK","SKIP" if s["plan"] else "PASS","SWAP","ACK","NEXT")
            s["eligible"] = sorted(k for k,u in s["units"].items() if u["side"]!=actor and k not in s["guards"])
            self._window = "DONE"
        totals(self._state)

    def result(self):
        with self._lock:
            check(self._window=="DONE","X_PENDING")
            row = self._base|dict(commands=self._events,state=self._state,trace=list(self._trace),
                                  boundary=self._cursor.node,totals=totals(self._state))
            return deepcopy(row)|dict(hash=digest(row))


def replay(p,row):
    try:
        h = Session(p,row["id"])
        for e in row["commands"]:
            h.submit(e["id"],e["version"],e["actor"],e["action"],e["args"])
        check(_same(h.result(),row),"X_REPLAY")
        return row["hash"]
    except (KeyError,AttributeError,IndexError,TypeError,StopIteration,RecursionError) as exc:
        raise ValueError("X_SCHEMA") from exc



def send(h,side,op,args=None):
    return h.submit("x"+str(h.version),h.version,side,op,args if args is not None else [])

def select_path(options,policy):
    def score(plan):
        moved = [path[-1] for k,path in plan if path]
        details = [bool(path) for k,path in plan if k.startswith("g")]
        return (int("partial" in policy and 0<sum(details)<len(details)),
                len(set(moved)),len(moved),sum(len(p) for _,p in plan))
    return options[0] if "stand" in policy else max(options,key=score)


def run(p,key,*,reverse=False,until="DONE"):
    h = Session(p,key)
    a = h._base["active"]
    d = posts_w.opposite(a)
    policy = CASES[key][-1]
    escorted = False
    while h._window!=until:
        w = h._window
        actor = a
        args = []
        op = {"MOVE":"STOP","REPEAT":"FINISH","CONVOY":"PASS"}.get(w,w)
        if w=="DECLARE":
            plans = [x["args"] for x in h.candidates(a)]
            if "skip" not in policy:
                args = [v for v in plans if v][-1 if "back" in policy else 0]
        elif w=="LOCK":
            actor = d
        elif w=="ROUTE":
            actor = d
            args = select_path([x["args"] for x in h.candidates(d)],policy)
        elif w=="CLAIM":
            actor = next(side for side in ((d,a) if reverse else (a,d))
                         if side not in h._state["rounds"][-1]["claims"])
            choices = h.candidates(actor)
            args = choices[-1 if "guard" in policy else 0]["args"]
        elif w=="TRANSFER":
            actor = h._state["pending"][0]["owner"]
            args = h.candidates(actor)[0]["args"]
        elif w=="CONVOY" and not escorted and "escort" in policy:
            args = next(x["args"] for x in h.candidates(actor) if x["action"]=="ESCORT")
            op,escorted = "ESCORT",True
        check(w!="DONE","X_NO_WINDOW")
        send(h,actor,op,args)
    return h.result() if until=="DONE" else h
