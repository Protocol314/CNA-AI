"""DZ. Match direct counter addenda, a corrected date and independent controls."""
from copy import deepcopy
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_mixed import _read
from land_siting import archive,index,sources
from land_opening_links import _where
from land_first_line import inputs as prior,_trial
from land import entry_identity as m,first_line
from land.kernel import canonical,digest,require

_DY="1579c7c090f4e12ac78284c958f389fc7ed49248d1ffc1291e25dde4d01df9c5"
_BK="5ecf86902a8781933ab09b899d50df949041642eca005cf0149da410e89be714"
_DQ="4e03cb5f5428db9166ffd5a3c4743bdb8fe6368d8674a82e100f20acc4cc9341"
_PINS={
    "first":"2f89a3f603751204fb7e24ad881ffb51f361d3b7bc047ffc784e71aa0407c4d2",
    "second":"81b2cf0b69c4814530d5bafb93c542ba1e4d83131ec65fcf2fb62ca5b813b2c0",
}


def _first(rows):
    out={}
    for loc,pos,tag,post,rank,icon,hq,name,short,symbol,bar,date,change in rows:
        at=[1,1] if date=="D" else list(reversed(list(map(int,date.split("/"))))) if date else None
        key=".".join(map(str,pos))
        require(key not in out,"DZ_DUPLICATE")
        out[key]=[loc,[tag,post,rank,icon,hq],[name,short,post,rank,symbol,bar,at],change]
    return out


def _source():
    a,b=[_read("p2-dz/"+k,p) for k,p in _PINS.items()]
    first,second=_first(a["values"]),b["values"]
    require([a["reader"],b["reader"]]==list(_PINS) and len(first)==8
            and canonical(first)==canonical(second),"DZ_INDEPENDENT")
    faces=index("faces")
    chips={".".join(map(str,p["position"])):p for p in faces.values() if p["primary"]}
    require(len(chips)==sum(f["primary"] for f in faces.values()),"DZ_UNIQUE")
    units,events,oa=index("subjects"),index("events"),index("oa")
    decisions=index("register",13)
    chosen=archive("BK",_BK)[0]["proposed"]
    dq=archive("DQ",_DQ)[0]["units"]
    scope,permissions={},{}
    views=[{},{}]
    for key,(ref,piece,line,change) in first.items():
        face=chips[key]
        k=face["subject"]
        u=units[k]
        src=oa[u["entry"]["oa"]]
        require(src["subject"]==k and src["role"]=="PRIMARY" and face["id"]==u["entry"]["face"]
                and _where(src["locator"])==ref and k not in scope,"DZ_PAIRS")
        use="FUTURE"
        if k in dq:
            require(dq[k]["face"]==face["id"],"DZ_ACTIVE")
            use="NAVAL" if dq[k]["level"] is None else "OPENING"
        log=[[i,events[i]["kind"],events[i]["at"]] for i in u["event_ids"]
             if events[i]["kind"] in ("initial","arrive")]
        require(all(events[i]["subject"]==k for i,_,_ in log),"DZ_ACTOR")
        scope[k]=dict(face=face["id"],position=face["position"],locator=src["locator"],
                      legacy=src["at"],expected=u["entry"]["at"],events=log,use=use)
        if use=="OPENING" and not log:
            require(chosen[k]["physical"]==face["id"] and u["entry"]["basis"]=="OA_DEPLOYED",
                    "DZ_PLACED")
            scope[k]["deployment"]=digest([_BK,chosen[k]])
        changes=[]
        if change:
            note="OA-3" if change=="OA-3" else "COUNTER-"+change[0]
            rule=decisions[note]
            require(not rule["applied"] and rule["strict"]=="UNRESOLVED"
                    and face["reread"]==("OA-3" if note=="OA-3" else "COUNTER-"+change),
                    "DZ_FILTER")
            if change=="OA-3":
                scan=src["recheck"]
                require(rule["status"]=="SUPPORTED" and scan["at"]==line[6]
                        and scan["at"]!=src["at"] and scan["initial"]==log[0][0]
                        and scan["subject"]==k and not scan["applied"],"DZ_OA")
                edit=["date",line[6],[1,1]]
            elif change=="2A":
                require(rule["status"]=="SPLIT" and dq[k]["hq"],"DZ_HEAD")
                edit=["stripe",False,True]
            else:
                require(change in ("7A","7B") and rule["status"]=="SPLIT","DZ_AT")
                edit=["symbol","gun","at"]
            permissions[change]=[k,face["id"],*edit]
            changes.append([change,*edit])
        else:
            require(src["at"]==line[6] or use=="NAVAL" and line[6] is None,"DZ_NO_EDITS")
        for idx,reading in enumerate((first,second)):
            _,token,body,_=reading[key]
            views[idx][k]=deepcopy(dict(face=face["id"],position=face["position"],
                                locator=src["locator"],piece=token,line=body,patches=changes))
    require({k for k,x in dq.items() if "IDENTITY" in x["issues"]}==
            {k for k in scope if k in dq and faces[dq[k]["face"]]["status"]!="AGREE"},"DZ_ALL")
    return dict(index=scope,first=views[0],second=views[1],authorized=permissions,
                readers=list(_PINS.values()),proof=digest([sources(),decisions,_DQ,_DY]))


