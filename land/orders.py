"""AJ. Initiative, both portions of an OS, and formation-level reserve orders.

The host supplies resolved initiative ratings and individual, pre-cleared
activity quotes. A quote can be exercised once per cycle. This accounting
slice does not itself certify a tactical path or compel a combat result.
"""
from fractions import Fraction
from . import accounts
from .kernel import SIDES, integer, token, require

name = "AJ/orders-v1"
_OFFENSE = ("ASSAULT", "PROBE", "ANTI", "BARRAGE")


def opening(units, rules, offers, *, cycles, preset, ratings, reserve_dp, gt=1):
    s = dict(units=units, rules=rules, offers=offers, cycles=cycles, ratings=ratings,
             reserve_dp=reserve_dp, gt=gt, os=1, cycle=1, portion=0, scores=[],
             winner=preset, first="", active="", reserve={}, used=[], attacks={},
             released=[], phase="FIRST" if preset else "INITIATIVE")
    require(not preset or gt == 1 and preset in SIDES, "UNRESOLVED_SCENARIO_OVERRIDE")
    validate(s)
    return s


def _roots(s):
    return {k:u["side"] for k, u in s["units"].items() if u["parent"] is None}


def validate_initial(s):
    expected = opening(**{k:s[k] for k in ("units", "rules", "offers", "cycles",
                                          "ratings", "reserve_dp", "gt")}, preset=s["winner"])
    require(s == expected, "AJ_USE_REPLAY")


def ratings(table, gt, *, leader, german):
    require(integer(gt, 1) and gt <= 111 and type(leader) is type(german) is bool
            and table["faces"] == 6, "AJ_FLAGS")
    entries = [v for a, b, v in table["cw"] if a <= gt <= b]
    require(len(entries) == 1, "UNRESOLVED_AJ_INTERVAL")
    ax = table["ax"]["leader" if leader else "german" if german else "other"]
    require(type(ax) is type(entries[0]) is int, "AJ_RATING")
    return dict(AX=ax, CW=entries[0])


def validate(s):
    require(integer(s["gt"], 1) and s["gt"] <= 111 and integer(s["os"], 1)
            and s["os"] <= 3 and integer(s["cycles"], 1)
            and integer(s["cycle"], 1) and s["cycle"] <= s["cycles"], "AJ_CLOCK")
    require(set(s["ratings"]) == set(SIDES) and all(type(r) is int for r in s["ratings"].values())
            and integer(s["reserve_dp"], 1), "AJ_RATING")
    accounts.validate(s["units"], s["rules"])
    roots = _roots(s)
    require(set(roots.values()) == set(SIDES) and set(s["offers"]) <= roots.keys(), "AJ_ROOT")
    for offers in s["offers"].values():
        for key, offer in offers.items():
            require(token(key) and type(offer) is list and len(offer) == 4, "AJ_QUOTE")
            kind, cost, control, distant = offer
            require(kind in ("MOVE", "DEFEND", *_OFFENSE) and type(control) is bool
                    and type(distant) is bool and (kind == "MOVE" or not (control or distant))
                    and token(cost), "AJ_KIND")
            try:
                value = Fraction(cost)
            except (ValueError, ZeroDivisionError) as exc:
                raise ValueError("AJ_PRICE") from exc
            require(str(value) == cost and value >= 0 and (kind != "MOVE" or value > 0), "AJ_PRICE")
    require(all(k in roots and r in ("I", "II", "R1", "R2")
                for k, r in s["reserve"].items()), "AJ_RESERVE")
    require(all(s["reserve"].get(k) in ("R1", "R2") for k in s["released"]), "AJ_RELEASE")
    require(s["phase"] in ("INITIATIVE", "FIRST", "F", "G", "G4", "DONE"), "AJ_PHASE")
    require((s["phase"] == "INITIATIVE" and s["winner"] == "")
            or (s["phase"] != "INITIATIVE" and s["winner"] in SIDES), "AJ_WINNER")
    if s["phase"] in ("F", "G", "G4"):
        require(s["first"] in SIDES and s["active"] ==
                (s["first"] if s["portion"] == 0 else _other(s["first"])), "AJ_ACTIVE")


def _other(side):
    return SIDES[side == "AX"]


