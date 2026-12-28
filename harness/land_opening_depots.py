"""EO. Original supply census under four private deployments and two allocation patterns."""
from collections import Counter,defaultdict
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_initial import _readings
from land_mixed import _read
from land_reserve_trucks import _DV,_BA,_PINS as _EI
from land_siting import archive,_CITY,sources
from land import engine,opening_depots as m
from land.kernel import SIDES,canonical,digest,require


_EN="32a17210078233ed2e3a63d330189f1be026749502d90b3b964210ae6a5bef02"
_PINS={
    "audit":"102f62ff1c3973d71e233ca63d770e9e5f5b1f36e02e5bf64510059a0f283bc2",
    "initial":"6dcc1fd7f30f914e49c380b015e1dd804dc993af954f4cd60a39ae263c45ad04",
    "marks":"e41a2098dc3ee25975c66dfa70a3b677184b6a8d5fe3ef8ec5bd899b262e0549",
    "primary":"ec89eea981c7ef099971f2ca8f5e75e8f67dc572bbefc9a0349eb714bcd321b4",
    "secondary":"65732330d1eae24f08295bcad4158ecb06e5d3a99476732b54cec197060ce886",
    "survey":"0044a9c1e24f24ce9d1a81b7e20a6d04a1b45a69f8900a1c36b7272b4cb4d132",
}


def _rows():
    packets={k:_read("p2-eo/"+k,h) for k,h in _PINS.items()}
    require(all(k==r["reader"] for k,r in packets.items()),"EO_ID")
    data={k:r["values"] for k,r in packets.items()}
    a,b=data["primary"],data["secondary"]
    first={k:v for k,v in a.items() if k not in (*SIDES,"stride")}
    second={k:v for k,v in b.items() if k not in SIDES}
    require(canonical(first)==canonical(second) and a["merge"] and not a["allow_dummy_air"],
            "EO_NOTES")
    prior=archive("BA",_BA)[2]
    labels=_readings()[2]["supply"]
    city=_read("p2-bh/city-review",_CITY)
    require(a["named"]==city["named"] and a["printed"]==city["printed"] and
            a["exclusion"]==prior["special"]["radius"][-1] and
            a["fakes"]==prior["special"]["dummies"],"EO_LOCATION")
    marks=data["marks"]
    catalog={k:kind for kind,keys in marks.items() for k in keys}
    require(len(catalog)==sum(map(len,marks.values())),"EO_DUPLICATE")
    original={k:kind for kind,keys in data["initial"].items() for k in keys}
    reviewed={k:kind for origin in ("audit","survey")
              for kind,keys in data[origin].items() for k in keys}
    require(original.keys()==catalog.keys() and all(catalog[k]==kind for k,kind in reviewed.items())
            and set(catalog)-set(marks["BOX"]+marks["CITY"])<=reviewed.keys(),"EO_READING")
    diff=[k for k in catalog if catalog[k]!=original[k]]
    require(len(diff)==2 and all(original[k]=="OTHER" and reviewed[k]=="VILLAGE"
                                 for k in diff),"EO_RESCAN")
    lots={}
    for side,n in zip(SIDES,a["fakes"],strict=True):
        original=prior["assets"][side]["supply"]
        for j,(row,other,base,label) in enumerate(zip(a[side],b[side],original,
                                                     labels[side],strict=True)):
            key=side+"/"+str(j)
            source=row[0]
            require(canonical(row)==canonical([None if x=="-" else x for x in other])
                    and canonical(row[1:])==canonical(base),"EO_CENSUS")
            at=None
            if source in ("C","CD"):
                require(source==("C" if side=="AX" else "CD") and
                        label.startswith("CHOICE_"+source+"_"),"EO_ZONE")
                role="CHOOSE"
            elif source in ("FIELDS","FACILITIES"):
                require(source==("FIELDS" if side=="AX" else "FACILITIES") and label=="AIR_POOL",
                        "EO_FACILITY")
                role="AIR"
            else:
                role="FIXED"
                if label==source+"?":
                    at=a["named"]
                elif label==source+"_BOX":
                    at="BOX/"+source
                else:
                    require(label==source,"EO_FIXED")
                    at=source
            lots[key]=dict(side=side,role=role,at=at,stock=base,
                           ref=digest([_PINS,side,j,label,row,other]))
        for j in range(n):
            lots[side+"/D"+str(j)]=dict(side=side,role="DUMMY",at=None,stock=None,
                                        ref=digest([_PINS,side,"D",j]))
    return a,lots,catalog