def _contrast(v,corrected):
    out=[]
    target=v["authorized"]["OA-3"][0]
    prev=v["index"][target]
    key=prev["events"][0][0]
    r=corrected["entries"][target]
    require(r["status"]=="JOINED" and r["at"]==[1,1] and r["events"]==[key]
            and r["legacy"]!=r["printed"] and r["printed"]!=r["at"],"DZ_EFFECT")
    for ticket,(k,*_) in v["authorized"].items():
        w=deepcopy(v)
        del w["authorized"][ticket]
        for side in ("first","second"):
            w[side][k]["patches"]=[]
        check=m.resolve(w,expected=digest(w))
        require(set(check["pending"])==set(corrected["pending"])|{k},"DZ_MINIMAL")
        out.append(check["seal"])
    for i,when in enumerate((r["legacy"],r["printed"])):
        w=deepcopy(v)
        w["index"][target]["events"].append(["probe"+str(i),"arrive",when])
        check=m.resolve(w,expected=digest(w))
        require(check["entries"][target]["reason"]=="EVENT" and target not in check["opening"],
                "DZ_TWICE")
        out.append(check["seal"])
    return target,out


def inputs():
    v=_source()
    r=m.resolve(v,expected=digest(v))
    require(len(r["pending"])==1 and r["entries"][r["pending"][0]]["reason"]=="DATE"
            and v["index"][r["pending"][0]]["use"]=="FUTURE"
            and len(r["opening"])==4,"DZ_SEPARATE")
    target,trials=_contrast(v,r)
    data,new=prior()
    previous=archive("DY",_DY)[1]
    ready={}
    for name,w in data.items():
        plan=new[name]["plan"]
        row=w["by"][target]
        blocked={k:uid if not plan["units"][k]["holds"] else None
                 for k,uid in w["historical"].items()}
        alt=w|dict(historical=blocked)
        state=first_line.opening(alt,expected=digest(alt))
        require(previous[name]==[digest(state),[row]] and not state["cards"][row]["targets"],
                "DZ_HOLD")
        for k in r["opening"]:
            require(r["entries"][k]["face"]==plan["units"][k]["physical"],"DZ_RECIPIENT")
            blocked[k]=r["entries"][k]["face"]
        ready[name]=w|dict(historical=blocked,proof=digest([r["seal"],w["proof"],name]))
    return v,r,trials,target,ready,new


def run():
    v,r,trials,target,ready,new=inputs()
    records={}
    summary={}
    for i,(name,w) in enumerate(sorted(ready.items())):
        cp,out=_trial(w,new[name]["plan"],2*i+1)
        row=w["by"][target]
        require(list(cp["start"]["cards"][row]["targets"])==[target]
                and out["recipients"][target]==w["lines"][row]["counts"],"DZ_HANDOFF")
        records[name]=[cp,out]
        summary[name]=dict(receipts=len(cp["record"]["events"]),withheld=sum(
                           x is None for x in w["historical"].values()))
    batch=[r,v,trials,records]
    return dict(anchor=digest(batch),reviewed=len(r["entries"]),opening=len(r["opening"]),
                name_only=sum(x["label"]=="NAME_ONLY" for x in r["entries"].values()),
                pending=len(r["pending"]),applied=len(v["authorized"]),contrasts=len(trials),
                layouts=summary,activated=0,strict_grants=0),batch
