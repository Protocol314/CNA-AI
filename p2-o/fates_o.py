"""Server-issued milestones after escape, outside the captor command menu."""
from copy import deepcopy
from custody import check,digest
import escape_o

from events_o import LINKED,REMOTE,CORRIDOR


def run(key,escorts):
    if key in LINKED:
        ident,index,actions = LINKED[key]
        row = next(x for x in escorts if x["id"]==ident)
        state = deepcopy(row["lots"][index])
        source = dict(escort=row["hash"],index=index)
    else:
        n,actions = REMOTE[key]
        state = escape_o.start(CORRIDOR,2,["q7"],"q0",n)
        source = dict(fixture="CLEAR_8",count=n)
    head = dict(id=key,source=source,initial=state)
    tip = digest(head)
    events = []
    for number,(kind,args) in enumerate(actions):
        state = escape_o.event(state,kind,args)
        e = dict(version=number,kind=kind,args=args.copy(),state=state,prev=tip)
        tip = e["hash"] = digest(e)
        events.append(e)
    result = head|dict(events=events,closing=deepcopy(state))
    return result|dict(hash=digest(result))


def examples(escorts):
    return [run(k,escorts) for k in (*LINKED,*REMOTE)]