def inputs():
    a,lots,catalog=_rows()
    geo=_read("p2-ei/geo",_EI["geo"])["values"]
    assigned=_read("p2-ei/first",_EI["first"])["values"]
    fields={k:f for row,f in zip(assigned["air"],
            ("AIRFIELD","STRIP","BASIN","ALIGHTING"),strict=True) for k in row}
    grants={k:city for keys,city in zip((geo["capital"],assigned["port"]),
            a["unlimited"],strict=True) for k in keys}
    fields.update({k:"AIRFIELD" for k in geo["capital"]})
    prior=archive("DV",_DV)[0]["sites"]
    district=archive("EN",_EN)[0]
    proof=digest([_EN,_PINS,_BA,_CITY,_EI,_DV,sources()])
    for label,(v,r) in sorted(district.items()):
        require(a["stride"]==v["grid"]["pitch"] and v["radius"]==a["exclusion"]
                and r["proof"]==digest(v),"EO_DISTANCE")
        sites={}
        for k,kind in sorted(catalog.items()):
            if k in prior:
                place=prior[k]
                require(place["box"]==(kind=="BOX") and
                        (kind=="BOX" or place["city"]==(kind=="CITY")),"EO_TERRAIN")
            region=r["cells"].get(k)
            owner=region["area"] if region else ("CW" if k[0]=="E" else "AX")
            facility=fields.get(k,"AIRFIELD" if kind=="BOX" else "NONE")
            sites[k]=dict(side=owner,kind=kind,unlimited=grants.get(k),facility=facility)
        require(set(grants)<=sites.keys() and len(grants)==7 and geo["box"] in sites,"EO_GRANTS")
        packet=dict(prior=v,pin=digest(v),proof=proof,sites=sites,lots=lots,
                    caps={k:q for k,q in a["caps"].items() if k!="NONE"})
        yield label,packet,r


def _options(packet,region,board,side,k,i):
    sites=packet["sites"]
    lot=packet["lots"][k]
    caps=packet["caps"]
    result={}
    for at,place in sites.items():
        if place["side"]!=side or at in board and board[at]["dummy"]:
            continue
        limits=caps[place["kind"]]
        if i is None:
            if at in board or place["unlimited"] is not None:
                continue
            role="dummy" if lot["role"]=="DUMMY" else "real"
            if at not in region["menus"][side][role]:
                continue
            if role=="dummy" and place["kind"]=="CITY":
                continue
            vector=lot["stock"]
            if not limits or vector is None or all((v or 0)<=w for v,w in
                                                   zip(vector,limits,strict=True)):
                result[at]=None
        elif place["kind"]!="BOX" and place["facility"]!="NONE":
            if side=="AX" and place["facility"]!="AIRFIELD":
                continue
            used=board[at]["total"] if at in board else [0]*4
            if limits is not None and (any(u>c for u,c in zip(used,limits,strict=True))
                                       or used[i]==limits[i]):
                continue
            result[at]=None if limits is None else limits[i]-used[i]
    return result


def _stock(q,key=None):
    zero=[0]*4
    ground=[n or 0 for n in q] if q else zero.copy()
    return dict(ground=ground,air=zero,total=ground.copy(),lot=key,dummy=False)


