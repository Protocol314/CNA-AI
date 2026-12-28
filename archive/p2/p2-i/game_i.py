"""P2-I trusted host. Joint loss choices are private until both are locked."""
from copy import deepcopy
from dataclasses import replace
from threading import RLock

import allocate_i
import battle_i
import board
from custody import check,digest
from fixtures_i import CASES,STOPS
from game_h import Seat
import prepare_i
from source_i import PROFILE


def opening(p,name,reverse=False):
    start,lock = prepare_i.lock(p,name,reverse)
    units,battle,hold = battle_i.roll(p,start,lock.state)
    raw = dict(id=name,profile=PROFILE,reverse=reverse,raw=lock.raw(),assignment=lock.events)
    return start,lock.state.cursor,units,battle,hold,raw


def stop(p,name):
    start,cur,units,battle,hold,raw = opening(p,name)
    check(hold and STOPS.get(name)==hold and cur.node=="III.G.3.f","STOP")
    check(prepare_i.replay(p,name,raw["raw"],raw["assignment"])==raw["assignment"][-1]["hash"],
          "LOCK_REPLAY")
    record = raw|dict(battle=battle,reason=hold,status="UNRESOLVED",node=cur.node)
    return record|dict(hash=digest(record))


def _claim(rows):
    check(type(rows) is list and len(rows)<=8 and all(
          type(r) is list and len(r)==3 and board.token(r[0])
          and all(type(n) is int for n in r[1:]) for r in rows),"CLAIM_SCHEMA")
    return tuple(map(tuple,rows))


def _plan(rows):
    check(type(rows) is list and 2<=len(rows)<=3 and all(
          type(r) is list and len(r)==2 and board.token(r[0]) and type(r[1]) is list
          and len(r[1])<=3 and all(board.token(k) for k in r[1]) for r in rows),"ROUTE_SCHEMA")
    return tuple((k,tuple(path)) for k,path in rows)


class Session:
    def __init__(self,p,name,reverse=False):
        self._p = p
        self._lock = RLock()
        start,cursor,units,b,why,raw = opening(p,name,reverse)
        check(not why,why)
        self._start,self._cursor,self._units,self._raw = start,cursor,units,raw
        self._plans,self._holds = battle_i.routes(p,start,units,b)
        b["routes"] = dict(available=len(self._plans),unresolved=len(self._holds))
        self._battle = b
        self._tip = digest([PROFILE,name,reverse,raw["assignment"][-1]["hash"],b])
        self._used = {(r["actor"],r["id"]) for r in raw["assignment"]}
        self._events = []
        self._claims = {}
        self._plan = None
        self._choices = {}
        self._excluded = {}
        self._final = None

    @property
    def version(self):
        with self._lock:
            return self._cursor.version

    @property
    def tip(self):
        with self._lock:
            return self._tip

    def seat(self,actor):
        check(type(actor) is str and actor in board.SIDES,"ACTOR")
        return Seat(self,actor)

    def _action(self,actor):
        check(type(actor) is str and actor in board.SIDES,"ACTOR")
        if self._final or actor in self._claims:
            return ""
        if self._plan is None:
            return "ROUTES" if actor=="CW" else ""
        return "CLAIM"

    def observe(self,actor):
        with self._lock:
            action = self._action(actor)
            roster = self._final["closing"]["units"] if self._final else self._units
            own = {k:r for k,r in roster.items() if r["side"]==actor}
            view = dict(node=self._cursor.node,version=self.version,action=action,own=own,target="x")
            if action=="ROUTES":
                view["required"] = self._battle["result"]["retreat"]
            elif action=="CLAIM":
                sample = self._choices[actor][0]
                view["lost"] = sum(n for _,n,_ in sample)
                view["captured"] = sum(n for _,_,n in sample)
                if actor=="AX":
                    view["quotas"] = self._battle["quotas"]
            return deepcopy(view)

    def candidates(self,actor):
        with self._lock:
            action = self._action(actor)
            if action=="ROUTES":
                return [dict(action=action,args=[[k,list(path)] for k,path in plan])
                        for plan in self._plans]
            if action=="CLAIM":
                return [dict(action=action,args=list(map(list,c))) for c in self._choices[actor]]
            return []

    def submit(self,cmd,version,actor,action,args):
        with self._lock:
            check(board.token(cmd) and type(version) is int and version==self.version,"VERSION")
            check(type(action) is str and action and action==self._action(actor),"WINDOW")
            check((actor,cmd) not in self._used,"DUPLICATE")
            plan,options,excluded = self._plan,self._choices,self._excluded
            claims = self._claims.copy()
            if action=="ROUTES":
                plan = _plan(args)
                check(plan not in self._holds,self._holds.get(plan,"ROUTE"))
                check(plan in self._plans,"ILLEGAL_ROUTE")
                options,excluded = battle_i.choices(self._p,self._units,self._battle,plan)
                payload = [[k,list(path)] for k,path in plan]
            else:
                choice = _claim(args)
                allocate_i.validate(*battle_i._args(self._p,self._units,self._battle,actor,plan),choice)
                check(choice in options[actor],"UNRESOLVED_BRIGADE_SHELL")
                claims[actor] = choice
                payload = list(map(list,choice))
            event = dict(id=cmd,version=version,prev=self._tip,actor=actor,action=action,args=payload)
            event["hash"] = digest(event)
            cursor = replace(self._cursor,version=version+1)
            final = None
            if len(claims)==2:
                b,edges,end = battle_i.settle(self._p,self._start,self._units,self._battle,
                                              plan,claims,cursor)
                b["excluded"] = excluded
                cursor = replace(cursor,node=end["cursor"]["node"],version=end["cursor"]["version"],
                                 engaged=tuple(end["cursor"]["engaged"]))
                final = self._raw|dict(commands=self._events+[event],battle=b,edges=edges,closing=end)
                final["hash"] = digest(final)
            # Publish only after validation, both postings, and phase handoff succeed.
            self._cursor,self._plan,self._choices = cursor,plan,options
            self._claims,self._excluded,self._final = claims,excluded,final
            self._tip = event["hash"]
            self._events.append(event)
            self._used.add((actor,cmd))
            return dict(id=cmd,action=action,version=self.version)

    def result(self):
        with self._lock:
            check(self._final is not None,"INCOMPLETE")
            return deepcopy(self._final)


def run(p,name,*,reverse=False,flip=False,route=-1,ax=0,cw=0):
    check(type(reverse) is type(flip) is bool and all(type(v) is int and v>=-1
          for v in (route,ax,cw)),"SCRIPT")
    s = Session(p,name,reverse)
    selections = [("AX",ax),("CW",cw)]
    if flip:
        selections.reverse()
    for i,(actor,index) in enumerate([("CW",route),*selections]):
        seat = s.seat(actor)
        choices = seat.candidates()
        check(index<len(choices),"CHOICE")
        seat.submit("i"+str(i),s.version,**choices[index])
    return s.result()


def replay(p,row):
    try:
        host = Session(p,row["id"],row["reverse"])
        check(prepare_i.replay(p,row["id"],row["raw"],row["assignment"])==
              row["assignment"][-1]["hash"],"LOCK")
        check(type(row["commands"]) is list and len(row["commands"])==3,"COUNT")
        for e in row["commands"]:
            host.submit(e["id"],e["version"],e["actor"],e["action"],e["args"])
        expected = host.result()
        check(digest(row)==digest(expected),"REPLAY")
        return expected["hash"]
    except (KeyError,TypeError,AttributeError,IndexError,RecursionError) as exc:
        raise ValueError("SCHEMA") from exc
