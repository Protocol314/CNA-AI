"""DU. Bound effective grades and gross weights on a pinned attachment forest."""
from collections import Counter,defaultdict

from . import counter_sizes,grades,hierarchy,initial
from .kernel import digest,integer,require,token


def _strength(u):
    n,maximal=u["current"],u["maximum"]
    if u["kind"] in ("hq","company"):
        require(n is None and maximal is None,"DU_NONNUMERIC")
        return
    require(maximal is None and n is None or integer(maximal,1),"DU_MAXIMUM")
    if n is None:
        return
    if integer(n,1):
        require(n<=maximal,"DU_EXCESS")
    else:
        require(type(n) is list and len(n)==2 and all(integer(i,1) for i in n)
                and n[0]<=n[1]<=maximal,"DU_SPAN")


def _check(v):
    require(type(v) is dict and v.keys()=={"weights","proof","singles","units"}
            and initial._hash(v["proof"]) and type(v["singles"]) is dict and v["units"],"DU_INPUT")
    counter_sizes._table(v["weights"])
    units=v["units"]
    hierarchy.validate(units)
    singles,seen={},set()
    for k,u in units.items():
        require(u.keys()=={"kind","side","level","grade","physical","at","assigned","attached",
                           "maximum","current","slots","holds"}
                and token(u["physical"]) and u["physical"] not in seen and type(u["holds"]) is list
                and all(map(token,u["holds"])) and len(set(u["holds"]))==len(u["holds"])
                and type(u["slots"]) is list and all(integer(i) for i in u["slots"])
                and u["slots"]==sorted(set(u["slots"])),"DU_RECORD")
        seen.add(u["physical"])
        level,kind=u["level"],u["kind"]
        require((u["grade"]==level or level=="brigade" and u["grade"]=="super")
                and (not u["slots"] or kind=="hq"),"DU_MARK")
        if kind=="single":
            require(u["side"]=="AX" and level=="brigade" and u["grade"]=="brigade","DU_SINGLE")
            singles[k]=u["physical"]
        else:
            require((kind=="hq" and level in ("brigade","division"))
                    or (level=="battalion" and kind in ("line","gun"))
                    or (level=="company" and kind=="company"),"DU_KIND")
        _strength(u)
    require(singles==v["singles"],"DU_PAIR")
    assigned,children=Counter(),defaultdict(list)
    for k,u in units.items():
        for p in (u["attached"],u["assigned"]):
            require(p is None or units[p]["kind"]=="hq","DU_PARENT")
        p=u["assigned"]
        if p and u["level"]==grades._DOWN[units[p]["level"]]:
            assigned[p]+=1
        if u["attached"]:
            children[u["attached"]].append(k)
    for k,n in assigned.items():
        require(all(i==0 or n<=i for i in units[k]["slots"]),"DU_COMPLEMENT")
    return children


def _unanimous(values):
    s=set(values)
    return next(iter(s)) if len(s)==1 else None


def _individual(u):
    if u["kind"]=="company":
        return False
    n,limit=u["current"],u["maximum"]
    if n is None:
        if limit is None:
            return None
        # Only live units are present. Use both endpoints of the positive
        # interval to avoid inventing an exact current strength.
        n=[1,limit]
    span=n if type(n) is list else [n]
    if u["kind"]=="single":
        return False if min(span)==limit else None
    factor=4 if u["kind"]=="gun" else 2
    return _unanimous(factor*t<limit for t in span)


def _hq(u,children,units,results):
    next_level=grades._DOWN[u["level"]]
    relevant=[k for k in children if units[k]["level"]==next_level and results[k]["active"]]
    lower=sum(results[k]["shell"] is False for k in relevant)
    upper=sum(results[k]["shell"] is not True for k in relevant)
    shell=None
    if u["slots"] and 0 not in u["slots"]:
        shell=_unanimous(grades._rating(dict(level=u["level"],maximum=i),n,len(relevant))
                         for i in u["slots"] for n in range(lower,upper+1))
    return shell,[lower,upper],any(results[k]["active"] for k in children)


def assess(v,*,expected):
    """A point band is conditional on occupancy. A hold never becomes approval."""
    require(digest(v)==expected,"DU_PIN")
    children=_check(v)
    units,w=v["units"],v["weights"]
    results,pieces,pending={},{},defaultdict(list)
    for k in sorted(units,key=lambda k:(-hierarchy._LEVELS.index(units[k]["level"]),k)):
        u=units[k]
        if u["kind"]=="hq":
            shell,bounds,active=_hq(u,children[k],units,results)
        else:
            shell,bounds,active=_individual(u),None,True
        level=u["level"]
        effective=None if shell is None else grades._DOWN[level] if shell else level
        i=counter_sizes._GRADES.index(u["grade"])
        weights=[0] if not active else sorted({w["shell" if low else "chart"][i]
                                              for low in ([shell] if shell is not None else [False,True])})
        results[k]=dict(shell=shell,effective=effective,active=active,bounds=bounds,weights=weights)
        if u["attached"] is None:
            pieces[k]=weights.copy()
        if u["holds"]:
            root=k
            while units[root]["attached"] is not None:
                root=units[root]["attached"]
            pending[root].append(k)
    result=dict(grades=results,pieces=pieces,uncertain=sorted(k for k,r in results.items()
                if r["shell"] is None),pending={k:sorted(xs) for k,xs in pending.items()},
                proof=expected,strict="UNRESOLVED",activated=False)
    return dict(result,seal=digest(result))
