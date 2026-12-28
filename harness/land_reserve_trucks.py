"""EI. Check private reserves against the pinned roster, controlled geography and first line."""
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_initial import _readings
from land_mixed import _read
from land_siting import archive,sources
from land import engine,reserve_trucks as m
from land.kernel import SIDES,canonical,digest,require


_BA="07d34eaed30804e39c83f40673f81f00e8f6c32d8c66ee65f085949f0f3c386d"
_DV="24738aacf75e590b96e71b227f6fd1577700f31b247fd2c9582cc4fcbe8538e3"
_DY="1579c7c090f4e12ac78284c958f389fc7ed49248d1ffc1291e25dde4d01df9c5"
_SIZES=("light","medium","heavy")
_PINS={
    "first":"4ed6ad072695659b79f9134a6e9d1e20d2e643fc3e6fdda47ed51fd95754f0c7",
    "second":"7835ba53f618cab65540c91658dab9d80cd536142a0ed9a15e8f7282799cc4af",
    "geo":"61cfc4a11d136471d62e2d9cc5ea30fb7a9832e782111ad7d700357b06b1106f",
    "assignment":"7f37c10bde1fd5f2f0b26a1b1e37547a66494488ac50459b2edf5ddd54a2c231",
}


_INHERENT={
    "inherent":"b353a8b95861a42a59e61428c5edb9ffa80d4a96601f8f23984e684fd9f6fa53",
    "independent":"33e44a5243b14abbbe1bbb549dd8364178597dde68694effc829b3f0631edca2",
}


def inputs():
    root=sources()
    setup=archive("BA",_BA)[2]
    assets=setup["assets"]
    _,_,labels,*_=_readings()
    reports=[_read("p2-ei/"+k,h) for k,h in _PINS.items()]
    require([r["reader"] for r in reports]==list(_PINS),"EI_READER")
    a,b,geo,assignment=[r["values"] for r in reports]
    require(canonical(a)==canonical(b) and a["tiers"]==labels["reserve"]
            and all(assets[s]["reserve"]==a["reserve"][s] for s in SIDES),"EI_ORIGINALS")
    original=[[at for at in assets[k] if at] for k in ("airfields","strips","basins","water")]
    require(all(sorted(old)==sorted(new) for old,new in zip(original,a["air"],strict=True))
            and sum(map(len,original))==len(set().union(*original))==50,"EI_AIR")
    surface,ground,_=archive("DV",_DV)
    places=surface["sites"]
    city,port=geo["capital"],a["port"]
    require(len(set(city))==5 and len(set(port))==2 and not set(city)&set(port)
            and all(places[k]["city"] for k in city+port)
            and set(city+port)<=set(geo["land"]["CW"]),"EI_CITIES")
    fields={k:name for cohort,name in zip(original,
            ("AIRFIELD","STRIP","BASIN","ALIGHTING"),strict=True) for k in cohort}
    require(len(geo["remote"])<a["offmap"] and geo["box"] in geo["remote"]
            and all(places[k]["box"] for k in geo["remote"]),"EI_REMOTE")
    routes={}
    for side,land in geo["land"].items():
        require(set(geo["depots"][side])<=set(labels["supply"][side]),"EI_DEPOT")
        for at in land:
            q=places[at]
            require(at not in routes and not q["box"] and q["facility"]==fields.get(at,"NONE"),
                    "EI_LOCAL")
            label=None
            if q["city"]:
                label=city[0] if at in city else port[0] if at in port else at
            depot=None
            if at in geo["depots"][side]:
                depot=digest([_BA,side,at])
            routes[at]=dict(side=side,region=geo["region"][side],name=label,
                            type="CITY" if label else "OTHER",depot=depot,facility=q["facility"])
    for at in geo["remote"]:
        routes[at]=dict(side="AX",region=None,name=at,type="BOX",depot=None,facility="AIRFIELD")
    require(not routes.keys()&set(geo["excluded"]),"EI_DISPUTED")
    rows={}
    for side in SIDES:
        for i,counts in enumerate(a["reserve"][side]):
            role=assignment["roles"][side][i]
            scope={"BOX":geo["box"],"REGION":geo["region"][side]}.get(role)
            if role=="CITY":
                scope=(city[0],port[0])[i]
            rows[side+"/"+str(i)]=dict(side=side,role=role,scope=scope,counts=counts,
                                       ref=digest([_PINS,side,i,a["tiers"][side][i]]))
    dy,_=archive("DY",_DY)
    left,right=[_read("p2-ei/"+k,h) for k,h in _INHERENT.items()]
    require(left["reader"]=="inherent" and right["reader"]=="independent" and
            canonical(left["values"])==canonical(right["values"]) and left["values"]["city"]==city
            and not set(city)&fields.keys() and left["values"]["onsite"] and left["values"]["boxes"],
            "EI_CITY_FIELDS")
    grant=dict(name=city[0],cells=city,proof=digest(_INHERENT))
    return dy,routes,rows,ground,digest([root,_BA,_DV,_DY,_PINS]),grant

