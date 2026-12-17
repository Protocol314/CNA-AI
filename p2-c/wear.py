"""Pure stop checks for one homogeneous, unloaded game-counter group.

The engine identifies stops and eligible groups, owns cumulative BP and RNG,
and records the positions of separated points. Each Plan is for one stop.
Only the group history resets at OS close. No source table lives here.
"""
from bisect import bisect_right
from dataclasses import dataclass, replace
from fractions import Fraction
from math import ceil


def _require(ok, code="UNRESOLVED_WEAR_TABLE"):
    if not ok:
        raise ValueError(code)


@dataclass(frozen=True, slots=True)
class Stock:
    key: str
    kind: str
    bar: int
    ready: int
    checked: int = -1

    def __post_init__(self):
        _require(type(self.key) is str and self.key.strip()
                 and type(self.kind) is str and type(self.bar) is int
                 and type(self.ready) is int and self.ready >= 0
                 and type(self.checked) is int and (self.checked == -1 or self.checked > 0),
                 "WEAR_STOCK")


@dataclass(frozen=True, slots=True)
class Plan:
    stock: Stock
    bp: Fraction
    weather: str
    raw: int
    column: int
    dice_count: int


@dataclass(frozen=True, slots=True)
class Result:
    stock: Stock
    broken: int
    percent: int


def _pair(value):
    return (type(value) is list and len(value) == 2
            and all(type(n) is int for n in value) and value[0] <= value[1])


def _validate_rows(rows, width, faces):
    # Intervals are over ordered pairs. Integers between the final face of
    # one tens digit and the first of the next are never legal outcomes.
    codes = [10*a+b for a in range(1, faces+1) for b in range(1, faces+1)]
    _require(type(rows) is list and rows)
    cursor = [0] * width
    previous = -1
    for row in rows:
        _require(type(row) is list and len(row) == 2)
        percent, cells = row
        _require(type(percent) is int and previous < percent <= 100
                 and type(cells) is list and len(cells) == width)
        previous = percent
        for i, span in enumerate(cells):
            if span is None:
                continue
            _require(_pair(span) and cursor[i] < len(codes)
                     and span[0] == codes[cursor[i]] and span[1] in codes)
            cursor[i] = codes.index(span[1]) + 1
    _require(all(pos == len(codes) for pos in cursor)
             and rows[0][0] == 0 and rows[0][1][0] == [codes[0], codes[-1]])


def _validate(rules):
    _require(type(rules) is dict and {
        "lower", "faces", "rows", "bar", "bar_range", "hot", "single_ignore", "alternate"
    } <= rules.keys())
    lower, faces, bar = rules["lower"], rules["faces"], rules["bar"]
    _require(type(lower) is list and len(lower) > 1 and lower[0] == 0
             and all(type(v) is int for v in lower) and sorted(set(lower)) == lower)
    _require(type(faces) is int and 1 < faces < 10)
    _require(type(bar) is dict and set(bar) == {"truck", "recon"}
             and all(type(v) is int and v <= 0 for v in bar.values())
             and _pair(rules["bar_range"]) and type(rules["hot"]) is int and rules["hot"] > 0)
    _validate_rows(rules["rows"], len(lower), faces)
    rates = {row[0] for row in rules["rows"]}
    alternate = rules["alternate"]
    _require(type(alternate) is dict and type(alternate.get("ratio")) is str
             and type(alternate.get("percent")) is int and alternate["percent"] in rates
             and type(rules["single_ignore"]) is int and rules["single_ignore"] in rates)
    try:
        ratio = Fraction(alternate["ratio"])
    except (ValueError, ZeroDivisionError) as exc:
        raise ValueError("UNRESOLVED_WEAR_TABLE") from exc
    _require(0 < ratio < 1 and str(ratio) == alternate["ratio"])


def plan(stock: Stock, bp: Fraction, rules: dict, *, weather: str = "normal") -> Plan:
    """§21.24–33. Determine the draw count before any random stream is consumed."""
    _validate(rules)
    _require(type(stock) is Stock and stock.ready > 0, "WEAR_UNAVAILABLE")
    _require(type(bp) is Fraction and bp >= 0, "WEAR_BP")
    _require(type(weather) is str and weather in ("normal", "hot"), "UNRESOLVED_WEAR_WEATHER")
    if stock.kind == "rated":
        low, high = rules["bar_range"]
        _require(low <= stock.bar <= high, "WEAR_BAR")
    else:
        _require(stock.kind in rules["bar"], "UNRESOLVED_WEAR_KIND")
        _require(rules["bar"][stock.kind] == stock.bar, "WEAR_BAR")
    lower = rules["lower"]
    raw = bisect_right(lower, ceil(bp)) - 1
    _require(raw >= stock.checked, "WEAR_BP_REGRESSION")
    shift = stock.bar + (rules["hot"] if weather == "hot" else 0)
    column = min(len(lower)-1, max(0, raw + shift)) if raw else 0
    count = 2 if column and raw > stock.checked else 0
    return Plan(stock, bp, weather, raw, column, count)


def resolve(p: Plan, dice: tuple[int, ...], rules: dict) -> Result:
    """§21.34–35. Return the remaining group and this stop's separated points."""
    _require(type(p) is Plan and all(type(v) is int for v in (p.raw, p.column, p.dice_count))
             and p == plan(p.stock, p.bp, rules, weather=p.weather), "WEAR_PLAN")
    _require(type(dice) is tuple and len(dice) == p.dice_count
             and all(type(d) is int and 1 <= d <= rules["faces"] for d in dice), "WEAR_DICE")
    group = replace(p.stock, checked=p.raw) if p.raw else p.stock
    if not dice:
        return Result(group, 0, 0)
    code = 10*dice[0] + dice[1]
    percent = next(rate for rate, cells in rules["rows"]
                   if (span := cells[p.column]) and span[0] <= code <= span[1])
    if group.ready == 1 and percent == rules["single_ignore"]:
        return Result(group, 0, percent)
    broken = ceil(Fraction(group.ready * percent, 100))
    alternate = rules["alternate"]
    if percent == alternate["percent"]:
        _require(broken == ceil(group.ready * Fraction(alternate["ratio"])),
                 "UNRESOLVED_WEAR_ROUNDING")
    return Result(replace(group, ready=group.ready-broken), broken, percent)


def reset(stock: Stock) -> Stock:
    """§21.25. The caller closes both sides together at the OS boundary."""
    _require(type(stock) is Stock, "WEAR_STOCK")
    return replace(stock, checked=-1)
