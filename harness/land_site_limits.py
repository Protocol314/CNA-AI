"""DV. Re-read the selected ground limits, city index and §60.5 facilities."""
from collections import Counter
from pathlib import Path
import json
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_mixed import _read
from land_siting import archive,sources
from land_terrain import _tables
from land import site_limits as m,site_orders
from land.kernel import canonical,digest,require

_BA="07d34eaed30804e39c83f40673f81f00e8f6c32d8c66ee65f085949f0f3c386d"
_BK="5ecf86902a8781933ab09b899d50df949041642eca005cf0149da410e89be714"
_DU="e36bde74e0f6200509af50357583ef28dd6ed9e11c835c1e9b5e636e8e0b7514"
_PINS={
    "first":"5e2ad23d05520344a69448ab3c2cabd2a4735bae7839bef94655c07a13d9f111",
    "second":"30cc548760434ba494f874b441a1de4f9bdec88ebe83caf114399c521d55b6c3",
}


def _sites(line):
    sites=[]
    for x in line.split():
        if "-" in x:
            a,b=x.split("-")
            require(a[:3]==b[:3] and a<b,"DV_GROUP")
            sites.extend(f"{a[:3]}{i:02}" for i in range(int(a[3:]),int(b[3:])+1))
        else:
            sites.append(x)
    require(len(sites)==len(set(sites)),"DV_REPEATED")
    return set(sites)


def _expand(index,table,city,field):
    surface={k:["COMMON",False,"NONE"] for k in index}
    for column,tag in ((city,"CITY"),("mountain","MOUNTAIN"),("desert","DESERT"),("salt","SALT")):
        for k in _sites(table[column]):
            require(k in surface and surface[k][0]=="COMMON","DV_GROUND")
            surface[k][0]=tag
    for k in _sites(table["garrison"]):
        require(k in surface,"DV_POST")
        surface[k][1]=True
    for column,tag in ((field,"AIRFIELD"),("strip","STRIP"),("boat","ALIGHTING")):
        for k in _sites(table[column]):
            require(k in surface and surface[k][2]=="NONE","DV_AIR")
            surface[k][2]=tag
    return surface


def inputs():
    bk=archive("BK",_BK)
    assets=archive("BA",_BA)[2]["assets"]
    start=bk[0]["checkpoint"]["start"]
    require(all(p["checkpoint"]["start"]==start for p in bk),"DV_MENUS")
    source=json.loads(start["source"])
    require(canonical(site_orders.opening(source,expected=start["manifest"]))==canonical(start),
            "DV_REBUILD")
    menus={k:v["options"] for k,v in start["cards"].items()}
    pool={site for values in menus.values() for site in values}
    area=pool&source["surface"].keys()
    readers=[_read("p2-dv/"+key,pin) for key,pin in _PINS.items()]
    require([r["reader"] for r in readers]==list(_PINS),"DV_READERS")
    a,b=[x["values"] for x in readers]
    require(len(area)==b["count"]==77 and pool-area==_sites(a["boxes"])
            and not (a["unknown"] or b["unknown"] or b["water"]),"DV_UNKNOWN")
    sites={k:source["surface"].get(k,"BOX") for k in pool}
    chart,_=_tables()
    w={k:row[3] for k,row in chart["terrain"].items()}
    require(w["clear"]==w["salt"]==w["desert"] and a["weights"]==[w["clear"],w["mountain"],w["city"]]
            and a["weights"]==[b["weights"][k] for k in ("ordinary","mountain","major")]
            and a["plane"]==[b["plane"][k] for k in ("field","strip")],"DV_LIMIT")
    scale=dict(common=w["clear"],mountain=w["mountain"],city=w["city"],
               airfield=a["plane"][0],strip=a["plane"][1])
    v=dict(sites=sites,menus=menus,scale=scale,first=_expand(area,a,"city","airfield"),
           second=_expand(area,b,"major","field"),readers=list(_PINS.values()),
           proof=digest([_BK,_BA,sources(),chart]))
    result=m.classify(v,expected=digest(v))
    by=result["sites"]
    require(not result["pending"] and len(by)==len(pool),"DV_AGREE")
    for key,flag in (("airfields","AIRFIELD"),("strips","STRIP"),("basins","BASIN"),
                     ("water","ALIGHTING")):
        require({k for k in area if by[k]["facility"]==flag}==area&set(assets[key]),"DV_BA")
    return v,result,bk,chart


def run():
    v,r,bk,chart=inputs()
    sites=r["sites"]
    weights,data=archive("DU",_DU)[:2]
    used=Counter()
    cases={}
    for name,d in data.items():
        units=d["units"]
        by={k:units[k]["at"] for k in weights[name]["pieces"]}
        require(set(by.values())<=sites.keys() and all(
                x["at"] in v["menus"][k] for k,x in units.items() if k in v["menus"]),"DV_COVER")
        used.update(by.values())
        cases[name]=[digest(by),len(set(by.values())),len(by)]
    records=[r,v,cases]
    return dict(anchor=digest(records),sites=len(sites),garrison=sum(
                x["garrison"] is True for x in sites.values()),pending=len(r["pending"]),
                map_types=dict(Counter(x["ground"] or "BOX" for x in sites.values())),
                occupied=len(used),visits=sum(used.values()),menus=len(v["menus"]),
                facilities=dict(Counter(x["facility"] for x in sites.values() if not x["box"])),
                activated=0,strict_grants=0),records
