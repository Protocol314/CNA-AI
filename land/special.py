"""AU. Land §§27.6-8 and 31 eligibility and expenditure quotations.

The host supplies authenticated counter types, stage history, locations,
movement costs, and sealed parameters. These checks do not draw dice, move
counters, reveal hidden records or adjudicate air/naval missions.
"""
from .kernel import integer, require


def _flags(*values):
    require(all(type(x) is bool for x in values), "AU_SPECIAL_FLAGS")


def _amount(rules, key):
    require(type(rules) is dict and integer(rules.get(key), 1), "AU_SPECIAL_RULE")
    return rules[key]


def rommel(dice, rules, *, available=True, stacked=False, entire=False, combat=False,
           lrdg=False):
    """Use one GT presence draw for each query of that same turn.

    A permanently removed or not yet deployed counter has no presence draw.
    Temporary absence expires before next turn's check. The morale adjustment
    applies after the ordinary rating cap per the clarification to §17.28.
    """
    _flags(available, stacked, entire, combat, lrdg)
    require(not entire or stacked, "AU_ESCORT_HISTORY")
    require(type(dice) is list, "AU_COMMAND_DICE")
    if not available:
        require(not dice, "AU_INACTIVE_DRAW")
        return dict(present=False, initiative=None, morale=0, cpa=0, react=False,
                    retreat_zoc=False)
    faces = _amount(rules, "faces")
    mark = _amount(rules, "absent_sum")
    require(faces >= 2 and 2 <= mark <= 2 * faces and len(dice) == 2
            and all(integer(x, 1) and x <= faces for x in dice), "AU_COMMAND_DICE")
    initiative = _amount(rules, "absent_initiative")
    morale = _amount(rules, "morale_bonus")
    cpa = _amount(rules, "cpa_bonus")
    present = sum(dice) != mark
    contact = present and not lrdg
    return dict(present=present, initiative=None if present else initiative,
                morale=morale if present and stacked and combat else 0,
                cpa=cpa if present and entire else 0, react=contact, retreat_zoc=contact)


def rommel_raid(actor, attempts, rules, *, campaign, present, colocated, remaining):
    """Charge an authorized raid. Results and any personal exceptions are external."""
    _flags(campaign, present, colocated)
    limit = _amount(rules, "campaign_limit" if campaign else "scenario_limit")
    cost = _amount(rules, "rommel_cost")
    require(actor == "LRDG" and present and colocated and integer(attempts)
            and attempts < limit and integer(remaining) and remaining >= cost,
            "ILLEGAL_AU_COMMAND_RAID")
    return dict(cost=cost, attempts=attempts + 1, eliminated=remaining == cost)


def deploy(unit, mode, distance, rules, *, coastal=False, motor=False, home=False,
           ready=False, terrain=0):
    """Return CP debit and inclusive supply duration, starting on the arrival OS.

    Distance means ship hexes for LAY and ship movement points for SAS.
    For an ordinary land leg pass its already assessed terrain charge.
    """
    _flags(coastal, motor, home, ready)
    require(unit in ("LAY", "SAS") and mode in ("land", "sea", "air")
            and integer(distance) and integer(terrain), "AU_DEPLOYMENT")
    if mode == "land":
        require(not distance, "AU_LAND_DISTANCE")
        return dict(cost=terrain, supplied=0)
    require(not motor, "ILLEGAL_AU_COMMANDO_TRANSPORT")
    supplied = _amount(rules, "supply_duration")
    if mode == "air":
        require(unit == "SAS" and not terrain and not distance, "ILLEGAL_AU_DROP")
        return dict(cost=_amount(rules, "air_cost"), supplied=supplied)
    require(coastal and distance > 0, "ILLEGAL_AU_LANDING")
    blocks, remainder = divmod(distance, _amount(rules, "sea_block"))
    if unit == "LAY":
        require(home and ready, "ILLEGAL_AU_STAGING")
        require(not remainder, "UNRESOLVED_AU_LAY_SEA_ROUNDING")
    else:
        require(not terrain, "AU_SAS_TRANSPORT_COST")
        blocks += int(bool(remainder))
    return dict(cost=blocks * _amount(rules, "sea_cost") + terrain, supplied=supplied)


def reembark(*, ship_here, coastal, forced):
    """Layforce can rejoin its waiting transport and immediately return home."""
    _flags(ship_here, coastal, forced)
    require(ship_here and coastal, "ILLEGAL_AU_REEMBARK")
    return dict(return_home=True, retreat_satisfied=forced)


def sas_raid(rules, *, facility, guarded, used_month, elapsed, segment=True):
    """Price one attempt against an Axis air facility after guards are cleared.

    elapsed counts complete intervening stages, or None before a first raid.
    """
    _flags(facility, guarded, used_month, segment)
    gap = _amount(rules, "raid_gap")
    require(facility and segment and not guarded and not used_month
            and (elapsed is None or integer(elapsed) and elapsed >= gap), "ILLEGAL_AU_SAS_RAID")
    return _amount(rules, "raid_cost")


def escort(rules, *, joined, escorted, returned, hidden):
    """Maintain continuous LRDG escort until the SAS reappears (§27.88 erratum)."""
    _flags(joined, escorted, returned, hidden)
    require(not (joined and hidden), "ILLEGAL_AU_DUPLICATE_ESCORT")
    accompanying = joined or hidden
    require(accompanying == escorted and (not returned or accompanying), "ILLEGAL_AU_ESCORT")
    secret = accompanying and not returned
    return dict(hidden=secret, cpa=_amount(rules, "escort_cpa") if secret else None)


def replenish(unit, count, rules, *, lost, available, trained, home=False, eliminated=False):
    """Quote infantry replacements trained for this specific commando counter."""
    _flags(home, eliminated)
    require(unit in ("LAY", "SAS") and integer(count, 1) and integer(lost) and count <= lost
            and integer(available) and integer(trained), "AU_REPLACEMENTS")
    if eliminated and unit == "LAY":
        raise ValueError("UNRESOLVED_AU_LAY_REBUILD")
    require(not eliminated and (unit == "SAS" or home)
            and trained >= _amount(rules, "training_period"), "ILLEGAL_AU_COMMANDO_TRAINING")
    cost = count * _amount(rules, "replacement_cost")
    require(cost <= available, "ILLEGAL_AU_REPLACEMENT_STOCK")
    return cost