def _post(s, key, oid):
    kind, cost, control, distant = s["offers"][key][oid]
    status = s["reserve"].get(key)
    limit = penalty = 0
    prior = s["attacks"].get(key, [])
    if kind == "MOVE":
        require(status != "II", "AJ_IMMOBILE")
        if status == "I":
            require(not control and not any(k == key and s["offers"][k][i][0] == "MOVE"
                                            for k, i in s["used"]), "AJ_ONE_HEX")
        if s["cycle"] > 1 and distant:
            require(key in s["released"], "AJ_DISTANCE")
    elif kind in _OFFENSE:
        require(status not in ("I", "II"), "AJ_HELD")
        if status in ("R1", "R2"):
            if kind in ("ASSAULT", "PROBE"):
                require(not set(prior).intersection(("ASSAULT", "PROBE")), "AJ_CLOSE")
            if status == "R1":
                require(kind != "PROBE", "UNRESOLVED_AJ_PROBE")
            else:
                require(not prior, "UNRESOLVED_AJ_MIXED_OFFENSE")
                penalty = s["reserve_dp"]
    if status in ("R1", "R2") and kind != "DEFEND":
        limit = 1 if status == "R1" else 2
    return accounts.charge(s["units"], key, s["rules"], "ATTACK" if kind in _OFFENSE else kind,
                           cost, reserve=limit, penalty=penalty)


def choices(s, actor):
    phase = s["phase"]
    if phase == "INITIATIVE" and actor == "AX":
        yield "INITIATIVE", []
    if phase == "FIRST" and actor == s["winner"]:
        for side in SIDES:
            yield "FIRST", [side]
    if phase == "G":
        for k, side in sorted(_roots(s).items()):
            if side != actor:
                continue
            for oid, offer in sorted(s["offers"].get(k, {}).items()):
                if (offer[0] == "DEFEND") == (actor == s["active"]) or [k, oid] in s["used"]:
                    continue
                try:
                    _post(s, k, oid)
                except ValueError:
                    continue
                yield "USE", [k, oid]
    if actor != s["active"]:
        return
    if phase == "F":
        for k, owner in sorted(_roots(s).items()):
            if owner == actor and k not in s["reserve"]:
                rows = [s["units"][m] for m in accounts.leaves(s["units"], k)]
                if all(not u["training"] and u["cohesion"] > s["rules"]["collapse"] for u in rows):
                    yield "HOLD", [k]
        yield "START", []
    if phase == "G":
        if s["cycle"] < s["cycles"]:
            yield "NEXT", []
        yield "END", []
    if phase == "G4":
        for k, status in sorted(s["reserve"].items()):
            if _roots(s)[k] == actor and status in ("I", "II"):
                yield "RELEASE", [k]
        yield "CONTINUE", []


def observe(s, actor):
    own = {k:u for k, u in s["units"].items() if u["side"] == actor}
    return {k:s[k] for k in ("gt", "os", "cycle", "phase", "active", "winner", "first")} | dict(
        units=own, reserve={k:v for k, v in s["reserve"].items() if k in own})


def apply(s, actor, op, args, roll):
    if op == "INITIATIVE":
        for _ in range(128):
            ax, cw = [roll() + s["ratings"][k] for k in SIDES]
            s["scores"].append([ax, cw])
            if ax != cw:
                s.update(winner="AX" if ax > cw else "CW", phase="FIRST")
                return
        raise ValueError("UNRESOLVED_AJ_TIES")
    if op == "FIRST":
        s.update(first=args[0], active=args[0], phase="F")
    elif op == "HOLD":
        s["reserve"][args[0]] = "I"
    elif op == "START":
        s["phase"] = "G"
    elif op == "USE":
        k, oid = args
        s["units"] = _post(s, k, oid)
        s["used"].append(args)
        kind = s["offers"][k][oid][0]
        if kind in _OFFENSE:
            s["attacks"].setdefault(k, []).append(kind)
    elif op == "NEXT":
        s.update(phase="G4", released=[])
    elif op == "RELEASE":
        k = args[0]
        s["reserve"][k] = "R1" if s["reserve"][k] == "I" else "R2"
        s["released"].append(k)
    elif op == "CONTINUE":
        for k, status in s["reserve"].items():
            if _roots(s)[k] == actor and status == "I":
                s["reserve"][k] = "II"
        s.update(phase="G", cycle=s["cycle"]+1, used=[])
    elif op == "END":
        s.update(cycle=1, used=[], released=[])
        if s["portion"] == 0:
            s.update(active=_other(actor), portion=1, phase="F")
        else:
            s.update(units=accounts.close(s["units"], s["rules"]), reserve={}, attacks={},
                     first="", active="", portion=0)
            if s["os"] == 3:
                s["phase"] = "DONE"
            else:
                s.update(phase="FIRST", os=s["os"]+1)
