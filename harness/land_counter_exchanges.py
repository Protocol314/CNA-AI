"""ED. Follow independently checked replacements through ordered service events."""
from copy import deepcopy
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_calendar import ledger
from land_mixed import _read
from land_opening_links import _where
from land_season_clock import raw
from land_siting import index,archive,sources
from land_entry_dates import _AX
from land import engine,entry_dates,counter_exchanges as m
from land.kernel import digest,canonical,require


_EB="cb335cf6e14cb450d764634fcf507bd91294ee3c4165244487e2df5777d1dd4c"
_PINS={
    "first":"20eb4af2f449813b0dea6485e122da62e898d4de7d9e86a657672950ffac86d4",
    "second":"b9aa6a8b9e73b3191d1bdcfe1352fe4c947ae31d5207fdb4ee061dc61f03e46f",
}


def _readings():
    left,right=[_read("p2-ed/"+name,pin) for name,pin in _PINS.items()]
    a,b=left["values"],right["values"]
    pairs=[[k,u,entry_dates.read(text,sheet=True) if text else None] for k,u,text in a["pairs"]]
    orders=[entry_dates.read(x,sheet=False) for x in a["service"]]
    first=dict(a,pairs=pairs,service=orders)
    require(left["reader"]=="first" and right["reader"]=="second"
            and canonical(first)==canonical(b) and not b["grant"],"ED_READERS")
    return first


def inputs():
    a=_readings()
    evidence=sources()
    oa=index("oa")
    view=archive("AX",_AX)[0]
    parents=archive("EB",_EB)[0]
    events,subjects,faces,_=ledger()
    by={_where(x["locator"]):x["subject"] for x in oa.values() if x["role"]=="PRIMARY"}
    time=raw()
    units,cards={},{}
    names={}

    def physical(loc):
        k=by[loc]
        p=view[k]
        f=faces[p["physical"]]
        require(f["primary"] and f["status"]=="AGREE" and f["subject"]==k
                and p["side"]==subjects[k]["side"]==oa[p["row"]]["side"] and p["at"]==oa[p["row"]]["at"]
                and not p["activated"] and _where(oa[p["row"]]["locator"])==loc,"ED_FACE")
        names[loc]=k
        return k,p

    def member(loc,host=None):
        k,p=physical(loc)
        require(p["at"] and not p["hold"] and k not in units,"ED_ROSTER")
        if p["direct"]:
            e,=[x for x in events if x["id"]==p["direct"]]
            require(e["subject"]==k and e["kind"]=="arrive" and e["at"]==p["at"],"ED_FIRST")
        elif p["at"]==[1,1]:
            require(p["groups"],"ED_START")
        else:
            b=parents["entries"][k]
            require(b["at"]==p["at"] and b["basis"]=="GROUP","ED_GROUP")
        # A synthetic balance accompanies the private identity. No asset is inferred.
        units[k]=dict(side=p["side"],face=p["physical"],first=p["at"],parent=host,
                      toe=1,state="LIVE",carry=digest([k,p["physical"],"trial"]))
        return k

    div,gun,bde,motor=a["pairs"]
    division=member(div[0])
    battery=member(gun[0],division)
    brigade=member(bde[0])
    support=member(motor[0])
    lead=member(a["trigger"][0])
    other=member(a["also"])
    require(a["trigger"][1]==div[0] and len(units)==6,"ED_HOST")
    observed=[]
    for previous,new,at in a["pairs"]:
        k,p=physical(new)
        uid=names[previous]
        require(p["at"]==at and p["side"]==units[uid]["side"]
                and not p["direct"] and not p["groups"] and k not in units,"ED_FACE_TIME")
        if at:
            observed.append(time["dates"][at[0]-1][:2])
        cards[k]=dict(unit=uid,face=p["physical"],at=at,
                      lead=None if at else lead,host=None if at else division,
                      authority=digest([_PINS,previous,new,at]))
    successor=names[bde[1]]
    require(observed==a["months"] and parents["entries"][successor]["reason"]=="SWAP"
            and successor in parents["pending"] and not cards[names[gun[1]]]["at"],"ED_CONCORDANCE")
    linked=[x for x in events if x["kind"]=="replace"]
    depart,back=[x for x in events if x["subject"]==successor and x["kind"] in ("withdraw","return")]
    old,new=[next(x for x in linked if x["subject"]==k) for k in (brigade,successor)]
    require(len(linked)==2 and old["row"]==new["row"] and old["at"]==new["at"]==bde[2]
            and [old["at"],depart["at"],back["at"]]==a["service"]
            and back["requires_actual_withdrawal"] and depart["review"]=="AFTER_REPLACEMENT"
            and all("REPLACEMENT_ONLY" in e["flags"] for e in linked)
            and depart["predecessors"]==[new["id"]] and back["predecessors"]==[depart["id"]]
            and not any(x["applied"] for x in [old,new,depart,back]),"ED_SEQUENCE")
    orders={depart["id"]:dict(target=successor,at=depart["at"],prior=None,check=[True,3,4]),
            back["id"]:dict(target=successor,at=back["at"],prior=depart["id"],check=None)}
    moves={q:dict(unit=u,parent=division,at=div[2]) for q,u in
           (("formation",lead),("support",other))}
    v=dict(proof=digest([evidence,_AX,_EB,_PINS,time["proof"],old,new,depart,back]),
           units=units,cards=cards,transfers=moves,service=orders)
    return v,[names[p[1]] for p in a["pairs"]],[depart["id"],back["id"]]


