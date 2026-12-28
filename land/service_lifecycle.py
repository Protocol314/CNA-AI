"""EG. Merge a closed service projection with first appearances and renamed pieces."""
from bisect import bisect_right
from copy import deepcopy

from . import availability,counter_exchanges,initial,muster_calendar,service
from .entry_identity import _date
from .kernel import canonical,digest,require,token


def _swaps(v,census):
    cp=v["exchange"]
    result=counter_exchanges.release(cp,expected=digest(cp))
    src=cp["start"]["source"]
    rows=v["muster"]["rows"]
    require({k:x["unit"] for k,x in src["cards"].items()}==v["muster"]["change"]
            and set(result["pending"].values())<={"CONDITION"},"EG_CARDS")
    for key,p in src["units"].items():
        unit=census["units"].get(key)
        require(unit and unit["side"]==p["side"] and unit["at"]==p["first"]
                and unit["faces"]==[p["face"]] and p["state"]=="LIVE","EG_SOURCE")
    for label,c in src["cards"].items():
        require(rows[label]["stamp"]==c["at"] and rows[label]["faces"]==[c["face"]],"EG_STAMP")
    return src,result


def _service_history(v,census,src):
    book=v["book"]
    trial=dict(book=book,changes=v["changes"])
    windows=availability.compare(trial,expected=digest(trial))
    units=book["units"]
    rows=v["muster"]["rows"]
    successors=census["successors"]
    packet=v["muster"]
    blocked=set(rows)|set(census["faces"])|set(packet["orders"])|set(packet["secondary"])
    groups={p["group"] for p in units.values()}
    actions={e["id"] for e in book["events"]}
    moves=set(src["transfers"])
    require(not blocked.intersection(groups|actions|moves)
            and not actions.intersection(groups|moves|packet["tables"].keys())
            and not moves.intersection(groups|packet["tables"].keys())
            and all(packet["tables"].get(k,"CW")=="CW" for k in groups),"EG_IDENTIFIERS")
    for k,u in units.items():
        require(k in census["units"] or k in src["cards"] and src["cards"][k]["at"] is not None,
                "EG_NO_PROXY")
        p=rows[k]
        require(p["side"]=="CW" and p["stamp"]==u["first"]
                and sorted(p["faces"])==sorted(u["faces"]),"EG_MATCH")
        if k in src["units"] or k in src["cards"]:
            require(not u["hold"],"UNRESOLVED_EG_HELD")
    # The old and new labels have separate rows in the historical source.
    # Only the new one may bear service obligations after a recorded change.
    scope=service._members(units)
    actual={}
    for e in book["events"]:
        ids=service._scope(e,scope,units)
        require(not ids.intersection(successors),"UNRESOLVED_EG_OLD_ORDER")
        new=ids.intersection(src["cards"])
        if not new:
            continue
        target=e["target"]
        require(new=={target} and e["at"]>units[target]["first"] and not units[target]["hold"],
                "EG_RENAMED")
        if e["kind"]=="withdraw":
            require(target in e["checks"],"EG_NO_CHECK")
            prior,check=None,e["checks"][target]
        else:
            require(len(e["prior"])==1,"EG_PREVIOUS")
            prior,check=e["prior"][0],None
        actual[e["id"]]=dict(target=target,at=e["at"],prior=prior,check=check)
    require(canonical(actual)==canonical(src["service"]),"EG_RECEIPTS")
    return windows


def _view(stream,t):
    i=bisect_right(stream,t,key=lambda x:x[0])
    if not i:
        return ["BEFORE",None]
    _,state,receipt=stream[i-1]
    return [state,receipt if state=="AWAY" else None]


def _events(unit,key,heir,when,windows):
    if not unit["at"]:
        return [[0,None,["HELD",None],["HELD",None]]]
    start=availability._tick(unit["at"])
    change=availability._tick(when) if when else None
    periods={0,start}
    if change is not None:
        require(change>start,"EG_SWAP_TIME")
        periods.add(change)
    for target in (key,heir):
        if target in windows:
            w=windows[target]
            periods.update(row[0] for row in w.schedule+w.note)
    result=[]
    for t in sorted(periods):
        current=heir if change is not None and t>=change else key
        if t<start:
            current=None
            a,b=["BEFORE",None],["BEFORE",None]
        elif current in windows:
            w=windows[current]
            a,b=_view(w.schedule,t),_view(w.note,t)
            require("BEFORE" not in (a[0],b[0]),"EG_GAP")
        else:
            a,b=["PRESENT",None],["PRESENT",None]
        values=[current,a,b]
        if not result or result[-1][1:]!=values:
            result.append([t,*values])
    return result


def compile_history(v,*,expected,policy="AGREE"):
    """Only dates of documented status changes are stored."""
    require(type(v) is dict and v.keys()=={"muster","proof","book","exchange","changes"}
            and initial._hash(v["proof"]) and digest(v)==expected,"EG_PIN")
    calendar=v["muster"]
    census=muster_calendar.resolve(calendar,expected=digest(calendar),policy=policy)
    src,swaps=_swaps(v,census)
    windows=_service_history(v,census,src)
    entries={}
    for k,u in sorted(census["units"].items()):
        heir=census["successors"].get(k)
        when=swaps["changes"].get(heir)
        entries[k]=_events(u,k,heir,when,windows)
    for change in src["transfers"].values():
        t=availability._tick(change["at"])
        for k in (change["unit"],change["parent"]):
            trail=entries[k]
            _,current,a,b=trail[bisect_right(trail,t,key=lambda row:row[0])-1]
            require(current and a[0]==b[0]=="PRESENT","UNRESOLVED_EG_TRANSFER")
            if current in windows:
                w=windows[current]
                require(not any(time==t and receipt for time,_,receipt in w.schedule+w.note),
                        "UNRESOLVED_EG_CONCURRENT")
    faces={k:p["faces"].copy() for k,p in calendar["rows"].items()
           if k in entries or k in src["cards"]}
    r=dict(spans=entries,faces=faces,policy=policy,proof=expected,entry=census["seal"],
           changes=swaps["seal"],pending_swaps=sorted(swaps["pending"]),activated=False,
           strict="UNRESOLVED")
    return r|dict(seal=digest(r))


class Timeline:
    """Detached, indexed host view for repeated queries against one checked history."""
    def __init__(self,h,*,expected):
        require(type(h) is dict and h.get("seal")==expected
                and digest({k:p for k,p in h.items() if k!="seal"})==expected,"EG_HISTORY")
        self._spans=deepcopy(h["spans"])
        self._faces=deepcopy(h["faces"])

    def at(self,key,when,mode="AGREE"):
        require(token(key) and key in self._spans and _date(when)
                and mode in ("AGREE","SCHEDULE","NOTE"),"EG_WHEN")
        t=availability._tick(when)
        rows=self._spans[key]
        _,current,schedule,note=rows[bisect_right(rows,t,key=lambda r:r[0])-1]
        if mode=="AGREE" and note!=schedule:
            state,receipt="UNRESOLVED",None
        else:
            state,receipt=note if mode=="NOTE" else schedule
        return dict(current=current,faces=self._faces[current].copy() if current else [],
                    state=state,custody=receipt)


def at(h,key,when,mode="AGREE"):
    """Convenience for trusted local outputs. Use Timeline with a prior pin across boundaries."""
    require(type(h) is dict,"EG_VIEW")
    return Timeline(h,expected=h.get("seal")).at(key,when,mode)
