"""AN. One side's post-repair patrol segment and OS handoff.

A host-approved board describes known occupied sites, routes and stores.
Reports, troop numbers, and undecided loss allocations stay with their owners.
"""
from . import accounts, scouting
from .kernel import SIDES, canonical, integer, require, token

name = "AN/patrol-v1"
_NONCOMBAT = ("truck", "aa", "engineer", "hq", "dummy")


def opening(units, cells, edges, rules, tables, *, active, first, os, excluded=None):
    s = dict(units=units, cells=cells, edges=edges, rules=rules, tables=tables, active=active,
             first=first, os=os, phase="L", reports=[], prisoners=[], pending={}, next=[],
             empty=[], reason="", dispatched={}, visited={}, excluded=[] if excluded is None else excluded)
    require(active in SIDES and first in SIDES and integer(os, 1) and os <= 3, "AN_STAGE")
    require(type(s["excluded"]) is list and all(token(label) for label in s["excluded"]), "AN_EXCLUDE")
    require(integer(rules["tolerance"]) and rules["tolerance"] <= 16
            and integer(rules["recon_adjust"]) and rules["recon_adjust"] <= 1
            and all(type(rules[k]) is bool for k in ("anti", "close")), "AN_RULE")
    faces = tables["faces"]
    require(integer(faces, 2) and faces <= 256, "AN_FACES")
    for key, n in (("survival", faces+1), ("objective", faces)):
        require(len(tables[key]) == n and all(type(row) is list and len(row) == 2
                and all(integer(v) for v in row) for row in tables[key]), "AN_LOSS")
    require(len(tables["recon"]) == faces and all(len(row) == rules["target_limit"]
            and all(integer(n, -1) for n in row) for row in tables["recon"]), "AN_RECON")
    for u in units.values():
        require(token(u["designation"]) and type(u["battalion"]) is type(u["motor"]) is bool
                and type(u["training"]) is bool, "AN_UNIT")
        if u["kind"] == "dummy":
            require(integer(u.get("cover"), 1) and u["battalion"] and u["motor"]
                    and any(v["at"] == u["at"] and v["kind"] not in _NONCOMBAT
                            for v in units.values()), "UNRESOLVED_AN_DUMMY")
        accounts._points["allowance"](_account(u), rules)
    scouting.plans(units, edges, cells, active, rules)
    return s


def _account(u):
    return accounts._points["Account"](u["cpa"], u["cohesion"], accounts._cost(u["spent"]), u["training"])


def validate_initial(s):
    require(canonical(s) == canonical(opening(**{k:s[k] for k in
        ("units", "cells", "edges", "rules", "tables", "active", "first", "os", "excluded")})),
        "AN_USE_REPLAY")


def validate(s):
    require(s["phase"] in ("L", "PATROL_LOSS", "REPORT", "OBJECTIVE", "DONE", "BLOCKED"), "AN_PHASE")
    require(all(integer(u["steps"], 1) for u in s["units"].values()) and
            all(integer(c["ammo"]) and integer(c["fuel"]) for c in s["cells"].values()), "AN_STOCK")


def _targets(s):
    return {k:u for k,u in s["units"].items()
            if u["at"] == s["pending"]["target"] and u["side"] != s["active"]}


def _combat(units):
    return {k:u for k,u in units.items() if u["kind"] not in _NONCOMBAT}


def _visible(s):
    group = _targets(s)
    if _combat(group):
        group = {k:u for k,u in group.items() if u["kind"] not in ("hq", "aa")}
    allowed = {k:u for k,u in group.items() if k not in s["pending"]["shown"]
               and u["designation"] not in s["excluded"]}
    return {k:u for k,u in allowed.items() if u["battalion"]} or allowed


def _objective(s):
    group = _targets(s)
    if _combat(group):
        return sorted(_combat(group))
    for kind in _NONCOMBAT[:-1]:
        keys = sorted(k for k,u in group.items() if u["kind"] == kind)
        if keys:
            return keys
    return []


def choices(s, actor):
    own = actor == s["active"]
    if s["phase"] == "L" and own:
        if s["units"] and not (s["rules"]["anti"] or s["rules"]["close"]):
            for args in scouting.plans(s["units"], s["edges"], s["cells"], actor, s["rules"]):
                target, assigned = args
                group = {k:u for k,u in s["units"].items() if u["at"] == target}
                if not _combat(group) and any(u["kind"] == "dummy" for u in group.values()):
                    continue
                origins = {}
                for k, n in assigned.items():
                    at = s["units"][k]["at"]
                    origins[at] = origins.get(at, 0)+n
                if any(s["dispatched"].get(at, 0)+n > s["rules"]["source_limit"]
                       for at, n in origins.items()):
                    continue
                if s["visited"].get(target, 0)+sum(assigned.values()) > s["rules"]["target_limit"]:
                    continue
                yield "PATROL", args
        yield "END", []
    if s["phase"] == "PATROL_LOSS" and own:
        for k, n in sorted(s["pending"]["assigned"].items()):
            if n:
                yield "LOSE", [k]
    if s["phase"] == "REPORT" and not own:
        tolerance = s["rules"]["tolerance"]
        for k, u in sorted(_visible(s).items()):
            count = u["cover"] if u["kind"] == "dummy" else u["steps"]
            for estimate in range(max(1, count-tolerance), count+tolerance+1):
                yield "REPORT", [k, estimate]
    if s["phase"] == "OBJECTIVE" and not own:
        for k in _objective(s):
            yield "LOSE", [k]


