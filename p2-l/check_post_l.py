"""P2-L. Second ledger for current positions, losses and stage close.

The host authenticates the fixed J/K roster and the independent result
reader supplies the charge, capture and DP totals. No board transitions or
primary combat calculators are called. Only the x -> w continuation is in scope.
"""
from copy import deepcopy
from fractions import Fraction

from custody import check


_POSITIONS = {"x":(0,0),"s":(0,-1),"w":(-1,0),"n2":(0,2)}
_FIELDS = {"CW":"attackers","AX":"defenders"}


def _adjacent(a,b):
    x,y = _POSITIONS[a]
    i,j = _POSITIONS[b]
    return max(abs(x-i),abs(y-j),abs(x+y-i-j))==1


def _rank(u):
    return ("company",0) if 2*u["toe"]<u["maximum"] else ("battalion",1)


def _spent(u):
    check(type(u["spent"]) is str,"POST_ACCOUNT")
    try:
        total = Fraction(u["spent"])
    except (ValueError,ZeroDivisionError) as exc:
        raise ValueError("POST_ACCOUNT") from exc
    check(0<=total<=18,"POST_ACCOUNT")
    return total


def _validate(units,rules):
    check(type(units) is dict and all(type(k) is str and k for k in units),"POST_ROSTER")
    for k,u in units.items():
        check(type(u) is dict and u["at"] in _POSITIONS
              and u["side"]==("CW" if u["at"] in ("x","n2") else "AX"),"POST_LOCATION")
        check(all(type(u[v]) is int for v in ("toe","maximum","lost","captured","stack",
                                               "assault","defense","cohesion"))
              and u["toe"]>0 and 0<=u["captured"]<=u["lost"]
              and u["toe"]+u["lost"]==u["maximum"] and u["assault"]==u["defense"]==1
              and (u["size"],u["stack"])==_rank(u)
              and rules["collapse"]<u["cohesion"]<=rules["bonus_limit"],"POST_COUNTER")
        _spent(u)
        links = u["engaged"]
        check(type(links) is list and all(type(j) is str and j in units for j in links)
              and links==sorted(set(links)),"POST_LINK")
    for k,u in units.items():
        for j in u["engaged"]:
            v = units[j]
            check(v["side"]!=u["side"] and k in v["engaged"]
                  and _adjacent(u["at"],v["at"]),"POST_RECIPROCAL")
    for pos in _POSITIONS:
        group = [u for u in units.values() if u["at"]==pos]
        check(sum(u["stack"] for u in group)<=rules["terrain"]["clear"][3]
              and sum(u["size"]=="company" for u in group)<=rules["company_max"],"POST_STACK")


def assess(units,rules):
    """Recompute projection by AX hex. Existing links do not imply a duty."""
    _validate(units,rules)
    own = {k:u for k,u in units.items() if u["side"]=="CW"}
    attackers = sorted(k for k,u in own.items() if u["at"]=="x")
    defenders = sorted(k for k,u in units.items() if u["at"]=="w")
    check(attackers and defenders,"UNRESOLVED_RETURN_TARGET")
    mandatory = []
    for pos in ("s","w"):
        group = [u for u in units.values() if u["at"]==pos]
        if (sum(u["stack"] for u in group)>rules["zoc_stack"]
                and sum(u["toe"] for u in group)>=rules["zoc_strength"]
                and any(_adjacent(u["at"],pos) for u in own.values())):
            mandatory.append(pos)
    check(mandatory in ([],["w"]),"UNRESOLVED_RETURN_COMMITMENT")
    pairs = sorted([k,j] for k,u in own.items() for j in u["engaged"])
    return dict(mandatory=mandatory,optional=[] if mandatory else ["w"],origins=["x"],
                attackers=attackers,defenders=defenders,engaged=pairs)


def post(units,removed,info,battle,claims,rules):
    """Settle both owners from the same snapshot. Preserve prior tombstones."""
    check(info==assess(units,rules) and type(removed) is dict
          and units.keys().isdisjoint(removed),"POST_SOURCE")
    for old in removed.values():
        check(type(old) is dict and old["engaged"]==[]
              and all(type(old[k]) is int for k in ("toe","lost","captured","maximum"))
              and old["toe"]==0 and old["lost"]==old["maximum"]>0
              and 0<=old["captured"]<=old["lost"],"POST_REMOVED")
    check(type(claims) is dict and claims.keys()==_FIELDS.keys(),"POST_CLAIMS")
    charged = battle["charges"]
    check(type(charged) is dict and charged.keys()==set(info["attackers"]+info["defenders"]),
          "POST_CHARGES")
    live,dead = deepcopy(units),deepcopy(removed)
    for side,field in _FIELDS.items():
        members = info[field]
        rows = claims[side]
        check(type(rows) is list and len(rows)<=len(members),"POST_ROWS")
        previous = ""
        lost = taken = 0
        for row in rows:
            check(type(row) is list and len(row)==3,"POST_ROW")
            k,n,c = row
            check(type(k) is str and k>previous and k in members and type(n) is type(c) is int
                  and 0<n<=units[k]["toe"] and 0<=c<=n,"POST_CLAIM")
            previous = k
            lost += n
            taken += c
            u = live[k]
            u.update(toe=u["toe"]-n,lost=u["lost"]+n,captured=u["captured"]+c)
        dp = battle["penalty"][side]
        check(type(dp) is int and dp>=0 and type(battle["due"][side]) is int
              and type(battle["captured"][side]) is int
              and (lost,taken)==(battle["due"][side],battle["captured"][side]),"POST_DUE")
        for k in members:
            u = live[k]
            cp = charged[k]
            check(type(cp) is int and cp>=0,"POST_CHARGE")
            total = _spent(u)+cp
            check(total<=18,"UNRESOLVED_CP_OVERAGE")
            u.update(spent=str(total),cohesion=u["cohesion"]-dp)
            if u["toe"]:
                check(u["cohesion"]>rules["collapse"],"UNRESOLVED_COLLAPSE")
                u["size"],u["stack"] = _rank(u)
            else:
                # The J convention preserves the counter's last live size.
                u["engaged"] = []
                dead[k] = live.pop(k)
    check(any(k in live for k in info["defenders"]),"UNRESOLVED_VACANCY")
    engaged = battle["result"]["engaged"]
    check(type(engaged) is bool,"POST_ENGAGED")
    links = {k:set(u["engaged"]).intersection(live) for k,u in live.items()}
    if engaged:
        for a in set(info["attackers"]).intersection(live):
            for d in set(info["defenders"]).intersection(live):
                links[a].add(d)
                links[d].add(a)
    for k,u in live.items():
        u["engaged"] = sorted(links[k])
    _validate(live,rules)
    return live,dead


def close(units,rules):
    """§§6.24 and 15.81. Idle recovery before resetting stage expenditure."""
    _validate(units,rules)
    opened = deepcopy(units)
    for u in opened.values():
        if not _spent(u) and u["cohesion"]<0:
            u["cohesion"] = min(0,u["cohesion"]+rules["idle_gain"])
        u.update(spent="0",engaged=[])
    return opened
