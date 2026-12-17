"""Single-writer development host. Owners never submit state or account patches."""
from copy import deepcopy
from dataclasses import replace
from threading import RLock

import battle_i
import battle_j
import battle_k
import board
from custody import check,digest
import game_i
import path_k
import prepare_k
from prepare_k import CASES,STOPS,ALL
from source_k import PROFILE
import stage_k
import window_k


def opening(p,name,reverse=False):
    start,host = prepare_k.lock(p,name,reverse)
    units,b,why = battle_i.roll(p,start,host.state)
    check(not why,why)
    raw = dict(id=name,profile=PROFILE,reverse=reverse,raw=host.raw(),assignment=host.events)
    ax,choices,held = battle_k.menu(p,start,units,b)
    raw["excluded"] = held
    return start,host.state.cursor,units,b,raw,ax,choices


def _initial(raw,b):
    return digest([PROFILE,raw["id"],raw["reverse"],raw["assignment"][-1]["hash"],b,raw["excluded"]])


def _event(cmd,version,actor,action,args,tip):
    e = dict(id=cmd,version=version,actor=actor,action=action,args=args,prev=tip)
    return e|dict(hash=digest(e))


def _route(p,start,projection,plan,cursor):
    b,_,_,after,_,base = projection
    # Validate both boards before charging any movement. The inherited
    # settlement function repeats the final-board check on an isolated copy.
    _,moves = path_k.apply(*battle_k.arguments(p,start,b,base,after),plan)
    battle,edges,end = battle_j.settle(p,start,projection[:5],plan,cursor)
    check(moves==battle["movement"],"MOVEMENT")
    return dict(battle=battle,edges=edges,closing=end)


def stop(p,name):
    check(name in STOPS,"STOP")
    start,cursor,units,b,raw,ax,choices = opening(p,name)
    record = raw|dict(status="UNRESOLVED",reason=STOPS[name],node=cursor.node,battle=b)
    if name=="duty":
        cw,projection = choices[0]
        plan = projection[4][-1]
        cmds,tip = [],_initial(raw,b)
        for i,(side,args) in enumerate((("AX",ax),("CW",cw),("CW",[[k,list(r)] for k,r in plan]))):
            e = _event("k"+str(i),10+i,side,"ROUTES" if i==2 else "CLAIM",args,tip)
            cmds.append(e)
            tip = e["hash"]
        result = _route(p,start,projection,plan,replace(cursor,version=13))
        try:
            stage_k.handoff(p,start.grid,result["closing"])
        except ValueError as exc:
            check(str(exc)==STOPS[name],"STOP_REASON")
        else:
            raise ValueError("DUTY_NOT_FOUND")
        cur = stage_k.cursor(result["closing"]["cursor"])
        preview = window_k.trace(p.dp.graph,cur)
        count = next(i for i,e in enumerate(preview) if e["node"]=="III.G.2")
        record.update(**result,node="III.G.2",commands=cmds,prefix=preview[:count])
    else:
        check(not choices and STOPS[name] in {e["reason"] for e in raw["excluded"]},"STOP_REASON")
    return record|dict(hash=digest(record))


def _matches(actual,expected):
    if type(actual) is not type(expected):
        return False
    if type(expected) is list:
        return len(actual)==len(expected) and all(_matches(a,b) for a,b in zip(actual,expected))
    return type(expected) in (str,int) and actual==expected


