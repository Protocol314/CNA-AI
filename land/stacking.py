"""AI local capacity over the current attachment forest, Land §§9.1-9.35.

The host supplies effective counter sizes, posted capacities, assigned
garrisons and eligible AA slots. A parent link denotes actual attachment,
never a nominal order-of-battle relationship or a temporary move group.
"""
from .kernel import SIDES, integer, require, token


def _formations(units, at):
    require(type(units) is dict and token(at), "UNRESOLVED_STACK_ROSTER")
    for key, u in units.items():
        require(token(key) and type(u) is dict and token(u.get("at"))
                and u.get("side") in SIDES and token(u.get("size")) and token(u.get("kind"))
                and integer(u.get("stack")) and type(u.get("parent")) is str
                and all(type(u.get(k)) is bool for k in ("on_route", "motor", "combat"))
                and type(u.get("zero_cpa", False)) is bool
                and (u.get("garrison", "") == "" or token(u["garrison"])),
                "UNRESOLVED_STACK_COUNTER")
    # Each ID has a unique path. Cache resolved roots without recursive calls.
    owners = {}
    for key in units:
        path = set()
        node = key
        while node not in owners:
            require(node not in path, "ILLEGAL_STACK_CYCLE")
            path.add(node)
            child = units[node]
            parent = child["parent"]
            if not parent:
                break
            require(parent in units, "UNRESOLVED_STACK_PARENT")
            require(all(child[k] == units[parent][k] for k in ("side", "at")),
                    "ILLEGAL_STACK_ATTACHMENT")
            node = parent
        root = owners.get(node, node)
        for member in path:
            owners[member] = root
    return {k: root for k, root in owners.items() if units[k]["at"] == at}


def roots(units, at):
    """The sorted independent pieces at this location, validated globally."""
    return sorted(set(_formations(units, at).values()))


def check(units, at, limit, route_limit, company_max, *, city=False,
          transit=False, forced=False, air_slots=0):
    """Check through or stop capacity for the complete projected friendly stack.

    Forced retreat applies stop limits even in intermediate hexes. Route
    capacity applies during passage whenever a motorized formation uses it.
    Nonuniform AA exemptions without an explicit choice remain unresolved.
    """
    require(all(integer(v) for v in (limit, route_limit, company_max, air_slots))
            and all(type(v) is bool for v in (city, transit, forced)),
            "UNRESOLVED_STACK_PARAMETERS")
    owners = _formations(units, at)
    require(len({units[k]["side"] for k in owners}) <= 1, "ILLEGAL_STACK_ENEMY")
    active_hq = {root for k, root in owners.items()
                 if k != root and units[k]["combat"]
                 and units[k]["kind"] not in ("hq", "air", "marker", "convoy")}
    stack = road = companies = 0
    motor = any(units[k]["motor"] and units[root]["on_route"]
                and units[k]["kind"] not in ("air", "marker") for k, root in owners.items())
    anti_air = []
    for key in sorted(set(owners.values())):
        u = units[key]
        kind, points = u["kind"], u["stack"]
        if kind in ("marker", "air") or (kind == "hq" and key not in active_hq):
            continue
        if u.get("garrison") == at or (u.get("zero_cpa") and not u["motor"]):
            continue
        if u["on_route"]:
            road += points
            motor |= u["motor"]
        if kind == "convoy":
            continue
        if kind == "aa":
            if city:
                continue
            anti_air.append(points)
        if points == 0 and u["size"] in ("company", "battery"):
            companies += 1
        stack += points
    if 0 < air_slots < len(anti_air):
        require(len(set(anti_air)) == 1, "UNRESOLVED_STACK_AA_PRIORITY")
    stack -= sum(anti_air[:air_slots])
    require(not motor or road <= route_limit, "ILLEGAL_ROAD_CAPACITY")
    if forced or not transit:
        require(stack <= limit, "ILLEGAL_STACK_CAPACITY")
        require(city or companies <= company_max, "ILLEGAL_COMPANY_CAPACITY")
    return dict(stack=stack, road=road, companies=companies)
