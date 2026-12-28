"""FA. One open-country approach to previously stationary opposing units."""
from copy import deepcopy
from fractions import Fraction

from . import accounts,initial,opening_contacts,opening_march,opening_ready,sheet_distance,terrain
from . import weapon_profiles
from .kernel import SIDES,canonical,digest,integer,require,token


name="FA/front-approach-v1"


def _terrain(row,*,moving):
    require(type(row) is list and len(row)==2,"FA_BORDER")
    obstacle,link=row
    if moving:
        require((obstacle,link) in (("cliff_up",""),("",""),("","unfinished"),("","track")),
                "UNRESOLVED_FA_MOVE")
    else:
        require(obstacle in ("","down","up") and link in ("","road","track"),"UNRESOLVED_FA_ZOC")
    return obstacle,"track" if link=="unfinished" else link


def _occupied(base,grid):
    taken={sheet_distance.position(grid,a) for a in base["broken"]}
    if base["reserve"] is not None:
        taken.add(sheet_distance.position(grid,base["reserve"]["at"]))
    for side in SIDES:
        depots=base["depots"][side]
        positions=base["trucks"][side]["positions"]
        touched=set(positions)|set(depots["stock"])|set(depots["dummy"])
        for labels in depots["unlimited"].values():
            touched.update(labels)
        for at in touched:
            if not at.startswith("BOX/"):
                taken.add(sheet_distance.position(grid,at))
    return taken


def _force(q,result,site):
    # Count the head once, even if several nested detachments contribute.
    # Do not turn a missing armor or gun rating into a zero-strength finding.
    b=q["base"]
    points=0
    witnesses={}
    for head in site["roots"]:
        group=result["pools"][head]
        rows=group["members"]
        require(group["side"]=="AX" and head in rows,"FA_GROUP")
        troops={}
        for k in rows:
            unit=b["units"][k]
            u=unit["unit"]
            require(not u["holds"] and unit["grade"]["active"] and unit["extra"] is None
                    and not unit["service"]["marked"] and unit["controller"]==head,"FA_HELD")
            order=result["orders"].get(k)
            if order is None or order["mode"]!="WALK" or order["printed"]:
                continue
            d=q["loads"]["units"][k]
            char=q["catalog"]["index"][d["nation"]][d["code"]]
            value=char["ratings"]["defense"]
            require(char["role"]=="INB" and not char["fixed"] and not char["emplaced"]
                    and "defense" not in char["conditional"] and integer(value)
                    and integer(order["pace"],1) and u["current"]==order["toe"]==u["maximum"],
                    "UNRESOLVED_FA_DEFENSE")
            troops[k]=order["toe"]*value
        if troops:
            points+=min(b["roots"][head])
            witnesses.update(troops)
    return dict(points=points,witnesses=witnesses,lower=sum(witnesses.values()))


def _support(q,result,sites,edges,rules):
    out={}
    for at,edge in sorted(edges.items()):
        obstacle,link=_terrain(edge,moving=False)
        for motor in (False,True):
            terrain.quote(rules,"AX","line",motor,"clear","clear",obstacle,link,link,"normal")
        line=_force(q,result,sites[at])
        require(line["points"]>rules["zoc_stack"] and line["lower"]>=rules["zoc_strength"],
                "UNRESOLVED_FA_LOWER")
        out[at]=line|dict(border=list(edge))
    return out


def _costs(p,row,rules):
    obstacle,link=_terrain(row,moving=True)
    out={}
    k=p["member"]
    for way in (("",link) if link else ("",)):
        cp,bp=terrain.quote(rules,"CW","line",False,"clear","clear",obstacle,link,way,"normal")
        require(bp==0,"FA_FOOT")
        if cp<=Fraction(p["cap"]):
            posted=accounts.charge(opening_march._account(p,"0",0),k,rules,"MOVE",str(cp))[k]
            require(posted["cohesion"]>rules["collapse"],"UNRESOLVED_FA_COLLAPSE")
            out[way]=dict(spent=posted["spent"],cohesion=posted["cohesion"])
    require(out,"UNRESOLVED_FA_COST")
    return out


