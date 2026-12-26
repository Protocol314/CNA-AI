"""CA. Pinned stationary detention of infantry captured on abstract patrols."""
from collections import Counter
from copy import deepcopy
from fractions import Fraction

from . import accounts, calendar, campaign, field_campaign as field
from .kernel import SIDES,canonical,digest,integer,require,token

name = "CA/patrol-posts-v1"


def opening(*,detention,**args):
    s = field.opening(**args)
    d = detention
    require(type(d) is dict and d.keys() == {"infantry","policy","limit","threshold",
            "guard_cpa","group","cost","stock"} and d["policy"] in ("RETURN","EVIDENCE") and
            all(integer(d[k],1) for k in ("guard_cpa","limit","threshold","group","cost")) and
            d["threshold"] <= d["limit"] and type(d["stock"]) is dict and
            set(d["stock"]) == set(SIDES) and all(integer(n) for n in d["stock"].values()),
            "CA_POLICY")
    ids = d["infantry"]
    require(type(ids) is list and all(token(k) and k in s["positions"] and
            not s["positions"][k]["motor"] and s["scouts"]["roles"][k][0] in ("line","recon")
            for k in ids) and ids == sorted(set(ids)),"CA_INFANTRY")
    s.update(detention=deepcopy(d),post_pin=digest([s["patrol_pin"],d]),
             watch={},interned=[],pending_posts=[],camps=[],booked=0,
             subsistence=d["stock"].copy(),meals=[])
    return s


def validate_initial(s):
    require(canonical(s) == canonical(opening(config=s["config"],sinks=s["sinks"],
            scouts=s["scouts"],weapons=s["weapons"],detention=s["detention"],
            **s["retreat_rules"])),"CA_REPLAY_ONLY")


def _sites(s,side=None):
    return Counter(row["at"] for row in s["interned"] if not side or row["captor"] == side)


def _front(s):
    m = s["patrolling"]
    return s["pending_posts"] and m and m["phase"] == "L"


def validate(s):
    field.validate(s)
    d = s["detention"]
    require(s["post_pin"] == digest([s["patrol_pin"],d]) and
            integer(s["booked"]) and s["booked"] <= len(s["interned"]),"CA_HOST")
    expected = s["interned"][s["booked"]:] + s["pending_posts"]
    require(s["custody"] == [{k:r[k] for k in ("source","captor","count")}
                             for r in expected],"CA_RECONCILE")
    captured = Counter(x["source"] for x in s["interned"]+s["pending_posts"])
    require(all(n <= s["losses"][k] for k,n in captured.items()),"CA_LOST")
    guards = {}
    for donor,g in s["watch"].items():
        u = s["positions"][donor]
        parent = s["turn"]["units"][donor]
        require(donor in d["infantry"] and u["side"] == g["side"] and u["at"] == g["at"]
                and g["at"] not in guards and integer(g["cpa"],1) and g["cpa"] == d["guard_cpa"]
                and integer(g["count"]) and g["count"] == 1 and type(g["cohesion"]) is int
                and g["cohesion"] == parent["cohesion"] and g["spent"] == parent["spent"]
                and 0 <= Fraction(g["spent"]) <= g["cpa"],"CA_DETAIL")
        guards[g["at"]] = donor
    sites = _sites(s)
    require(set(guards) == set(sites) and all(n <= d["limit"] for n in sites.values()) and
            s["camps"] == sorted(k for k,n in sites.items() if n > d["threshold"]),"CA_DUTY")
    known = set()
    prior = [1,1]
    for i,r in enumerate(s["interned"]):
        require(r["count"] == 1 and r["serial"] == i and r["guard"] == guards[r["at"]]
                and r["captor"] == s["watch"][r["guard"]]["side"] != s["positions"][r["source"]]["side"]
                and calendar._date(r["date"]) and prior <= r["date"] <= s["date"]
                and r["mode"] == ("SHARE" if r["at"] in known else "DETAIL")
                and r["source"] in d["infantry"],"CA_LOT")
        known.add(r["at"])
        prior = r["date"]
    _audit_meals(s)


