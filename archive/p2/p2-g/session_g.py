"""Versioned policy choices for bounded scripts, separate from the printed graph clock."""
from copy import deepcopy
from threading import RLock

import audit_g
import board
from custody import check,digest
import play_g
import source_g


class Seat:
    __slots__ = ("__session","__side")

    def __init__(self,session,side):
        self.__session,self.__side = session,side

    def observe(self):
        return self.__session.observe(self.__side)

    def candidates(self):
        return self.observe()["candidates"]

    def submit(self,cmd,version,action,args):
        return self.__session.submit(cmd,version,self.__side,action,args)


class Session:
    """Select a release policy, order two targets or extend the engaged pair.

    The policy runner never accepts a seed, an account, a result or a count.
    Until a new result is accepted, the prior posted snapshot is authoritative.
    """
    def __init__(self,ctx,family):
        check(type(family) is str and family in ("reserve","series","dual"),"FAMILY")
        self._ctx,self._family = ctx,family
        self._tip = digest([source_g.PARENT,source_g.PROFILE,family])
        self._lock = RLock()
        self._events,self._ids = [],set()
        self._record = self._pending = None
        self._closed = False

    @property
    def events(self):
        with self._lock:
            return deepcopy(self._events)

    @property
    def tip(self):
        with self._lock:
            return self._tip

    @property
    def version(self):
        with self._lock:
            return len(self._events)

    def seat(self,side):
        check(type(side) is str and side in board.SIDES,"SEAT")
        return Seat(self,side)

    def result(self):
        with self._lock:
            check(self._closed,"PENDING")
            return deepcopy(self._record)

    def _choices(self):
        if self._closed:
            return "",()
        if self._pending:
            return "CW",("WITHDRAW","REFUSE")
        if self._family=="reserve":
            return "AX",("FIRST","LATE")
        if self._family=="dual":
            return "AX",("WEST_FIRST","EAST_FIRST")
        return "AX",("AGAIN","END") if self._record else ("AGAIN",)

    def observe(self,side):
        with self._lock:
            check(type(side) is str and side in board.SIDES,"SEAT")
            who,actions = self._choices()
            own = {}
            if self._record:
                s = self._record["cycles"][-1]["after"]
                own = {u["key"]:dict(account=u["account"],at=u["at"],remaining=s["toe"][u["key"]],
                                     engaged=bool(u["engaged"])) for u in s["segment"]["units"] if u["side"]==side}
            view = dict(own=own,version=self.version,closed=self._closed,
                        candidates=[dict(action=act,args=[]) for act in actions] if who==side else [])
            if who==side=="CW":
                view["retreat"] = self._pending["cycles"][-1]["results"][0]["result"]["result"]["retreat"]
            return deepcopy(view)

    def submit(self,cmd,version,side,action,args):
        with self._lock:
            who,choices = self._choices()
            check(type(side) is str and who==side and board.token(cmd) and (side,cmd) not in self._ids
                  and type(version) is int and version==self.version,"AUTHORITY")
            check(type(action) is str and action in choices and type(args) is list and not args,"CHOICE")
            pending,record = self._pending,self._record
            closed = True
            if action in ("FIRST","LATE"):
                record = play_g.run(self._ctx,action.lower())
            elif action in ("WEST_FIRST","EAST_FIRST"):
                record = play_g.run(self._ctx,"dual",swap=action=="EAST_FIRST")
            elif action=="AGAIN":
                previous = record["cycles"] if record else []
                proposal = play_g.run(self._ctx,"series",rounds=len(previous)+1)
                check(proposal["cycles"][:-1]==previous,"PREFIX")
                last = proposal["cycles"][-1]
                if last["results"][0]["result"]["result"]["retreat"]:
                    pending = proposal
                    closed = False
                else:
                    record = proposal
                    closed = len(record["cycles"])==3
            elif action in ("WITHDRAW","REFUSE"):
                record = pending if action=="WITHDRAW" else play_g.run(
                    self._ctx,"series",rounds=len(pending["cycles"]),refuse=True)
                check(record["cycles"][:-1]==pending["cycles"][:-1],"CHOICE_PREFIX")
                pending = None
            else:
                check(action=="END" and record is not None,"END")
            candidate = pending or record
            audit_g.verify(self._ctx,candidate)
            # Only commit the actual played prefix. The optional terminal
            # ACK/END transitions remain provisional until that choice is made.
            value = candidate["hash"] if closed else candidate["cycles"][-1]["hash"]
            row = dict(id=cmd,actor=side,version=version,action=action,args=[],prev=self._tip,
                       value=value,closed=closed)
            tip = digest(row)
            self._events.append(row|dict(hash=tip))
            self._ids.add((side,cmd))
            self._tip,self._record,self._pending,self._closed = tip,record,pending,closed
            return dict(id=cmd,version=version+1,closed=closed)


def replay(ctx,family,events):
    check(type(events) is list and 1<=len(events)<=4,"LENGTH")
    s = Session(ctx,family)
    for e in events:
        check(type(e) is dict,"SCHEMA")
        s.submit(e.get("id"),e.get("version"),e.get("actor"),e.get("action"),e.get("args"))
        check(digest(e)==digest(s.events[-1]),"REPLAY")
    s.result()
    return s.tip
