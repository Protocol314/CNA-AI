"""ES. First-OS foot costs on fully read same-sheet land windows."""
from copy import deepcopy
from heapq import heappop,heappush
from itertools import combinations
from fractions import Fraction

import re

from . import atlas,depot_ground,initial,opening_ready,site_orders,terrain
from .kernel import digest,integer,require,token


def _read(row):
    require(type(row) is dict and row.keys()=={"cells","edges"}
            and type(row["cells"]) is dict and 0<len(row["cells"])<=256
            and type(row["edges"]) is list,"ES_READ")
    cells=row["cells"]
    for k,f in cells.items():
        require(site_orders._site(k) and type(f) is list and len(f)==3
                and f[0] in ("clear","rough") and type(f[1]) is type(f[2]) is bool,"ES_CELL")
    require(len({k[0] for k in cells})==1,"ES_SHEET")
    pairs={}
    for item in row["edges"]:
        require(type(item) is list and len(item)==3 and all(token(i) and i in cells for i in item[:2])
                and item[2] in ("","track","road","unfinished"),"ES_EDGE")
        a,b=sorted(item[:2])
        require((a,b) not in pairs and atlas.printed_neighbors(a,b),"ES_ADJACENCY")
        pairs[a,b]=item[2]
    require(pairs.keys()=={(a,b) for a,b in combinations(sorted(cells),2)
                           if atlas.printed_neighbors(a,b)},"ES_INCOMPLETE")
    return cells,pairs


def _reading(cells,pairs,rules):
    data={}
    for k,t in cells.items():
        i,j=int(k[1:3]),int(k[3:])
        field=rules["terrain"][t[0]]
        require(type(field) is list and len(field)==4 and integer(field[3],1),"ES_LIMIT")
        data[k]=dict(sheet=k[0],number=k[1:],q=i,r=j-(i-1)//2,land=t[0],limit=field[3])
    edges=[]
    for (a,b),mark in sorted(pairs.items()):
        way="track" if mark=="unfinished" else mark
        edges.extend([[a,b,"",way],[b,a,"",way]])
    return dict(cells=data,edges=edges)


def _positive(x):
    return integer(x,1) and x<1000000 or token(x) and bool(re.fullmatch(
           r"[1-9][0-9]{0,5}(?:/[1-9][0-9]{0,5})?",x))


def compile_area(v,*,expected):
    """Host only. Both readings must include even the unmarked adjacent sides."""
    require(digest(v)==expected and type(v) is dict and v.keys()=={
            "first","second","date","proof","rules"} and type(v["proof"]) is list
            and len(v["proof"])==2 and all(map(initial._hash,v["proof"]))
            and len(set(v["proof"]))==2 and type(v["date"]) is list
            and all(integer(n) for n in v["date"]) and v["date"]==[1,1],"ES_PIN")
    require(not set(depot_ground._storage(v["first"])).intersection(
            depot_ground._storage(v["second"])),"ES_SHARED")
    left,a=_read(v["first"])
    right,b=_read(v["second"])
    require(left.keys()==right.keys() and all(left[k][::2]==right[k][::2] for k in left)
            and a==b,"UNRESOLVED_ES_COMPARISON")
    r=v["rules"]
    require(type(r) is dict and type(r.get("terrain")) is dict and r.get("dev_d10") is True
            and type(r.get("crossing")) is dict and type(r.get("road")) is list
            and len(r["road"])>=3 and _positive(r["road"][0])
            and _positive(r.get("track_factor")) and Fraction(r["track_factor"])<1
            and integer(r.get("sand_factor"),2) and r["sand_factor"]<1000000
            and all(type(r["terrain"].get(t[0])) is list and len(r["terrain"][t[0]])==4
                    and _positive(r["terrain"][t[0]][0]) for t in left.values()),"ES_RULES")
    board=atlas.build(_reading(left,a,r),_reading(right,b,r))
    result=dict(proof=expected,source=deepcopy(v),board=board,rules=deepcopy(r),
                villages=sorted(k for k,t in left.items() if t[2]),
                coast=sorted(k for k,t in left.items() if t[1] and right[k][1]),
                held=sorted(k for k,t in left.items() if t[1]!=right[k][1]),
                unbuilt=[list(key) for key in sorted(a) if a[key]=="unfinished"],
                strict="UNRESOLVED",activated=False)
    return result|dict(seal=digest(result))


def _check(area,expected):
    require(opening_ready._sealed(area) and area["seal"]==expected
            and initial._hash(area.get("proof")) and type(area.get("source")) is dict
            and compile_area(area["source"],expected=area["proof"])["seal"]==expected,"ES_AREA")
    return atlas._checked(area["board"])


def _cost(area,cells,a,b,link,way,sky):
    require(way=="" or way==link,"ILLEGAL_ES_WAY")
    cp,bp=terrain.quote(area["rules"],"CW","line",False,cells[a]["land"],
                        cells[b]["land"],"",link,way,sky)
    require(cp>0 and not bp,"ES_COST")
    return cp


def leg(area,a,b,way,sky,*,expected):
    cells,edges=_check(area,expected)
    require(token(a) and token(b) and (a,b) in edges and edges[a,b][0]=="","ES_LEG")
    return _cost(area,cells,a,b,edges[a,b][1],way,sky)


def paths(area,start,sky,avoid,*,expected):
    """Dijkstra over positive exact quotes. Ties use leg count then lexical path."""
    cells,edges=_check(area,expected)
    require(token(start) and start in cells and sky in terrain.WEATHER and type(avoid) is list
            and all(token(k) and k in cells for k in avoid) and len(set(avoid))==len(avoid)
            and start not in avoid,"ES_QUERY")
    adj={k:[] for k in cells if k not in avoid}
    for (a,b),(mark,link) in edges.items():
        require(not mark,"ES_OBSTACLE")
        if a in adj and b in adj:
            for way in (("",link) if link else ("",)):
                adj[a].append((b,way,_cost(area,cells,a,b,link,way,sky)))
    best={start:(Fraction(),0,())}
    heap=[(*best[start],start)]
    while heap:
        cost,n,steps,a=heappop(heap)
        if best[a]!=(cost,n,steps):
            continue
        for b,way,value in adj[a]:
            trial=(cost+value,n+1,steps+((b,way),))
            if b not in best or trial<best[b]:
                best[b]=trial
                heappush(heap,(*trial,b))
    prices={k:dict(cp=str(z[0]),steps=[list(step) for step in z[2]]) for k,z in sorted(best.items())}
    result=dict(proof=expected,sky=sky,start=start,avoid=sorted(avoid),paths=prices,
                unreachable=sorted(adj.keys()-prices.keys()),strict="UNRESOLVED",activated=False)
    return result|dict(seal=digest(result))
