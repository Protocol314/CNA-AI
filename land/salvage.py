"""AE. Continuous custody of unrepaired points, with server-issued movement contacts.

Service windows quote a graph, field support and *synthetic* field die outcomes.
They never accept a repaired amount from a player. A repaired point leaves the
capture ledger permanently. A split carries its original serial and OS locks.
"""
from collections import Counter
from copy import deepcopy

from . import tow_routes
from .kernel import SIDES, integer, require, token

name = "AE/salvage-v1"


def opening(network, markers, windows):
    lots, initial = [], {}
    for serial, owner, at, n in markers:
        require(token(serial) and serial not in initial and integer(n, 1), "AE_SOURCE")
        initial[serial] = n
        lots.append(dict(source=serial, origin=owner, owner=owner, at=at, qty=n,
                         attempted=0, moved=0))
    s = dict(network=deepcopy(network), windows=deepcopy(windows), i=0, initial=initial,
             lots=lots, captures=[], released=[], tows=[], attempts=[], phase="NEW")
    require(windows and lots, "AE_EMPTY")
    _advance(s, 0)
    validate(s)
    return s


def _advance(s, inc=1):
    s["i"] += inc
    if s["i"] == len(s["windows"]):
        s["phase"] = "DONE"
    else:
        w = s["windows"][s["i"]]
        s["phase"] = "TAKE" if w["mode"] == "CONTACT" else "TOW"


def validate(s):
    nodes = tow_routes.nodes(s["network"])
    previous, serviced = 0, set()
    for w in s["windows"]:
        t, side = w["os"], w["side"]
        require(integer(t, 1) and t >= previous and side in SIDES and
                set(w["blocked"]) <= nodes, "AE_WINDOW")
        previous = t
        if w["mode"] == "CONTACT":
            require(w["location"] in nodes and type(w["qualified"]) is bool
                    and set(w["protected"]) <= nodes and integer(w["reach"]), "AE_CONTACT")
        else:
            require(w["mode"] == "SERVICE" and (side, t) not in serviced and
                    set(w["depots"] + w["field"]) <= nodes and integer(w["budget"])
                    and 2 <= len(w["results"]) <= 256 and all(integer(v) for v in w["results"]),
                    "AE_SERVICE")
            serviced.add((side, t))
    total = Counter()
    for m in s["lots"] + s["released"]:
        require(m["source"] in s["initial"] and m["at"] in nodes and m["owner"] in SIDES
                and m["origin"] in SIDES and integer(m["qty"]), "AE_LOT")
        total[m["source"]] += m["qty"]
    require(dict(total) == s["initial"], "AE_LOSS")
    require(sum(r["qty"] for r in s["released"]) == sum(r["success"] for r in s["attempts"]),
            "AE_RELEASE")
    # Reconstruct eligibility locks by stable marker, including splits and seizures.
    attempts, moved = {}, {}
    for r in s["attempts"]:
        for marker in r["markers"]:
            require(integer(marker) and marker < len(s["lots"])
                    and attempts.get(marker, 0) < r["os"], "AE_REPEAT")
            attempts[marker] = r["os"]
    for marker, os in sorted([(t["target"], t["os"]) for t in s["tows"]] +
                             [(c["marker"], c["os"]) for c in s["captures"] if c["path"]]):
        require(integer(marker) and marker < len(s["lots"]) and moved.get(marker, 0) < os,
                "AE_DOUBLE_TRANSFER")
        moved[marker] = os
    for index, m in enumerate(s["lots"]):
        require(integer(m["attempted"]) and integer(m["moved"])
                and m["attempted"] == attempts.get(index, 0)
                and m["moved"] == moved.get(index, 0), "AE_LOCK")
    require(integer(s["i"]) and s["i"] <= len(s["windows"]), "AE_SEQUENCE")
    if s["i"] == len(s["windows"]):
        require(s["phase"] == "DONE", "AE_DONE")
    else:
        kind = s["windows"][s["i"]]["mode"]
        require(s["phase"] in (("TAKE",) if kind == "CONTACT" else ("TOW", "REPAIR")), "AE_PHASE")