def _audit_meals(s):
    # Stationary cohorts never leave. Recompute the population before each
    # day's first debit, including on a stopped or terminal clock.
    d = s["detention"]
    last = campaign._offset(s["date"])
    if not s["conditions"] or s["reason"] == "UNRESOLVED_CA_STORES":
        last -= 1
    lots = s["interned"]
    first = campaign._offset(lots[0]["date"])+1 if lots else last+1
    require(len(s["meals"]) == max(0,last-first+1),"CA_DATES")
    stock = d["stock"].copy()
    population = Counter()
    i = 0
    for stamp,r in enumerate(s["meals"],first):
        date = [stamp//3+1,stamp%3+1]
        while i < len(lots) and lots[i]["date"] < date:
            population[lots[i]["captor"],lots[i]["at"]] += 1
            i += 1
        paid = dict.fromkeys(SIDES,0)
        for (side,_),n in population.items():
            paid[side] += (1+(n-1)//d["group"])*d["cost"]
        require(canonical(r) == canonical(dict(at=date,lots=i,debits=paid)),"CA_RECEIPT")
        for side in SIDES:
            stock[side] -= paid[side]
    require(canonical(stock) == canonical(s["subsistence"]) and
            all(integer(n) for n in stock.values()),"CA_FOOD")


def observe(s,actor):
    result = field.observe(s,actor)
    return result | dict(guarded=dict(_sites(s,actor)),provisions=s["subsistence"][actor],
                         details={k:g for k,g in s["watch"].items() if g["side"] == actor})


def _detail(s):
    due = s["pending_posts"][0]
    site,side = due["at"],due["captor"]
    require(due["source"] in s["detention"]["infantry"] and not due.get("unknown_party"),
            "UNRESOLVED_CA_TYPE")
    require(site is not None,"UNRESOLVED_CA_LOCATION")
    require(_sites(s)[site] < s["detention"]["limit"],"UNRESOLVED_CA_CAPACITY")
    if any(g["at"] == site for g in s["watch"].values()):
        return [["SHARE",[]]]
    t,m = s["turn"],s["patrolling"]
    options = []
    for k in s["detention"]["infantry"]:
        u,p,a = t["units"][k],s["positions"][k],s["stats"][k]
        if (p["side"] == side and p["at"] == site and k not in s["watch"]
                and k not in s["engaged"] and k not in t["reserve"] and not u["training"]
                and u["cohesion"] > t["rules"]["collapse"] and
                Fraction(u["spent"]) <= s["detention"]["guard_cpa"] and
                (k not in m["available"] or m["available"][k] > m["detached"].get(k,0))
                and 2*(a["toe"]-1) >= a["maximum"]):
            options.append(["DETAIL",[k]])
    require(options,"UNRESOLVED_CA_GUARD")
    return options


def choices(s,actor):
    if s["status"] != "RUNNING":
        return
    if _front(s):
        if actor == s["pending_posts"][0]["captor"]:
            yield from _detail(s)
        return
    for op,args in field.choices(s,actor):
        if s["watch"] and op in ("MARCH","ATTACK","REACT","RETIRE","COMMIT","HOLD","AGAIN"):
            continue
        yield op,args


def _receive(s,op,args):
    row = s["pending_posts"].pop(0)
    t,m = s["turn"],s["patrolling"]
    if op == "DETAIL":
        k, = args
        u = t["units"][k]
        s["watch"][k] = dict(side=row["captor"],at=row["at"],count=1,
               spent=u["spent"],cpa=s["detention"]["guard_cpa"],cohesion=u["cohesion"])
        s["stats"][k]["toe"] -= 1
        m["units"][k]["steps"] -= 1
        if k in m["available"]:
            m["available"][k] -= 1
    else:
        k, = [k for k,g in s["watch"].items() if g["at"] == row["at"]]
    s["interned"].append(row | dict(serial=len(s["interned"]),guard=k,mode=op))
    s["camps"] = sorted(k for k,n in _sites(s).items() if n > s["detention"]["threshold"])


def _capture(s):
    m = s["patrolling"]
    p = m["pending"]
    if s["detention"]["policy"] != "RETURN":
        return dict(at=None)
    if m["phase"] == "PATROL_LOSS":
        return dict(at=p["target"])
    survivors = {k for k,n in p["assigned"].items() if n}
    if survivors.difference(s["detention"]["infantry"]):
        return dict(at=None,unknown_party=True)
    origins = {s["positions"][k]["at"] for k in survivors}
    return dict(at=next(iter(origins)) if len(origins)==1 else None)


def _charge(s):
    d = s["detention"]
    group = d["group"]
    charges = {side:d["cost"]*sum((n+group-1)//group for n in _sites(s,side).values())
               for side in SIDES}
    if any(s["subsistence"][k] < n for k,n in charges.items()):
        require(s["via"][:2] == ["ACK","ONE"],"CA_WINDOW")
        s.update(node="III.C.1",via=s["via"][:2])
        raise ValueError("UNRESOLVED_CA_STORES")
    for k,n in charges.items():
        s["subsistence"][k] -= n
    s["meals"].append(dict(at=s["date"].copy(),lots=len(s["interned"]),debits=charges))


def _advance(s,actor,op,args,roll):
    if op in ("DETAIL","SHARE"):
        s["via"] = []
        s["actions"] += 1
        _receive(s,op,args)
    else:
        count = len(s["custody"])
        site = _capture(s) if op == "LOSE" else None
        field.apply(s,actor,op,args,roll)
        if op == "LOSE" and len(s["custody"]) > count:
            s["pending_posts"].append(s["custody"][-1] | site | dict(date=s["date"].copy()))
        if op == "DETERMINE" and s["interned"] and s["status"] == "RUNNING":
            _charge(s)
    if s["status"] == "RUNNING":
        if _front(s):
            _detail(s)
        if s["watch"] and s["node"] == "III.G.3.d":
            require(not s["contest"]["mandatory"],"UNRESOLVED_CA_CONTACT")


def apply(s,actor,op,args,roll):
    try:
        _advance(s,actor,op,args,roll)
    except ValueError as exc:
        if not str(exc).startswith("UNRESOLVED_"):
            raise
        s.update(status="BLOCKED",reason=str(exc))


def close_posts(s):
    require(not s["pending_posts"] and len(s["custody"])+s["booked"] == len(s["interned"]),
            "CA_UNASSIGNED")
    s["booked"] = len(s["interned"])
    s["custody"] = []
    for g in s["watch"].values():
        a = accounts._points["Account"](g["cpa"],g["cohesion"],Fraction(g["spent"]),False)
        end = accounts._points["close"](a,s["turn"]["rules"])
        g.update(spent=str(end.spent),cohesion=end.cohesion)
