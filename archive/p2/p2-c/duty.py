"""Private DEV-LAND-DUTY handoff for one phasing side, without resolution.

Use after movement, reactions and any change to the projecting stacks have
settled. §11 supplies the phasing-side procedure. This module neither applies
the pending §10.3 clarification nor infers an outcome for the opposing side.

The engine supplies all facts except the exact target orders in declare().
The returned unit IDs are private evidence, unsuitable for player observations.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass

import board as movement
import points


@dataclass(frozen=True, slots=True)
class Duty:
    side: str
    target: str
    projectors: tuple[str, ...]
    affected: tuple[str, ...]
    required: tuple[str, ...]
    waived: tuple[str, ...]
    forced: tuple[tuple[str, str], ...]
    blocked: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Declaration:
    side: str
    target: str
    kind: str
    units: tuple[str, ...]


def _check(condition, reason):
    if not condition:
        raise ValueError(reason)


def _keys(keys, allowed):
    _check(type(keys) is tuple and all(movement.token(k) and k in allowed for k in keys)
           and len(set(keys)) == len(keys), "DUTY_FACTS")
    return set(keys)


def _pairs(rows, reason):
    _check(type(rows) is tuple and all(type(pair) is tuple and len(pair) == 2
           and all(movement.token(key) for key in pair) for pair in rows)
           and len(set(rows)) == len(rows), reason)


def _unsupported(board, unit, target, rules, parents):
    """Limit the handoff to independent, available counters on simple ground."""
    if (unit.kind != "line" or unit.attached or unit.parent or unit.key in parents
            or unit.fighting or unit.engaged or unit.reserve or unit.building
            or unit.account.training or points.incapacitated(unit.account, rules)):
        return "UNRESOLVED_COUNTER_STATE"
    if (board.edge(unit.at, target).obstacle
            or any(t.land != "clear" or t.mine or t.rain
                   for t in (board.tiles[unit.at], board.tiles[target]))):
        return "UNRESOLVED_TERRAIN"
    return ""


def assess(board, segment, side, rules, *, pinned=(), guns=(), forced=(), eligible=()) -> tuple[Duty, ...]:
    """Group §10.31 pressure and §8.53 prior commitments by enemy hex.

    pinned and guns identify active-side §10.32 exceptions. eligible attests
    to an otherwise legal, supplied, full commitment of each named active
    counter for this fixture. No partial allocation or amount is inferred.
    forced contains (mover, target unit) pairs whose announced target did not
    leave. The caller must stop on an intervening relocation or retreat.

    Only the active side is assessed. affected, required and waived identify
    counters on that side. required models the fixture's full-commitment
    policy. The obligation itself is per target, not one order per counter.
    A block has precedence over both an apparent waiver and an order.
    This stage never validates alternative methods under §§10.33–36 or 15.9.
    """
    _check(type(side) is str and side in movement.SIDES, "DUTY_SIDE")
    _check(type(segment) is movement.Segment and type(segment.units) is tuple
           and not (segment.pending or segment.current or segment.moved or segment.stopped),
           "DUTY_MOVEMENT_OPEN")
    movement.ready(board, segment, rules)
    active = {u.key: u for u in segment.units if u.side == side}
    other = {u.key: u for u in segment.units if u.side != side}
    pinned_ids, gun_ids = _keys(pinned, active), _keys(guns, active)
    _check(pinned_ids.isdisjoint(gun_ids), "UNRESOLVED_PIN_STATUS")  # §12.44
    exempt = pinned_ids | gun_ids
    certified = _keys(eligible, active)
    _pairs(forced, "DUTY_FORCED")

    # Movement cover (§10.26) cannot negate the underlying projection here.
    sources = defaultdict(set)
    affected = defaultdict(set)
    commitments = defaultdict(list)
    accounted = set()
    for unit in active.values():
        for enemy in movement.zone(board, segment, side, unit.at, rules):
            target = other[enemy].at
            sources[target].add(enemy)
            affected[target].add(unit.key)
            accounted.add(enemy)
    for mover, enemy in forced:
        _check(mover in active and enemy in other and active[mover].combat
               and other[enemy].combat and board.adjacent(active[mover].at, other[enemy].at),
               "UNRESOLVED_PRIOR_DECLARATION")
        target = other[enemy].at
        commitments[target].append((mover, enemy))
        affected[target].add(mover)
        accounted.add(enemy)
    # The B ledger alone cannot identify the actor of an earlier announcement.
    _check(type(segment.obligations) is tuple and all(k in accounted for k in segment.obligations),
           "UNRESOLVED_PRIOR_DECLARATION")

    exempt.update(k for k, u in active.items() if not u.combat)
    uses = Counter(k for group in affected.values() for k in group - exempt)
    parents = {u.parent for u in active.values() if u.attached}
    result = []
    for target, group in sorted(affected.items()):
        required = group - exempt
        blocked = set()
        if any(k in exempt for k, _ in commitments[target]):
            blocked.add("UNRESOLVED_PRIOR_DECLARATION")
        if any(active[k].attached or active[k].parent or active[k].reserve
               or points.incapacitated(active[k].account, rules) for k in group & exempt):
            blocked.add("UNRESOLVED_WAIVER_STATUS")
        if any(not active[k].combat and not any(v.combat and v.at == active[k].at
               for v in active.values()) for k in group):
            blocked.add("UNRESOLVED_CAPTURE")
        for key in required:
            if key not in certified:
                blocked.add("UNRESOLVED_ELIGIBILITY")
            if uses[key] > 1:
                blocked.add("UNRESOLVED_MULTIPLE_TARGETS")
            reason = _unsupported(board, active[key], target, rules, parents)
            if reason:
                blocked.add(reason)
        result.append(Duty(side, target, tuple(sorted(sources[target])), tuple(sorted(group)),
                           tuple(sorted(required)), tuple(sorted(group & exempt)),
                           tuple(sorted(commitments[target])), tuple(sorted(blocked))))
    return tuple(result)


def declare(duties, side, orders) -> tuple[Declaration, ...]:
    """Validate a complete immutable engine assessment and actor target orders.

    A declaration records intent only. Never advance through unresolved
    effects on its strength. §10.32 waivers are automatic and take no order.
    """
    _check(type(side) is str and side in movement.SIDES and type(duties) is tuple,
           "DUTY_SIDE")
    _pairs(orders, "DUTY_ORDERS")
    targets = set()
    expected = set()
    result = []
    for row in duties:
        _check(type(row) is Duty and row.side == side and row.target not in targets,
               "DUTY_SCOPE")
        if row.blocked:
            raise ValueError(row.blocked[0])
        targets.add(row.target)
        if row.required:
            expected.add((row.target, "ASSAULT"))
            result.append(Declaration(side, row.target, "ASSAULT", row.required))
        else:
            _check(row.waived and not row.forced, "UNRESOLVED_WAIVER")
            result.append(Declaration(side, row.target, "WAIVED", row.waived))
    _check(set(orders) == expected, "DUTY_INCOMPLETE")
    return tuple(result)