def observe(s, actor):
    return dict(phase=s["phase"], lots=[[i, m["qty"], m["at"]] for i, m in
                enumerate(s["lots"]) if m["owner"] == actor and m["qty"]],
                released=[m for m in s["released"] if m["owner"] == actor])


def _eligible(s, w):
    for i, m in enumerate(s["lots"]):
        if (m["qty"] and m["owner"] == w["side"] and m["at"] not in w["blocked"]
                and max(m["attempted"], m["moved"]) < w["os"]):
            yield i, m


def _groups(s, w):
    by_site = {}
    for i, m in _eligible(s, w):
        if m["at"] in w["field"]:
            group = "ALL" if w["side"] == "CW" else ("OWN" if m["origin"] == "AX" else "CAP")
            by_site.setdefault((m["at"], group), []).append(i)
    return by_site


def choices(s, actor):
    if s["phase"] == "DONE":
        return
    w = s["windows"][s["i"]]
    if actor != w["side"]:
        return
    if s["phase"] == "TAKE":
        for i, m in enumerate(s["lots"]):
            if m["qty"] and m["owner"] != actor and tow_routes.contact(
                    s["network"], m["at"], w["location"], w["qualified"], m["at"] in w["protected"]):
                reach = w["reach"] if max(m["attempted"], m["moved"]) < w["os"] else 0
                for path in tow_routes.relocations(s["network"], m["at"], w["blocked"], reach):
                    yield "TAKE", [i, path]
                return
        yield "PASS", []
    elif s["phase"] == "TOW":
        for i, m in _eligible(s, w):
            if m["at"] in w["depots"] or not w["depots"]:
                continue
            for path in tow_routes.routes(s["network"], m["at"], w["depots"], w["blocked"], w["budget"]):
                for n in range(1, m["qty"]+1):
                    yield "TOW", [i, n, path]
        yield "END_TOW", []
    else:
        for location, group in sorted(_groups(s, w)):
            yield "REPAIR", [location, group]
        yield "END_REPAIR", []


def apply(s, actor, op, args, roll):
    w = s["windows"][s["i"]]
    if op == "TAKE":
        i, path = args
        m = s["lots"][i]
        s["captures"].append(dict(os=w["os"], marker=i, old=m["owner"], to=actor,
                                  qty=m["qty"], origin=m["at"], path=path))
        m["owner"] = actor
        if path:
            m.update(at=path[-1], moved=w["os"])
        if next(choices(s, actor))[0] == "PASS":
            _advance(s)
    elif op == "TOW":
        i, n, path = args
        m = s["lots"][i]
        target = i
        if m["qty"] != n:
            m["qty"] -= n
            # Only a previous OS can have a spent attempt here. The new serial
            # has not itself undergone a repair, and starts locked by this tow.
            m = dict(m, qty=n, attempted=0)
            target = len(s["lots"])
            s["lots"].append(m)
        costs = {(a, b): v for a, b, v in s["network"]}
        cp = sum(costs[a, b] for a, b in zip([m["at"]]+path, path))
        s["tows"].append(dict(os=w["os"], owner=actor, source=i, target=target, qty=n, cp=cp,
                              origin=m["at"], path=path))
        m.update(at=path[-1], moved=w["os"])
    elif op == "END_TOW":
        s["phase"] = "REPAIR"
    elif op == "REPAIR":
        ids = _groups(s, w)[tuple(args)]
        die = roll(len(w["results"]))
        available = w["results"][die-1]
        attempted = sum(s["lots"][i]["qty"] for i in ids)
        s["attempts"].append(dict(os=w["os"], owner=actor, qty=attempted, markers=ids,
                                  die=die, success=min(available, attempted)))
        for i in ids:
            m = s["lots"][i]
            n = min(m["qty"], available)
            if n:
                s["released"].append(dict(source=m["source"], owner=actor, origin=m["origin"],
                                          at=m["at"], qty=n, needs_fuel=True, assigned=False))
            m.update(qty=m["qty"]-n, attempted=w["os"])
            available -= n
    else:
        require(op in ("PASS", "END_REPAIR"), "AE_ACTION")
        _advance(s)
