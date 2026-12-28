"""EL. Straight hex counts on the printed lattice, independent of traffic or terrain."""
from collections import defaultdict,deque
from copy import deepcopy

from . import initial,site_orders
from .kernel import canonical,digest,integer,require,token


def _grid(v):
    require(type(v) is dict and v.keys()=={"sheets","rows","pitch"}
            and token(v["sheets"]) and v["sheets"] in "ABCDE"
            and integer(v["rows"],1) and v["rows"]<=60
            and integer(v["pitch"],1) and v["pitch"]<=33,"EL_GRID")
    return v["sheets"],v["rows"],v["pitch"]


def position(grid,k):
    sheets,rows,pitch=_grid(grid)
    require(site_orders._site(k) and k[0] in sheets,"EL_LABEL")
    row,col=int(k[1:3]),int(k[3:])
    require(row<=rows and col<=pitch+row%2,"EL_EDGE")
    return row,2*(pitch*sheets.index(k[0])+col)-row%2


def _apart(a,b):
    dr=abs(a[0]-b[0])
    dx=abs(a[1]-b[1])
    return max(dr,(dr+dx)//2)


def distance(grid,first,second):
    return _apart(position(grid,first),position(grid,second))


def lattice(grid):
    sheets,rows,pitch=_grid(grid)
    groups=defaultdict(list)
    for sheet in sheets:
        for i in range(1,rows+1):
            for j in range(1,pitch+1+i%2):
                k=f"{sheet}{i:02}{j:02}"
                groups[position(grid,k)].append(k)
    return dict(groups)


def proximity(grid,origins):
    """Minimum nominal count from a non-empty set, including every printed alias."""
    require(type(origins) is list and origins and all(map(token,origins))
            and len(origins)==len(set(origins)),"EL_ORIGINS")
    start={position(grid,k) for k in origins}
    cells=lattice(grid)
    queue=deque(sorted(start))
    costs=dict.fromkeys(start,0)
    while queue:
        r,x=queue.popleft()
        for dr,dx in ((0,-2),(0,2),(-1,-1),(-1,1),(1,-1),(1,1)):
            neighbor=(r+dr,x+dx)
            if neighbor in cells and neighbor not in costs:
                costs[neighbor]=costs[r,x]+1
                queue.append(neighbor)
    require(len(costs)==len(cells),"EL_DISCONNECTED")
    return {k:costs[pos] for pos,labels in cells.items() for k in labels}


def outside(grid,occupied,options,radius):
    require(integer(radius) and type(options) is list and all(map(token,options))
            and len(options)==len(set(options)),"EL_RADIUS")
    counts=proximity(grid,occupied)
    require(set(options)<=counts.keys(),"EL_TARGET")
    return sorted(k for k in options if counts[k]>radius)


def _read(grid,index):
    require(type(index) is list and len(index)>=2,"EL_TABLE")
    rows={}
    taken=set()
    for i,entry in enumerate(index):
        require(type(entry) is list and len(entry)==i+1 and all(integer(n,1) for n in entry[1:]),
                "EL_ROW")
        key=entry[0]
        pos=position(grid,key)
        require(pos not in taken,"EL_DUPLICATE")
        taken.add(pos)
        rows[key]=entry[1:]
    return rows


def reconcile(v,*,expected):
    require(type(v) is dict and v.keys()=={"grid","first","second","readers","variants"}
            and digest(v)==expected and type(v["readers"]) is list
            and len(v["readers"])==2 and all(map(initial._hash,v["readers"]))
            and len(set(v["readers"]))==2 and type(v["variants"]) is dict,"EL_PIN")
    grid=v["grid"]
    rows=_read(grid,v["first"])
    other=_read(grid,v["second"])
    require(canonical(v["first"])==canonical(v["second"])
            and {id(r) for r in v["first"]}.isdisjoint(id(r) for r in v["second"]),
            "EL_TWO_READINGS")
    require(list(rows)==list(other) and v["variants"].keys()<=rows.keys(),"EL_INDEX")
    ids=list(rows)
    comparisons=[]
    for k,row in rows.items():
        for t,n in zip(ids[:len(row)],row,strict=True):
            comparisons.append([k,t,n,distance(grid,k,t)])
    by={}
    alternatives=defaultdict(list)
    occupied={position(grid,t) for t in rows}
    for k,x in v["variants"].items():
        site=position(grid,x)
        require(site not in occupied,"EL_USED")
        alternatives[site].append(k)
        cases=[]
        for a,b,printed,observed in comparisons:
            if k in (a,b):
                target=b if k==a else a
                cases.append([target,printed,observed,distance(grid,x,target)])
        by[k]=dict(variant=x,comparison=cases)
    shared=sorted(sorted(g) for g in alternatives.values() if len(g)>1)
    out=dict(grid=deepcopy(grid),proof=expected,pairs=comparisons,variants=by,shared=shared,
             differences=sum(n!=m for _,_,n,m in comparisons),passage=False,strict="UNRESOLVED")
    return out|dict(seal=digest(out))