def _targets(sites,rows,units):
    combat={u["at"] for u in units.values() if not u["holds"] and u["kind"]=="line"
            and u["current"] is not None
            and min(u["current"] if isinstance(u["current"],list) else [u["current"]])>0}
    menus={}
    for key,row in rows.items():
        who=row["side"]
        local={at for at,x in sites.items() if x["side"]==who}
        air={at for at in local if sites[at]["facility"]!="NONE"}
        cities={at for at in local if sites[at]["type"]=="CITY"}
        depot={at for at in local if sites[at]["depot"]}
        remote={at for at in local if sites[at]["type"]=="BOX"}
        ordinary=local.intersection(air|cities|depot|combat)-remote
        role=row["role"]
        if role=="AIR":
            offered=air
        elif role=="BOX":
            offered=remote&{row["scope"]}
        elif role=="CITY":
            offered={at for at in cities if sites[at]["name"]==row["scope"]}
        elif role=="MAP":
            offered=ordinary
        else:
            offered={at for at in ordinary if sites[at]["region"]==row["scope"]}
        require(offered,"EI_NO_CHOICES")
        menus[key]=sorted(offered)
    return menus


def _account(cp,units,menus,rows,first,out,step):
    inventory=Counter()
    totals=Counter()
    for code,row in rows.items():
        for k,n in zip(_SIZES,row["counts"],strict=True):
            if n:
                inventory[code,k]=n
    placed=Counter()
    for e in cp["record"]["events"]:
        i,t,at,n=e["args"]
        row=rows[i]
        channel="air" if row["role"]=="AIR" else "general"
        require(e["action"]=="station" and not e["draws"] and e["actor"]==row["side"]
                and 0<n<=inventory[i,t] and at in menus[i],"EI_RECEIPT")
        inventory[i,t]-=n
        placed[row["side"],at,channel,t]+=n
        totals[row["side"],t]+=n
    require(not any(inventory.values()) and first["seal"]==out["first"]
            and not cp["record"]["cursor"] and not out["activated"],"EI_BALANCE")
    for side,r in out["by"].items():
        attached=[sum(a[j] for k,a in first["recipients"].items() if units[k]["side"]==side)
                  for j in range(3)]
        reserve=[totals[side,t] for t in _SIZES]
        require(r["attached"]==attached and r["reserve"]==reserve
                and r["combined"]==[a+b for a,b in zip(attached,reserve,strict=True)]
                and {at for s,at,_,_ in placed if s==side}==r["positions"].keys(),"EI_TOTAL")
        for at,q in r["positions"].items():
            counts=Counter()
            for channel in ("air","general"):
                require(q[channel]==[placed[side,at,channel,t] for t in _SIZES],"EI_LOT")
                for j,t in enumerate(_SIZES):
                    counts[t]+=placed[side,at,channel,t]
            require(q["total"]==[counts[t] for t in _SIZES]
                    and q["road_halves"]==-(-counts.total()//step),"EI_ROAD")


def _case(packet,first,ground,seed):
    source=json.loads(packet["prior"]["start"]["source"])["start"]
    units=source["army"]["units"]
    require(canonical(ground)==canonical(source["ground"]),"EI_START")
    menus=_targets(packet["sites"],packet["rows"],units)
    inherent=packet.get("inherent")
    if inherent:
        key,=[i for i,r in packet["rows"].items() if r["side"]=="CW" and r["role"]=="AIR"]
        menus[key]=sorted(menus[key]+inherent["cells"])
    start=m.opening(packet,expected=digest(packet))
    require(menus=={k:r["targets"] for k,r in start["data"]["rows"].items()},"EI_GROUPS")
    g=engine.Engine(m.name,start,seed)
    for side in SIDES if seed%2==0 else reversed(SIDES):
        used=set()
        while ops:=g.candidates(side):
            action,args=ops[-1]
            key,kind,at,n=args
            if inherent and side=="CW" and packet["rows"][key]["role"]=="AIR":
                city=inherent["cells"]
                dst=city[(seed+_SIZES.index(kind))%len(city)]
                action,args=next(pair for pair in ops if pair[1][2:]==[dst,n])
            elif seed%2 and ops[0][1][2]!=at and (key,kind) not in used and n>1:
                action,args=next(pair for pair in ops if pair[1][2:]==[ops[0][1][2],n//2])
            used.add((key,kind))
            g.submit("q"+str(g.version),g.version,side,action,args)
    cp=g.checkpoint()
    out=m.release(cp,expected=digest(cp))
    _account(cp,units,menus,packet["rows"],first,out,source["army"]["weights"]["truck"][0])
    return [cp,out],sum(map(len,menus.values()))


def run():
    dy,sites,rows,ground,proof,grant=inputs()
    records=[]
    menu_sizes={}
    commands=0
    for mode in ("LIST","PERMANENT"):
        samples=[]
        nset=set()
        for name,pair in sorted(dy.items()):
            for seed,(prior,first) in enumerate(pair):
                v=dict(proof=proof,sites=sites,rows=rows,prior=prior,pin=digest(prior))
                if mode=="PERMANENT":
                    v["inherent"]=grant
                (cp,out),n=_case(v,first,ground,seed)
                require(out["parent"]==digest(prior),"EI_CHAIN")
                commands+=len(cp["record"]["events"])
                samples.append([name,seed,cp,out])
                nset.add(n)
            for side in SIDES:
                a,b=[r[-1]["by"][side] for r in samples[-2:]]
                require(a["combined"]==b["combined"] and a["positions"]!=b["positions"],"EI_SPLIT")
        require(len(samples)==8 and len(nset)==1,"EI_PLANS")
        menu_sizes[mode]=nset.pop()
        if mode=="LIST":
            require(digest(samples)=="aab0cc9e3a5128333b592812a26cbfc086732726bfea15fe71c6c598adad8bc9",
                    "EI_BASELINE")
        else:
            for old,new in zip(records[0],samples,strict=True):
                a,b=old[-1]["by"],new[-1]["by"]
                require(a["AX"]==b["AX"] and a["CW"]["combined"]==b["CW"]["combined"]
                        and any(any(q["air"]) and at in grant["cells"]
                                for at,q in b["CW"]["positions"].items()),"EI_USAGE")
        records.append(samples)
    require(menu_sizes["PERMANENT"]==menu_sizes["LIST"]+len(grant["cells"])
            and len(rows)==7,"EI_SAMPLE")
    return dict(anchor=digest(records),cases=sum(map(len,records)),orders=commands,lines=len(rows),
                candidates=menu_sizes,sites=len(sites),onmap=sum(r["type"]!="BOX"
                for r in sites.values()),activated=0,strict_grants=0),records
