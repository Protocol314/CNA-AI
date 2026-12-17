"""Private, pure combat declarations on the flat P2-D counter fixtures.

The engine supplies the current roster, checks activity against its accounts
and commits both plans before revealing anything. All identifiers below are
internal. A seat's target aliases are mapped to counters by the calling engine.
No declaration here resolves a battle, settles an obligation or publishes a
probe. In particular §15.22 and §§5.2,15.94 disagree on disclosure timing.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import combinations

import board
from board import require, token


@dataclass(frozen=True, slots=True)
class Trait:
    """Current immutable counter facts. TOE is the surviving indivisible pool."""
    key: str
    toe: int
    kind: str = "line"
    barrage: int = 0
    anti: int = 0
    assault: int = 1
    defense: int = 1
    ammo: bool = True
    italian: bool = False

    def __post_init__(self):
        require(token(self.key) and type(self.kind) is str and self.kind in ("line", "gun", "armor")
                and type(self.toe) is int and self.toe > 0
                and all(type(n) is int and n >= 0 for n in
                        (self.barrage, self.anti, self.assault, self.defense))
                and type(self.ammo) is bool and type(self.italian) is bool, "COMBAT_TRAIT")
        require(not self.barrage or self.kind == "gun", "UNRESOLVED_BARRAGE_CLASS")


def _index(traits):
    require(type(traits) is tuple and all(type(t) is Trait for t in traits), "COMBAT_TRAITS")
    cards = {t.key: t for t in traits}
    require(len(cards) == len(traits), "DUPLICATE_TRAIT")
    return cards


def _context(grid, seg, traits, side):
    require(type(side) is str and side in board.SIDES, "COMBAT_SIDE")
    require(type(grid) is board.Board and type(seg) is board.Segment and type(seg.units) is tuple
            and not (seg.pending or seg.current or seg.stopped or seg.moved)
            and all(type(u) is board.Unit for u in seg.units), "COMBAT_SEGMENT")
    cards = _index(traits)
    units = {u.key: u for u in seg.units}
    require(units and len(units) == len(seg.units) and cards.keys() == units.keys(), "COMBAT_ROSTER")
    occupied = {}
    for u in seg.units:
        require(u.at in grid.tiles and occupied.setdefault(u.at, u.side) == u.side, "COMBAT_HEX")
        require(u.combat and u.kind == "line" and u.stack > 0
                and not (u.attached or u.parent or u.assigned or u.fighting
                         or u.engaged or u.reserve or u.building or u.account.training),
                "UNRESOLVED_COUNTER_STATE")
    return units, cards


def _rows(rows, width, code):
    require(type(rows) is tuple and all(type(row) is tuple and len(row) == width
            and token(row[0]) for row in rows), code)


def _adjacent(grid, units, u):
    return any(v.side != u.side and grid.adjacent(u.at, v.at) for v in units.values())


def _position_keys(grid, units, cards):
    result = set()
    for k, t in cards.items():
        if t.kind != "line" and _adjacent(grid, units, units[k]):
            # §5.2 names armor. §11 and §12.1 only specify the gun procedure.
            require(t.kind == "gun", "UNRESOLVED_ARMOR_POSITION")
            result.add(k)
    return result


def _postures(cards, rows):
    _rows(rows, 2, "POSITION_ROWS")
    result = {}
    for k, value in rows:
        require(k in cards and cards[k].kind == "gun" and k not in result
                and type(value) is str and value in ("FRONT", "BACK"), "POSITION")
        result[k] = value
    return result


def positions(grid, seg, traits, side, orders) -> tuple:
    """§11, §12.11–12. One choice for each adjacent gun counter, for the segment."""
    units, cards = _context(grid, seg, traits, side)
    expected = {k for k in _position_keys(grid, units, cards) if units[k].side == side}
    chosen = _postures({k:t for k,t in cards.items() if units[k].side==side}, orders)
    require(expected == chosen.keys(), "POSITION_COVERAGE")
    return tuple(sorted(chosen.items()))


def barrage(grid, seg, traits, side, stance, orders) -> tuple:
    """§§12.13–16, 12.2, 12.31–32. A row is (counter, target counter, TOE).

    Rows sharing a target comprise a single combined barrage in this profile.
    Independent barrages on the same target from distinct hexes require a
    grouping decision outside this format. No result or cost is applied here.
    """
    units, cards = _context(grid, seg, traits, side)
    postures = _postures(cards, stance)
    require(_position_keys(grid, units, cards) == postures.keys(), "POSITION_COVERAGE")
    _rows(orders, 3, "BARRAGE_ROWS")
    assigned = Counter()
    grouped = defaultdict(set)
    for k, target, amount in orders:
        require(k in units and units[k].side == side and k in postures
                and cards[k].barrage and cards[k].ammo, "BARRAGE_SOURCE")
        require(token(target) and target in units and units[target].side != side
                and grid.adjacent(units[k].at, units[target].at), "BARRAGE_TARGET")
        require(type(amount) is int and amount > 0 and k not in grouped[target], "BARRAGE_SHARE")
        require(not assigned[k] or postures[k] == "FRONT", "BARRAGE_SPLIT")
        assigned[k] += amount
        require(assigned[k] <= cards[k].toe, "BARRAGE_TOE")
        grouped[target].add(k)
    for group in grouped.values():
        if len(group) > 1:
            require(all(postures[k] == "FRONT" for k in group), "BARRAGE_COMBINE")
            if any(cards[k].italian for k in group):
                require(len({units[k].at for k in group}) == 1, "BARRAGE_ORIGIN")
    return tuple(sorted(orders))


def _keys(keys, units):
    require(type(keys) is tuple and all(token(k) and k in units for k in keys)
            and len(set(keys)) == len(keys), "COMBAT_STATUS")
    return set(keys)


def _shares(cards, orders):
    _rows(orders, 4, "ASSIGN_ROWS")
    used = Counter()
    seen = set()
    for k, target, role, amount in orders:
        require(k in cards and type(role) is str and role in ("ANTI", "CLOSE", "WITHHOLD")
                and type(target) is str and (target == "" if role == "WITHHOLD" else token(target))
                and type(amount) is int and amount > 0, "ASSIGN_SHARE")
        require((k, target, role) not in seen, "DUPLICATE_SHARE")
        seen.add((k, target, role))
        used[k] += amount
    require(all(n == cards[k].toe for k, n in used.items()), "ASSIGN_TOE")
    return used.keys()


def _ordinary(grid, origin, target):
    require(not grid.edge(origin, target).obstacle and all(
            tile.land == "clear" and not (tile.rain or tile.mine)
            for tile in (grid.tiles[origin], grid.tiles[target])), "UNRESOLVED_COMBAT_TERRAIN")


def assign(grid, seg, traits, side, active, stance, orders, *, pinned=(), spent=()) -> tuple:
    """§§11, 12.18, 13.28, 14.12–13, 14.26 and 15.1–2.

    Rows are (counter, hex, role, TOE). Defenders use their own hex for both
    roles. Coverage of actual attacks and possible §14.23 reallocation must
    wait for both sealed orders. WITHHOLD records all remaining points with
    an empty target, including those unavailable to participate. It grants no
    exemption from losses. spent identifies prior §13 retreats.
    """
    units, cards = _context(grid, seg, traits, side)
    require(type(active) is str and active in board.SIDES, "ACTIVE_SIDE")
    postures = _postures(cards, stance)
    pins, retreats = _keys(pinned, units), _keys(spent, units)
    require(not pins.intersection(retreats) and all(cards[k].kind != "gun" for k in pins)
            and all(units[k].side != active for k in retreats), "UNRESOLVED_COUNTER_STATUS")
    # A retreat may remove adjacency. The sealed positions are never reselected.
    current = _position_keys(grid, units, cards)
    if retreats:
        require(current - retreats <= postures.keys(), "UNRESOLVED_POSITION_AFTER_RETREAT")
    else:
        require(current == postures.keys(), "POSITION_COVERAGE")
    own = {k for k, u in units.items() if u.side == side}
    require(_shares({k:cards[k] for k in own}, orders) == own, "ASSIGN_COVERAGE")
    close = defaultdict(list)
    for k, target, role, _ in orders:
        if role == "WITHHOLD":
            continue
        t, u = cards[k], units[k]
        require(k not in pins and k not in retreats and postures.get(k) != "BACK"
                and t.ammo, "ASSIGN_UNAVAILABLE")
        require(role != "ANTI" or t.anti > 0, "ASSIGN_RATING")
        require(role != "CLOSE" or (t.assault if side == active else t.defense) > 0,
                "UNRESOLVED_CLOSE_RATING")
        if side != active:
            require(target == u.at and _adjacent(grid, units, u), "DEFENSE_HEX")
            continue
        require(any(v.at == target and v.side != side for v in units.values()), "ASSIGN_TARGET")
        _ordinary(grid, u.at, target)
        if role == "CLOSE":
            close[k].append(target)
    for targets in close.values():
        require(all(grid.adjacent(a, b) for a, b in combinations(targets, 2)), "CLOSE_FAN")
    return tuple(sorted(orders))


def probe(traits, orders) -> tuple:
    """Private §15.25/91 classification for validated phasing orders only.

    Each target counts its participating counters. For each such counter,
    count its CLOSE shares across all targets. A decision under §10.31 still
    needs the basic differential, and disclosure remains a separate gate.
    """
    cards = _index(traits)
    _shares(cards, orders)
    total = Counter()
    participants = defaultdict(set)
    for k, target, role, amount in orders:
        if role == "CLOSE":
            total[k] += amount
            participants[target].add(k)
    result = []
    for target, group in sorted(participants.items()):
        committed = sum(total[k] for k in group)
        available = sum(cards[k].toe for k in group)
        result.append((target, "PROBE" if 2 * committed < available else "ASSAULT"))
    return tuple(result)
