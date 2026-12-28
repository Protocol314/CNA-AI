"""EN. Initial ground dump districts. No stocks or occupation are assigned."""
from . import initial,sheet_distance,site_orders
from .kernel import SIDES,digest,integer,require


def _read(v,rows,pitch):
    require(type(v) is dict and v.keys()=={"border","spans","held"}
            and type(v["spans"]) is dict and v["spans"].keys()=={"C","D"}
            and type(v["border"]) is list and len(v["border"])==rows
            and all(c is None or integer(c) and c<=pitch+i%2
                    for i,c in enumerate(v["border"],1))
            and site_orders._ids(v["held"]),"EN_SCAN")
    result={}
    for sheet,lines in v["spans"].items():
        require(type(lines) is list and len(lines)==rows,"EN_ROWS")
        for i,groups in enumerate(lines,1):
            stop=pitch+i%2
            require(type(groups) is list,"EN_GROUPS")
            land=set()
            tail=-1
            for pair in groups:
                require(type(pair) is list and len(pair)==2
                        and all(integer(n,1) for n in pair)
                        and tail+1<pair[0]<=pair[1]<=stop,"EN_SPAN")
                land.update(range(pair[0],pair[1]+1))
                tail=pair[1]
            cut=v["border"][i-1]
            for j in range(1,stop+1):
                country="AX" if sheet=="C" and (cut is None or j<=cut) else "CW"
                result[f"{sheet}{i:02}{j:02}"]=country if j in land else None
    require(set(v["held"])<=result.keys(),"EN_HELD")
    return result


def _storage(v):
    if type(v) in (list,dict):
        yield id(v)
        for x in (v.values() if type(v) is dict else v):
            yield from _storage(x)


def _region(scans,keys,pending):
    claims={r[k] for k in keys for r in scans}
    if set(keys)&pending or None in claims and len(claims)>1:
        return None,["COAST"]
    if claims=={None}:
        return None,["NO_LAND"]
    if len(claims)>1:
        return None,["BORDER"]
    return claims.pop(),[]


def inspect(v,*,expected):
    require(digest(v)==expected and type(v) is dict and v.keys()=={
            "first","second","grid","occupied","air","proof","readers","radius"}
            and initial._hash(v["proof"]) and type(v["readers"]) is list
            and len(v["readers"])==2 and all(map(initial._hash,v["readers"]))
            and len(set(v["readers"]))==2 and integer(v["radius"])
            and type(v["occupied"]) is dict and set(v["occupied"])==set(SIDES)
            and all(xs and site_orders._ids(xs) for xs in v["occupied"].values())
            and site_orders._ids(v["air"]),"EN_PROOF")
    grid=v["grid"]
    sheets,rows,pitch=sheet_distance._grid(grid)
    require("BCDE" in sheets,"EN_EXTENT")
    a,b=v["first"],v["second"]
    scans=[_read(x,rows,pitch) for x in (a,b)]
    require(set(_storage(a)).isdisjoint(_storage(b)),"EN_COPY")
    pending=set(a["held"]+b["held"])
    troops={}
    for side,places in v["occupied"].items():
        for k in places:
            pos=sheet_distance.position(grid,k)
            require(troops.setdefault(pos,side)==side,"EN_MIXED")
    facilities={sheet_distance.position(grid,k) for k in v["air"]}
    require(len(facilities)==len(v["air"]) and set(v["air"])<=scans[0].keys(),"EN_FIELDS")
    world=sheet_distance.lattice(grid)
    for pos in troops:
        keys=[k for k in world[pos] if k in scans[0]]
        if keys:
            _,flags=_region(scans,keys,pending)
            require(not set(flags)&{"NO_LAND","COAST"},"EN_OCCUPIED_LAND")
    distances=sheet_distance.proximity(grid,v["occupied"]["CW"])
    cells={}
    index={}
    menus={s:dict(real=[],dummy=[]) for s in SIDES}
    for pos,aliases in world.items():
        keys=[k for k in aliases if k in scans[0]]
        if not keys:
            continue
        key=keys[0]
        index.update(dict.fromkeys(keys,key))
        area,hold=_region(scans,keys,pending)
        near=distances[key]
        if area:
            if len(keys)<len(aliases):
                hold.append("EDGE")
            if troops.get(pos,area)!=area:
                hold.append("OPPOSING")
            if area=="AX" and near<=v["radius"]:
                hold.append("RADIUS")
        air=pos in facilities
        cells[key]=dict(area=area,sites=keys,hold=hold,nearest=near,air=air,
                        occupant=troops.get(pos))
        if not hold:
            menus[area]["real"].append(key)
            if not air:
                menus[area]["dummy"].append(key)
    require(index.keys()==scans[0].keys(),"EN_INCOMPLETE")
    result=dict(proof=expected,cells=cells,index=index,menus=menus,
                activated=False,strict="UNRESOLVED")
    return result|dict(seal=digest(result))
