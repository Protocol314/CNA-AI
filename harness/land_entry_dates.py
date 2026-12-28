"""EA. Re-read competing day stamps from two sources and both print orders."""
from copy import deepcopy
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_mixed import _read
from land_siting import archive,index,sources
from land_opening_links import _where
from land import entry_dates as m
from land.kernel import canonical,digest,require

_AX="15448a99eb653d150122951e9418c5e96ad431bb6a9d0e58e9a45204d681dcf9"
_DZ="68e92eb482787ad147f616acbbceabf167046885919c4daf6081724e4b8e4d92"
_PINS={
    "first":"3a4e9c3ee6fdfc7878d89c5bf7051ec01341100cae411673140159b699f1cf2b",
    "second":"d8a51156e813a7a82d168870dd78493d098be774ad936ebd1849aee029d43ee2",
}


def _source():
    a,b=[_read("p2-ea/"+k,p) for k,p in _PINS.items()]
    first={}
    for ref,date,track,stamp,role in a["values"]:
        require(ref not in first,"EA_DUPLICATE")
        first[ref]=[m.read(date,sheet=True) if date else None,track.rsplit(".",1)[0] if track else None,
                    m.read(stamp,sheet=False) if stamp else None,role]
    second=b["values"]
    require([a["reader"],b["reader"]]==list(_PINS) and len(first)==9 and
            canonical(first)==canonical(second),"EA_INDEPENDENT")
    return first,second,{x[0]:x[2] for x in a["values"]}


_SWAP="56169b8d2b0b2d7d7fc73b133cc6705a1a57268aed1409ca962b466075fc9a8f"


def inputs():
    origin,destination=_read("p2-ea/exchange",_SWAP)["values"]
    first,second,lines=_source()
    base=archive("AX",_AX)[0]
    prior=archive("DZ",_DZ)
    units,faces,oa=index("subjects"),index("faces"),index("oa")
    events,mentions,rows=index("events"),index("mentions"),index("contexts")
    by_location={_where(x["locator"]):x for x in oa.values() if x["role"]=="PRIMARY"}
    before=prior[0]
    corrected=set(prior[1]["authorized"][t][0] for t in prior[1]["authorized"])
    target,=before["pending"]
    expected={k for k in base if units[k]["entry"]["basis"] in ("D05","MISSING","HQ_DATE_NOT_INFERRED")}
    scope,ledger={},{}
    views=[{},{}]
    for loc,(stamp,_,at,mode) in first.items():
        src=by_location[loc]
        k=src["subject"]
        p=base[k]
        uid=p["physical"]
        unit=units[k]
        f=faces[uid]
        ref=unit["entry"]
        require(k not in scope and k not in corrected and p["row"]==src["id"]==ref["oa"]
                and uid==ref["face"] and f["primary"] and f["subject"]==k and f["status"]=="AGREE"
                and unit["side"]==src["side"]==p["side"] and not p["activated"]
                and stamp==src["at"] and p["at"]==ref["at"] and not p["groups"],"EA_LINK")
        role={"D05":"DIRECT","MISSING":"EXCHANGE","HQ_DATE_NOT_INFERRED":"PARENT"}[ref["basis"]]
        require(role==mode and (mode=="DIRECT")==(p["direct"] is not None),"EA_TYPE")
        previous=None
        actor=k
        if mode=="PARENT":
            actor=src["table"]
            extra=unit["identity"]
            require(extra["history"]==units[actor]["event_ids"] and extra["project_parent_at"]==at
                    and events[extra["distinct_event"]]["subject"] not in (k,actor)
                    and not extra["create_event"],"EA_PARENT")
        elif mode=="EXCHANGE":
            require(loc==destination,"EA_SWAP")
            previous=by_location[origin]["subject"]
            require(previous in base and base[previous]["direct"] and base[previous]["side"]==p["side"]
                    and base[previous]["physical"]!=uid,"EA_PREVIOUS")
        scope[k]=dict(side=p["side"],face=uid,locator=src["locator"],printed=stamp,
                      prior=p["at"],parent=src["table"],errata=[],exchange=previous)
        ids=[i for i in unit["event_ids"] if events[i]["kind"] in ("initial","arrive")]
        require(ids==([p["direct"]] if mode=="DIRECT" else []),"EA_CARDINALITY")
        if mode=="PARENT":
            ids=units[actor]["event_ids"]
        require(len(ids)==int(mode!="EXCHANGE"),"EA_EVENTS")
        path=ordinal=None
        for i in ids:
            e=events[i]
            line=rows[e["row"]]
            name=mentions[e["mention"]]
            path,ordinal=line["locator"],name["ordinal"]
            require(i not in ledger and i in line["events"] and name["id"] in line["mentions"]
                    and e["subject"]==name["subject"]==actor and e["kind"]=="arrive"
                    and name["row"]==line["id"] and name["kind"]=="ARRIVE"
                    and name["status"]=="LINK" and name["role"]=="NAMED" and not e["applied"]
                    and e["side"]==name["side"]==line["side"]==p["side"]
                    and at==e["at"]==name["at"]==line["at"] and _where(path)==lines[loc]
                    and e["flags"] in (["D05-R3"],["D05-R4"]),"EA_EVENT_PROOF")
            ledger[i]=dict(side=e["side"],actor=actor,kind=e["kind"],locator=path,ordinal=ordinal,at=at)
        for j,reading in enumerate((first,second)):
            d,book,t,tag=reading[loc]
            require(book==(_where(path).rsplit(".",1)[0] if path else None),"EA_COLUMN")
            views[j][k]=deepcopy([src["locator"],d,path,ordinal,t,tag])
    require(scope.keys()==expected and target in scope and scope[target]["face"]==before["entries"][target]["face"]
            and before["entries"][target]["reason"]=="DATE","EA_ALL")
    v=dict(index=scope,events=ledger,first=views[0],second=views[1],readers=list(_PINS.values()),
           proof=digest([sources(),_AX,_DZ,_SWAP]))
    r=m.resolve(v,expected=digest(v))
    require(len(r["named"])==7 and {r["entries"][k]["reason"] for k in r["pending"]}==
            {"EXCHANGE","PARENT"} and len(r["pending"])==2 and target in r["named"].values()
            and before["entries"][target]["printed"]==r["entries"][target]["printed"]
            and r["entries"][target]["at"]!=before["entries"][target]["printed"],"EA_REVIEW")
    return v,r


def run():
    v,r=inputs()
    clock=[[gt,os] for gt in range(1,112) for os in (1,2,3)]
    scans={}
    for event,k in r["named"].items():
        p=r["entries"][k]
        a,b=p["printed"],p["at"]
        windows=[t for t in clock if (a<=t)!=(b<=t)]
        require(windows and windows==p["different"] and len(windows)==abs(p["shift"])
                and b==v["events"][event]["at"],"EA_VERIFY")
        alt=deepcopy(v)
        del alt["events"][event]
        x=m.resolve(alt,expected=digest(alt))
        require(x["entries"][k]["reason"]=="ABSENT" and x["named"]=={
                i:u for i,u in r["named"].items() if i!=event},"EA_LOST")
        scans[event]=[windows,x["seal"]]
    delta=[r["entries"][k]["shift"] for k in r["named"].values()]
    batch=[r,v,scans]
    return dict(anchor=digest(batch),reviewed=len(v["index"]),direct=len(scans),
                later=sum(n>0 for n in delta),earlier=sum(n<0 for n in delta),
                compared=len(scans)*len(clock),different=sum(map(abs,delta)),
                controls=len(scans),pending=len(r["pending"]),activated=0,strict_grants=0),batch
