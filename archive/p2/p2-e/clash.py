"""Private §15 adjudication on ordinary line counters in clear terrain.

The caller verifies eligibility, participation, effective organizational
sizes, morale and the sealed table. Both sides must have positive raw points.
The roll stream, per-counter allocations and board state stay with the engine.
"""
from copy import deepcopy
from dataclasses import astuple, dataclass


def _check(ok, reason):
    if not ok:
        raise ValueError(reason)


def _positive(n):
    return type(n) is int and n > 0


@dataclass(frozen=True, slots=True)
class Differential:
    raw_a: int
    raw_d: int
    actual_a: int
    actual_d: int
    basic: int
    ratio: int
    size: int
    morale: int
    column: int
    final: int


@dataclass(frozen=True, slots=True)
class Result:
    loss_a: int
    loss_d: int
    capt_a: bool
    capt_d: bool
    engaged: bool
    retreat: int


def _size(a, d, table):
    """§15.53 takes the largest effective size on each side of this combat."""
    known = ("company", "battalion", "brigade", "brigade2", "brigade3", "division")
    _check(a in known and d in known, "CLOSE_SIZE")
    if a == d or a.startswith("brigade") and d.startswith("brigade"):
        return 0
    if "division" not in (a, d):
        a = "brigade" if a.startswith("brigade") else a
        d = "brigade" if d.startswith("brigade") else d
    for big, small, shift in table["sizes"]:
        if (big, small) in ((a, d), (d, a)):
            _check(_positive(shift), "SIZE_SHIFT")
            return shift if big == a else -shift
    raise ValueError("UNRESOLVED_SIZE_EQUIVALENCE")


def _bands(rows):
    _check(type(rows) is list and len(rows) > 1 and rows[0]["lo"] is None, "CLOSE_BANDS")
    for left, right in zip(rows, rows[1:]):
        _check(type(left["hi"]) is int and type(right["lo"]) is int
               and left["hi"] + 1 == right["lo"]
               and (right["hi"] is None or type(right["hi"]) is int
                    and right["lo"] <= right["hi"]), "CLOSE_BANDS")


def extend(table, extension):
    """Append the complete §15.77 section for supported line-only engagements."""
    _check(type(extension) is dict and type(extension.get("columns")) is list
           and len(extension["columns"]) == 3, "OVERRUN_COLUMNS")
    extra = extension["columns"]
    required = {"lo", "hi", "attack", "defend", "capt_a", "capt_d", "engage", "retreat"}
    _check(all(type(row) is dict and row.keys() == required for row in extra)
           and extra[-1]["hi"] is None, "OVERRUN_STRUCTURE")
    rows = table["columns"] + extra
    _bands(rows)
    faces = len(table["prisoners"])
    for row in extra:
        for role in ("attack", "defend"):
            _caps(row[role], table)
        moves = row["retreat"]
        _check(type(moves) is list and len(moves) == 3, "OVERRUN_RETREAT")
        for sums in (row["capt_a"], row["capt_d"], row["engage"], *moves):
            _check(type(sums) is list and all(type(n) is int and 2 <= n <= 2 * faces for n in sums)
                   and len(sums) == len(set(sums)), "OVERRUN_SUM")
        _check(len(set().union(*moves)) == sum(map(len, moves)), "OVERRUN_RETREAT")
    return deepcopy(table | {"columns": rows})


