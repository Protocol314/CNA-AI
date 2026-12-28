"""P2-AA secondary combat calculation. Separate paid and non-rating sets."""
from fractions import Fraction
from math import ceil,floor

import audit_e
import check_battle_n
import check_battle_r as prior
import check_battle_s
import check_battle_y
from custody import check


def roll(p, seed, index, units, target, retired=(), *, prepaid=None, paths=None):
    check(type(seed) is type(index) is int and 0 <= seed < 2**63 and 0 <= index <= 2**64 - 6*256,
          "AA_BATTLE_STREAM")
    try:
        groups = check_battle_y._groups(units, target, p.dp.movement)
        defenders = groups["CW"]
        check(type(retired) in (list, tuple) and all(k in defenders for k in retired)
              and len(set(retired)) == len(retired), "AA_ARRIVALS")
        committed = [k for k in defenders if k not in retired]
        check(committed, "UNRESOLVED_ZERO_DEFENSE")
        check(prepaid.keys()<=set(defenders),"AA_BILLS")
        bill = check_battle_y._bill(p,units,groups,prepaid.keys(),prepaid)
        table = p.second["result"]
        rng = audit_e.Audit(dict(seed=seed, initial=dict(index=index)), table)
        rng.rolls = []
        mods = {side: check_battle_n._modifier(p.second, min(8, bill["levels"][side]),
                                              rng.draw("MORALE_" + side), defending=side == "CW")
                for side in groups}
        surrender = [side for side in groups if mods[side] is None]
        strength = {side: sum(units[k]["toe"] for k in keys) for side, keys in groups.items()}
        due, captured, penalty = (dict.fromkeys(groups, 0) for _ in range(3))
        diff = result = restriction = None
        dice = {}
        if surrender:
            check(paths is None, "AA_NO_ROUTE")
            if len(surrender) == 1:
                loser, = surrender
                due[loser] = captured[loser] = strength[loser]
        else:
            contest = prior._contest(units, groups | dict(CW=committed))
            diff = audit_e._calc(table, contest, mods["AX"] - mods["CW"])
            costs = p.second["combat"]["costs"]
            if diff["final"] <= costs["threshold"]:
                refund = costs["defend"] - costs["reduced"]
                for k in defenders:
                    bill["refunds"][k] = min(refund, bill["charges"][k])
            result = audit_e.result(table, diff["column"], rng.draw("CLOSE_AX"), rng.draw("CLOSE_CW"))
            check(result is not None, "UNRESOLVED_CRT_GAP")
            due["AX"] = ceil(Fraction(diff["raw_a"] * result["loss_a"], 100))
            rounding = ceil if diff["column"] >= len(table["bands"]) else floor
            due["CW"], restriction = check_battle_s._defender_losses(
                units, defenders, result, table, rounding, paths)
            if paths is not None:
                bill["paths"] = {k: paths[k].copy() for k in defenders}
            for side, tag in (("AX", "a"), ("CW", "d")):
                if result["capt_" + tag]:
                    dice[side] = rng.draw("CAPTURE_" + side, 1)[0]
                    pct = table["prisoners"][dice[side] - 1]
                    captured[side] = ceil(Fraction(due[side] * pct, 100))
                if 100 * due[side] >= table["rates"]["dp_pct"] * diff["raw_" + tag]:
                    penalty[side] = table["rates"]["dp"]
        menu = {side: prior._allocations(units, keys, due[side], captured[side])
                for side, keys in groups.items()}
        if restriction is not None:
            menu["CW"] = list(filter(restriction, menu["CW"]))
            check(menu["CW"], "UNRESOLVED_ALLOCATION_EMPTY")
        bill.update(index_start=index, index_end=rng.s["index"], rolls=rng.rolls, mods=mods,
                    surrender=surrender, differential=diff, result=result, dice=dice, due=due,
                    captured=captured, penalty=penalty, pool=strength["CW"], retired=sorted(retired))
        return bill, menu
    except (KeyError, IndexError, TypeError, AttributeError, ArithmeticError) as exc:
        raise ValueError("AA_BATTLE_SCHEMA") from exc
