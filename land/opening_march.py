"""ET. One independent foot detachment in a quiet part of a pinned opening."""
from collections import defaultdict
from copy import deepcopy
from fractions import Fraction

from . import accounts,initial,opening_lift,opening_ready,opening_roads,opening_stacks
from . import sheet_distance,terrain
from .kernel import SIDES,canonical,digest,integer,require,token


name="ET/opening-march-v1"


def _stops(base,stop,grid,cells,k,side,size,rules):
    require(opening_ready._sealed(stop) and stop["seal"]==base["stop"]
            and stop["strict"]=="UNRESOLVED" and stop["activated"] is False,"ET_STOPS")
    roots=defaultdict(set)
    enemy=set()
    occupied={}
    for key,p in base["units"].items():
        if key!=p["controller"]:
            continue
        u=p["unit"]
        at=u["at"]
        roots[at].add(key)
        if at.startswith("BOX/"):
            continue
        pos=sheet_distance.position(grid,at)
        require(occupied.setdefault(pos,at)==at,"UNRESOLVED_ET_ALIAS")
        if u["side"]!=side:
            enemy.add(pos)
    table=stop["sites"]
    require(roots.keys()==table.keys() and all(type(w["pieces"]) is list
            and sorted(w["pieces"])==sorted(roots[at]) for at,w in table.items()),"ET_ROSTER")
    radius=rules["repeat_radius"]
    require(integer(radius,2) and integer(rules["company_max"]),"ET_RADIUS")
    free={}
    for at,c in cells.items():
        pos=sheet_distance.position(grid,at)
        require(occupied.get(pos,at)==at,"UNRESOLVED_ET_ALIAS")
        limit=c["limit"]
        if any(sheet_distance._apart(pos,m)<=radius for m in enemy):
            free[at]=None
            continue
        if at not in table:
            free[at]=limit
            continue
        w=table[at]
        require(w["status"]=="FIT" and canonical(w["limits"])==canonical([limit])
                and type(w["outcomes"]) is list and w["outcomes"] and
                all(type(y) is list and len(y)==2 and all(integer(n) for n in y)
                    and y[0]<=limit and y[1]<=rules["company_max"] for y in w["outcomes"]),
                "ET_FIT")
        counts=[r[0] for r in w["outcomes"]]
        # No new exemptions. Existing exemptions must already be proved by DW.
        upper=sum(max(base["roots"][key]) for key in roots[at])
        own=size if k in roots[at] else 0
        require(own<=min(counts)<=max(counts)<=upper,"ET_ACCOUNT")
        free[at]=max(0,limit-(upper-own))
    return free


def _foot_order(v,rules):
    source=v["source"]
    prior=source["source"]
    base=prior["base"]
    cp=v["lift"]
    w=v["stacks"]
    require(canonical(opening_stacks.review(w,expected=digest(w)))==canonical(v["stop"])
            and all(x["status"] in ("FIT","BOX") for x in v["stop"]["sites"].values())
            and canonical(w["army"])==canonical(prior["army"])
            and w["company_max"]==rules["company_max"]
            and canonical(w["services"])==canonical(
                {key:a["service"] for key,a in base["units"].items()}),"ET_DW")
    p=opening_lift.project(source,expected=digest(source))
    require(cp["start"]["plan"]["seal"]==p["seal"],"ET_PLAN")
    result=opening_lift.release(cp,expected=digest(cp))
    require(result["source"]==p["seal"] and result["manifest"]==base["seal"],"ET_LIFT")
    k=v["member"]
    require(token(k) and k in result["orders"],"ET_MEMBER")
    o=result["orders"][k]
    person=base["units"][k]
    u=person["unit"]
    sizes=base["roots"][k]
    require(o["alone"] and o["mode"]=="WALK" and o["root"]==k and not o["holds"]
            and not any(result["pools"][k]["total"]) and not any(person["received"])
            and not o["printed"] and u["assigned"] is u["attached"] is None
            and u["side"]=="CW" and o["at"]==u["at"] and not u["holds"]
            and len(sizes)==1 and integer(sizes[0],1),"ET_SOLO")
    require(integer(rules.get("nonmotor_max"),1)
            and rules["nonmotor_max"]==p["rates"]["top"]
            and rules["voluntary_factor"]==p["rates"]["limit"],"ET_TARIFF")
    return base,k,u,o,sizes,result


def _bind(v,expected):
    area=v["area"]
    cells,_=opening_roads._check(area,area["seal"])
    rules=area["rules"]
    base,k,u,o,sizes,result=_foot_order(v,rules)
    require(o["at"] in cells,"ET_TARIFF")
    free=_stops(base,v["stop"],v["grid"],cells,k,u["side"],sizes[0],rules)
    encumbered=sorted(at for at,n in free.items() if n is None or n<sizes[0])
    require(o["at"] not in encumbered,"UNRESOLVED_ET_START")
    x=dict(proof=expected,manifest=base["seal"],assignment=result["seal"],area=deepcopy(area),
           member=k,origin=o["at"],side=o["side"],size=sizes[0],cpa=o["pace"],cap=o["cap"],
           free=free,encumbered=encumbered,strict="UNRESOLVED",activated=False)
    return x|dict(seal=digest(x))


def bind(v,*,expected):
    """Host pairs ER replay, equivalent EP occupancy, the DX stop table and ES."""
    require(digest(v)==expected and type(v) is dict and v.keys()=={
            "source","stop","area","member","lift","grid","stacks"},"ET_SOURCE")
    try:
        return _bind(v,expected)
    except (AttributeError,KeyError,IndexError,TypeError) as exc:
        raise ValueError("ET_SCHEMA") from exc