def observe(s, actor):
    own = actor == s["active"]
    return dict(phase=s["phase"], units={k:u for k,u in s["units"].items() if u["side"] == actor},
                reports=s["reports"] if own else [], empty=s["empty"] if own else [],
                next=s["next"], target=s["pending"].get("target"))


def _objective_roll(s, roll):
    p, tables = s["pending"], s["tables"]
    loss = tables["objective"][roll(tables["faces"])-1].copy()
    if not sum(p["assigned"].values()):
        loss = [sum(loss), 0]
    require(sum(loss) <= sum(u["steps"] for u in _targets(s).values() if u["kind"] != "dummy"),
            "UNRESOLVED_AN_OBJECTIVE")
    p["loss"] = loss
    if sum(loss):
        s["phase"] = "OBJECTIVE"
    else:
        s.update(phase="L", pending={})


def _recon(s, roll):
    p, tables = s["pending"], s["tables"]
    net = sum(p["assigned"].values())
    if net:
        n = tables["recon"][roll(tables["faces"])-1][net-1]
        if n and _visible(s):
            p["remaining"] = len(_targets(s)) if n == -1 else n
            s["phase"] = "REPORT"
            return
    _objective_roll(s, roll)


def _launch(s, args, roll):
    target, assigned = args
    rules, tables = s["rules"], s["tables"]
    s["visited"][target] = s["visited"].get(target, 0)+sum(assigned.values())
    for k, n in assigned.items():
        at = s["units"][k]["at"]
        s["dispatched"][at] = s["dispatched"].get(at, 0)+n
        origin = s["cells"][at]
        for resource in ("ammo", "fuel"):
            origin[resource] -= n*rules[resource]
    s["pending"] = dict(target=target, assigned=assigned.copy(), shown=[], loss=[0, 0])
    if not _combat(_targets(s)):
        s["empty"].append(target)
    else:
        i = roll(tables["faces"])
        if all(s["units"][k]["kind"] == "recon" for k in assigned):
            i -= rules["recon_adjust"]
        loss = tables["survival"][i].copy()
        require(sum(loss) <= sum(assigned.values()), "UNRESOLVED_AN_OVERLOSS")
        if sum(loss):
            s["pending"]["loss"] = loss
            s["phase"] = "PATROL_LOSS"
            return
    _recon(s, roll)


def _end(s):
    if s["first"] == s["active"]:
        other = "AX" if s["first"] == "CW" else "CW"
        s["next"] = ["III.F", other, s["os"]]
    else:
        for u in s["units"].values():
            account = accounts._points["close"](_account(u), s["rules"])
            u.update(spent=str(account.spent), cohesion=account.cohesion)
        s["next"] = [["IV", "V", "VI"][s["os"]-1], "", min(3, s["os"]+1)]
    s["phase"] = "DONE"


def apply(s, actor, op, args, roll):
    p = s["pending"]
    try:
        if op == "END":
            _end(s)
        elif op == "PATROL":
            _launch(s, args, roll)
        elif op == "REPORT":
            k, estimate = args
            u = s["units"][k]
            kind = "armor" if u["kind"] == "dummy" else u["kind"]
            s["reports"].append(dict(at=p["target"], designation=u["designation"],
                                     motor=u["motor"], kind=kind, estimate=estimate))
            p["shown"].append(k)
            p["remaining"] -= 1
            if not p["remaining"] or not _visible(s):
                _objective_roll(s, roll)
        else:
            k, = args
            u = s["units"][k]
            attack = s["phase"] == "PATROL_LOSS"
            if attack:
                p["assigned"][k] -= 1
            slot = 0 if p["loss"][0] else 1
            if slot:
                captor = "AX" if actor == "CW" else "CW"
                s["prisoners"].append(dict(source=k, captor=captor, count=1))
            p["loss"][slot] -= 1
            u["steps"] -= 1
            if not u["steps"]:
                del s["units"][k]
            if not sum(p["loss"]):
                if attack:
                    _recon(s, roll)
                else:
                    s.update(phase="L", pending={})
            elif not attack:
                require(_objective(s), "UNRESOLVED_AN_OBJECTIVE")
    except ValueError as exc:
        if not str(exc).startswith("UNRESOLVED"):
            raise
        s.update(phase="BLOCKED", reason=str(exc))
