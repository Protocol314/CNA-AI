"""AT. One host-certified final approach, through the common segment/phase end.

Use a single record per eligible battalion or smaller unit, and one pooled
record for all eligible transport. An escort is part of that host record.
Combat losses and overspending are outputs for the next accounting window.
"""
from copy import deepcopy

from .kernel import SIDES, canonical, integer, require, token
from .terrain import LAND, number, quote

name = "AT/field-v1"


def _marker(g):
    require(type(g) is dict and token(g.get("at")) and g.get("mine") is True
            and g.get("mine_owner") in SIDES and type(g.get("decoy")) is bool
            and type(g.get("known", False)) is bool,
            "AT_MARKER")


def _remove(g):
    return dict(deepcopy(g), mine=False, decoy=False, mine_owner=None, known=True)


def clear(ground, *, engineer, began, ended, stayed, spent):
    """Whole-OS evidence. Do not infer continuous presence from two endpoints."""
    _marker(ground)
    require(not ground["decoy"] and engineer is True and stayed is True
            and began == ended == ground["at"] and number(spent) == 0,
            "UNRESOLVED_AT_CLEARANCE")
    return _remove(ground)


def price(rules, side, ground, unit):
    """Quote ordinary, adjacent, normal-weather approach plus the marker once."""
    _marker(ground)
    motor = unit["pool"] != "foot"
    cp, bp = quote(rules, side, "line", motor, unit.get("from_land", "clear"),
                   ground["terrain"], "", "", "", "normal")
    enemy = side != ground["mine_owner"]
    require(not (enemy and unit["engineer"]), "UNRESOLVED_AT_ENGINEER")
    key = "enemy" if enemy else "friendly_engineer" if unit["engineer"] else "friendly"
    row = rules.get("mine", {}).get(key)
    wear = rules.get("mine_bp")
    require(type(row) is list and len(row) == 2 and type(wear) is list and len(wear) == 2,
            "UNRESOLVED_AT_PRICE")
    extra = row[int(motor)]
    cp += number(unit["cpa"] if extra == "CPA" else extra)
    if motor:
        bp += number(wear[int(enemy)])
    return cp, bp


def opening(ground, side, entrants, rules):
    _marker(ground)
    known = ground.get("known", False)
    require(ground.get("terrain") in LAND, "UNRESOLVED_AT_GROUND")
    require(not (known and ground["decoy"]), "UNRESOLVED_AT_DUMMY_TIMING")
    require(side in SIDES and type(entrants) is dict and entrants
            and type(rules) is dict and integer(rules.get("hit"), 1)
            and rules["hit"] <= 6, "AT_CONFIG")
    for k, u in entrants.items():
        require(token(k) and type(u) is dict and u.get("side", side) == side and u.get("pool") in
                ("foot", "mounted", "tank", "trucks") and integer(u.get("steps"), 1)
                and type(u.get("engineer")) is bool and integer(u.get("cpa"), 1)
                and number(u.get("limit")) >= 0, "AT_UNIT")
    require(sum(u["pool"] == "trucks" for u in entrants.values()) <= 1, "AT_POOL")
    return dict(ground=dict(ground, known=known), side=side, entrants=entrants, rules=rules,
                moved={}, revealed=known, done=False, hold=None)


def validate_initial(s):
    require(canonical(s) == canonical(opening(**{k:s[k] for k in
            ("ground", "side", "entrants", "rules")})), "AT_INITIAL")


def validate(s):
    require(type(s["moved"]) is dict and s["moved"].keys() <= s["entrants"].keys()
            and type(s["revealed"]) is bool and type(s["done"]) is bool, "AT_STATE")
    if s["ground"]["mine"]:
        _marker(s["ground"])
    else:
        require(s["done"] and s["revealed"] and s["moved"], "AT_REMOVAL")
    for k, entry in s["moved"].items():
        u = s["entrants"][k]
        require(number(entry["cp"]) <= number(u["limit"]) and number(entry["bp"]) >= 0
                and integer(entry["steps"]) and u["steps"] - entry["steps"] in (0, 1),
                "AT_ACCOUNT")


def choices(s, actor):
    if actor != s["side"] or s["done"] or s["hold"]:
        return
    for k, u in sorted(s["entrants"].items()):
        if k in s["moved"]:
            continue
        try:
            cp, _ = price(s["rules"], actor, s["ground"], u)
        except ValueError as error:
            if not str(error).startswith(("UNRESOLVED_", "ILLEGAL_")):
                raise
            continue
        if cp <= number(u["limit"]):
            yield "ENTER", [k]
    yield "END", []


def observe(s, actor):
    g = s["ground"]
    out = dict(at=g["at"], mine=g["mine"], done=s["done"])
    if g["mine"] and (s["revealed"] or actor == g["mine_owner"]):
        out.update(decoy=g["decoy"])
    if actor == s["side"]:
        out.update(moved=s["moved"], hold=s["hold"])
    return out


def apply(s, actor, op, args, roll):
    g = s["ground"]
    if op == "END":
        if s["revealed"] and g["decoy"]:
            s["ground"] = _remove(g)
        s["done"] = True
        return
    k, = args
    u = s["entrants"][k]
    cp, bp = price(s["rules"], actor, g, u)
    row = dict(cp=str(cp), bp=str(bp), steps=u["steps"], die=None)
    if g["mine_owner"] != actor:
        s["revealed"] = True
        g["known"] = True
        if u["pool"] != "foot":
            if g["decoy"]:
                s["hold"] = "UNRESOLVED_AT_DUMMY_VEHICLE"
            else:
                row["die"] = roll(6)
                row["steps"] -= int(row["die"] >= s["rules"]["hit"])
    s["moved"][k] = row
