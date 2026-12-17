"""§14 on independent synthetic counters, using a verified private table.

plan() sees the sealed joint assignment. resolve() computes all results from
that snapshot before apply() accepts either owner's losses. Hit and Fire are
engine records, never seat input. This module neither draws dice nor mutates
the board. The caller authenticates the table, roles, handoff and ownership.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass

import allocation
import board
from board import require, token


@dataclass(frozen=True, slots=True)
class Fire:
    side: str
    target: str
    phasing: bool
    raw: int
    actual: int
    pool: tuple
    redirect: int | None
    locations: tuple


@dataclass(frozen=True, slots=True)
class Hit:
    fire: Fire
    dice: tuple
    damage: int


@dataclass(frozen=True, slots=True)
class Marker:
    key: str
    at: str
    amount: int


@dataclass(frozen=True, slots=True)
class Result:
    assignments: tuple
    markers: tuple
    credits: tuple


def _rows(rows, width, code):
    require(type(rows) is tuple and all(type(r) is tuple and len(r) == width
            and token(r[0]) for r in rows), code)


def _strength(table, raw):
    # §11.33 conflicts with the rounding boundary. The zero column has an
    # explicit raw interval under §14.6. Do not extend it into the conflict.
    require(type(raw) is int and raw > 0, "ANTI_RAW")
    if raw <= table["zero_raw_max"]:
        return 0
    divisor = table["divisor"]
    require(raw * 2 > divisor, "UNRESOLVED_ANTI_ROUNDING")
    return (2 * raw + divisor) // (2 * divisor)


def lookup(table, actual, dice, phasing):
    """Ordered dice, saturated column and a phasing row shift with a floor."""
    require(type(actual) is int and actual >= 0 and type(phasing) is bool, "ANTI_STRENGTH")
    require(type(dice) is tuple and len(dice) == 2
            and all(type(d) is int and 1 <= d <= table["faces"] for d in dice), "ANTI_DICE")
    pair = dice[0] * 10 + dice[1]
    rows = table["rows"]
    matches = [i for i, (first, last, _) in enumerate(rows) if first <= pair <= last]
    require(len(matches) == 1, "UNRESOLVED_ANTI_PAIR")
    idx = max(0, matches[0] + (table["phasing_shift"] if phasing else 0))
    cells = rows[idx][2]
    value = cells[min(actual, len(cells) - 1)]
    require(type(value) is int and value >= 0, "UNRESOLVED_ANTI_CELL")
    return value


def _exposure(units, ratings, assignments, spent, side, target, phasing):
    """§§13.28,14.11–12,14.44. Only a retreat overrides withholding."""
    pool, locations = [], {}
    present = False
    for key, at, role, n in assignments:
        unit = units[key]
        if unit.side == side or key not in ratings:
            continue
        if phasing:
            if unit.at != target:
                continue
        elif at != target:
            # A non-phasing reply is against participants in this particular
            # assault. Their loss markers remain on their own origin squares.
            continue
        present = True
        if role != "WITHHOLD" or key in spent:
            pool.append((key, role, n, ratings[key]))
            locations[key] = unit.at
    return present, tuple(sorted(pool)), tuple(sorted(locations.items()))


def plan(grid, seg, traits, active, assignments, protection, table, *,
         pinned=(), spent=(), stance=()) -> tuple[Fire, ...]:
    """Produce one simultaneous exchange per side and non-phasing hex.

    protection is the engine's complete tuple of (counter, positive rating)
    entries for ordinary protected counters. Other counters carry no rating.
    An empty exposed pool does not by itself justify §14.23 reassignment.
    """
    _rows(assignments, 4, "ANTI_ASSIGNMENTS")
    _rows(protection, 2, "ANTI_PROTECTION")
    require(type(seg) is board.Segment and type(seg.units) is tuple
            and all(type(u) is board.Unit for u in seg.units), "ANTI_ROSTER")
    units = {u.key: u for u in seg.units}
    require(all(row[0] in units for row in assignments), "ANTI_COUNTER")
    for side in board.SIDES:
        orders = tuple(row for row in assignments if units[row[0]].side == side)
        allocation.assign(grid, seg, traits, side, active, stance, orders,
                          pinned=pinned, spent=spent)

    cards = {t.key: t for t in traits}
    ratings = {}
    for key, rate in protection:
        require(key in units and key not in ratings and type(rate) is int and rate > 0,
                "ANTI_PROTECTION")
        require(cards[key].kind == "line", "UNRESOLVED_PROTECTED_CLASS")
        ratings[key] = rate

    attacks = {at for k, at, role, _ in assignments
               if units[k].side == active and role != "WITHHOLD"}
    groups = defaultdict(list)
    for k, at, role, n in assignments:
        if role == "ANTI" and at in attacks:
            groups[at, units[k].side].append((k, n))
    result = []
    for target, side in sorted(groups, key=lambda p: (p[0], p[1] != active)):
        phasing = side == active
        shares = groups[target, side]
        raw = sum(cards[k].anti * n for k, n in shares)
        actual = _strength(table, raw)
        present, pool, locations = _exposure(
            units, ratings, assignments, spent, side, target, phasing)
        # -1: no option. None: printed quantity ambiguous, only an explicit
        # decline is supported. Otherwise all candidate limits coincide.
        redirect = -1
        if not present:
            limits = {v // table["return_divisor"]
                      for v in (raw, actual, sum(n for _, n in shares))}
            redirect = limits.pop() if len(limits) == 1 else None
        result.append(Fire(side, target, phasing, raw, actual, pool, redirect, locations))
    return tuple(result)


def resolve(fires, dice, table) -> tuple[Hit, ...]:
    """Consume one engine-supplied ordered pair per exposed pool, in plan order."""
    require(type(fires) is tuple and all(type(f) is Fire for f in fires)
            and len({(f.side, f.target) for f in fires}) == len(fires), "ANTI_FIRES")
    require(type(dice) is tuple and len(dice) == sum(bool(f.pool) for f in fires),
            "ANTI_DRAW_COUNT")
    pairs = iter(dice)
    hits = []
    for f in fires:
        pair = next(pairs) if f.pool else ()
        damage = lookup(table, f.actual, pair, f.phasing) if f.pool else 0
        hits.append(Hit(f, pair, damage))
    return tuple(hits)


def _choices(hits, redirects):
    options = {(h.fire.side, h.fire.target): h.fire.redirect
               for h in hits if h.fire.redirect != -1}
    _rows(redirects, 3, "ANTI_CHOICES")
    credits = []
    for side, target, n in redirects:
        require(token(target) and (side, target) in options and type(n) is int and n >= 0,
                "ANTI_CHOICE")
        cap = options.pop((side, target))
        if n:
            require(cap is not None, "UNRESOLVED_ANTI_REDIRECT")
            require(n <= cap, "ANTI_REDIRECT_LIMIT")
            credits.append((side, target, n))
    require(not options, "ANTI_DECISION_REQUIRED")
    return tuple(sorted(credits))


def apply(hits, assignments, losses, redirects) -> Result:
    """Owner choices use (key, target, role, TOE). §14.23 uses (side, hex, n).

    Credits are a separate quantity pending close resolution. They never
    create new counters or change the sealed TOE assignments. A marker is
    only an inventory of lost points, with no recovery or capture assumed.
    """
    require(type(hits) is tuple and all(type(h) is Hit for h in hits)
            and len({(h.fire.side, h.fire.target) for h in hits}) == len(hits), "ANTI_HITS")
    credits = _choices(hits, redirects)
    _rows(assignments, 4, "ANTI_ASSIGNMENTS")
    _rows(losses, 4, "ANTI_LOSSES")
    balance = {}
    for k, at, role, n in assignments:
        require(type(at) is str and type(role) is str and type(n) is int and n > 0
                and (k, at, role) not in balance, "ANTI_ASSIGNMENT")
        balance[k, at, role] = n
    claims = {}
    for k, at, role, n in losses:
        require(type(at) is str and type(role) is str and type(n) is int
                and 0 < n <= balance.get((k, at, role), 0)
                and (k, at, role) not in claims, "ANTI_LOSS")
        claims[k, at, role] = n

    markers = Counter()
    seen = set()
    for hit in hits:
        locations = dict(hit.fire.locations)
        capacity = absorbed = 0
        smallest = None
        for k, role, count, rating in hit.fire.pool:
            entry = (k, "" if role == "WITHHOLD" else hit.fire.target, role)
            require(entry not in seen and balance.get(entry) == count, "ANTI_STALE_SHARE")
            seen.add(entry)
            capacity += count * rating
            removed = claims.pop(entry, 0)
            if removed:
                smallest = rating if smallest is None else min(smallest, rating)
                balance[entry] -= removed
                markers[k, locations[k]] += removed
                absorbed += removed * rating
        # §14.43–45. Ignore excess beyond all exposed points, permit
        # indivisible overage but reject any dispensable extra removal.
        required = min(capacity, hit.damage)
        require(absorbed >= required and (smallest is None or absorbed - smallest < required),
                "ANTI_ABSORPTION")
    require(not claims, "ANTI_INELIGIBLE_LOSS")
    left = tuple((*entry, n) for entry, n in sorted(balance.items()) if n)
    placed = tuple(Marker(k, at, n) for (k, at), n in sorted(markers.items()))
    return Result(left, placed, credits)
