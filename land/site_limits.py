"""DV. Reconcile independently read opening ground limits and air facility types."""
from . import initial,site_orders
from .kernel import digest,integer,require,token

_TERRAIN=("COMMON","DESERT","SALT","MOUNTAIN","CITY")
_AIR=("NONE","AIRFIELD","STRIP","BASIN","ALIGHTING")


def _check(v):
    require(type(v) is dict and v.keys()=={"proof","readers","menus","first","second","sites","scale"}
            and initial._hash(v["proof"]) and type(v["readers"]) is list and len(v["readers"])==2
            and all(map(initial._hash,v["readers"])) and v["readers"][0]!=v["readers"][1]
            and all(type(v[k]) is dict for k in ("menus","first","second","sites","scale")),
            "DV_INPUT")
    sites,scale=v["sites"],v["scale"]
    require(scale.keys()=={"common","city","mountain","airfield","strip"}
            and all(integer(x,1) for x in scale.values())
            and scale["city"]>scale["common"]>scale["mountain"]
            and scale["airfield"]>scale["strip"],"DV_SCALE")
    menu=set()
    for k,opts in v["menus"].items():
        require(token(k) and site_orders._ids(opts) and opts,"DV_MENU")
        menu.update(opts)
    require(sites and sites.keys()==menu,"DV_SITES")
    onmap=set()
    for k,surface in sites.items():
        if surface=="BOX":
            require(k.startswith("BOX/") and site_orders._location([k[4:]])=="NAME","DV_BOX")
        else:
            require(surface in ("LAND","COAST") and site_orders._site(k),"DV_SURFACE")
            onmap.add(k)
    distinct=set()
    for name in ("first","second"):
        require(v[name].keys()==onmap,"DV_MISSING")
        for row in v[name].values():
            require(type(row) is list and len(row)==3 and row[0] in (*_TERRAIN,None)
                    and (type(row[1]) is bool or row[1] is None) and row[2] in (*_AIR,None)
                    and id(row) not in distinct,"DV_READING")
            distinct.add(id(row))


def _match(x,y):
    return x if x==y else None


def classify(v,*,expected):
    """A common stop limit does not imply common movement costs or site rights."""
    require(digest(v)==expected,"DV_PIN")
    _check(v)
    sites={}
    scale=v["scale"]
    cap={k:scale[k.lower()] if k in ("CITY","MOUNTAIN") else scale["common"] for k in _TERRAIN}
    air={k:scale[k.lower()] if k in ("AIRFIELD","STRIP") else 0 for k in _AIR}
    for k,surface in sorted(v["sites"].items()):
        if surface=="BOX":
            sites[k]=dict(box=True,limits=[],ground=None,city=None,air_slots=None,facility=None,
                          garrison=None,issues=[])
            continue
        x,y=v["first"][k],v["second"][k]
        ground,garrison,facility=(_match(a,b) for a,b in zip(x,y,strict=True))
        city=None
        limits=[]
        if x[0] and y[0]:
            city=_match(x[0]=="CITY",y[0]=="CITY")
            limits=sorted({cap[x[0]],cap[y[0]]})
        issues=[key for key,item in (("AIR",facility),("GARRISON",garrison),("TERRAIN",ground))
                if item is None]
        sites[k]=dict(box=False,limits=limits,ground=ground,city=city,air_slots=air.get(facility),
                      facility=facility,garrison=garrison,issues=issues)
    result=dict(sites=sites,pending=[k for k,r in sites.items() if r["issues"]],
                proof=expected,strict="UNRESOLVED",activated=False)
    return result|dict(seal=digest(result))
