"""P2-J single-writer host. No route is offered against a stale roster."""
from copy import deepcopy
from dataclasses import replace
from threading import RLock

import allocate_i
import battle_i
import battle_j
import board
from custody import check,digest
import game_i
from prepare_j import CASES,lock
import prepare_j
from source_j import PROFILE


class Session(game_i.Session):
    def __init__(self,p,name,reverse=False):
        self._p = p
        self._lock = RLock()
        start,host = lock(p,name,reverse)
        units,b,why = battle_i.roll(p,start,host.state)
        check(not why,why)
        b["distance"] = 0 if CASES[name].stand else b["result"]["retreat"]
        self._start,self._cursor,self._units,self._battle = start,host.state.cursor,units,b
        self._raw = dict(id=name,profile=PROFILE,reverse=reverse,raw=host.raw(),assignment=host.events)
        self._tip = digest([PROFILE,name,reverse,host.events[-1]["hash"],b])
        self._used = {(r["actor"],r["id"]) for r in host.events}
        self._events = []
        self._claims = {}
        self._choices = {s:allocate_i.options(*battle_j.allocation(p,units,b,s)) for s in board.SIDES}
        self._plans = ()
        self._projection = self._final = None

    def _action(self,actor):
        check(type(actor) is str and actor in board.SIDES,"ACTOR")
        if self._final:
            return ""
        if self._projection:
            return "ROUTES" if actor=="CW" else ""
        return "CLAIM" if actor not in self._claims else ""

    def observe(self,actor):
        with self._lock:
            action = self._action(actor)
            roster = self._final["closing"]["units"] if self._final else self._units
            if self._projection and not self._final:
                roster = self._projection[1]
            own = {k:r for k,r in roster.items() if r["side"]==actor}
            view = dict(node=self._cursor.node,version=self.version,action=action,own=own,target="x")
            if action=="ROUTES":
                view["required"] = self._battle["distance"]
            elif action=="CLAIM":
                sample = self._choices[actor][0]
                view["lost"] = sum(n for _,n,_ in sample)
                view["captured"] = sum(n for _,_,n in sample)
                if actor=="AX":
                    view["quotas"] = self._battle["quotas"]
            return deepcopy(view)

    def submit(self,cmd,version,actor,action,args):
        with self._lock:
            check(board.token(cmd) and type(version) is int and version==self.version,"VERSION")
            check(type(action) is str and action and action==self._action(actor),"WINDOW")
            check((actor,cmd) not in self._used,"DUPLICATE")
            projection,claims,final = self._projection,self._claims.copy(),None
            if action=="CLAIM":
                choice = game_i._claim(args)
                check(choice in self._choices[actor],"ILLEGAL_CLAIM")
                claims[actor] = choice
                if len(claims)==2:
                    projection = battle_j.project(self._p,self._start,self._units,self._battle,claims)
                payload = list(map(list,choice))
            else:
                check(type(args) is list and len(args)<=3 and all(
                      type(r) is list and len(r)==2 and board.token(r[0]) and type(r[1]) is list
                      and len(r[1])<=3 and all(board.token(k) for k in r[1]) for r in args),"ROUTE_SCHEMA")
                plan = tuple((k,tuple(path)) for k,path in args)
                payload = [[k,list(path)] for k,path in plan]
            event = dict(id=cmd,version=version,prev=self._tip,actor=actor,action=action,args=payload)
            event["hash"] = digest(event)
            cursor = replace(self._cursor,version=version+1)
            if action=="ROUTES":
                b,edges,end = battle_j.settle(self._p,self._start,projection,plan,cursor)
                cursor = replace(cursor,node=end["cursor"]["node"],version=end["cursor"]["version"],
                                 engaged=tuple(end["cursor"]["engaged"]))
                final = self._raw|dict(commands=self._events+[event],battle=b,edges=edges,closing=end)
                final["hash"] = digest(final)
            self._cursor,self._claims,self._projection,self._final = cursor,claims,projection,final
            self._plans = projection[-1] if projection else ()
            self._tip = event["hash"]
            self._events.append(event)
            self._used.add((actor,cmd))
            return dict(id=cmd,action=action,version=self.version)


def run(p,name,*,reverse=False,flip=False,route=-1,ax=0,cw=0):
    check(type(reverse) is type(flip) is bool and all(type(v) is int and v>=-1
          for v in (route,ax,cw)),"SCRIPT")
    s = Session(p,name,reverse)
    selections = [("AX",ax),("CW",cw)]
    if flip:
        selections.reverse()
    for i,(actor,index) in enumerate([*selections,("CW",route)]):
        seat = s.seat(actor)
        choices = seat.candidates()
        check(index<len(choices),"CHOICE")
        seat.submit("j"+str(i),s.version,**choices[index])
    return s.result()


def replay(p,row):
    try:
        host = Session(p,row["id"],row["reverse"])
        check(prepare_j.replay(p,row["id"],row["raw"],row["assignment"])==
              row["assignment"][-1]["hash"],"LOCK")
        check(type(row["commands"]) is list and len(row["commands"])==3,"COUNT")
        for e in row["commands"]:
            host.submit(e["id"],e["version"],e["actor"],e["action"],e["args"])
        expected = host.result()
        check(digest(row)==digest(expected),"REPLAY")
        return expected["hash"]
    except (KeyError,TypeError,AttributeError,IndexError,RecursionError) as exc:
        raise ValueError("SCHEMA") from exc
