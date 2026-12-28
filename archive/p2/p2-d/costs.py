"""One segment of counter accounting (§6.3, §§11.21–27, §15.96).

Facts are trusted engine findings, never seat instructions. Inputs name hexes
rather than individual attackers. The caller verifies allocation, adjacency,
activity eligibility and the provenance of the final adjusted differential.
"""
from collections import defaultdict
from dataclasses import dataclass, replace
from fractions import Fraction

import board
import points


_CLOSE = ("ASSAULT", "PROBE")
_EARLY = ("BARRAGE", "HOLD_OFF")
_RATES = ("attack", "under_barrage", "probe", "defend", "defend_probe",
          "refund", "reduced", "threshold", "probe_worse_than")


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


@dataclass(frozen=True, slots=True)
class Fact:
    kind: str
    origin: str
    target: str
    differential: int | None = None

    def __post_init__(self):
        _require(type(self.kind) is str and self.kind in (*_CLOSE, *_EARLY, "ANTI")
                 and board.token(self.origin) and board.token(self.target)
                 and self.origin != self.target, "COMBAT_FACT")
        _require(self.differential is None or
                 (self.kind in _CLOSE and type(self.differential) is int), "FINAL_DIFFERENTIAL")


@dataclass(frozen=True, slots=True)
class Charge:
    unit: str
    cp: int | None


def _check_rates(r):
    _require(type(r) is dict and all(type(r.get(k)) is int for k in _RATES), "COMBAT_RATES")
    _require(0 < r["probe"] < r["attack"] and 0 < r["under_barrage"] < r["attack"]
             and 0 < r["defend_probe"] < r["defend"]
             and r["threshold"] + 1 == r["probe_worse_than"] < 0
             and r["refund"] == r["defend_probe"] and 0 < r["reduced"] == r["defend"] - r["refund"],
             "UNRESOLVED_COMBAT_RATES")


def _roster(segment):
    _require(type(segment) is board.Segment and type(segment.units) is tuple
             and all(type(u) is board.Unit for u in segment.units), "COMBAT_UNITS")
    units = {u.key: u for u in segment.units}
    _require(len(units) == len(segment.units), "DUPLICATE_COUNTER")
    by_hex = defaultdict(list)
    for u in segment.units:
        here = by_hex[u.at]
        _require(not here or here[0].side == u.side, "MIXED_HEX")
        here.append(u)
    return units, by_hex


def _value(tags, final, r):
    """Net cost, not a speculative debit followed by a cohesion refund."""
    if "attack" in tags:
        return r["attack"]
    if "under_barrage" in tags:
        # The two lesser phasing costs have no explicit combination rule.
        return None if "probe" in tags else r["under_barrage"]
    if "probe" in tags:
        return r["probe"]
    if "defend" in tags:
        return r["defend"]
    if "incoming" in tags:
        # §11.21c names a particular class, whereas the chart lists the
        # general case. Do not charge for that disputed trigger alone.
        return r["defend"] if final or "anti" in tags else None
    if final:
        kind, diff = final
        if diff is None:
            return None
        if kind == "ASSAULT":
            return r["reduced"] if diff <= r["threshold"] else r["defend"]
        if "anti" in tags:
            return None  # Independent anti engagement plus a probe.
        return 0 if diff < r["probe_worse_than"] else r["defend_probe"]
    if "anti" in tags:
        return r["defend"]
    return None


def quote(segment, active, facts, params, *, before=None) -> tuple[Charge, ...]:
    """Quote every affected counter, including those withheld.

    Use the occupancy at barrage time in before, and the post-retreat
    occupancy in segment. Both snapshots must contain the same live roster.
    A deferred amount is None. A resolved zero is included explicitly.
    """
    _check_rates(params)
    _require(type(active) is str and active in board.SIDES, "COMBAT_SIDE")
    _require(type(facts) is tuple and all(type(f) is Fact for f in facts), "COMBAT_FACTS")
    live, now = _roster(segment)
    initial, early = _roster(before) if before is not None else (live, now)
    _require(initial.keys() == live.keys() and all(
        u.side == live[k].side and (u.side != active or u.at == live[k].at)
        for k, u in initial.items()), "UNRESOLVED_COMBAT_ROSTER")

    tags = defaultdict(set)
    finals = {}
    for f in facts:
        occupants = early if f.kind in _EARLY else now
        source = occupants.get(f.origin)
        target = occupants.get(f.target)
        _require(source and target and source[0].side != target[0].side, "COMBAT_HEX")
        phasing = source[0].side == active
        _require(phasing or f.kind in ("BARRAGE", "ANTI"), "COMBAT_DIRECTION")
        if f.kind in _CLOSE:
            entry = (f.kind, f.differential)
            _require(finals.setdefault(f.target, entry) == entry, "CONFLICTING_ASSAULT")
            origin_tag, target_tag = ("probe" if f.kind == "PROBE" else "attack"), "close"
        elif f.kind == "ANTI":
            origin_tag, target_tag = ("attack", "anti") if phasing else ("reply", "attacked")
        elif not phasing:
            origin_tag, target_tag = "defend", "under_barrage"
        else:
            origin_tag = "attack"
            target_tag = "defend" if f.kind == "HOLD_OFF" else "incoming"
        for u in source:
            tags[u.key].add(origin_tag)
        for u in target:
            tags[u.key].add(target_tag)
    return tuple(Charge(key, _value(tags[key], finals.get(live[key].at), params))
                 for key in sorted(tags))


def settle(segment, active, facts, params, rules, *, before=None) -> board.Segment:
    """Apply one complete batch exactly once at the caller's segment boundary.

    Earlier movement costs remain posted. Any uncertainty aborts the batch.
    Versioning and duplicate command detection belong to the session.
    """
    charges = quote(segment, active, facts, params, before=before)
    _require(all(v.cp is not None for v in charges), "UNRESOLVED_COMBAT_COST")
    by_key = {v.unit: v.cp for v in charges}
    units = tuple(replace(u, account=points.spend(u.account, Fraction(by_key[u.key]),
                                                rules, movement=False))
                  if by_key.get(u.key) else u for u in segment.units)
    return replace(segment, units=units)
