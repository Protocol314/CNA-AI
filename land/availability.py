"""CK. Post-schedule presence windows in a closed service trial.

These are statements about the obligations ledger, never an on-map location.
"""
from bisect import bisect_right
from dataclasses import dataclass

from . import service
from .kernel import digest, integer, require, token
from .schedule import _date


def _tick(at):
    _date(at)
    return 3*(at[0]-1)+at[1]-1


def month(weeks,when):
    """Require a full four-week month in a continuous game calendar."""
    require(type(weeks) is list and 0<len(weeks)<=111 and type(when) is list and len(when)==2
            and all(integer(q,1) for q in when) and when[1]<=12,"CK_MONTH")
    index,previous = [],None
    for i,d in enumerate(weeks,1):
        require(type(d) is list and len(d)==3 and all(integer(j,1) for j in d)
                and d[1]<=12 and d[2]<=4,"CK_WEEK")
        current = d[0]*48+4*(d[1]-1)+d[2]
        require(previous is None or previous+1==current,"CK_CALENDAR")
        if d[:2]==when:
            index.append(i)
        previous = current
    require(len(index)==4,"UNRESOLVED_CK_MONTH")
    return [index[0],1],[index[-1],3]


def _state(entries,t):
    i = bisect_right(entries,t,key=lambda v:v[0])
    return entries[i-1][1] if i else "BEFORE"


@dataclass(frozen=True,slots=True)
class Window:
    schedule: tuple
    note: tuple

    def at(self,when,basis="AGREE"):
        t = _tick(when)
        require(basis in ("SCHEDULE","NOTE","AGREE"),"CK_POLICY")
        actual,variant = _state(self.schedule,t),_state(self.note,t)
        if basis == "NOTE":
            return variant
        if basis == "SCHEDULE" or variant == actual:
            return actual
        return "UNRESOLVED"


def _states(units,events,plan):
    out = {k:[(_tick(u["first"]),"HELD" if u["hold"] else "PRESENT","")]
           for k,u in units.items()}
    for e,row in zip(events,plan,strict=True):
        t = _tick(e["at"])
        for field,state in (("departed","AWAY"),("lost","LOST"),("returned","PRESENT")):
            for k in row[field]:
                prev,status,key = out[k][-1]
                require(prev<t or not key and prev==t,"CK_ORDER")
                if field == "returned":
                    require(status=="AWAY" and key==row[field][k],"CK_PRIOR")
                else:
                    require(status=="PRESENT","CK_ABSENT")
                out[k].append((t,state,e["id"]))
    return out


def compare(v,*,expected):
    """Only a terminal obligation may be retimed under the same-success assumption."""
    require(type(v) is dict and v.keys()=={"book","changes"} and digest(v)==expected
            and type(v["changes"]) is list,"CK_INPUT")
    book = v["book"]
    plan = service._compile(book)
    units,events = book["units"],book["events"]
    scope = service._members(units)
    schedule = _states(units,events,plan)
    variant = {k:list(values) for k,values in schedule.items()}
    selected = set()
    for entry in v["changes"]:
        require(type(entry) is dict and entry.keys()=={"event","leader","at"}
                and token(entry["event"]) and token(entry["leader"]),"CK_CLAIM")
        leader,change = entry["leader"],_tick(entry["at"])
        e = next((e for e in events if e["id"]==entry["event"]),None)
        require(e and e["kind"]=="withdraw" and leader in units and not units[leader]["parent"]
                and not units[leader]["hold"] and len(scope[leader])>1
                and e["target"] in (leader,units[leader]["group"])
                and not selected.intersection(scope[leader])
                and scope[leader] <= service._scope(e,scope,units),"CK_SCOPE")
        old = _tick(e["at"])
        require(change != old and schedule[leader][-1][2]==e["id"],"CK_TERMINAL")
        # An empty withdrawal or return may become effective after a retiming.
        # Check the full target sets, including earlier withdrawals from stock.
        require(not any(other["id"]!=e["id"] and _tick(other["at"])>=min(old,change)
                        and scope[leader] & service._scope(other,scope,units)
                        for other in events),"CK_INTERSECTION")
        selected.update(scope[leader])
        for k in scope[leader]:
            trail = schedule[k]
            t,state,source = trail[-1]
            if source != e["id"]:
                # A previous removal or a hold is not released by a changed deadline.
                require(state in ("HELD","AWAY","LOST") and t < min(change,old)
                        and all(r[2] != e["id"] for r in trail),"CK_NOT_TERMINAL")
                continue
            require(t==old and state in ("AWAY","LOST") and trail[-2][0]<min(change,old)
                    and trail[-2][1]=="PRESENT","CK_PRIOR")
            # A missed deadline cannot be assumed to fail under a new date.
            variant[k][-1] = (change,"AWAY" if state=="AWAY" else "UNRESOLVED",source)
    return {k:Window(tuple(row),tuple(variant[k])) for k,row in schedule.items()}
