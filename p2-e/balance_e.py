"""Secondary check of a sealed P2-E balance, independent of the result engine.

The caller authenticates the starting position and checks the graph, command
owners, dice, differential and table outcomes. Here the journal's selected
losses are claims. Reconstruct the resulting roster and compare every field.
The supported population has one target, one origin, line counters with unit
close ratings and at most one protected counter per side.
"""
from collections import Counter
from copy import deepcopy
from fractions import Fraction

from custody import digest


def _check(condition, field):
    if not condition:
        raise ValueError("BALANCE_" + field)


def _equal(actual, expected, field):
    # Canonical JSON distinguishes True from 1 in nested ledger fields.
    _check(type(actual) is type(expected) and digest(actual) == digest(expected), field)


def _count(n):
    _check(type(n) is int and n >= 0, "COUNT")
    return n


def _ceil(n, d):
    return -(-n // d)


def _remove_armor(initial, final, units, target):
    """Charge a role once. Withheld counters cannot absorb these hits."""
    pool, incoming = {}, set()
    for key, h, role, n in initial["assignments"]:
        _check(_count(n) and (key, h, role) not in pool, "SHARE")
        pool[key, h, role] = n
        if role == "ANTI":
            incoming.add("CW" if units[key]["side"] == "AX" else "AX")
    protected = {k for k, h, role in pool if h == target and role in ("ANTI", "CLOSE")
                 and units[k]["side"] in incoming and units[k]["protection"] > 0}
    _check(len({units[k]["side"] for k in protected}) == len(protected), "PROTECTION_SCOPE")
    damage = final["damage"]
    _check(type(damage) is dict and damage.keys() == protected, "DAMAGE_POOL")
    seen = set()
    for key, h, role, n in final["anti_losses"]:
        row = key, h, role
        _check(key in protected and h == target and role in ("ANTI", "CLOSE")
               and row not in seen and 0 < _count(n) <= pool[row], "ANTI_LOSS")
        seen.add(row)
        pool[row] -= n
        units[key]["armor"] += n
        units[key]["toe"] -= n
    for k in protected:
        u = units[k]
        before = sum(n for key, h, r, n in initial["assignments"]
                     if key == k and h == target and r != "WITHHOLD")
        removed = min(before, _ceil(_count(damage[k]), u["protection"]))
        _check(u["armor"] == removed and u["toe"] >= 0, "DAMAGE")
    markers = [dict(key=k, at=units[k]["at"], amount=units[k]["armor"])
               for k in sorted(protected) if units[k]["armor"]]
    _equal(final["markers"], markers, "MARKERS")
    after = [[*row, n] for row, n in sorted(pool.items()) if n]
    _equal(final["assignments"], after, "ASSIGNMENTS")
    return {k: n for k, h, role, n in after if h == target and role == "CLOSE"}


def _quotes(raw, final, units, combatants):
    """One obligation per occupied hex, before any mandatory movement."""
    price = raw["costs"]
    target = raw["target"]
    origins = {units[k]["at"] for k in combatants if units[k]["side"] == "AX"}
    _check(len(origins) == 1 and target not in origins, "ORIGIN")
    # A counter that left after the earlier barrage cannot be charged a
    # defense cost just because other counters remained in the former hex.
    firing = {units[k]["at"] for k, _, _ in raw["barrage"]}
    exited = {k for _, k, _ in raw["barrage"] if k in raw["spent"]}
    diff = final["differential"]
    discount = diff is not None and diff["final"] <= price["threshold"] and not firing
    due = {}
    for k, u in units.items():
        if u["at"] in origins or u["at"] in firing:
            due[k] = price["attack"]
        elif u["at"] == target:
            due[k] = price["reduced" if discount else "defend"]
        elif k in exited:
            due[k] = None
    _equal(final["quotes"], due, "QUOTES")
    return due


def _casualties(final, b, units, committed, defenders, empty):
    """Solve required totals independently of the owner's casualty choices."""
    rules = b["rates"]
    result = final["result"]
    retreat = _count(result["retreat"])
    steps = _count(final["steps"])
    # §15.77. The separate overrun columns start after the ordinary bands.
    overrun = not empty and _count(final["differential"]["column"]) >= len(b["bands"])
    _check(steps <= retreat and not (retreat and result["engaged"]), "RETREAT")
    if empty:
        _equal(result, dict(loss_a=0, loss_d=0, capt_a=False, capt_d=False,
                            engaged=False, retreat=rules["empty_steps"]), "UNDEFENDED")
        _check(steps == retreat, "MANDATORY")

    for k, u in units.items():
        claim = final["units"][k]
        lost, captured = _count(claim["lost"]), _count(claim["captured"])
        _check(captured <= lost <= min(u["toe"], committed.get(k, 0)), "ELIGIBLE")
        u.update(lost=lost, captured=captured, toe=u["toe"]-lost)

    captured_sides = set()
    for side, suffix in (("AX", "a"), ("CW", "d")):
        participants = [k for k in committed if units[k]["side"] == side]
        pool = sum(committed[k] for k in participants)
        pct = _count(result["loss_" + suffix])
        if side == "CW":
            pct += rules["refusal"] * (retreat - steps)
        required = (_ceil(pool * pct, 100) if side == "AX" or overrun else pool * pct // 100)
        taken = 0
        if result["capt_" + suffix]:
            captured_sides.add(side)
            die = _count(final["capture_dice"][side])
            _check(1 <= die <= len(b["prisoners"]), "CAPTURE_DIE")
            taken = _ceil(required * b["prisoners"][die-1], 100)
        _check(sum(units[k]["lost"] for k in participants) == required and
               sum(units[k]["captured"] for k in participants) == taken, "TOTALS")
        if pool and required * 100 >= rules["dp_pct"] * pool:
            for k in participants:
                units[k]["cohesion"] -= rules["dp"]
    _check(final["capture_dice"].keys() == captured_sides, "CAPTURE_SIDES")
    if empty:
        for k in defenders:
            units[k]["cohesion"] -= rules["empty_dp"]
    return steps


def _post(raw, final, units, committed, due, defenders, steps):
    movement = raw["movement"]
    price, _, _, capacity = movement["terrain"]["clear"]
    # The certified nonmotor corridor advances in increasing h-number order.
    _check(raw["target"] == "h2" and steps <= 4, "CORRIDOR")
    for i in range(steps):
        for k in defenders:
            units[k]["at"] = f"h{i+3}"
        loads = Counter()
        for u in units.values():
            loads[u["at"]] += u["stack"]
        _check(max(loads.values()) <= capacity, "CAPACITY")

    for k, u in units.items():
        added = due.get(k, 0) + (Fraction(price) * steps if k in defenders else 0)
        spent = Fraction(u["spent"])
        overrun = max(0, spent + added - u["cpa"]) - max(0, spent - u["cpa"])
        _check(overrun.denominator == 1, "CP_FRACTION")
        u["spent"] = str(spent + added)
        u["cohesion"] -= int(overrun)
        if k not in committed or not u["toe"]:
            continue
        if final["result"]["engaged"]:
            u["engaged"] = sorted(j for j in committed if units[j]["toe"]
                                  and units[j]["side"] != u["side"])
        if steps and u["side"] == "AX":
            u["cohesion"] = min(movement["bonus_limit"], u["cohesion"] + movement["vacate_gain"])


def _audit(raw, final, b):
    initial = raw["initial"]
    units = deepcopy(initial["units"])
    _check(final["units"].keys() == units.keys(), "ROSTER")
    for unit in units.values():
        _check(unit["side"] in ("AX", "CW") and not unit["engaged"] and
               all(unit[k] == 0 for k in ("armor", "lost", "captured")), "CARRY")
    committed = _remove_armor(initial, final, units, raw["target"])
    for key in committed:
        u = units[key]
        _check(u["assault" if u["side"] == "AX" else "defense"] == 1, "SCOPE")
    defenders = {k for k, u in units.items() if u["at"] == raw["target"] and u["side"] == "CW"}
    empty = defenders.isdisjoint(committed)
    _check(defenders and (final["differential"] is None) == empty, "DEFENSE")
    gap = final["hold"] == "UNRESOLVED_TABLE_GAP"
    _equal(final["pending"], {}, "UNFINISHED_DECISIONS")
    if gap:
        _equal(final["capture_dice"], {}, "GAP_CAPTURES")
        _check(final["result"] is None, "GAP_RESULT")
        due = {}
        _equal(final["quotes"], due, "GAP_QUOTES")
    else:
        due = _quotes(raw, final, units, committed)
    if gap or None in due.values():
        _check(final["phase"]=="BLOCKED" and _count(final["steps"])==0,"BLOCK_STATE")
        _check(final["settled"] is False and
               (gap or final["hold"] == "UNRESOLVED_BARRAGE_CP"), "BLOCK")
        _equal(final["units"], initial["units"], "PARTIAL_POST")
        for key in ("obligations", "pinned"):
            _equal(final[key], initial[key], "PARTIAL_FLAGS")
        return

    _check(final["hold"]=="SEGMENT_COMPLETE" and final["settled"] is True
           and final["phase"]=="END","CLOSE")
    _equal(final["obligations"], [], "OBLIGATIONS")
    _equal(final["pinned"], [], "PIN")
    steps = _casualties(final, b, units, committed, defenders, empty)
    _post(raw, final, units, committed, due, defenders, steps)
    _equal(final["units"], units, "POST")


def verify(raw, final, b):
    """Reject invalid balances, even when all event hashes were recomputed."""
    try:
        _audit(raw, final, b)
    except (KeyError, TypeError, IndexError, AttributeError, ArithmeticError) as exc:
        raise ValueError("BALANCE_SCHEMA") from exc
    return True
