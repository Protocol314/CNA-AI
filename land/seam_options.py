"""EM. Compare physical readings for previously withheld same-row crossings."""
from copy import deepcopy
from itertools import product
import re

from . import corridors,engine,initial,junctions,sheet_distance
from .kernel import SIDES,digest,integer,require,token


def _reading(r,n):
    require(type(r) is dict and r.keys()=={"land","visible","coast","leg"}
            and all(type(r[k]) is list and len(r[k])==n for k in ("land","visible","coast"))
            and all(type(x) is bool for x in r["visible"]+r["coast"])
            and type(r["leg"]) is list and len(r["leg"])==n//2
            and all(x in ("0","r","t","?","x") for x in r["leg"]),"EM_READING")
    for kind,coast in zip(r["land"],r["coast"],strict=True):
        require(token(kind) and set(kind)<=set("CGRVX") and len(set(kind))==len(kind)
                and (kind=="X" and not coast or kind!="X" and ("X" not in kind or coast)),
                "EM_SURFACE")


def _cells(grid,key):
    require(token(key) and re.fullmatch("(?:AB|BC|CD|DE)[0-9]{2}",key),"EM_KEY")
    _,_,p=sheet_distance._grid(grid)
    left,right=key[0]+key[2:],key[1]+key[2:]
    start,finish=left+f"{p:02}",right+"01"
    require(sheet_distance.distance(grid,start,finish)==1,"EM_SPAN")
    if int(key[2:])%2:
        over,end=left+f"{p+1:02}",right+"02"
        require(sheet_distance.distance(grid,over,finish)==0 and
                sheet_distance.distance(grid,over,end)==1,"EM_ALIAS")
        return [[start],[over,finish],[end]]
    return [[start],[finish]]


def inspect(v,*,expected):
    require(digest(v)==expected and type(v) is dict and v.keys()=={
            "grid","key","readers","first","second","prior","proof"} and initial._hash(v["proof"])
            and type(v["readers"]) is list and len(v["readers"])==2
            and all(map(initial._hash,v["readers"])) and v["readers"][0]!=v["readers"][1],
            "EM_SOURCE")
    old=v["prior"]
    require(type(old) is dict and old.keys()=={"scope","stamp","legs"} and old["scope"]=="HOLD"
            and old["legs"]==[] and initial._hash(old["stamp"]),"EM_SCOPE")
    labels=_cells(v["grid"],v["key"])
    a,b=v["first"],v["second"]
    for r in (a,b):
        _reading(r,sum(map(len,labels)))
    require({id(x) for x in a.values()}.isdisjoint(id(x) for x in b.values()),"EM_SHARED")
    all_clear=all(a["visible"]+b["visible"])
    surfaces=[]
    disputed=[]
    coast_conflicts=set()
    index=0
    for i,group in enumerate(labels):
        values=set()
        shoreline=set()
        for _ in group:
            for r in (a,b):
                values.update(r["land"][index])
                shoreline.add(r["coast"][index])
            index+=1
        surfaces.append(sorted(values))
        if len(shoreline)>1:
            coast_conflicts.add(i)
        if len(values)>1 or i in coast_conflicts:
            disputed.append(i)
    edges=[]
    for i,(x,y) in enumerate(zip(a["leg"],b["leg"],strict=True)):
        ends=surfaces[i:i+2]
        if ["X"] in ends or x==y=="x":
            edges.append("WATER")
        elif x!=y or x=="?" or coast_conflicts & {i,i+1} or any("X" in choices for choices in ends):
            edges.append("HOLD")
        else:
            edges.append({"0":"","r":"road","t":"track"}[x])
    # A cut through the row precludes a crossing even when another leg is unknown.
    outcome="WATER" if "WATER" in edges else "HOLD" if "HOLD" in edges else "COMPARE"
    routes=[]
    if outcome=="COMPARE":
        for sample in product(*surfaces):
            path=[junctions._GROUND[k] for k in sample]
            steps=[dict(origin=u,destination=w,obstacle="",link=link)
                   for u,w,link in zip(path[:-1],path[1:],edges,strict=True)]
            routes.append(dict(scope="PRINT" if all_clear else "SLOT",legs=steps,
                               stamp=digest([expected,path])))
    r=dict(proof=expected,positions=labels,options=surfaces,uncertain=disputed,leg=edges,
           visible=all_clear,result=outcome,samples=routes,strict="UNRESOLVED",access=False)
    return r|dict(seal=digest(r))


def compare(v,*,expected,rules,side,motor,reverse,ways,slots,limit):
    """Same orders over every reading. No selection of the cheapest interpretation."""
    review=inspect(v,expected=expected)
    require(review["result"]=="COMPARE","UNRESOLVED_EM_CROSSING")
    require(side in SIDES and all(type(x) is bool for x in (motor,reverse,slots))
            and (review["visible"] or slots) and type(ways) is list
            and len(ways)==len(review["leg"]) and all(type(x) is str for x in ways)
            and integer(limit,1),"EM_PLAN")
    samples=[]
    paths=set()
    costs=set()
    for i,route in enumerate(review["samples"]):
        built=[True if x["link"]=="road" else None for x in route["legs"]]
        state=corridors.opening(route,expected=digest(route),rules=rules,side=side,motor=motor,
                                mode="AGREE",built=built,reverse=reverse,limit=limit,slots=slots)
        h=engine.Engine(corridors.name,state,i)
        charges=[]
        for leg,way in enumerate(ways):
            s=h.state
            require(way in s["available"],"EM_NOT_COMMON")
            charges.append(s["available"][way])
            h.submit("leg"+str(leg),leg,side,"CROSS",[way])
        cp=h.checkpoint()
        end=engine.restore(cp,expected=digest(cp)).state
        require(end["phase"]=="DONE" and not cp["record"]["cursor"],"EM_REPLAY")
        paths.add(tuple(row[0] for row in charges))
        costs.add(tuple(row[1] for row in charges))
        samples.append(dict(checkpoint=cp,charges=charges,spent=end["spent"],wear=end["wear"]))
    both=len(paths)==len(costs)==1
    r=dict(review=review["seal"],common=deepcopy(samples[0]["charges"]) if both else None,
           same_cp=len(paths)==1,same_bp=len(costs)==1,trials=samples,
           strict="UNRESOLVED",access=False)
    return r|dict(seal=digest(r))