def _build(v,expected):
    rules=v["rules"]
    proof=v["proof"]
    require(v["supply"]=="ASSUMED","UNRESOLVED_FA_AMMUNITION")
    require(type(proof) is list and len(proof)==2 and all(map(initial._hash,proof))
            and proof[0]!=proof[1] and type(v["first"]) is dict and 1<=len(v["first"])<=6
            and set(weapon_profiles._objects(v["first"])).isdisjoint(weapon_profiles._objects(v["second"]))
            and canonical(v["first"])==canonical(v["second"]),
            "FA_READERS")
    require(integer(rules["zoc_stack"]) and integer(rules["zoc_strength"],1)
            and type(rules["collapse"]) is int and rules["collapse"]<0,"FA_RULES")
    base,k,u,o,sizes,result=opening_march._foot_order(v,rules)
    grid=v["grid"]
    q=v["source"]["source"]
    sites=opening_contacts._sites(opening_contacts._roots(q))
    occupied={sheet_distance.position(grid,a) for a in sites}|_occupied(base,grid)
    enemies={a for a,t in sites.items() if t["side"]=="AX"}
    origin=u["at"]
    require(all(sheet_distance.distance(grid,origin,a)>1 for a in enemies),"FA_START")
    before=opening_contacts._fronts(grid,sites)
    require(all(sites[at]["upper"]<=rules["zoc_stack"] for pair in before for at in pair),
            "UNRESOLVED_FA_PRIOR")
    limit=rules["terrain"]["clear"][3]
    require(integer(limit,1) and sizes[0]<=limit,"FA_CAPACITY")
    p=dict(proof=expected,member=k,side="CW",origin=origin,size=sizes[0],cpa=o["pace"],cap=o["cap"],
           manifest=base["seal"],assignment=result["seal"],lines={},supply=v["supply"],
           grid=deepcopy(grid),strict="UNRESOLVED",activated=False)
    for dest,data in sorted(v["first"].items()):
        loc=sheet_distance.position(grid,dest)
        require(loc not in occupied and origin[0]==dest[0]
                and sheet_distance.distance(grid,origin,dest)==1,"FA_VACANT")
        occupied.add(loc)
        peers={a for a in enemies if sheet_distance.distance(grid,dest,a)==1}
        require(peers and data.keys()=={"move","opposed"} and data["opposed"].keys()==peers,
                "FA_NEIGHBORS")
        for at in peers|{origin}:
            require(v["stop"]["sites"][at]["limits"]==[limit] and at[0]==dest[0]
                    and all(v["stacks"]["ground"][r][at][0]=="COMMON" for r in ("first","second")),
                    "FA_GROUND")
        support=_support(q,result,sites,data["opposed"],rules)
        quotes=_costs(p,data["move"],rules)
        p["lines"][dest]=dict(support=support,quotes=quotes,move=list(data["move"]))
    return p|dict(seal=digest(p))


def bind(v,*,expected):
    require(type(v) is dict and v.keys()=={"source","stop","member","lift","grid","stacks",
            "first","second","proof","rules","supply"} and digest(v)==expected,"FA_SOURCE")
    try:
        return _build(v,expected)
    except (KeyError,TypeError,IndexError,AttributeError) as exc:
        raise ValueError("FA_SCHEMA") from exc


def _verify(p):
    require(token(p["member"]) and integer(p["cpa"],1) and integer(p["size"],1)
            and type(p["lines"]) is dict and 1<=len(p["lines"])<=6
            and accounts._cost(p["cap"])>=p["cpa"],"FA_CARD")
    grid=p["grid"]
    origin=p["origin"]
    seen={}
    for dest,row in p["lines"].items():
        require(sheet_distance.distance(grid,origin,dest)==1 and origin[0]==dest[0]
                and row.keys()=={"support","quotes","move"} and type(row["support"]) is dict
                and row["support"] and type(row["quotes"]) is dict and row["quotes"],"FA_LINES")
        _,link=_terrain(row["move"],moving=True)
        for way,price in row["quotes"].items():
            require(way in ("",link) and price.keys()=={"spent","cohesion"}
                    and 0<accounts._cost(price["spent"])<=accounts._cost(p["cap"])
                    and type(price["cohesion"]) is int and price["cohesion"]==
                    min(0,p["cpa"]-accounts._cost(price["spent"])),"FA_DEBIT")
        for at,line in row["support"].items():
            require(sheet_distance.distance(grid,dest,at)==1 and at[0]==dest[0]
                    and at not in p["lines"] and sheet_distance.distance(grid,origin,at)>1,"FA_SCOPE")
            _terrain(line["border"],moving=False)
            witnesses=line["witnesses"]
            require(integer(line["points"],1) and integer(line["lower"],1)
                    and type(witnesses) is dict and all(token(k) and k!=p["member"]
                        and seen.setdefault(k,at)==at and integer(n) for k,n in witnesses.items())
                    and sum(witnesses.values())==line["lower"],"FA_WITNESS")


