"""ES. A private interior land window, compared to the earlier coastline and the CP chart."""
from collections import Counter
from copy import deepcopy
from fractions import Fraction
from itertools import combinations,product
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_depot_ground import inputs as coastline,_kind
from land_terrain import _tables,LAND
from land_mixed import _read
from land import atlas,opening_roads as m
from land.kernel import canonical,digest,require


_PINS={
    "first":"8d447a88ab76234e7a9825d5a0c250949447b39d58571a0e154d39c7f70486e1",
    "second":"86b20afa4e298d284d76560aaee25f39172ff47adfc4ec9a46aa072a30378907",
    "detail":"ce2a74d50d8fe41ac3d966ac2c18167333c5e2f9a97ae5fffad34c7731870af9",
}


def _key(n):
    return "C"+str(n)


def _rows(source,second):
    if second:
        tiles=[n for band in source["window"]
               for n in range(int(band[:4]),int(band[-4:])+1)]
        villages=source["sites"]
        kind=dict(T="track",U="unfinished",R="road")
        groups=[(kind[k],legs) for k,*legs in source["links"]]
    else:
        tiles=[i*100+j for i,a,b in source["bands"] for j in range(a,b+1)]
        villages=source["village"]
        groups=[(k,path) for k in ("track","unfinished","road") for path in source[k]]
    edges={}
    for k,legs in groups:
        for a,b in zip(legs,legs[1:]):
            pair=tuple(sorted([a,b]))
            require(pair not in edges,"ES_UNIQUE")
            edges[pair]=k
    require(not source["obstacles"] and len(tiles)==len(set(tiles))==23
            and set(source["coast"]+source["rough"]+villages)<=set(tiles),"ES_BOUNDS")
    cells={_key(n):["rough" if n in source["rough"] else "clear",
                    n in source["coast"],n in villages] for n in tiles}
    out=[]
    for a,b in combinations(sorted(tiles),2):
        if second:
            adj=atlas.printed_neighbors(_key(a),_key(b))
        else:
            # Independent geometry using the two centers on the staggered grid.
            i,j=divmod(a,100)
            u,v=divmod(b,100)
            dx=2*j-i%2-(2*v-u%2)
            adj=dx*dx+3*(i-u)**2==4
        if adj:
            out.append([_key(a),_key(b),edges.pop((a,b),"")])
    require(not edges,"ES_LINK")
    return dict(cells=cells,edges=out)


def inputs():
    readings=[_read("p2-es/"+k,h) for k,h in _PINS.items()]
    require([r["reader"] for r in readings]==list(_PINS),"ES_PROVENANCE")
    a,b,d=[r["values"] for r in readings]
    rules,rows=_tables()
    u=dict(first=_rows(a,False),second=_rows(b,True),rules=rules,date=[1,1],
           proof=list(_PINS.values())[:2])
    require(a["effect"]=="track" and b["at_start"]=="T" and not d["rule"]==""
            and len(d["clips"])==len(d["sea_outside"])==2,"ES_DETAIL")
    initial=m.compile_area(u,expected=digest(u))
    require(initial["held"]==sorted(map(_key,d["sea_outside"])),"ES_RECHECK")
    v=deepcopy(u)
    for k in initial["held"]:
        require(u["first"]["cells"][k][1] and not u["second"]["cells"][k][1],"ES_INLAND")
        v["first"]["cells"][k][1]=False
    v["proof"][0]=digest([v["proof"][0],_PINS["detail"],initial["seal"]])
    _,_,_,earlier=next(coastline())
    require(all(_kind(x,k)=="CW" and k not in x["coast"]["uncertain"]
                for k in u["first"]["cells"] for x in earlier),"ES_EN")
    return v,rows,initial


def _oracle(v,rows,sky):
    # Use the second reading and independent all-pairs closure without heap traversal.
    items=v["second"]["cells"]
    distances={(k,k):Fraction(0) for k in items}
    labels={}
    for x,y,mark in v["second"]["edges"]:
        for a,b in ((x,y),(y,x)):
            raw=Fraction(rows[LAND.index(items[b][0])][1])
            ways={"":raw}
            if mark:
                if mark=="road":
                    ways["road"]=raw/2 if sky=="rain" else Fraction(rows[12][1])
                else:
                    ways["track"]=raw/2
            for way,price in ways.items():
                labels[a,b,way]=price*(v["rules"]["sand_factor"] if sky=="sand" else 1)
            distances[a,b]=min(labels[a,b,key] for key in ways)
    for k in items:
        for a,b in product(items,repeat=2):
            if (a,k) in distances and (k,b) in distances:
                through=distances[a,k]+distances[k,b]
                distances[a,b]=min(distances.get((a,b),through),through)
    return distances,labels


def run():
    v,rows,initial=inputs()
    area=m.compile_area(v,expected=digest(v))
    require(not area["held"] and canonical(area["board"])==canonical(initial["board"]),
            "ES_IDENTICAL_LAND")
    records=[initial,area]
    reports=Counter()
    nodes=sorted(area["board"]["cells"])
    for sky in ("normal","hot","rain","sand"):
        distances,labels=_oracle(v,rows,sky)
        for (a,b,way),price in labels.items():
            require(m.leg(area,a,b,way,sky,expected=area["seal"])==price,"ES_TARIFF")
            reports["quotes"]+=1
            reports["fractional"]+=price.denominator>1
        for origin in nodes:
            q=m.paths(area,origin,sky,[],expected=area["seal"])
            require(not q["unreachable"] and sorted(q["paths"])==nodes,"ES_NETWORK")
            for target,p in q["paths"].items():
                at=origin
                spent=Fraction()
                seen={origin}
                for b,way in p["steps"]:
                    require(b not in seen and (at,b,way) in labels,"ES_ROUTE")
                    spent+=labels[at,b,way]
                    seen.add(b)
                    at=b
                require(at==target and Fraction(p["cp"])==distances[origin,target]==spent,
                        "ES_MINIMUM")
                reports["distinct" if origin!=target else "same"]+=1
            records.append(q)
    return dict(anchor=digest(records),sites=len(nodes),directed=len(area["board"]["edges"]),
                comparisons=dict(reports),initial_differences=len(initial["held"]),
                reviewed=len(initial["held"])-len(area["held"]),activated=0,strict_grants=0),records