def _check(p):
    require(opening_ready._sealed(p) and p.keys()=={"proof","manifest","assignment","area",
            "member","origin","side","size","cpa","cap","free","encumbered","strict",
            "activated","seal"} and p["strict"]=="UNRESOLVED" and p["activated"] is False
            and all(initial._hash(p[t]) for t in ("proof","manifest","assignment"))
            and p["side"]=="CW" and token(p["member"]) and token(p["origin"])
            and integer(p["size"],1) and integer(p["cpa"],1),"ET_AUTH")
    area=p["area"]
    cells,_=opening_roads._check(area,area["seal"])
    rules=area["rules"]
    require(p["origin"] in cells and p["cpa"]<=rules["nonmotor_max"]
            and p["cap"]==str(p["cpa"]*Fraction(rules["voluntary_factor"]))
            and type(p["free"]) is dict and p["free"].keys()==cells.keys()
            and all(n is None or integer(n) and n<=cells[k]["limit"] for k,n in p["free"].items())
            and p["encumbered"]==sorted(k for k,n in p["free"].items() if n is None or n<p["size"])
            and p["origin"] not in p["encumbered"],"ET_BOUNDS")


def _account(p,spent,cohesion):
    return {p["member"]:dict(side=p["side"],parent=None,cpa=p["cpa"],size=p["size"],
            training=False,transport=None,spent=spent,cohesion=cohesion)}


def opening(plan,sky,*,expected):
    _check(plan)
    require(plan["seal"]==expected and sky in terrain.WEATHER,"ET_SEAL")
    accounts.validate(_account(plan,"0",0),plan["area"]["rules"])
    return dict(plan=deepcopy(plan),sky=sky,at=plan["origin"],steps=[],spent="0",cohesion=0,
                status="MARCH")


def _quote(p,sky,at,spent,cohesion,dest,way):
    area=p["area"]
    rules=area["rules"]
    require(token(dest) and dest not in p["encumbered"] and way in ("","track","road")
            and cohesion>rules["collapse"],"ILLEGAL_ET_DESTINATION")
    edge=next((e for e in area["board"]["edges"] if e[:2]==[at,dest]),None)
    require(edge is not None and not edge[2],"ILLEGAL_ET_EDGE")
    price=opening_roads._cost(area,area["board"]["cells"],at,dest,edge[3],way,sky)
    total=Fraction(spent)+price
    require(total<=Fraction(p["cap"]),"ILLEGAL_ET_LIMIT")
    after=accounts.charge(_account(p,spent,cohesion),p["member"],rules,"MOVE",str(price))
    row=after[p["member"]]
    return dict(origin=at,at=dest,way=way,cost=str(price),spent=row["spent"],
                cohesion=row["cohesion"])


def _post(s,dest,way):
    require(s["status"]=="MARCH","ET_CLOSED")
    q=_quote(s["plan"],s["sky"],s["at"],s["spent"],s["cohesion"],dest,way)
    s["steps"].append(q)
    s.update(at=dest,spent=q["spent"],cohesion=q["cohesion"])


def validate(s):
    require(type(s) is dict and s.keys()=={"plan","sky","at","steps","spent","cohesion","status"}
            and s["status"] in ("MARCH","STOPPED") and type(s["steps"]) is list,"ET_STATE")
    fresh=opening(s["plan"],s["sky"],expected=s["plan"]["seal"])
    for q in s["steps"]:
        require(type(q) is dict and {"at","way"}<=q.keys(),"ET_STEP")
        _post(fresh,q["at"],q["way"])
    fresh["status"]=s["status"]
    require(canonical(fresh)==canonical(s),"ET_TRAIL")


def validate_initial(s):
    require(s["status"]=="MARCH" and not s["steps"],"ET_REPLAY_ONLY")


def choices(s,actor):
    p=s["plan"]
    if actor!=p["side"] or s["status"]!="MARCH":
        return
    for a,b,_,link in p["area"]["board"]["edges"]:
        if a!=s["at"]:
            continue
        for way in (("",link) if link else ("",)):
            try:
                _quote(p,s["sky"],a,s["spent"],s["cohesion"],b,way)
            except ValueError as exc:
                if str(exc).startswith("ILLEGAL_") or str(exc)=="UNRESOLVED_FRACTIONAL_DP":
                    continue
                raise
            yield "STEP",[b,way]
    yield "STOP",[]


def apply(s,actor,op,args,dice):
    require(actor in SIDES and (op,args) in choices(s,actor),"ET_ORDER")
    if op=="STEP":
        _post(s,*args)
    else:
        s["status"]="STOPPED"


def observe(s,actor):
    if actor!=s["plan"]["side"]:
        return {}
    return deepcopy({t:s[t] for t in ("sky","at","spent","cohesion","status","steps")}
               |{t:s["plan"][t] for t in ("member","cpa","cap","size")})


def release(cp,*,expected):
    """Hand off the verified delta, without advancing the operation or altering EP."""
    from . import engine
    require(type(cp) is dict and cp.get("domain")==name,"ET_DOMAIN")
    s=engine.restore(cp,expected=expected).state
    require(s["status"]=="STOPPED","ET_UNFINISHED")
    r={t:s[t] for t in ("sky","at","spent","cohesion","steps")}
    p=s["plan"]
    r.update(proof=expected,manifest=p["manifest"],plan=p["seal"],origin=p["origin"],
             member=p["member"],strict="UNRESOLVED",activated=False)
    return r|dict(seal=digest(r))