def _differential(a, d, size, morale, table):
    _check(_positive(a) and _positive(d) and type(morale) is int, "CLOSE_INPUT")
    divisor, ratio, shift = table["divisor"], table["ratio"], table["shift"]
    _check(_positive(divisor) and _positive(ratio) and ratio > 1 and _positive(shift), "SCALE")
    # §§11.32–34, 15.28. Sum before rounding; a small battle uses raw values.
    if max(a, d) < divisor:
        x, y = a, d
    else:
        x, y = ((2 * n + divisor) // (2 * divisor) for n in (a, d))
    basic = x - y
    bonus = shift if a >= ratio * d else -shift if d >= ratio * a else 0
    bands = table["columns"]
    _bands(bands)
    # Shifts are in printed columns, including those spanning several integers.
    origin = next((i for i, r in enumerate(bands) if r["hi"] is None or basic <= r["hi"]), None)
    _check(origin is not None, "UNRESOLVED_OVERRUN")
    column = max(0, origin + bonus + size + morale)
    if bands[-1]["hi"] is None:
        column = min(column, len(bands) - 1)
    _check(column < len(bands), "UNRESOLVED_OVERRUN")
    row = bands[column]
    # The bound nearest zero is sufficient for all CP thresholds in this profile.
    final = row["hi"] if row["hi"] is not None and row["hi"] < 0 else row["lo"]
    return Differential(a, d, x, y, basic, bonus, size, morale, column, final)


def calculate(attack, defense, a_size, d_size, table, *, morale=0) -> Differential:
    """Use total raw points, equivalent sizes and the signed §15.61 shift."""
    return _differential(attack, defense, _size(a_size, d_size, table), morale, table)


def _caps(caps, table):
    faces = len(table["prisoners"])
    _check(type(caps) is list and len(caps) == len(table["loss"])
           and all(type(x) is int and (x == 0 or 1 <= x // 10 <= faces and 1 <= x % 10 <= faces)
                   for x in caps), "CLOSE_CAPS")
    present = [x for x in caps if x]
    _check(present and present[-1] == 11 * faces and present == sorted(set(present)),
           "CLOSE_CAPS")


def _loss(row, side, dice, table, corrected):
    # The same two dice determine both a base-ten ordered pair and a sum.
    faces = len(table["prisoners"])
    _check(type(dice) is tuple and len(dice) == 2
           and all(_positive(x) and x <= faces for x in dice), "CLOSE_DICE")
    pair = 10 * dice[0] + dice[1]
    for column, kind, lo, hi in table["gaps"]:
        if (column, kind) == (row["lo"], side) and lo <= pair <= hi:
            raise ValueError("UNRESOLVED_CRT_GAP")
    correction = table["correction"]
    if (side == "defend" and row["lo"] == correction["column"]
            and correction["printed"] <= pair < correction["corrected"]):
        # The overlap has two candidates on the printed sheet. Only the
        # earlier percentage survives this private correction.
        _check(corrected and correction["id"] == "SEP-034-1", "UNRESOLVED_CRT_OVERLAP")
    caps = row[side]
    _caps(caps, table)
    for percent, end in zip(table["loss"], caps):
        if pair <= end:
            _check(type(percent) is int and 0 <= percent <= 100, "LOSS_RATE")
            return percent
    raise ValueError("UNRESOLVED_CRT_CELL")


def read(column, dice_a, dice_d, table, *, corrected=False) -> Result:
    """Read a zero-based column directly for a second-reading comparison."""
    _check(type(column) is int and 0 <= column < len(table["columns"])
           and type(corrected) is bool, "CLOSE_COLUMN")
    row = table["columns"][column]
    a = _loss(row, "attack", dice_a, table, corrected)
    d = _loss(row, "defend", dice_d, table, corrected)
    total_a, total_d = sum(dice_a), sum(dice_d)
    moves = [n for n, sums in enumerate(row["retreat"], 1) if total_d in sums]
    _check(len(moves) <= 1, "UNRESOLVED_RETREAT")
    # A mandated retreat suppresses an engagement, even with no losses.
    return Result(a, d, total_a in row["capt_a"], total_d in row["capt_d"],
                  not moves and total_a in row["engage"], moves[0] if moves else 0)


def resolve(diff, dice_a, dice_d, table, *, corrected=False) -> Result:
    """Roll one full assault, leaving a conditional prisoner roll to the caller."""
    _check(type(diff) is Differential and all(type(x) is int for x in astuple(diff))
           and diff == _differential(diff.raw_a, diff.raw_d, diff.size, diff.morale, table),
           "CLOSE_DIFFERENTIAL")
    return read(diff.column, dice_a, dice_d, table, corrected=corrected)


def captured(losses, die, table) -> int:
    """§15.85–86, for the uniform ratings of the line profile."""
    rates = table["prisoners"]
    _check(type(losses) is int and losses >= 0 and _positive(die) and die <= len(rates),
           "CAPTURE_ROLL")
    percent = rates[die - 1]
    _check(type(percent) is int and 0 <= percent <= 100, "CAPTURE_RATE")
    return (losses * percent + 99) // 100


def dp(removed, committed, table) -> int:
    """§15.87 uses actual TOE losses relative to the committed TOE."""
    _check(type(removed) is int and removed >= 0 and _positive(committed), "LOSS_TOTAL")
    _check(_positive(table["dp"]) and _positive(table["dp_percent"])
           and table["dp_percent"] <= 100, "LOSS_THRESHOLD")
    return table["dp"] if 100 * removed >= table["dp_percent"] * committed else 0