def _case(packet,area,seed):
    state=m.opening(packet,expected=digest(packet))
    h=engine.Engine(m.name,state,seed)
    sites=packet["sites"]
    groups={}
    totals={}
    dummy={}
    problems={}
    for side in SIDES[::(-1 if seed else 1)]:
        rows={k:r for k,r in packet["lots"].items() if r["side"]==side}
        board={r["at"]:_stock(r["stock"],k) for k,r in rows.items() if r["role"]=="FIXED"}
        totals[side]={}
        for name in ("ground","air"):
            totals[side][name]=[sum((r["stock"][i] or 0) for r in rows.values()
                if r["stock"] and (r["role"]=="AIR")==(name=="air")) for i in range(4)]
        for role in ("CHOOSE","DUMMY","AIR"):
            for k,r in sorted(rows.items()):
                if r["role"]!=role:
                    continue
                tasks=([i,n] for i,n in enumerate(r["stock"]) if n) if role=="AIR" else [(None,1)]
                for i,n in tasks:
                    split=bool(seed)
                    while n:
                        opts=_options(packet,area,board,side,k,i)
                        menu=h.candidates(side)
                        require(opts and {x[1][1] for x in menu}==opts.keys()
                                and all(x[1][0]==k for x in menu),"EO_MENU")
                        at=sorted(opts)[-1 if seed and split else 0]
                        if i is None:
                            args=[k,at]
                            action="locate"
                            board[at]=_stock(r["stock"],k)
                            board[at]["dummy"]=role=="DUMMY"
                            n=0
                        else:
                            q=min(n,opts[at]) if opts[at] is not None else n
                            value=q//2 if split and q>1 else q
                            action="allocate"
                            args=[k,at,i,value]
                            board.setdefault(at,_stock(None))
                            board[at]["air"][i]+=value
                            board[at]["total"][i]+=value
                            n-=value
                        require([action,args] in menu,"EO_SPLIT")
                        h.submit("d"+str(h.version),h.version,side,action,args)
                        split=False
        require(not h.candidates(side),"EO_COMPLETE")
        dummy[side]={k:x["lot"] for k,x in board.items() if x["dummy"]}
        groups[side]={k:{t:q for t,q in x.items() if t!="dummy"} for k,x in board.items()
                      if not x["dummy"]}
        problems[side]={}
        for k,entry in groups[side].items():
            cap=packet["caps"][sites[k]["kind"]]
            if cap:
                err=[max(x-y,0) for x,y in zip(entry["total"],cap,strict=True)]
                if any(err):
                    problems[side][k]=err
    cp=h.checkpoint()
    out=m.review(cp,expected=digest(cp))
    require(out["district"]==area["seal"] and h.state["status"]==out["status"]=="CONFLICT"
            and not cp["record"]["cursor"] and not h.disposition().strict
            and not out["activated"],"EO_GUARD")
    require(not problems["AX"] and len(problems["CW"])==1,"EO_UNEXPECTED_CONFLICT")
    for side,report in out["by"].items():
        pool=defaultdict(list)
        for k,t in sorted(sites.items()):
            if t["side"]==side and t["unlimited"]:
                pool[t["unlimited"]].append(k)
        require(report["ground"]==totals[side]["ground"] and report["air"]==totals[side]["air"]
                and report["stock"]==groups[side] and report["unlimited"]==dict(pool)
                and report["dummy"]==dummy[side] and report["conflicts"]==problems[side],
                "EO_BALANCE")
        require(report["merged"]==sorted(k for k,t in groups[side].items()
                if sites[k]["facility"]!="NONE" and t["lot"] and sites[k]["kind"]!="BOX"),
                "EO_FACILITIES")
    return cp,out


def run():
    records=[]
    orders=Counter()
    overlaps=Counter()
    sites=set()
    conflicts=set()
    for label,packet,district in inputs():
        pair=[]
        for seed in (0,1):
            cp,out=_case(packet,district,seed)
            records.append([label,seed,cp,out])
            pair.append(out)
            orders.update(ev["action"] for ev in cp["record"]["events"])
            for side,d in out["by"].items():
                overlaps[side]+=len(d["merged"])
                sites.update(d["stock"])
                conflicts.update(d["conflicts"])
        for side in SIDES:
            first,last=[x["by"][side] for x in pair]
            require(first["stock"]!=last["stock"] and first["dummy"]!=last["dummy"]
                    and first["air"]==last["air"] and first["ground"]==last["ground"],
                    "EO_VARIATION")
    sources=Counter(r["role"] for r in packet["lots"].values())
    require(len(conflicts)==1 and len(records)==8 and len(sources)==4,"EO_SUMMARY")
    return dict(anchor=digest(records),cases=len(records),orders=dict(orders),merged=dict(overlaps),
                lots=dict(sources),conflicts=len(conflicts),conflicted_cases=len(records),
                reviewed=len(packet["sites"]),used=len(sites),activated=0,strict_grants=0),records
