"""EX. Reconcile the scenario heading, gazetteer, map and actual EW endpoints."""
from collections import Counter,defaultdict
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_mixed import _read
from land_short_column import inputs as starts
from land_sheet_distance import _cube
from land_siting import archive
from land import short_objectives as m,short_victory
from land.kernel import SIDES,digest,require


_EW="c546a235ed56cce53e34a4681f77237b74ba1ab0a304529824a21200b6462a06"
_PINS={
    "first":"23c095c8acac688d79677e93cb6f99ad6f895a1fd1482cf9154726183f4ab429",
    "second":"5a07de89a888ed57a8171911d6c4995ca46b4ae1e335c16927612e30875e503c",
}


def _pair(grid):
    scans=[_read("p2-ex/"+k,h) for k,h in _PINS.items()]
    require([s["reader"] for s in scans]==list(_PINS),"EX_ORDER")
    a,b=[s["values"] for s in scans]
    require(a["refs"]==[b["case"],b["printed"],b["heading"]]==["60.22","60.71","60.81"],
            "EX_REFERENCE")
    direct=[dict(side=s,level=l,areas=x.split(),need=n,route=r) for s,l,x,n,r in a["goals"]]
    first=dict(goals=direct,areas=a["targets"],passage=a["pass"],routes=a["routes"])
    locations={k:r.split() for k,r in b["bycell"].items()}
    order={z:k for k,xs in locations.items() for z in xs}
    pass_name=order[b["locations"]]
    alt,=set(locations[pass_name])-{b["locations"]}
    locations[pass_name]=[b["locations"]]
    indirect=[]
    routes={}
    for side in SIDES:
        for level,(cells,supply,how) in zip(("TACTICAL","DECISIVE","STRATEGIC"),
                                            b["groups"][side],strict=True):
            goals=list(dict.fromkeys(order[k] for k in cells.split()))
            require([x for k in goals for x in locations[k]]==cells.split(),"EX_AREAS")
            if supply in order:
                route,ids="BASE",[order[supply]]
            elif len(supply)==1:
                route,ids="SECTION",[supply]
            else:
                route,ids="CITIES",supply.split()
            require(routes.setdefault(route,ids)==ids and how in ("ALL","ANY"),"EX_SOURCE")
            indirect.append(dict(side=side,level=level,areas=goals,route=route,
                                 need=len(goals) if how=="ALL" else 1))
    second=dict(goals=indirect,areas=locations,routes=routes,passage=[pass_name,b["locations"],alt])
    v=dict(grid=grid,readers=list(_PINS.values()),first=first,second=second)
    return m.chart(v,expected=digest(v)),b


def _verify(table,other,v,last,out):
    b=v["entry"]["base"]
    known=v["entry"]["entries"]["units"]
    cells=set()
    square=defaultdict(set)
    units={}
    pitch=table["grid"]["pitch"]
    for uid,at in last["positions"].items():
        side=b["units"][uid]["unit"]["side"] if uid in b["units"] else known[uid]["side"]
        if at.startswith("BOX/"):
            continue
        square[side].add(_cube(at,pitch))
        cells.add(at)
        # A deliberately optimistic control case. This hostile test permits
        # every occupant to fight and trace every route, even an empty HQ.
        units[uid]=dict(site=at,side=side,combat=True,toe=1,ready=None,supply=sorted(table["routes"]))
    for label in table["routes"]["CITIES"]:
        require(table["areas"][label] in b["depots"]["CW"]["unlimited"].values(),"EX_CITIES")
    _,primary,alt=table["passage"]
    for policy,x in out["styles"].items():
        for check in x["checks"]:
            side=check["side"]
            idx=("TACTICAL","DECISIVE","STRATEGIC").index(check["level"])
            sites,_,how=other["groups"][side][idx]
            present=0
            for at in sites.split():
                hit=_cube(at,pitch) in square[side]
                if at==primary:
                    optional=_cube(alt,pitch) in square[side]
                    hit={"TEXT":hit,"EITHER":hit or optional,"BOTH":hit and optional}[policy]
                present+=int(hit)
            missing=max(0,(1 if how=="ANY" else len(sites.split()))-present)
            require(check["short"]==missing and missing>0,"EX_NECESSARY")
    cities={z for xs in table["areas"].values() for z in xs}
    require(all(not any(_cube(x,pitch)==_cube(y,pitch) for y in cities if x!=y)
                for x in cells),"EX_ALIAS")
    config=dict(sites=sorted(cells|cities),areas=table["areas"],goals=table["goals"],complete=True)
    try:
        short_victory.evaluate("60.22",config,units)
    except ValueError as exc:
        require(str(exc)=="UNRESOLVED_BE_NO_OBJECTIVE","EX_HOLD")
    else:
        raise ValueError("EX_UNSUPPORTED_AWARD")


def run():
    results=[]
    counts=Counter()
    cases=archive("EW",_EW)
    for (tags,mode,v),(label,method,cp,last) in zip(starts(),cases,strict=True):
        require(tags==label and mode==method,"EX_EW")
        table,peer=_pair(v["entry"]["grid"])
        out=m.review(table,v,cp,expected=digest([table,v,cp]))
        require(out["end"]==last["seal"] and out["observed"]==306 and out["stable"],"EX_END")
        _verify(table,peer,v,last,out)
        counts.update(x["status"] for x in out["styles"].values())
        results.append([tags,mode,out])
    require(len(results)==8 and counts=={"NO_POSITION":24},"EX_TRIALS")
    return dict(anchor=digest(results),cases=len(results),styles=len(out["styles"]),
                observed=out["observed"],goals=len(table["goals"]),areas=len(table["areas"]),
                conditions=sum(len(s["checks"]) for _,_,r in results for s in r["styles"].values()),
                counts=dict(counts),heading_conflicts=1,site_variants=1,
                changed_gaps=sum(not report["same_deficits"] for _,_,report in results),
                activated=0,strict_grants=0,awards=0),results