def opening(plan,*,expected):
    require(opening_ready._sealed(plan) and plan["seal"]==expected and plan["activated"] is False
            and plan["strict"]=="UNRESOLVED" and plan["side"]=="CW" and plan["supply"]=="ASSUMED"
            and all(initial._hash(plan[k]) for k in ("proof","manifest","assignment"))
            and type(plan["lines"]) is dict and plan["lines"],"FA_PLAN")
    try:
        _verify(plan)
    except (KeyError,TypeError,IndexError,AttributeError) as exc:
        raise ValueError("FA_PLAN") from exc
    return dict(plan=deepcopy(plan),at=plan["origin"],way=None,spent="0",cohesion=0,
                status="LEAD",duties=[])


def choices(s,actor):
    status=s["status"]
    if status=="LEAD" and actor=="AX":
        yield "PASS",[]
    elif status=="MARCH" and actor=="CW":
        for at,line in sorted(s["plan"]["lines"].items()):
            for way in sorted(line["quotes"]):
                yield "STEP",[at,way]
    elif status=="REACTION" and actor=="AX":
        yield "DECLINE",[]
    elif status=="HALTED" and actor=="CW":
        yield "CLOSE",[]


def apply(s,actor,op,args,roll):
    require((op,args) in choices(s,actor),"FA_ORDER")
    if op=="PASS":
        s["status"]="MARCH"
    elif op=="STEP":
        at,way=args
        s.update(at=at,way=way,status="REACTION",**s["plan"]["lines"][at]["quotes"][way])
    elif op=="DECLINE":
        s["status"]="HALTED"
    else:
        s.update(status="DUTY",duties=sorted(s["plan"]["lines"][s["at"]]["support"]))


def validate(s):
    fresh=opening(s["plan"],expected=s["plan"]["seal"])
    for actor,op,args in (("AX","PASS",[]),("CW","STEP",[s["at"],s["way"]]),
                          ("AX","DECLINE",[]),("CW","CLOSE",[])):
        if fresh["status"]==s["status"]:
            break
        apply(fresh,actor,op,args,None)
    require(canonical(fresh)==canonical(s),"FA_STATE")


def validate_initial(s):
    require(s["status"]=="LEAD","FA_REPLAY")


def observe(s,actor):
    p=s["plan"]
    out=dict(status=s["status"])
    if s["way"] is not None:
        out["at"]=s["at"]
        if actor=="CW":
            out["controlled_by"]=sorted(p["lines"][s["at"]]["support"])
    if actor=="CW":
        out.update(member=p["member"],at=s["at"],spent=s["spent"],cohesion=s["cohesion"])
        if s["status"]=="DUTY":
            out["duties"]=list(s["duties"])
    return out


def release(v,cp,*,expected):
    """Rebuild from the actual host input before transferring a private duty list."""
    from . import engine
    require(type(cp) is dict and cp.get("domain")==name,"FA_DOMAIN")
    p=bind(v,expected=digest(v))
    require(canonical(cp.get("start"))==canonical(opening(p,expected=p["seal"])),"FA_REBIND")
    s=engine.restore(cp,expected=expected).state
    return _receipt(p,s,expected)


def _receipt(p,s,expected):
    require(s["status"]=="DUTY","FA_INCOMPLETE")
    r={k:p[k] for k in ("member","origin","manifest","assignment","size","cpa","strict",
                         "activated","supply")}
    r.update(proof=expected,source=p["proof"],support=p["lines"][s["at"]]["support"],
             **{k:s[k] for k in ("at","way","spent","cohesion","duties")})
    return r|dict(seal=digest(r))
