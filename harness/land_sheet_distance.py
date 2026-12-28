"""EL. Audit the land distance index, printed overlaps and actual opening exclusions."""
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_first_line import _BA,_DX
from land_mixed import _read
from land_siting import archive,sources,_CITY
from land import sheet_distance as m
from land.kernel import canonical,digest,require

_CI="129e0102329d9eac36ec10c5b7f2679364b4fdef3841c283517bfd096e6f715f"
_PINS={
    "first":"302b1dccd599de015f896fbe33a9331b1353bd7cc73de3b08772d0cb8c636356",
    "rescan":"40c58709bf11f821fab04275fd816184e3b723e80e12840fc075f588a83aa0b7",
    "second":"175ab28bd08c89ec7fcca4cd42b1c920c3c0e8cf9a0f606bf92b5d90ed12a3f5",
}


def inputs():
    items=[_read("p2-el/"+k,pin) for k,pin in _PINS.items()]
    require([x["reader"] for x in items]==list(_PINS),"EL_READERS")
    a,c,b=[x["values"] for x in items]
    require(canonical(b)==canonical(c) and a["pitch"]==b["pitch"] and a["star"]==b["star"]
            and [r[0] for r in a["table"]]==[r[0] for r in b["table"]],"EL_CORRECTION")
    delta=[[i,j,x,y] for i,(p,q) in enumerate(zip(a["table"],b["table"],strict=True))
           for j,(x,y) in enumerate(zip(p,q,strict=True)) if x!=y]
    require(len(delta)==1,"EL_CORRECTED_CELL")
    city=_read("p2-bh/city-review",_CITY)
    require(city["official"] is False,"EL_LOCATION")
    grid=dict(sheets="ABCDE",rows=60,pitch=b["pitch"])
    v=dict(grid=grid,readers=[_PINS[k] for k in ("rescan","second")],
           first=c["table"],second=b["table"],variants={city["named"]:city["printed"]})
    proof=digest([sources(),_CITY,_BA,_DX,_PINS,_CI])
    return v,delta,proof


def _cube(k,step):
    row=int(k[1:3])
    q=int(k[3:])+step*(ord(k[0])-ord("A"))-(row+1)//2
    return row,q,-row-q


def _count(a,b):
    return max(abs(x-y) for x,y in zip(a,b,strict=True))


def _seams(grid,geometry):
    scope=Counter()
    steps={}
    for row in archive("CI",_CI):
        key=row["key"]
        left,right,n=key[0],key[1],key[2:]
        last=left+n+str(grid["pitch"])
        first=right+n+"01"
        require(m.distance(grid,last,first)==1 and _count(geometry[last],geometry[first])==1,
                "EL_NEIGHBOR")
        if int(n)%2:
            overlap=left+n+str(grid["pitch"]+1)
            require(m.distance(grid,overlap,first)==0 and geometry[overlap]==geometry[first],
                    "EL_JOIN")
        state=row["route"]["scope"]
        scope[state]+=1
        steps[key]=state
    require(len(steps)==240 and scope["HOLD"]==4,"EL_ALL_ROWS")
    return steps


def _masks(grid,geometry):
    dx=archive("DX",_DX)[0]
    radius=archive("BA",_BA)[2]["special"]["radius"][-1]
    samples={}
    for label,layout in sorted(dx.items()):
        locations=sorted({u["at"] for u in layout["army"]["units"].values()
                          if u["side"]=="CW" and not u["at"].startswith("BOX/")})
        computed=m.proximity(grid,locations)
        rendered=[geometry[k] for k in locations]
        require(all(computed[k]==min(_count(x,y) for x in rendered)
                    for k,y in geometry.items()),"EL_BREADTH")
        allowed=m.outside(grid,locations,list(geometry),radius)
        require(allowed==sorted(k for k,x in computed.items() if x>radius),"EL_CLOSURE")
        samples[label]=dict(stop=layout["stop"]["seal"],locations=locations,
                            limit=radius,counts=computed)
    return samples


def run():
    v,delta,proof=inputs()
    result=m.reconcile(v,expected=digest(v))
    grid=v["grid"]
    groups=m.lattice(grid)
    geom={k:_cube(k,grid["pitch"]) for labels in groups.values() for k in labels}
    require(len(set(geom.values()))==len(groups) and all(len({geom[k] for k in labels})==1
            for labels in groups.values()),"EL_GEOMETRY")
    rows=_seams(grid,geom)
    sources=[row[0] for row in v["first"]]
    for loc in sources:
        flood=m.proximity(grid,[loc])
        require(all(_count(geom[loc],x)==flood[k]==m.distance(grid,loc,k)
                    for k,x in geom.items()),"EL_ALL")
    differences=Counter()
    for a,b,n,calc in result["pairs"]:
        require(calc==_count(geom[a],geom[b]),"EL_CUBE")
        differences[str(calc-n)]+=1
    require(len(result["pairs"])==190 and result["differences"]==11,"EL_DISCREPANCY")
    key,=result["variants"]
    variant=result["variants"][key]
    alt=variant["variant"]
    cases=variant["comparison"]
    require(all(n==official==_count(geom[t],geom[key]) and other==_count(geom[t],geom[alt])
                and other!=n for t,n,official,other in cases),"EL_CONFLICT")
    masks=_masks(grid,geom)
    records=[dict(proof=proof,rescan=delta,distances=result),rows,masks]
    return dict(anchor=digest(records),labels=len(geom),positions=len(groups),
                overlap=len(geom)-len(groups),rows=len(rows),sites=len(sources),
                paths=len(sources)*len(geom),pairs=len(result["pairs"]),differences=dict(differences),
                conflicts=result["differences"],location_checks=len(cases),
                exclusion_checks=len(masks)*len(geom),permissions=0,strict_grants=0),records