def _trial(v,priority):
    g=engine.Engine(m.name,m.opening(v,expected=digest(v)),13)
    seals=[]
    for side in priority:
        while g.candidates(side):
            (action,args),=g.candidates(side)
            g.submit(f"settle{g.version}",g.version,side,action,args)
            seals.append(digest(g.state["roster"]))
    cp=g.checkpoint()
    r=m.release(cp,expected=digest(cp))
    require(r["strict"]=="UNRESOLVED" and not r["activated"] and not cp["record"]["cursor"]
            and all((p["carry"],p["toe"])==(v["units"][k]["carry"],v["units"][k]["toe"])
                    for k,p in r["roster"].items()),"ED_CARRY")
    return cp,r,seals


def run():
    packet,aliases,sequence=inputs()
    root,gun,bde,support=aliases
    depart,back=sequence
    host=packet["cards"][root]["unit"]
    sub=packet["cards"][gun]["unit"]
    lead=packet["cards"][gun]["lead"]
    unit=packet["cards"][bde]["unit"]
    base={k:c["at"] for k,c in packet["cards"].items() if c["at"]}
    records=[packet,aliases,sequence]
    swaps=successful=commands=held=0
    for linked in (True,False):
        for ready in (True,False):
            for n in (0,1):
                v=deepcopy(packet)
                if not linked:
                    del v["transfers"]["formation"]
                v["service"][depart]["check"][0]=ready
                v["units"][host]["toe"]=n
                one,r,first=_trial(v,["CW","AX"])
                two,other,second=_trial(v,["AX","CW"])
                require(canonical(r)==canonical(other) and first[-1]==second[-1],"ED_PRIORITY")
                expected=base|({gun:base[root]} if linked else {})
                require(r["changes"]==expected and r["pending"]==({} if linked else {gun:"CONDITION"})
                        and r["returns"]==({back:depart} if ready else {})
                        and r["roster"][unit]["state"]==("LIVE" if ready else "LOST")
                        and r["roster"][sub]["parent"]==(lead if linked else host)
                        and r["roster"][lead]["parent"]==(host if linked else None)
                        and len(r["retired"])==len(expected),"ED_SNAPSHOT")
                swaps+=len(expected)
                successful+=int(ready)
                commands+=len(first)+len(second)
                held+=len(r["pending"])
                records.append([one,two,r,first,second])
    return dict(anchor=digest(records),physical=len(aliases)+len(packet["units"]),
                identities=len(packet["units"]),dated=len(base),conditional=len(aliases)-len(base),
                cases=len(records)-3,replays=(len(records)-3)*2,commands=commands,
                changes=swaps,untriggered=held,returns=successful,added=0,
                activated=0,strict_grants=0),records
