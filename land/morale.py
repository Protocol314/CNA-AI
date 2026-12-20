"""Land §§6.26, 17.2 and 28.1. Host supplies readings and event context.

Evaluate one already aggregated, homogeneous party per call. The parent engine
retains responsibility for group membership, CP costs, simultaneous effects,
and subsequent custody. A table gap must never produce prisoners.
"""
from .kernel import integer, require


def _code(dice, faces):
    require(integer(faces, 2) and faces < 10 and type(dice) is list and len(dice) == 2
            and all(integer(d, 1) and d <= faces for d in dice), "MORALE_DICE")
    return 10 * dice[0] + dice[1]


def raw(table, cohesion, dice, faces):
    """Read one ordered roll against inclusive upper endpoints, preserving null."""
    code = _code(dice, faces)
    require(type(table) is dict and type(cohesion) is int, "MORALE_TABLE")
    row = table.get(str(cohesion))
    require(type(row) is list and row, "UNRESOLVED_MORALE_ROW")
    previous = 0
    selected = None
    for band in row:
        require(type(band) is list and len(band) == 2, "MORALE_BAND")
        end, shift = band
        require(type(end) is int and previous < end and 1 <= end // 10 <= faces
                and 1 <= end % 10 <= faces and (shift is None or type(shift) is int),
                "MORALE_BAND")
        if previous < code <= end:
            selected = shift
        previous = end
    require(previous == 10 * faces + faces, "UNRESOLVED_MORALE_GAP")
    return selected


def adjudicate(table, *, base, cohesion, dice, rules):
    """Return the effective table shift and capped rating, both zero on surrender.

    The low endpoint is an automatic result. Above it, only an explicit null
    in the designated surrender rows can activate the strength comparison.
    For a positive base at that boundary, supply defending and the raw enemy
    offensive and own defensive strengths. The reverse ratio is unresolved.
    """
    keys = ("faces", "min_morale", "max_morale", "low_row", "high_row",
            "surrender_row", "forced_row", "ratio", "fallback")
    require(type(rules) is dict and all(type(rules.get(k)) is int for k in keys),
            "MORALE_RULES")
    low, high = rules["min_morale"], rules["max_morale"]
    require(low <= 0 < high and rules["low_row"] <= rules["forced_row"]
            <= rules["surrender_row"] < rules["high_row"] and rules["ratio"] > 0
            and rules["fallback"] < 0, "MORALE_LIMITS")
    require(type(table) is dict and type(cohesion) is int, "MORALE_INPUT")
    require(type(base) is int and low <= base <= high, "UNRESOLVED_BASIC_MORALE")
    require(type(rules.get("defending", False)) is bool and
            all(integer(rules[k], 1) for k in ("enemy", "own") if k in rules),
            "MORALE_STRENGTH")
    surrender = dict(rating=0, shift=0, surrender=True)
    if cohesion <= rules["low_row"]:
        _code(dice, rules["faces"])
        return surrender
    level = min(cohesion, rules["high_row"])
    shift = raw(table, level, dice, rules["faces"])
    if shift is None:
        require(level <= rules["surrender_row"], "UNRESOLVED_MORALE_GAP")
        if base <= 0 or level <= rules["forced_row"]:
            return surrender
        require(rules.get("defending") is True and "enemy" in rules and "own" in rules,
                "UNRESOLVED_SURRENDER_RATIO")
        if rules["enemy"] >= rules["ratio"] * rules["own"]:
            return surrender
        shift = rules["fallback"]
    return dict(rating=max(low, min(high, base + shift)), shift=shift, surrender=False)


def resolve(attacker, defender):
    """Combine both simultaneous checks before creating any prisoner lots."""
    for party in (attacker, defender):
        require(type(party) is dict and type(party.get("surrender")) is bool
                and type(party.get("shift")) is int and type(party.get("rating")) is int
                and (not party["surrender"] or party["rating"] == party["shift"] == 0),
                "MORALE_RESULT")
    a, d = attacker["surrender"], defender["surrender"]
    if not (a or d):
        return dict(assault=True, engaged=False, surrendered="",
                    shift=attacker["rating"] - defender["rating"])
    side = "" if a and d else ("ATTACKER" if a else "DEFENDER")
    return dict(assault=False, engaged=a and d, surrendered=side, shift=0)


def collapse(cohesion, threshold, entered):
    """§6.26 surrender requires a fresh enemy entry beside the affected unit."""
    require(type(cohesion) is int and type(threshold) is int and threshold < 0
            and type(entered) is bool, "MORALE_ENTRY")
    return entered and cohesion <= threshold