class Session(game_i.Session):
    def __init__(self,p,name,reverse=False):
        check(type(name) is str and name in CASES,STOPS.get(name,"SAMPLE") if type(name) is str else "SAMPLE")
        self._init(p,opening(p,name,reverse))

    def _init(self,p,prepared):
        # Used by the finite sweep to share the certified, read-only menu.
        self._p,self._lock = p,RLock()
        self._start,self._cursor,self._units,b,self._raw,self._ax,self._choices = prepared
        check(self._choices and self._raw["id"] in CASES,"NO_CLAIM")
        self._tip = _initial(self._raw,b)
        self._used = {(r["actor"],r["id"]) for r in self._raw["assignment"]}
        self._events = []
        self._claims = {}
        self._projection = self._result = self._pending = self._final = None

    def _action(self,actor):
        check(type(actor) is str and actor in board.SIDES,"ACTOR")
        if self._final:
            return ""
        if self._pending:
            return "ORGANIZE" if actor=="CW" else ""
        if self._projection:
            return "ROUTES" if actor=="CW" else ""
        return "CLAIM" if actor not in self._claims else ""

    def _offers(self,actor):
        action = self._action(actor)
        if action=="CLAIM":
            return [self._ax] if actor=="AX" else [opt for opt,_ in self._choices]
        if action=="ROUTES":
            return [[[k,list(path)] for k,path in plan] for plan in self._projection[4]]
        if action=="ORGANIZE":
            return [[],["b",2]] if self._pending[1] is not None else [[]]
        return []

    def candidates(self,actor):
        with self._lock:
            return deepcopy([dict(action=self._action(actor),args=x) for x in self._offers(actor)])

    def observe(self,actor):
        with self._lock:
            action = self._action(actor)
            if self._pending:
                state = self._final["follow"] if self._final else self._pending[0]
                rows = state["snapshots"]["final"]["units"]
                roster = {u["key"]:u for u in rows}
            else:
                roster = self._projection[1] if self._projection else self._units
            view = dict(node=self._cursor.node,version=self.version,action=action,
                        own={k:u for k,u in roster.items() if u["side"]==actor})
            if self._pending and actor=="CW":
                view.update(stock=state["snapshots"]["stock"],lot=state["lot"])
            return deepcopy(view)

    def submit(self,cmd,version,actor,action,args):
        with self._lock:
            check(board.token(cmd) and type(version) is int and version==self.version,"VERSION")
            check(type(action) is str and action and action==self._action(actor),"WINDOW")
            check((actor,cmd) not in self._used,"DUPLICATE")
            offers = self._offers(actor)
            index = next((i for i,opt in enumerate(offers) if _matches(args,opt)),None)
            check(index is not None,"CHOICE")
            e = _event(cmd,version,actor,action,deepcopy(offers[index]),self._tip)
            cursor = replace(self._cursor,version=version+1)
            tip,claims,projection = e["hash"],self._claims.copy(),self._projection
            pending,result,final = self._pending,self._result,None
            if action=="CLAIM":
                claims[actor] = index
                if len(claims)==2:
                    projection = self._choices[claims["CW"]][1]
            elif action=="ROUTES":
                result = _route(self._p,self._start,projection,projection[4][index],cursor)
                lot = CASES[self._raw["id"]].lot
                pending = stage_k.prepare(self._p,self._start.grid,result["closing"],lot)
                cursor = pending[2]
                tip = digest([tip,result,pending[0]])
            else:
                follow = stage_k.finish(self._p,*pending,e["args"])
                cursor = stage_k.cursor(follow["finish"]["after"])
                final = self._raw|result|dict(commands=self._events+[e],follow=follow)
                final["hash"] = tip = digest(final)
            self._cursor,self._claims,self._projection = cursor,claims,projection
            self._pending,self._result,self._final = pending,result,final
            self._events.append(e)
            self._used.add((actor,cmd))
            self._tip = tip
            return dict(id=cmd,version=self.version,action=action)


def play(s,*,flip=False,cw=0,route=-1,organize=-1):
    check(type(flip) is bool and all(type(i) is int and i>=-1 for i in (cw,route,organize)),"SCRIPT")
    claims = [("AX",0),("CW",cw)]
    if flip:
        claims.reverse()
    for i,(actor,index) in enumerate([*claims,("CW",route),("CW",organize)]):
        seat = s.seat(actor)
        choices = seat.candidates()
        check(index<len(choices),"SCRIPT_INDEX")
        seat.submit("k"+str(i),s.version,**choices[index])
    return s.result()


def run(p,name,*,reverse=False,**script):
    return play(Session(p,name,reverse),**script)


def replay(p,row):
    try:
        host = Session(p,row["id"],row["reverse"])
        check(prepare_k.replay(p,row["id"],row["raw"],row["assignment"])==
              row["assignment"][-1]["hash"],"LOCK")
        check(type(row["commands"]) is list and len(row["commands"])==4,"COUNT")
        for e in row["commands"]:
            host.submit(e["id"],e["version"],e["actor"],e["action"],e["args"])
        expected = host.result()
        check(digest(row)==digest(expected),"REPLAY")
        return expected["hash"]
    except (KeyError,TypeError,AttributeError,IndexError,RecursionError) as exc:
        raise ValueError("SCHEMA") from exc
