"""EU. Reconcile the first scenario's on-time arrivals with independently read markers."""
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_catalog import index
from land_mixed import _read
from land_siting import archive
from land_opening_ready import _PINS as roster
from land_opening_manifest import _SEALS
from land_service_lifecycle import _PINS as history
from land_characteristics import readings as national
from land_weapon_profiles import readings as systems
from land_loadout import _facts
from land_scenarios import _windows
from land import short_entries as m
from land.kernel import canonical,digest,require


_PINS={
    "first":"41dbf345830400c6faea3f594369548ca211cf8e83959dff537d22ca0c5fc303",
    "second":"af1fd48f148922869cedf7046151ab3c43bab37b21724edf0a9129c6e69f2892",
}


_MORALE={
    "p2-ay/context-a":"f929cf50ed8cfd364927d4f00ae65cbaddb7e94b57be07ec6b21ec01f43edd54",
    "p2-e/reading-B":"10c5975009f9b0b55d8157164807d6f424fd0f78fa2b20405dbb3d418f11abf3",
}


def _raw():
    labels=_read("p2-eu/models","e126cac833bca8c1131ede1e033ee81b5dbc01146fba2751b4c4ba340fd12862")
    require(labels["reader"]=="models","EU_MODELS")
    aliases=labels["values"]
    scans=[_read("p2-eu/"+k,p) for k,p in _PINS.items()]
    require([r["reader"] for r in scans]==list(_PINS),"EU_READINGS")
    a,b=[r["values"] for r in scans]
    require(len(a["cards"])==len(b["cards"])==len(b["counter"])==21
            and a["sign"]==b["sign"] and b["sign"] and len(b["group"])==1,"EU_SCHEDULE")
    first,second={},{}
    for page,group,row,gt,os,code,strength,basic,entry,note,pos,mark in a["cards"]:
        key=page,group,row
        notes={"":[],"LATER":["LATER","UNRESOLVED"],"ASSIGN":["ORDER"],"ORDERS":["ORDER"]}[note]
        if page==21 and 2<=row<=4:
            notes=["NAME"]
        first[key]=dict(locator=["charts-cw",*key],at=[gt,os],reading=dict(code=code,
                strength=strength,basic=basic,entry=entry),notes=notes,position=pos,mark=mark)
    for (label,code,load,basic,entry,stamp,tag),(position,mark) in zip(
            b["cards"],b["counter"],strict=True):
        key=tuple(map(int,label.split(".")))
        qty,sep,model=load.partition("x")
        if sep and model in aliases:
            load=qty+sep+aliases[model]
        notes=[]
        if tag=="a":
            notes+=["LATER","UNRESOLVED"]
        if tag=="b":
            notes+=["ORDER" if key[0]==11 else "NAME"]
        if label.rsplit(".",1)[0] in b["group"] and key[-1]==1:
            notes.append(b["group"][label.rsplit(".",1)[0]])
        second[key]=dict(locator=["charts-cw",*key],at=list(map(int,stamp.split("/"))),
                reading=dict(code=code,strength=load.replace("@",""),basic=basic,entry=entry),
                notes=notes,position=list(map(int,position.split("."))),mark=mark)
    require(len(first)==len(second)==21 and second.keys()==first.keys(),"EU_UNIQUE")
    return first,second,a["trucks"],[[line[:2],line[2:]] for line in b["trucks"]]


