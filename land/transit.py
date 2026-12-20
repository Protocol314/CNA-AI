"""AG. Organization, attached movement, convoy and independent CW rail tickets.

The host supplies an authorized short corridor and separate rail manifest.
One DRIVE is one uninterrupted ride to a chosen stop. Its group has a single
path and a common wear stop. Fuel tokens are synthetic test inputs.
"""
from copy import deepcopy
from itertools import combinations

from . import wear, rail
from .kernel import SIDES, integer, require, token

name = "AG/transit-v1"


def opening(*, side, fleet, goods, network, tariffs, blocked, chart, railroad=None):
    require(not (set(fleet) & set(goods)), "AG_IDENTITIES")
    if railroad is not None:
        require(side == "CW" and not set(railroad["riders"]).intersection(set(fleet) | set(goods)),
                "AG_DOUBLE_BOOKING")
    s = deepcopy(dict(phase="ORG", side=side, fleet=fleet, goods=goods, network=network,
                      tariffs=tariffs, blocked=blocked, chart=chart, trips=[], pending=[], handling=[],
                      start={k: [v["at"], v["spent"], v["fuel"]] for k, v in fleet.items()},
                      broken={k: 0 for k in fleet}, initial={k: v["ready"] for k, v in fleet.items()},
                      rail=None if railroad is None else rail.opening(**railroad)))
    validate(s)
    return s


def _weight(s, truck):
    return sum(m["space"] for m in s["goods"].values() if m["on"] == truck)


def _fits(t, k, g):
    if t["line"] == 1:
        return g["kind"] == "UNIT" and k == t["target"]
    return g["kind"] in ("REPL", "CARGO")


def validate(s):
    require(s["side"] in SIDES and s["phase"] in ("ORG", "G", "H", "LOSS", "J", "DONE"),
            "AG_WINDOW")
    require(0 < len(s["fleet"]) <= 8 and len(s["network"]) <= 256
            and all(integer(s["tariffs"][k], 1) for k in ("ORG", "MOVE")), "AG_LIMIT")
    require(len({(a, b) for a, b, _, _ in s["network"]}) == len(s["network"])
            and all(token(a) and token(b) and a != b and integer(cp, 1) and integer(bp)
                    for a, b, cp, bp in s["network"]), "AG_LINK")
    require(bool(s["pending"]) == (s["phase"] == "LOSS"), "AG_STOP")
    for k, g in s["goods"].items():
        require(token(k) and token(g["at"]) and integer(g["space"], 1)
                and integer(g["spent"]) and g["kind"] in ("UNIT", "REPL", "CARGO"), "AG_LOAD")
        if g["on"] != "":
            t = s["fleet"].get(g["on"])
            require(t and g["at"] == t["at"] and _fits(t, k, g), "AG_PLACEMENT")
    for k, t in s["fleet"].items():
        require(token(k) and token(t["at"]) and integer(t["line"]) and 1 <= t["line"] <= 3
                and all(integer(t[n]) for n in ("cpa", "spent", "fuel", "ready", "capacity"))
                and t["cpa"] and t["capacity"] and t["spent"] <= t["cpa"], "AG_BUDGET")
        require(t["line"] != 1 or t.get("target") in s["goods"], "AG_ASSIGNED")
        require(integer(s["broken"][k]) and t["ready"] + s["broken"][k] == s["initial"][k]
                and _weight(s, k) <= t["ready"]*t["capacity"], "AG_CONSERVATION")
    require(not set(s["goods"]).intersection(s["fleet"]), "AG_IDENTITIES")
    if s["rail"] is not None:
        require(s["side"] == "CW" and not set(s["rail"]["riders"]).intersection(
                set(s["goods"]) | set(s["fleet"])), "AG_DOUBLE_BOOKING")
        rail.validate(s["rail"])
    _reconcile(s)


def _reconcile(s):
    """Check movement, handling charges, tank balances and losses from the OS opening."""
    accounts = deepcopy(s["start"])
    require(accounts.keys() == s["fleet"].keys(), "AG_ACCOUNTS")
    graph = {(a, b): cp for a, b, cp, _ in s["network"]}
    lost = dict.fromkeys(accounts, 0)
    for trip in s["trips"]:
        path = [trip["from"]] + trip["path"]
        prices = [graph.get(edge) for edge in zip(path, path[1:])]
        require(prices and None not in prices and sum(prices) == trip["cp"], "AG_PRICE")
        for uid in trip["ids"]:
            loc, spent, fuel = accounts[uid]
            require(loc == path[0], "AG_FROM")
            accounts[uid] = [path[-1], spent + sum(prices), fuel - len(prices)]
        for i, row in enumerate(trip["lost"]):
            require(row in trip["checks"][i]["choices"], "AG_DAMAGE")
            for uid, n in row.items():
                lost[uid] += n
    for uid, op, item, phase in s["handling"]:
        require(item in s["goods"] and op in ("LOAD", "UNLOAD") and phase in ("ORG", "G", "H"),
                "AG_RECEIPT")
        accounts[uid][1] += s["tariffs"]["ORG" if phase == "ORG" else "MOVE"]
    require(lost == s["broken"] and all(accounts[k] == [t["at"], t["spent"], t["fuel"]]
            for k, t in s["fleet"].items()), "AG_LEDGER")


