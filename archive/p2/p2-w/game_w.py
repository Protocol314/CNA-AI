"""P2-W. Interrupt the active V clock for an authenticated intake, then resume it."""
from copy import deepcopy

import battle_v
import board
import convoy_w
from custody import check,digest
import game_v
import posts_w
from scenarios_w import CASES,FROM_OPENING
from source_w import PARENT,PROFILE
from window_k import _same


class Session(game_v.Session):
    def __init__(self,p,name):
        check(type(name) is str and name in CASES,"W_SAMPLE")
        parent = CASES[name][0]
        row, = [r for r in p.v_review["episodes"] if r["id"]==parent]
        super().__init__(p,parent)
        check(self._base["initial"]==row["initial"] and self._base["prefix"]==row["prefix"]
              and row["hash"]==digest({k:v for k,v in row.items() if k!="hash"}),"W_PREFIX")
        self._state = posts_w.opening(self._state)
        self._base.update(profile=PROFILE,id=name,origin=parent,parent=PARENT,
                          initial=digest(self._state),receipt=row["hash"])
        self._tip = digest(self._base)
        self._resume = ""

    def _options(self,actor):
        check(type(actor) is str and actor in board.SIDES,"ACTOR")
        s,q,r = self._state,self._camp,self._rules
        if self._window=="TRANSFER":
            for args,_ in posts_w.offers(s,q,r,actor):
                yield "TRANSFER",args
            return
        yield from super()._options(actor)
        if actor!=self._cursor.active:
            return
        if self._window=="MOVE" and self._cursor.cycle==1 and not s["moved"]:
            for k in sorted(s["guards"]):
                if s["units"][k]["side"]==actor and k not in s["guard_moves"]:
                    for dest,_,_ in sorted(q["state"]["layout"]):
                        try:
                            posts_w.guard_step(s,q,r,actor,k,dest)
                        except ValueError:
                            continue
                        yield "GUARD",[k,dest]
        if self._window=="CONVOY":
            relieved = any(e["action"]=="RELIEVE" and e["actor"]==actor for e in self._events)
            for op,args in convoy_w.options(s,q,r,actor):
                if op!="RELIEVE" or not relieved:
                    yield op,args
            for k in sorted(s["guards"]):
                try:
                    posts_w.return_guard(s,q,r,actor,k)
                except ValueError:
                    continue
                yield "RETURN",[k]

    def observe(self,actor):
        with self._lock:
            view = super().observe(actor)
            s = self._state
            view["details"] = {k:deepcopy(g)|dict(orphaned=k in s["orphaned"])
                               for k,g in s["guards"].items() if k in view["units"]}
            view["groups"] = {k:deepcopy(g) for k,g in s["groups"].items()
                              if s["owners"][k]==actor and g["held"]}
            if s["pending"] and s["pending"][0]["owner"]==actor:
                x = s["pending"][0]
                view["intake"] = {k:x[k] for k in ("group","count","origin","spent")}
                view["intake"]["recapture"] = x["exit"]>=0
            return view

    def _resume_or_wait(self,window):
        if self._state["pending"]:
            first = self._state["pending"][0]["owner"]
            # Never commit an event with no legal follow-up.
            next(posts_w.offers(self._state,self._camp,self._rules,first))
            self._window,self._resume = "TRANSFER",window
        else:
            if window=="REPEAT":
                self._advance("ASSAULT","ACK")
            self._window,self._resume = window,""

    def _apply(self,actor,op,args):
        s,q,r = self._state,self._camp,self._rules
        if op=="CLAIM":
            out = deepcopy(s)
            claims = out["rounds"][-1]["claims"]
            claims[actor] = args
            self._state = out
            if len(claims)==2:
                self._state = battle_v.settle(out,r,self._base["policy"])
                check(self._state["units"],"UNRESOLVED_EMPTY_BOARD")
                self._menu = {}
                posts_w.register(self._state,s)
                self._resume_or_wait("REPEAT")
        elif op=="TRANSFER":
            self._state = next(out for a,out in posts_w.offers(s,q,r,actor) if _same(a,args))
            self._resume_or_wait(self._resume)
        elif op in ("GUARD","MOVE","ESCORT"):
            if op=="GUARD":
                self._state = posts_w.guard_step(s,q,r,actor,*args)
            elif op=="ESCORT":
                self._state = convoy_w.step(s,q,r,actor,op,args)
            else:
                super()._apply(actor,op,args)
            posts_w.entry(self._state,s,actor,args[-1])
            self._resume_or_wait(self._window)
        elif op=="RELIEVE":
            self._state = convoy_w.step(s,q,r,actor,op,args)
            if args[-1] not in s["guards"]:
                posts_w.issue(self._state,"h"+actor,args[-1])
        elif op=="RETURN":
            self._state = posts_w.return_guard(s,q,r,actor,args[0])
        else:
            super()._apply(actor,op,args)
        posts_w.totals(self._state)

    def result(self):
        with self._lock:
            row = super().result()
            del row["hash"]
            row["totals"] = posts_w.totals(row["state"])
            return row|dict(hash=digest(row))


def replay(p,row):
    try:
        h = Session(p,row["id"])
        for e in row["commands"]:
            h.submit(e["id"],e["version"],e["actor"],e["action"],e["args"])
        check(_same(h.result(),row),"W_REPLAY")
        return row["hash"]
    except (KeyError,AttributeError,IndexError,TypeError,StopIteration,RecursionError) as exc:
        raise ValueError("W_SCHEMA") from exc


def sample(p,key):
    return Session(p,key)


def send(h,side,op,args=None):
    return h.submit("w"+str(h.version),h.version,side,op,args if args is not None else [])


def capture(p,key,reverse=False):
    """Use the V decisions, including their real dice and loss owners, until intake."""
    h = Session(p,key)
    parent, = [r for r in p.v_review["episodes"] if r["id"]==h._base["origin"]]
    events = parent["commands"]
    for i,e in enumerate(events):
        if reverse and e["action"]=="CLAIM":
            first = events[i-1]["action"]!="CLAIM"
            e = events[i+1 if first else i-1]
        send(h,e["actor"],e["action"],e["args"])
        if h._window=="TRANSFER":
            return h
    raise ValueError("W_NO_CAPTURE")


def play(h,orders):
    """Complete unrequested actions with no further attack, movement or convoy."""
    for side,op,args in orders:
        send(h,side,op,args)
    while h._window!="DONE":
        op = {"MOVE":"STOP","DECLARE":"DECLARE","REPEAT":"FINISH","CONVOY":"PASS"}.get(h._window)
        check(op is not None,"W_PENDING")
        send(h,h._cursor.active,op)
    return h.result()


def run(p,key):
    h = Session(p,key) if key in FROM_OPENING else capture(p,key)
    return play(h,CASES[key][1])
