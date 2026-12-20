"""AT. Cross-check movement receipts against reading B and shifted anti-armour fire."""
from fractions import Fraction
from itertools import product
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from land_terrain import _tables
from land_mixed import _read, tables
from land import defenses, minefield as mf, gunnery
from land.kernel import Session, digest, replay, require


def run():
    p = _read("p2-at/reader-a", "7beba2c27b3e926268d45eedffd34857be6339c3dba420ee1cafc58f18cc1cef")
    r, rows = _tables()
    r.update(hit=p["hit"], mine_bp=[int(v[3]) for v in rows[-2:]])
    ground = dict(at="x", mine=True, mine_owner="CW", decoy=False,
                  terrain="clear", city=False, fort=0, known=True)
    moves, fire, held = [], [], []
    for side, pool, cpa, seed in product(("CW", "AX"), ("foot", "mounted", "tank", "trucks"),
                                        (7, 11), range(12)):
        unit = dict(steps=3, cpa=cpa, limit=80, pool=pool, engineer=False)
        initial = mf.opening(ground, side, {"a":unit}, r)
        h = Session(mf, initial, seed)
        h.submit("1", 0, side, "ENTER", ["a"])
        h.submit("2", 1, side, "END", [])
        require(replay(mf, initial, seed, h.record()).state == h.state, "AT_REPLAY")
        result = h.state["moved"]["a"]
        motor = pool != "foot"
        row = rows[-1 if side == "AX" else -2]
        extra = row[1+motor]
        cost = Fraction(rows[0][1+motor]) + (cpa if extra == "+CPA" else Fraction(extra))
        bp = Fraction(rows[0][3]) + Fraction(row[3]) if motor else 0
        require(Fraction(result["cp"]) == cost and Fraction(result["bp"]) == bp
                and (result["die"] is not None) == (side == "AX" and motor), "AT_PRICE")
        moves.append([side, pool, cpa, seed, h.record()["tip"], result])
    aa = tables()["anti"]
    pairs = range(1, aa["faces"]+1)
    origin = dict(ground, at="y")
    reference = _read("p2-e/reading-B",
                      "10c5975009f9b0b55d8157164807d6f424fd0f78fa2b20405dbb3d418f11abf3")
    columns = reference["anti_by_power"]
    for level in range(p["pin_level"]+1):
        try:
            shifts = defenses.effects(dict(ground, city=True, fort=level), [origin], "AX", p)
        except ValueError as exc:
            require(level in p["unknown_close"] and str(exc) == "UNRESOLVED_AT_CLOSE", "AT_HOLD")
            held.append(level)
            continue
        for power in range(1, len(columns)):
            adjusted = max(0, power + shifts["anti"])
            for i, pair in enumerate(product(pairs, repeat=2)):
                value = gunnery.anti(aa, power*aa["divisor"], list(pair), False,
                                     shift=shifts["anti"])
                require(value == columns[adjusted][i//2], "AT_FIRE")
                fire.append([level, power, list(pair), value])
    records = [moves, fire, held]
    return dict(moves=len(moves), shifted=len(fire), disputed=len(held),
                anchor=digest(records)), records


if __name__ == "__main__":
    print(json.dumps(run()[0], sort_keys=True))
