"""AK. Sealed mixed-arms encounter over one pre-cleared assault hex.

Inputs represent eligible, supplied participants at equal effective size
and morale. Range, ammunition and retreat decisions precede the fixture.
Only non-truck line targets and unsplit gun missions are offered here.
"""
from collections import Counter
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
import runpy
from . import gunnery
from .kernel import SIDES, canonical, integer, token, require

name = "AK/encounter-v1"
_CLOSE = Path(__file__).resolve().parents[1] / "archive/p2" / "p2-e/clash.py"
require(sha256(_CLOSE.read_bytes()).hexdigest() ==
        "a6ad92f5827c965b68b63eaa109e5df373275946a2196bae11246e0d74fb6146", "AK_CRT")
clash = runpy.run_path(str(_CLOSE))
_ROLES = ("rear", "front", "line", "armor")


def foe(side):
    return "CW" if side == "AX" else "AX"


def opening(units, active, tables):
    return formation(units,active,tables,arrivals=False)


def formation(units,active,tables,*,arrivals):
    s = dict(units=units, active=active, tables=tables, fire={}, assignments={}, pinned=[],
             damage={}, losses={}, claims={}, points={}, no_exposure=[], result={}, reason="", phase="FIRE")
    validate(s,arrivals=arrivals)
    if not any(u["gun"] for u in units.values()):
        s["phase"] = "ASSIGN"
    return s


def validate_initial(s):
    require(canonical(s) == canonical(opening(s["units"], s["active"], s["tables"])),
            "AK_USE_REPLAY")


def validate(s,*,arrivals=False):
    require(s["active"] in SIDES and s["phase"] in ("FIRE", "ASSIGN", "ABSORB", "DONE", "BLOCKED")
            and set(s["tables"]) == {"barrage", "anti", "close"}, "AK_PROFILE")
    for k, u in s["units"].items():
        require(token(k) and len(canonical(k)) <= 96 and u["role"] in _ROLES and token(u["origin"])
                and u["side"] in SIDES and type(u["arrived"]) is bool
                and all(integer(u[n]) for n in ("steps", "gun", "close", "anti", "armor"))
                and 0 < u["steps"] <= 48, "AK_UNIT")
        require(bool(u["gun"]) == (u["role"] in ("rear", "front"))
                and bool(u["armor"]) == (u["role"] == "armor")
                and (u["role"] != "rear" or u["anti"] == u["close"] == 0)
                and (not u["arrived"] or u["side"] != s["active"] and not u["gun"]),
                "UNRESOLVED_AK_CLASS")
    live = [u for u in s["units"].values() if u["role"] != "rear" and not u["arrived"]]
    present = {u["side"] for u in live}
    require(present == set(SIDES) or (arrivals and present == {s["active"]}
            and any(u["arrived"] for u in s["units"].values())), "AK_PARTICIPANTS")
    require(len({u["origin"] for u in s["units"].values()
                 if u["side"] != s["active"] and u["role"] != "rear"}) == 1, "AK_TARGET")
    require(len(s["units"]) <= 32, "AK_FIXTURE_BOUND")


def _remaining(s, side):
    for k, u in sorted(s["units"].items()):
        if u["side"] != side or u["arrived"]:
            continue
        if s["phase"] == "FIRE":
            if u["gun"] and k not in s["fire"]:
                return k
        elif u["role"] != "rear" and k not in s["pinned"] and k not in s["assignments"]:
            return k
    return None


def _pool(s, side):
    # Protect role shares separately. Their loss markers use the original counter ID.
    pool = {}
    for k, u in sorted(s["units"].items()):
        if u["side"] == side and u["armor"]:
            for index, n in enumerate(s["assignments"].get(k, [0, 0])+[u["steps"] if u["arrived"] else 0]):
                if n:
                    pool[str(index)+k] = [n, u["armor"]]
    return pool


def choices(s, actor):
    phase = s["phase"]
    if phase == "ABSORB" and actor not in s["claims"]:
        for claim in gunnery.allocate(s["damage"][actor], _pool(s, actor)):
            yield "ABSORB", [claim]
    if phase not in ("FIRE", "ASSIGN"):
        return
    k = _remaining(s, actor)
    if k is None:
        return
    u = s["units"][k]
    if phase == "FIRE":
        yield "FIRE", [k, ""]
        for dst, t in sorted(s["units"].items()):
            if t["side"] == actor or t["role"] != "line" or t["arrived"]:
                continue
            support = [s["units"][g] for g, target in s["fire"].items() if target == dst]
            if not support or (u["role"] == "front" and
                               all(v["role"] == "front" and v["origin"] == u["origin"] for v in support)):
                yield "FIRE", [k, dst]
    else:
        for anti in range(1 + (u["steps"] if u["anti"] else 0)):
            for close in range(1 + (u["steps"]-anti if u["close"] else 0)):
                yield "ASSIGN", [k, anti, close]