def inputs():
    first,second,own,peer=_raw()
    a,b=dict(cards={},trucks=own),dict(cards={},trucks=peer)
    cards=archive("EF",history["EF"])[0]["rows"]
    starts=archive("EP",roster["EP"])
    events=archive("EG",_SEALS["EG"])[1:]
    weights=archive("DX",roster["DX"])[0]["0A"]["army"]["weights"]
    w=_windows()[0]["60.22"]
    oa,faces=index("oa"),index("faces")
    arrivals={k:r for k,r in cards.items() if r["stamp"] and w["start"]<r["stamp"]<=w["stop"]}
    require(len(arrivals)==21 and all(x["side"]=="CW" for x in arrivals.values()),"EU_EF")
    people={}
    for rid,r in oa.items():
        k=r["subject"]
        if k not in arrivals:
            continue
        snap=arrivals[k]
        face,=snap["faces"]
        f=faces[face]
        pos=tuple(r["locator"][1:])
        require(r["role"]=="PRIMARY" and not r["uncertain"] and k not in people
                and rid==r["id"] and snap["stamp"]==r["at"] and r["side"]==snap["side"]
                and f["status"]=="AGREE" and f["subject"]==f["a"]==f["b"]==k
                and f["primary"] and r["printed"]=="/".join(map(str,reversed(r["at"]))),
                "EU_INDEX")
        people[k]=dict(side=snap["side"],row=rid,face=face,at=snap["stamp"],
                       locator=r["locator"],position=f["position"])
        a["cards"][rid]=first[pos]
        b["cards"][face]=second[pos]
    require(len(people)==21 and not any(x["link"].startswith("COUNTER-") and
            x["face"] in b["cards"] for x in index("fields").values())
            and not any(x["link"].startswith("COUNTER-") and x["face"] and
            x["face"]["id"] in b["cards"] for x in index("proposals").values()),"EU_UPDATES")
    limits=[_read(k,p) for k,p in _MORALE.items()]
    bounds,check=[[r["min_morale"],r["max_morale"]] for r in limits]
    require(bounds==check,"EU_LIMITS")
    common=dict(bounds=bounds,national=national()[0],systems=systems(),us=_facts()["us"],
                weights=weights,
                readers=list(_PINS.values()),first=a,second=b,people=people,window=w)
    for tags,_,base in starts:
        h,=[h for *_,h in events if h["seal"]==base["parents"]["history"]]
        yield tags,dict(history=h,base=base,**common)


def run():
    results=[]
    reference=None
    cohorts={}
    for tags,v in inputs():
        r=m.audit(v,expected=digest(v))
        snapshot={k:r[k] for k in ("initial","units","calendar","trucks")}
        policy=v["history"]["policy"]
        pair=(set(r["pending"]),set(r["future"]))
        require(cohorts.setdefault(policy,pair)==pair,"EU_CALENDAR")
        if reference is None:
            reference=canonical(snapshot)
        require(canonical(snapshot)==reference and len(r["initial"])==285
                and len(r["units"])==21 and len(r["future"])+len(r["pending"])==701,"EU_UNIVERSE")
        for i,ids in enumerate(r["calendar"]):
            date=[i//3+1,i%3+1]
            expected={k for k,p in v["people"].items() if p["at"]==date}
            require(ids==sorted(expected),"EU_BATCH")
            for k in ids:
                z=r["units"][k]
                raw=v["second"]["cards"][z["face"]]
                u=raw["reading"]
                require(z["morale"]==[u["basic"],u["basic"] if u["entry"] is None else u["entry"]]
                        and z["mark"]==raw["mark"] and z["code"]==u["code"]
                        and z["at"]==date and z["stack"]==int(z["mark"][-1]),"EU_ROW")
                if "x" in u["strength"]:
                    lot,=z["lots"]
                    n,kind=u["strength"].split("x")
                    require(lot["qty"]==int(n)==z["toe"] and lot["model"]==kind,"EU_STRENGTH")
        results.append([tags,r])
    held,future=cohorts["AGREE"]
    local,later=cohorts["LOCAL"]
    require(len(results)==8 and len(held)==8 and len(local)==6 and held>local
            and later>future and later-future==held-local,"EU_CASES")
    one=results[0][1]
    details=list(one["units"].values())
    return dict(anchor=digest(results),cases=len(results),initial=len(one["initial"]),
                arrivals=len(details),periods=len(one["calendar"]),
                batches=sum(bool(x) for x in one["calendar"]),last=len(one["calendar"][-1]),
                accompanied=sum(any(x) for x in one["trucks"]),
                future={k:len(z) for k,(_,z) in cohorts.items()},
                pending={k:len(z) for k,(z,_) in cohorts.items()},
                rated=sum(x["pace"] is not None for x in details),
                lots=sum(len(x["lots"]) for x in details),
                notes=dict(Counter(n for x in details for n in x["notes"])),
                issues=dict(Counter(n for x in details for n in x["issues"])),
                activated=0,strict_grants=0),results
