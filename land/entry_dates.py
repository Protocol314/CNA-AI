"""EA. Reconcile direct first arrivals, keeping context and swaps off the track."""
from copy import deepcopy
import re

from . import initial
from .entry_identity import _arrays,_date,_position
from .kernel import SIDES,digest,integer,require,token


def read(text,*,sheet):
    """OA uses OS/GT. Reinforcement tracks use GT/OS. No implicit clock."""
    require(type(sheet) is bool and type(text) is str and
            re.fullmatch(r"[1-9][0-9]{0,2}/[1-9][0-9]{0,2}",text),"EA_CLOCK")
    result=list(map(int,text.split("/")))
    if sheet:
        result.reverse()
    require(_date(result),"EA_RANGE")
    return result


def _loc(x):
    return type(x) is list and len(x)==4 and token(x[0]) and _position(x[1:])


def _stamp(x):
    return _date(x) and x!=[1,1]


def _reading(x):
    require(type(x) is list and len(x)==6 and _loc(x[0]) and
            (x[1] is None or _stamp(x[1])) and x[5] in ("DIRECT","PARENT","EXCHANGE")
            and (x[2:5]==[None,None,None] or _loc(x[2]) and integer(x[3],1)
                 and _stamp(x[4])),"EA_SCAN")


def _check(v):
    require(type(v) is dict and v.keys()=={"proof","index","readers","first","second","events"}
            and initial._hash(v["proof"]) and type(v["readers"]) is list and len(v["readers"])==2
            and all(map(initial._hash,v["readers"])) and len(set(v["readers"]))==2
            and all(type(v[k]) is dict for k in ("index","first","second","events"))
            and v["index"] and v["index"].keys()==v["first"].keys()==v["second"].keys()
            and set(_arrays(v["first"])).isdisjoint(_arrays(v["second"])),"EA_FRAME")
    faces,locations,actors=set(),set(),{}
    for k,p in v["index"].items():
        require(token(k) and type(p) is dict and p.keys()=={"face","side","locator","printed",
                "prior","parent","exchange","errata"} and token(p["face"]) and p["face"] not in faces
                and _loc(p["locator"]) and tuple(p["locator"]) not in locations and p["side"] in SIDES
                and all(p[t] is None or _stamp(p[t]) for t in ("printed","prior"))
                and type(p["errata"]) is list and all(map(token,p["errata"]))
                and (p["parent"] is None or token(p["parent"]) and p["parent"] not in v["index"])
                and (p["exchange"] is None or token(p["exchange"]) and
                     p["exchange"] not in (k,p["parent"])),"EA_INDEX")
        locations.add(tuple(p["locator"]))
        faces.add(p["face"])
        _reading(v["first"][k])
        _reading(v["second"][k])
        for actor in (k,p["parent"]):
            if actor is not None:
                require(actors.setdefault(actor,p["side"])==p["side"],"EA_FORCE")
    rows,mentions={},set()
    for key,e in v["events"].items():
        require(token(key) and type(e) is dict and e.keys()=={"actor","side","locator","ordinal",
                "kind","at"} and token(e["actor"]) and e["actor"] in actors
                and actors[e["actor"]]==e["side"] and _loc(e["locator"]) and integer(e["ordinal"],1)
                and e["kind"]=="arrive" and _stamp(e["at"]),"EA_EVENT")
        loc=tuple(e["locator"])
        point=(loc,e["ordinal"])
        signature=[e["side"],e["at"]]
        require(point not in mentions and loc not in locations
                and rows.setdefault(loc,signature)==signature,"EA_SOURCE")
        mentions.add(point)


def _reason(p,first,second,ids):
    if first!=second:
        return "READING"
    if p["errata"]:
        return "ERRATA"
    if first[:2]!=[p["locator"],p["printed"]]:
        return "SHEET"
    if len(ids)>1:
        return "MULTIPLE"
    if p["exchange"]:
        if not ids and first[2:]==[None,None,None,"EXCHANGE"] and p["printed"] is p["prior"] is None:
            return "EXCHANGE"
        return "CONFLICT"
    if not ids:
        return "ABSENT"
    _,e=ids[0]
    parent=e["actor"]==p["parent"]
    if first[2:]!=[e["locator"],e["ordinal"],e["at"],"PARENT" if parent else "DIRECT"]:
        return "TRACK"
    if p["printed"] is None:
        return "SHEET"
    if p["prior"]!=(None if parent else e["at"]):
        return "PRIOR"
    return "PARENT" if parent else None


def _ordinal(at):
    return (at[0]-1)*3+at[1]-1


def resolve(v,*,expected):
    """Apply only direct, unopposed named arrivals in this date review."""
    require(digest(v)==expected,"EA_PIN")
    _check(v)
    by={}
    for event,e in v["events"].items():
        by.setdefault(e["actor"],[]).append((event,e))
    entries,named,pending={},{},[]
    for k,p in sorted(v["index"].items()):
        ids=by.get(k,[])+by.get(p["parent"],[])
        reason=_reason(p,v["first"][k],v["second"][k],ids)
        event=at=shift=None
        different=[]
        if reason:
            pending.append(k)
        else:
            event,e=ids[0]
            at=e["at"]
            named[event]=k
            a,b=map(_ordinal,(p["printed"],at))
            shift=b-a
            different=[[i//3+1,i%3+1] for i in range(min(a,b),max(a,b))]
        entries[k]=dict(face=p["face"],printed=deepcopy(p["printed"]),at=deepcopy(at),
                        event=event,reason=reason,
                        shift=shift,different=different)
    data=dict(entries=entries,named=named,pending=pending,proof=expected,
              activated=False,strict="UNRESOLVED")
    return data|dict(seal=digest(data))