def observe(s, actor):
    own = {k:u for k, u in s["units"].items() if u["side"] == actor}
    return dict(phase=s["phase"], units=own, pinned=[k for k in s["pinned"] if k in own],
                assignments={k:v for k, v in s["assignments"].items() if k in own},
                fire={k:v for k, v in s["fire"].items() if k in own},
                damage=s["damage"].get(actor), result=s["result"], reason=s["reason"])


def _barrage(s, roll, review=None):
    sums = Counter()
    for k, dst in s["fire"].items():
        if dst:
            u = s["units"][k]
            sums[dst] += u["gun"] * u["steps"]
    pins = []
    table = s["tables"]["barrage"]
    if review:
        sums = review.barrage(s,sums)
    for dst, value in sorted(sums.items()):
        if gunnery.barrage(table, value, [roll(table["faces"]) for _ in range(2)]) == "PIN":
            pins.append(dst)
    s.update(pinned=pins, phase="ASSIGN")


def _exchange(s, roll, review=None):
    table = s["tables"]["anti"]
    damage = dict.fromkeys(SIDES, 0)
    require(any(sum(shares) and s["units"][k]["side"] == s["active"]
                for k, shares in s["assignments"].items()), "UNRESOLVED_AK_NO_ATTACK")
    for side in (s["active"], foe(s["active"])):
        target = foe(side)
        power = sum(u["anti"]*s["assignments"].get(k, [0])[0] for k, u in s["units"].items()
                    if u["side"] == side)
        if power:
            require(any(v["armor"] and v["side"] == target for v in s["units"].values()),
                    "UNRESOLVED_AK_REDIRECT")
            if _pool(s, target):
                if review:
                    power = review.anti(s,side,power)
                damage[target] = gunnery.anti(table, power, [roll(table["faces"]) for _ in range(2)],
                                             side == s["active"])
            else:
                # Consistent with P2-E. No exposed target means no dice.
                s["no_exposure"].append(side)
    for side in SIDES:
        require(gunnery.allocate(damage[side], _pool(s, side)), "UNRESOLVED_AK_ABSORPTION")
    s.update(phase="ABSORB", damage=damage)


def balance(s):
    """Account for simultaneous owner claims before deciding if a close roll exists."""
    require(set(s["claims"]) == set(SIDES),"AK_CLAIMS")
    points = dict.fromkeys(SIDES, 0)
    for side in SIDES:
        losses = Counter()
        for slot, n in s["claims"][side].items():
            if n:
                losses[slot[1:]] += n
        s["losses"][side] = dict(losses)
    for k, (_, n) in s["assignments"].items():
        u = s["units"][k]
        side = u["side"]
        points[side] += (n - s["claims"][side].get("1"+k, 0)) * u["close"]
    s["points"] = points


def close(s,roll):
    active,points = s["active"],s["points"]
    require(points[active] > 0 and points[foe(active)] > 0, "UNRESOLVED_AK_EMPTY_CLOSE")
    table = s["tables"]["close"]
    diff = clash["calculate"](points[active], points[foe(active)], "battalion", "battalion", table)
    dice = [tuple(roll(len(table["prisoners"])) for _ in range(2)) for _ in range(2)]
    result = clash["resolve"](diff, *dice, table)
    s.update(result=asdict(result), differential=asdict(diff), phase="DONE")


def _finish(s,roll,review=None):
    balance(s)
    if review and all(s["points"].values()):
        review.assault(s)
    close(s,roll)


def apply(s, actor, op, args, roll, *, review=None):
    try:
        if op == "FIRE":
            s["fire"][args[0]] = args[1]
            if not any(_remaining(s, side) for side in SIDES):
                _barrage(s, roll, review)
            else:
                return
        elif op == "ASSIGN":
            s["assignments"][args[0]] = args[1:]
        elif op == "ABSORB":
            s["claims"][actor] = args[0]
            if len(s["claims"]) == 2:
                _finish(s, roll, review)
            return
        if not any(_remaining(s, side) for side in SIDES):
            _exchange(s, roll, review)
    except ValueError as exc:
        if not str(exc).startswith("UNRESOLVED"):
            raise
        s.update(phase="BLOCKED", reason=str(exc))
