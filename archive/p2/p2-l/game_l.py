"""Single writer for linked OS1 decisions and the first joint OS2 window."""
from copy import copy,deepcopy
from dataclasses import replace
from threading import RLock

import battle_l
import board
from custody import check,digest
import duties_l
from fixtures_i import LAYOUT
import flow_l
import game_i
from game_k import _matches
import gateway
from source_l import CASES,PROFILE
from stage_k import cursor
import window_k


class Session(game_i.Session):
    """A new command stream rooted at the authenticated CW decision boundary."""
    def __init__(self,p,name):
        check(type(name) is str and name in CASES,"SAMPLE")
        self._p,self._lock = p,RLock()
        self._grid = board.Board(tuple(board.Tile(*r) for r in LAYOUT),())
        origin = p.sources[name]
        end = origin["closing"]
        prefix = flow_l.prefix(p.dp.graph,cursor(end["cursor"]))
        if name=="duty":
            check(origin["prefix"]==prefix,"TRANSFER")
        self._base = dict(id=name,profile=PROFILE,source=origin["hash"],prefix=prefix)
        self._tip = digest([PROFILE,name,origin["hash"],prefix])
        self._rounds,self._events,self._used = [],[],set()
        self._final = None
        self._units,self._removed = end["units"],end["removed"]
        self._seed = origin["raw"]["seed"]
        last = origin["battle"]["rolls"][-1]
        self._index = last["index"]+len(last["raw"])
        seg = board.ready(self._grid,gateway.segment(end["segment"]),p.dp.movement)
        check(not (seg.pending or seg.obligations or seg.current or seg.moved or seg.stopped),"OPEN")
        self._seg = replace(seg,advance=())
        self._start = cursor(prefix[-1]["after"])
        self._begin()

    @property
    def version(self):
        with self._lock:
            return self._base["prefix"][-1]["version"]+len(self._events)

    def _window(self,stage,at):
        self._stage,self._cursor,self._locks = stage,at,{}

    def _begin(self):
        rules = self._p.dp.movement
        self._seg = board.finish(self._grid,self._seg,"CW",rules)
        # No motorized counters or movement. Both sides acknowledge the
        # empty breakdown window before the active seat can declare.
        at,edge = window_k._step(self._p.dp.graph,self._start)
        check(edge["choice"]=="ACK" and at.node=="III.G.3","BREAKDOWN")
        self._info = duties_l.assess(self._grid,self._seg,rules)
        check(battle_l.affordable(self._p,self._seg,self._info),"UNRESOLVED_CP_OVERAGE")
        self._window("DECLARE",at)

    def _can_repeat(self):
        return (any(u.at=="x" for u in self._seg.units) and
                all(u.account.spent+self._p.dp.rates["attack" if u.side=="CW" else "defend"]
                    <=u.account.cpa for u in self._seg.units if u.at in ("x","w")))

    def _offers(self,actor):
        check(type(actor) is str and actor in board.SIDES,"ACTOR")
        if self._final or actor in self._locks:
            return []
        if self._stage in ("DECLARE","REPEAT") and actor!="CW":
            return []
        if self._stage=="DECLARE":
            # AGAIN commits to a new stationary assault in this profile.
            orders = [("DECLARE",["w"])]
            if not self._info["mandatory"] and not self._rounds:
                orders.append(("PASS",[]))
            return orders
        if self._stage=="ASSIGN":
            keys = battle_l.groups(self._info)[actor]
            return [("ASSIGN",[[k,"w","CLOSE",self._units[k]["toe"]] for k in keys])]
        if self._stage=="CLAIM":
            return [("CLAIM",list(map(list,rows))) for rows in self._menu[actor]]
        if self._stage=="REPEAT":
            return ([("AGAIN",[])] if self._can_repeat() else [])+[("END",[])]
        check(self._stage=="ORGANIZE","WINDOW")
        return [("ORGANIZE",[])]

    def candidates(self,actor):
        with self._lock:
            return [dict(action=a,args=rows) for a,rows in self._offers(actor)]

    def observe(self,actor):
        with self._lock:
            actions = list(dict.fromkeys(a for a,_ in self._offers(actor)))
            own = {k:v for k,v in self._units.items() if v["side"]==actor}
            view = dict(node=self._cursor.node,version=self.version,actions=actions,own=own,
                        cycle=self._cursor.cycle,os=self._cursor.os)
            if "DECLARE" in actions:
                view["mandatory"] = self._info["mandatory"]
            if "CLAIM" in actions:
                view.update(lost=self._battle["due"][actor],captured=self._battle["captured"][actor])
            return deepcopy(view)

    def _handoff(self,quiet):
        p = self._p
        edges = (flow_l.quiet if quiet else flow_l.tail)(p.dp.graph,self._start)
        self._before = dict(units=self._units,removed=self._removed)
        seg = self._seg
        for edge in edges:
            key = edge["node"],edge["choice"]
            if key==("HANDOFF","OS2"):
                seg = board.end_stage(seg,p.dp.movement)
                seg = replace(seg,units=tuple(replace(u,engaged=()) for u in seg.units))
            elif key==("IV","NEXT"):
                seg = board.begin_stage(self._grid,seg)
        self._seg = board.ready(self._grid,seg,p.dp.movement)
        self._units = {u.key:self._units[u.key]|dict(spent=str(u.account.spent),
                       cohesion=u.account.cohesion,engaged=list(u.engaged)) for u in seg.units}
        self._tail = edges
        self._window("ORGANIZE",cursor(edges[-1]["after"]))

    def _process(self,e):
        p = self._p
        action = e["action"]
        if action=="PASS":
            self._handoff(True)
        elif action=="DECLARE":
            # Up to REPEAT the two branches use the same structural edges.
            self._common = flow_l.round_edges(p.dp.graph,self._start,False)[:10]
            self._window("ASSIGN",cursor(self._common[5]["after"]))
        elif action in ("AGAIN","END"):
            repeat = action=="AGAIN"
            edges = flow_l.round_edges(p.dp.graph,self._start,repeat)
            check(edges[:10]==self._common,"BRANCH")
            self._rounds = self._rounds+[dict(info=self._info,battle=self._battle,claims=self._claims,
                                               units=self._units,removed=self._removed,edges=edges)]
            self._start = cursor(edges[-1]["after"])
            if repeat:
                self._begin()
            else:
                self._handoff(False)
        else:
            self._locks = self._locks|{e["actor"]:e["args"]}
            if len(self._locks)<2:
                return
            if action=="ASSIGN":
                self._battle,self._menu = battle_l.roll(p,self._seed,self._index,self._seg,
                                                        self._units,self._info)
                self._index = self._battle["index_end"]
                self._window("CLAIM",cursor(self._common[7]["after"]))
            elif action=="CLAIM":
                self._claims = self._locks
                self._seg,self._units,self._removed = battle_l.post(
                    p,self._grid,self._seg,self._units,self._removed,self._info,self._battle,self._claims)
                self._window("REPEAT",cursor(self._common[-1]["after"]))
            else:
                finish = window_k.finish(p.dp.graph,self._cursor)
                self._cursor = cursor(finish["after"])
                closing = dict(units=self._units,removed=self._removed,cursor=finish["after"],
                               index=self._index)
                self._final = self._base|dict(rounds=self._rounds,tail=self._tail,before=self._before,
                    closing=closing,finish=finish,commands=self._events)
                self._tip = self._final["hash"] = digest(self._final)

    def submit(self,cmd,version,actor,action,args):
        with self._lock:
            check(board.token(cmd) and type(version) is int and version==self.version,"VERSION")
            check(type(action) is str and type(actor) is str and (actor,cmd) not in self._used,"COMMAND")
            match = next((v for a,v in self._offers(actor) if action==a and _matches(args,v)),None)
            check(match is not None,"CHOICE")
            event = dict(id=cmd,version=version,actor=actor,action=action,args=match,
                         node=self._cursor.node,graph_version=self._cursor.version,prev=self._tip)
            event["hash"] = digest(event)
            # All nested data is persistent or copied by the posting functions.
            draft = copy(self)
            draft._events = self._events+[event]
            draft._used = self._used|{(actor,cmd)}
            draft._tip = event["hash"]
            draft._process(event)
            self.__dict__.update(draft.__dict__)
            return dict(id=cmd,version=self.version,action=action)


def run(p,name,*,cycles=3,reverse=False,last=False):
    check(type(cycles) is int and cycles>=0 and type(reverse) is type(last) is bool,"SCRIPT")
    host = Session(p,name)
    def send(actor,action):
        choices = [v for v in host.candidates(actor) if v["action"]==action]
        check(choices,"SCRIPT_"+action)
        host.submit("l"+str(host.version),host.version,actor,**choices[-1 if last else 0])
    def joint(action):
        for actor in (("CW","AX") if reverse else ("AX","CW")):
            send(actor,action)
    if not cycles:
        send("CW","PASS")
    for i in range(cycles):
        send("CW","DECLARE")
        joint("ASSIGN")
        joint("CLAIM")
        send("CW","AGAIN" if i+1<cycles else "END")
    joint("ORGANIZE")
    return host.result()


def replay(p,row):
    try:
        host = Session(p,row["id"])
        for e in row["commands"]:
            host.submit(e["id"],e["version"],e["actor"],e["action"],e["args"])
        result = host.result()
        check(window_k._same(row,result),"REPLAY")
        return result["hash"]
    except (KeyError,IndexError,TypeError,AttributeError,RecursionError) as exc:
        raise ValueError("SCHEMA") from exc
