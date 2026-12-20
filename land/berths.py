"""AR. Host-authorized first placements under Land §§5 and 20.12-15.

The host authenticates schedule events, actual arrivals, coastal shipping
authority and attached vehicle counts. Each lot is indivisible. Stack and
throughput demand are separate, already converted host quantities. A larger
normalized level denotes better performance. No CP are charged here.
"""
from copy import deepcopy

from .kernel import SIDES, integer, require, token


_SITES = ("axis_home", "diversion", "cw_home", "cw_special")
_KINDS = ("reinforcement", "return", "stock", "ammunition", "coastal")


def _check(lot, ports, rules):
    require(type(ports) is dict, "AR_PORTS")
    for site, p in ports.items():
        require(token(site) and type(p) is dict and p.get("side") in SIDES
                and all(integer(p.get(k)) for k in ("space", "throughput", "level"))
                and all(type(p.get(k)) is bool for k in ("efficient", "open")), "AR_PORT")
    require(type(rules) is dict and type(rules.get("west_clear")) is bool
            and all(integer(rules.get(k)) for k in ("min_level", "max_companies", "max_trucks"))
            and all(token(rules.get(k)) and rules[k] in ports for k in _SITES)
            and len({rules[k] for k in _SITES}) == len(_SITES), "AR_RULES")
    require(type(lot) is dict and lot.get("side") in SIDES and lot.get("kind") in _KINDS
            and type(lot.get("special")) is bool
            and all(integer(lot.get(k)) for k in
                    ("stack", "load", "battalions", "companies", "trucks")), "AR_LOT")
    route = lot.get("route")
    require(type(route) is list and all(token(h) and h in ports for h in route)
            and len(set(route)) == len(route), "AR_ROUTE")
    require(not lot["special"] or (lot["side"] == "CW"
            and lot["kind"] in ("reinforcement", "stock")), "AR_SPECIAL")
    require("diversion_load" not in lot or (integer(lot["diversion_load"])
            and lot["kind"] == "reinforcement" and lot["side"] == "AX"), "AR_DIVERSION_LOAD")


def _load(lot, site, rules):
    # §20.15 can charge a diverted reinforcement even when the host has
    # normalized its ordinary §55.3 port demand to zero.
    return lot.get("diversion_load", lot["load"]) if site == rules["diversion"] else lot["load"]


def _divert(lot, port, rules):
    # The alternative sizes cannot be mixed. The host supplies only vehicles
    # assigned to arrive with these counters or their parent formation.
    battalions, companies = lot["battalions"], lot["companies"]
    size_ok = ((battalions == 1 and companies == 0) or
               (battalions == 0 and 0 < companies <= rules["max_companies"]))
    return (rules["west_clear"] and port["efficient"] and port["level"] >= rules["min_level"]
            and size_ok and lot["trucks"] <= rules["max_trucks"])


def sites(lot, ports, rules):
    """List legal destinations for a single authorized lot.

    A nonempty route restricts a reinforcement or returning unit's default
    choices. Other cargo requires a positive list of authorized destinations.
    The host reserves zero stock load for designated exempt replacements.
    """
    _check(lot, ports, rules)
    route = set(lot["route"])
    kind = lot["kind"]
    if kind == "return":
        require(lot["side"] == "CW", "UNRESOLVED_AR_AXIS_RETURN")
        candidates = {rules["cw_home"], rules["cw_special"]}
    elif kind == "reinforcement":
        if lot["side"] == "CW":
            candidates = {rules["cw_special" if lot["special"] else "cw_home"]}
        else:
            candidates = {rules["axis_home"]}
            diversion = rules["diversion"]
            if _divert(lot, ports[diversion], rules):
                candidates.add(diversion)
    else:
        candidates = route.copy()
        if lot["special"]:
            candidates.intersection_update({rules["cw_special"]})
    if route:
        candidates.intersection_update(route)
    exempt = kind in ("reinforcement", "return") or (kind == "stock" and lot["load"] == 0)
    return sorted(site for site in candidates if ports[site]["open"]
                  and ports[site]["side"] == lot["side"]
                  and (exempt or ports[site]["efficient"])
                  and ports[site]["space"] >= lot["stack"]
                  and ports[site]["throughput"] >= _load(lot, site, rules))


def land(ports, lot, destination, rules):
    """Commit both capacity debits on a fresh ledger, with no movement charge."""
    require(token(destination) and destination in sites(lot, ports, rules), "ILLEGAL_AR_SITE")
    remaining = {key: deepcopy(p) for key, p in ports.items()}
    remaining[destination]["space"] -= lot["stack"]
    remaining[destination]["throughput"] -= _load(lot, destination, rules)
    return remaining
