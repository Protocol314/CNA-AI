"""Pure, single-unit operations-stage accounting. No printed table defaults.

The caller establishes action eligibility, the effective CPA and exact cost.
Both sides' portions of an operations stage share the same account. A caller
must preserve individual accounts when querying a formation's representative.
"""

from dataclasses import dataclass, replace
from fractions import Fraction
from typing import Iterable


@dataclass(frozen=True, slots=True)
class Account:
    cpa: int
    cohesion: int = 0
    spent: Fraction = Fraction()
    training: bool = False

    def __post_init__(self):
        if type(self.cpa) is not int or self.cpa < 0:
            raise ValueError("INVALID_CPA")
        if type(self.cohesion) is not int:
            raise ValueError("INVALID_COHESION")
        if type(self.spent) is not Fraction or self.spent < 0:
            raise ValueError("INVALID_SPENT")
        if type(self.training) is not bool:
            raise ValueError("INVALID_TRAINING")


def _validate(account: Account, rules: dict) -> None:
    if type(account) is not Account:
        raise ValueError("INVALID_ACCOUNT")
    if type(rules) is not dict:
        raise ValueError("INVALID_RULES")
    for key in ("bonus_limit", "collapse", "idle_gain", "vacate_gain", "static_cpa"):
        value = rules.get(key)
        if type(value) is not int or (value >= 0 if key == "collapse" else value <= 0):
            raise ValueError(f"INVALID_RULE_{key}")
    if account.cohesion > rules["bonus_limit"]:
        raise ValueError("COHESION_ABOVE_LIMIT")


def allowance(account: Account, rules: dict, *, movement: bool = True,
              transport_cpa: int | None = None) -> int:
    """Return the applicable ceiling. Transport eligibility is a caller precondition."""
    _validate(account, rules)
    if type(movement) is not bool:
        raise ValueError("INVALID_MOVEMENT")
    if transport_cpa is not None:
        if type(transport_cpa) is not int or transport_cpa <= 0:
            raise ValueError("INVALID_TRANSPORT_CPA")
        return transport_cpa
    if account.cpa == 0 and not movement:
        return rules["static_cpa"]
    return account.cpa


def formation_allowance(members: Iterable[Account], rules: dict, *, movement: bool = True) -> int:
    """Members should already reflect any authorized transport assignments."""
    limit = min((allowance(a, rules, movement=movement) for a in members), default=None)
    if limit is None:
        raise ValueError("UNRESOLVED_EMPTY_FORMATION")
    return limit


def incapacitated(account: Account, rules: dict) -> bool:
    _validate(account, rules)
    return account.cohesion <= rules["collapse"]


def surrender(account: Account, rules: dict, *, enemy_entered_adjacent: bool) -> bool:
    """Only the §6.26 event. Existing adjacency alone does not trigger it."""
    if type(enemy_entered_adjacent) is not bool:
        raise ValueError("INVALID_ADJACENCY_EVENT")
    return incapacitated(account, rules) and enemy_entered_adjacent


def validate_activity(account: Account, rules: dict, kind: str) -> None:
    """Check §6 restrictions only. Consumption remains possible after collapse."""
    if kind not in ("MOVE", "ATTACK", "DEFEND", "CONSUME"):
        raise ValueError("UNRESOLVED_ACTIVITY")
    if incapacitated(account, rules) and kind != "CONSUME":
        raise ValueError("INCAPACITATED")
    if kind == "MOVE" and account.cpa == 0:
        raise ValueError("NO_MOVEMENT_ALLOWANCE")


def spend(account: Account, cost: Fraction, rules: dict, *, movement: bool = True) -> Account:
    """Post one exact cost. Validate attack/defense eligibility before nonmovement costs."""
    if type(cost) is not Fraction or cost < 0:
        raise ValueError("INVALID_COST")
    limit = allowance(account, rules, movement=movement)
    if movement:
        validate_activity(account, rules, "MOVE")
    total = account.spent + cost
    before = max(Fraction(), account.spent - limit)
    after = max(Fraction(), total - limit)
    if before.denominator != 1 or after.denominator != 1:
        raise ValueError("UNRESOLVED_FRACTIONAL_DP")
    penalty = (after - before).numerator
    return replace(account, spent=total, cohesion=account.cohesion - penalty)


def recover(account: Account, rules: dict, *, vacated: bool = False) -> Account:
    """Apply one confirmed direct-vacancy event or the single stage-end idle check.

    The caller distinguishes direct vacancy from reaction and pre-assault retreat.
    Training covers both instructor and trainee. Other profile-specific exclusions
    must be resolved upstream. Use close() alone for ordinary stage completion.
    """
    _validate(account, rules)
    if type(vacated) is not bool:
        raise ValueError("INVALID_VACANCY_EVENT")
    if vacated:
        updated = min(rules["bonus_limit"], account.cohesion + rules["vacate_gain"])
    elif account.spent == 0 and not account.training and account.cohesion < 0:
        updated = min(0, account.cohesion + rules["idle_gain"])
    else:
        return account
    return replace(account, cohesion=updated)


def close(account: Account, rules: dict) -> Account:
    """Finish one stage, retaining training and cohesion but no unused balance."""
    return replace(recover(account, rules), spent=Fraction())


def aggregate(members: Iterable[tuple[int, Account | int]]) -> int:
    """Compute a representative from (stacking points, account or child result).

    Resolve subformations bottom-up. Only maximal sizes participate in this
    level's unweighted mean. An exact half lacks a confirmed tie rule.
    """
    largest = None
    total = count = 0
    for size, member in members:
        level = member.cohesion if type(member) is Account else member
        if type(size) is not int or size < 0 or type(level) is not int:
            raise ValueError("INVALID_FORMATION_MEMBER")
        if largest is None or size > largest:
            largest, total, count = size, level, 1
        elif size == largest:
            total += level
            count += 1
    if not count:
        raise ValueError("UNRESOLVED_EMPTY_FORMATION")
    floor, remainder = divmod(total, count)
    if remainder * 2 == count:
        raise ValueError("UNRESOLVED_COHESION_ROUNDING")
    return floor + int(remainder * 2 > count)
