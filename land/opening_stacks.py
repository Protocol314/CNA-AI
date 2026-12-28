"""DW. Check opening stop limits without making choices for either army."""
from collections import defaultdict
from itertools import product

from . import initial,opening_grades,site_limits
from .kernel import digest,integer,require,token


def _check(v):
    require(type(v) is dict and v.keys()=={"proof","army","ground","services","company_max",
                                            "omitted","special","nonland"}
            and initial._hash(v["proof"]) and integer(v["company_max"])
            and type(v["services"]) is dict and type(v["special"]) is dict
            and type(v["nonland"]) is dict and type(v["omitted"]) is list and all(map(token,v["omitted"]))
            and len(set(v["omitted"]))==len(v["omitted"]),"DW_INPUT")
    grades=opening_grades.assess(v["army"],expected=digest(v["army"]))
    ground=site_limits.classify(v["ground"],expected=digest(v["ground"]))
    units,service=v["army"]["units"],v["services"]
    menus,extra,omitted=v["ground"]["menus"],v["special"],set(v["omitted"])
    require(omitted<=menus.keys() and not extra.keys()&menus.keys()
            and service.keys()==units.keys()==(menus.keys()-omitted)|extra.keys(),"DW_ROSTER")
    require(v["nonland"].keys()==omitted,"DW_OMITTED")
    seen={u["physical"] for u in units.values()}
    for row in v["nonland"].values():
        require(type(row) is dict and row.keys()=={"physical","kind","evidence"}
                and token(row["physical"]) and row["physical"] not in seen
                and row["kind"]=="SHIP" and initial._hash(row["evidence"]),"DW_NONLAND")
        seen.add(row["physical"])
    groups=defaultdict(list)
    for k,u in sorted(units.items()):
        if k in extra:
            require(u["kind"]=="hq" and extra[k]==u["at"] and u["at"] in ground["sites"]
                    and not ground["sites"][u["at"]]["box"],"DW_SUPPLEMENT")
        else:
            require(u["at"] in menus[k],"DW_MENU")
        s=service[k]
        require(type(s) is dict and s.keys()=={"physical","post","marked","pure","zero_plus","motor"}
                and s["physical"]==u["physical"] and (s["motor"] is None or type(s["motor"]) is bool)
                and all(type(s[t]) is bool for t in ("pure","marked","zero_plus"))
                and (not s["pure"] or u["kind"] in ("line","company"))
                and (not s["zero_plus"] or u["kind"] not in ("hq","single"))
                and (not s["marked"] and s["post"] is None or s["marked"] and token(s["post"])
                     and s["post"] in ground["sites"] and not ground["sites"][s["post"]]["box"]),
                "DW_SERVICE")
        root=k
        while units[root]["attached"] is not None:
            root=units[root]["attached"]
        groups[root].append(k)
    return grades,ground,groups


def _charges(v,grades,group,k,at,post,city):
    """Return (needs AA allowance, points, companies) before applying limited slots."""
    services=v["services"]
    s=services[k]
    u=v["army"]["units"][k]
    exempt=s["post"]==at and (post=="ALL" or post=="UNIFORM"
                              and all(services[i]["post"]==at for i in group))
    if exempt or s["pure"] and city or not grades["grades"][k]["active"]:
        return {(False,0,0)}
    zero=[False]
    if s["zero_plus"]:
        zero=[False,True] if s["motor"] is None else [not s["motor"]]
    results=set()
    for z,n in product(zero,grades["pieces"][k]):
        company=int(n==0 and u["assigned"] is None and u["level"] in ("company","battalion"))
        points=0 if z else n
        results.add((s["pure"] and bool(points or company),points,company))
    return results


def _costs(options,slots):
    """Never keep a charge that could still use a free air slot."""
    if slots is None:
        if any(air for rows in options for air,_,_ in rows):
            return None
        slots=0
    # A skipped eligible unit can only survive when every slot is taken.
    states={(0,False,0,0)}
    for rows in options:
        after=set()
        for (spent,skipped,n,c),(air,w,b) in product(states,rows):
            if air and spent<slots:
                after.add((spent+1,skipped,n,c))
            after.add((spent,skipped or air,n+w,c+b))
        states=after
    return {(n,c) for spent,skipped,n,c in states if not skipped or spent==slots}


def _status(v,grades,groups,ids,at,site):
    sides={v["army"]["units"][k]["side"] for k in ids}
    require(len(sides)==1,"DW_ENEMY")
    holds=sorted(k for k in ids if k in grades["pending"])
    row=dict(pieces=sorted(ids),pending=holds,limits=site["limits"].copy(),
             status="UNRESOLVED",outcomes=[])
    if site["box"]:
        require(sides=={"AX"},"DW_BOX")
        return row|dict(status="BOX")
    verdicts=set()
    costs=set()
    ground=v["ground"]
    facilities={ground[r][at][2] for r in ("first","second")}
    air={ground["scale"][f.lower()] if f in ("AIRFIELD","STRIP") else 0
         for f in facilities} if None not in facilities else {None}
    # A disputed town entry and the treatment of mixed HQs are shared
    # interpretations for all units in the same stack.
    posted=[k for k in ids if v["services"][k]["post"]==at]
    posts=["ALL"]
    if any(v["services"][i]["post"]!=at for k in posted for i in groups[k]):
        posts.append("UNIFORM")
    if posted and site["garrison"] is not True:
        posts.append("NONE")
    for limit,slots,post in product(site["limits"],air,posts):
        city=limit==v["ground"]["scale"]["city"]
        charges=[_charges(v,grades,groups[k],k,at,post,city) for k in ids]
        options=_costs(charges,slots)
        if options is None:
            return row
        verdicts.update(n<=limit and (city or c<=v["company_max"]) for n,c in options)
        costs.update(options)
    if verdicts:
        row["status"]="DEPENDENT" if len(verdicts)>1 else "FIT" if True in verdicts else "OVER"
        row["outcomes"]=[list(x) for x in sorted(costs)]
    return row


def review(v,*,expected):
    """This stage checks only the proposed physical arrangement and stop limits."""
    require(digest(v)==expected,"DW_PIN")
    grades,ground,groups=_check(v)
    positions=defaultdict(list)
    for k in sorted(groups):
        positions[v["army"]["units"][k]["at"]].append(k)
    sites={at:_status(v,grades,groups,ids,at,ground["sites"][at])
           for at,ids in sorted(positions.items())}
    result=dict(sites=sites,grades=grades["seal"],ground=ground["seal"],proof=expected,
                strict="UNRESOLVED",activated=False)
    return result|dict(seal=digest(result))
