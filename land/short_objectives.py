"""EX. Necessary occupancy bounds for the first short scenario, no inferred route."""
from collections import defaultdict
from copy import deepcopy

from . import depot_ground,initial,opening_ready,sheet_distance,short_column,short_victory
from .kernel import SIDES,canonical,digest,require,token


_STYLES=("TEXT","EITHER","BOTH")


def _verify(grid,r):
    areas,goals=r["areas"],r["goals"]
    require(type(areas) is dict and type(r["routes"]) is dict and type(r["passage"]) is list
            and len(r["passage"])==3,"EX_SHAPE")
    require(not areas.keys()&set(grid["sheets"]),"EX_NAMES")
    sites=[x for labels in areas.values() for x in labels]
    short_victory.validate("60.22",dict(complete=True,areas=areas,sites=sites,goals=goals))
    key,primary,other=r["passage"]
    require(token(key) and areas[key]==[primary] and sheet_distance.distance(grid,primary,other)==1,
            "EX_PASS")
    physical={sheet_distance.position(grid,x) for x in sites+[other]}
    require(len(physical)==len(sites)+1 and
            {g["route"] for g in goals}==r["routes"].keys(),"EX_SITE")
    for endpoints in r["routes"].values():
        require(type(endpoints) is list and endpoints and all(map(token,endpoints))
                and len(endpoints)==len(set(endpoints)) and (set(endpoints)<=areas.keys()
                or len(endpoints)==1 and endpoints[0] not in areas
                and endpoints[0] in list(grid["sheets"])),"EX_ROUTE")


def _safe(grid,table):
    try:
        _verify(grid,table)
    except (KeyError,IndexError,AttributeError,TypeError) as exc:
        raise ValueError("EX_INPUT") from exc


def _check(table):
    require(opening_ready._sealed(table)
            and table.keys()=={"areas","goals","passage","routes","grid","proof","seal"}
            and initial._hash(table["proof"]),"EX_TABLE")
    _safe(table["grid"],table)


def chart(v,*,expected):
    """Resolve two independent sets of objective groupings; no route fulfillment."""
    require(digest(v)==expected and type(v) is dict and v.keys()=={"grid","first","second","readers"}
            and type(v["readers"]) is list and len(v["readers"])==2
            and all(map(initial._hash,v["readers"])) and v["readers"][0]!=v["readers"][1],
            "EX_PROOF")
    a,b=v["first"],v["second"]
    require(type(a) is dict and a.keys()=={"areas","goals","passage","routes"}
            and canonical(a)==canonical(b)
            and set(depot_ground._storage(a)).isdisjoint(depot_ground._storage(b)),"EX_CHART")
    _safe(v["grid"],a)
    row=deepcopy(a|dict(grid=v["grid"],proof=expected))
    return row|dict(seal=digest(row))


def _occupants(grid,pieces):
    require(type(pieces) is dict and pieces,"EX_POSITIONS")
    locations={}
    covered=defaultdict(set)
    for key,u in pieces.items():
        require(token(key) and type(u) is dict and u.keys()=={"at","side"}
                and u["side"] in SIDES and token(u["at"]),"EX_PIECE")
        site,side=u["at"],u["side"]
        if site.startswith("BOX/"):
            require(token(site[4:]) and "/" not in site[4:],"EX_BOX")
            continue
        point=sheet_distance.position(grid,site)
        require(locations.setdefault(point,side)==side,"EX_MIXED")
        covered[side].add(point)
    return covered


def bound(table,pieces,*,expected,style):
    """Even every occupant with perfect supply cannot take more than this many areas."""
    _check(table)
    require(table["seal"]==expected and style in _STYLES,"EX_TABLE")
    grid=table["grid"]
    board=_occupants(grid,pieces)
    key,primary,other=table["passage"]
    places={k:{sheet_distance.position(grid,x) for x in xs} for k,xs in table["areas"].items()}
    if style!="TEXT":
        places[key].add(sheet_distance.position(grid,other))
    tests=[]
    possible=[]
    for g in table["goals"]:
        here=board[g["side"]]
        covered=[]
        for area in g["areas"]:
            if area==key and style=="BOTH":
                match=places[area]<=here
            else:
                match=bool(places[area]&here)
            if match:
                covered.append(area)
        deficit=max(0,g["need"]-len(covered))
        if not deficit:
            possible.append([g["side"],g["level"]])
        tests.append(dict(side=g["side"],level=g["level"],route=g["route"],
                          present=covered,absent=sorted(set(g["areas"])-set(covered)),
                          short=deficit))
    x=dict(status="NEEDS_PROOF" if possible else "NO_POSITION",
           checks=tests,style=style,possible=possible,source=expected,roster=digest(pieces),
           winner=None,activated=False,strict="UNRESOLVED")
    return x|dict(seal=digest(x))


def review(table,v,cp,*,expected):
    require(digest([table,v,cp])==expected,"EX_BINDING")
    _check(table)
    r=short_column.release(v,cp,expected=digest(cp))
    base=v["entry"]["base"]["units"]
    entrants=v["entry"]["entries"]["units"]
    require(canonical(table["grid"])==canonical(v["entry"]["grid"])
            and base.keys()|entrants.keys()==r["positions"].keys()
            and not base.keys()&entrants.keys(),"EX_ROSTER")
    pieces={k:dict(at=at,side=base[k]["unit"]["side"] if k in base else entrants[k]["side"])
            for k,at in r["positions"].items()}
    styles={t:bound(table,pieces,expected=table["seal"],style=t) for t in _STYLES}
    options={canonical(result["possible"]) for result in styles.values()}
    deficits={tuple(x["short"] for x in result["checks"]) for result in styles.values()}
    out=dict(proof=expected,end=r["seal"],styles=styles,observed=len(pieces),
             stable=len(options)==1,same_deficits=len(deficits)==1,
             winner=None,activated=False,strict="UNRESOLVED")
    return out|dict(seal=digest(out))
