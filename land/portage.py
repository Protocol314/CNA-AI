"""AV. One CW inter-port personnel window at III.H.

The host supplies normalized stack and personnel demand and the remaining
campaign-calendar capacity. Source and destination mean actual origin and
landing site (DEV reading of §30.55). Mixed shipments stay blocked.
"""
from .kernel import SIDES, canonical, integer, require, token
from .terrain import number

name = "AV/portage-v1"


def opening(*, units, ports, plans, allow_bombarded=False):
    require(type(allow_bombarded) is bool and type(ports) is dict and type(units) is dict
            and type(plans) is dict, "AV_BATCH")
    for k, p in ports.items():
        require(token(k) and type(p) is dict and p.get("side") in SIDES
                and type(p.get("open")) is bool and integer(p.get("max_level"), 1)
                and all(integer(p.get(k)) for k in ("space", "throughput", "shipped", "remaining",
                                                     "level")) and p["level"] <= p["max_level"]
                and all(k in p and (p[k] is None or integer(p[k])) for k in ("incoming", "outgoing")),
                "AV_PORT")
    for k, u in units.items():
        require(token(k) and type(u) is dict and u.get("side") in SIDES
                and all(token(u.get(i)) and u[i] in ports for i in ("at", "start"))
                and integer(u.get("cpa"), 1) and number(u.get("spent")) >= 0
                and type(u.get("bombarded", False)) is bool and integer(u.get("load"), 1)
                and integer(u.get("stack")), "AV_UNIT")
    for k, order in plans.items():
        require(token(k) and type(order) is list and len(order) == 3
                and all(token(x) and x in ports for x in order[:2]) and order[0] != order[1]
                and type(order[2]) is list and order[2] and all(token(x) and x in units
                for x in order[2]) and len(set(order[2])) == len(order[2]), "AV_PLAN")
    return dict(units=units, ports=ports, plans=plans, allow_bombarded=allow_bombarded,
                receipts=[], holds={}, done=False)


def validate_initial(s):
    require(canonical(s) == canonical(opening(**{k:s[k] for k in
            ("units", "ports", "plans", "allow_bombarded")})), "AV_INITIAL")


def validate(s):
    endpoints = [k for key in s["receipts"] for k in s["plans"][key][:2]]
    require(len(set(endpoints)) == len(endpoints) and all(integer(p[k]) for p in
            s["ports"].values() for k in ("space", "remaining")), "AV_BALANCE")


def _cost(s, key):
    a, b, team = s["plans"][key]
    us = [s["units"][k] for k in team]
    return sum(u["load"] for u in us), sum(u["stack"] for u in us)


def choices(s, actor):
    if actor != "CW" or s["done"]:
        return
    used = {k for key in s["receipts"] for k in s["plans"][key][:2]}
    for key, (a,b,team) in sorted(s["plans"].items()):
        if a in used or b in used:
            continue
        start, end = s["ports"][a], s["ports"][b]
        if not all(p["side"] == actor and p["open"] and p["level"] == p["max_level"]
                   and not p["shipped"] for p in (start, end)):
            continue
        if not all(u["side"] == actor and u["at"] == u["start"] == a
                   and not number(u["spent"]) and (s["allow_bombarded"] or not u.get("bombarded"))
                   for u in (s["units"][i] for i in team)):
            continue
        load, stack = _cost(s, key)
        if load <= min(start["outgoing"] or 0, end["incoming"] or 0, start["remaining"],
                       end["remaining"]) and stack <= end["space"]:
            yield "TRANSFER", [key]
    yield "END", []


def observe(s, actor):
    return {k:s[k] for k in ("done", "receipts", "holds")} if actor == "CW" else {}


def apply(s, actor, op, args, roll):
    if op == "END":
        s["done"] = True
        return
    key, = args
    a, b, team = s["plans"][key]
    load, stack = _cost(s, key)
    for endpoint, col, change in ((a, "outgoing", stack), (b, "incoming", -stack)):
        port = s["ports"][endpoint]
        port[col] -= load
        port["remaining"] -= load
        port["space"] += change
    for uid in team:
        u = s["units"][uid]
        u.update(at=b, spent=u["cpa"])
    # A later supply writer must not consume the unreconciled tonnage.
    s["holds"][b] = "UNRESOLVED_AV_INBOUND_TONNAGE"
    s["receipts"].append(key)