def observe(s, actor):
    view = {"phase": s["phase"]}
    if actor == s["side"]:
        view.update(fleet=s["fleet"], goods=s["goods"], broken=s["broken"])
        if s["phase"] == "J":
            view["rail"] = rail.observe(s["rail"], actor)
    return view


def _paths(s, at, budget, fuel):
    # Short simple paths in the closed development corridor. Do not prune by
    # cheapest distance: intermediate stops, budget and wear can differ.
    layer = [([at], 0)]
    for _ in range(min(fuel, 8)):
        following = []
        for path, used in layer:
            for a, b, cp, _ in s["network"]:
                if a == path[-1] and b not in path and b not in s["blocked"] and used+cp <= budget:
                    next_path = path + [b]
                    yield next_path[1:]
                    following.append((next_path, used+cp))
        layer = following
        if not layer:
            break


def _tariff(s):
    return s["tariffs"]["ORG" if s["phase"] == "ORG" else "MOVE"]


def choices(s, actor):
    if s["side"] != actor or s["phase"] == "DONE":
        return
    phase = s["phase"]
    if phase == "J":
        yield from rail.choices(s["rail"], actor)
        return
    if phase == "LOSS":
        for option in s["pending"][0]["choices"]:
            yield "DISTRIBUTE", [option]
        return
    fleet = s["fleet"]
    ready = {}
    for key, t in sorted(fleet.items()):
        if not t["ready"] or phase != "ORG" and (phase == "G") != (t["line"] == 1):
            continue
        if t["spent"] + _tariff(s) <= t["cpa"]:
            for k, g in sorted(s["goods"].items()):
                if g["on"] == key:
                    yield "UNLOAD", [k]
                elif (not g["on"] and g["at"] == t["at"] and _fits(t, k, g)
                      and g["space"]+_weight(s, key) <= t["ready"]*t["capacity"]):
                    yield "LOAD", [key, k]
        if phase != "ORG" and t["fuel"] and t["spent"] < t["cpa"]:
            ready.setdefault(t["at"], []).append(key)
    count = 0
    for at, keys in ready.items():
        for n in range(1, len(keys)+1):
            for ids in combinations(keys, n):
                budget = min(fleet[k]["cpa"]-fleet[k]["spent"] for k in ids)
                fuel = min(fleet[k]["fuel"] for k in ids)
                for path in _paths(s, at, budget, fuel):
                    count += 1
                    require(count <= 10000, "UNRESOLVED_AG_MENU")
                    if phase == "H" and any(t["phase"] == "H" and t["from"] == at
                                            and t["path"] == path for t in s["trips"]):
                        continue
                    yield "DRIVE", [list(ids), path]
    yield "END_" + phase, []


def _drive(s, ids, path, roll):
    start = s["fleet"][ids[0]]["at"]
    prices = {(a, b): (cp, bp) for a, b, cp, bp in s["network"]}
    legs = [dict(cp=prices[a, b][0], bp=prices[a, b][1], weather="normal", road=False)
            for a, b in zip([start]+path, path)]
    cp = sum(l["cp"] for l in legs)
    batch = {}
    for k in ids:
        t = s["fleet"][k]
        t.update(at=path[-1], spent=t["spent"]+cp, fuel=t["fuel"]-len(path))
        batch[k] = dict(unit=k, kind="truck", model=t["model"], nation=t["nation"],
                        bar=s["chart"]["bar"]["truck"], ready=t["ready"], bp=t["bp"],
                        checked=t["checked"])
    for g in s["goods"].values():
        if g["on"] in ids:
            g["at"] = path[-1]
    after, checks = wear.stop(batch, legs, s["chart"], roll)
    for k, row in after.items():
        s["fleet"][k].update(bp=row["bp"], checked=row["checked"])
    s["trips"].append({"from": start, "ids": ids, "path": path, "phase": s["phase"],
                       "cp": cp, "checks": checks, "lost": []})
    if checks:
        s["phase"], s["pending"] = "LOSS", checks.copy()


def apply(s, actor, op, args, roll):
    if s["phase"] == "J":
        rail.apply(s["rail"], actor, op, args, roll)
        if s["rail"]["done"]:
            s["phase"] = "DONE"
    elif op in ("LOAD", "UNLOAD"):
        g = s["goods"][args[-1]]
        key = args[0] if op == "LOAD" else g["on"]
        s["fleet"][key]["spent"] += _tariff(s)
        s["handling"].append([key, op, args[-1], s["phase"]])
        if op == "LOAD":
            g.pop("stranded", None)
        g["on"] = key if op == "LOAD" else ""
    elif op == "DRIVE":
        _drive(s, *args, roll)
    elif op == "DISTRIBUTE":
        for key, n in args[0].items():
            t = s["fleet"][key]
            t["ready"] -= n
            s["broken"][key] += n
            if t["ready"]*t["capacity"] < _weight(s, key):
                for g in s["goods"].values():
                    if g["on"] == key:
                        g.update(on="", stranded=True)
        s["trips"][-1]["lost"].append(args[0])
        s["pending"].pop(0)
        if not s["pending"]:
            s["phase"] = s["trips"][-1]["phase"]
    else:
        s["phase"] = {"END_ORG": "G", "END_G": "H",
                      "END_H": "J" if s["rail"] is not None else "DONE"}[op]
