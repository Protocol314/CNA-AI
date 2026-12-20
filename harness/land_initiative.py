"""AJ. Compare the two private readers over all GTs and four presence masks."""
import json
from itertools import product
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "harness")]
from land import orders
from land.kernel import Session, digest, replay, require
from land_terrain import _tables, _read


def run():
    table, _ = _tables()
    rows = _read("B", "710f27256d3fcac79cf19258258cca11d55593f7398f1abdc2d549fc9da4b20b"
                 )["initiative"]["rows"]
    rules = {k:table[k] for k in ("bonus_limit", "collapse", "idle_gain", "vacate_gain", "static_cpa")}
    units = {side:dict(side=side, parent=None, size=1, cpa=8, transport=None,
                       cohesion=0, spent="0", training=False) for side in ("AX", "CW")}
    records, tied = [], 0
    for seed, (gt, leader, german) in enumerate(product(range(1, 112), (False, True), (False, True))):
        actual = orders.ratings(table, gt, leader=leader, german=german)
        cw, = [v for _, lo, hi, v in rows[:3] if lo <= gt <= hi]
        ax = rows[3 if leader else 4 if german else 5][-1]
        require(actual == {"CW":cw, "AX":ax}, "AJ_TABLE")
        start = orders.opening(units, rules, {}, cycles=1, preset="", ratings=actual,
                               reserve_dp=2, gt=gt)
        game = Session(orders, start, seed)
        game.submit("i", 0, "AX", "INITIATIVE", [])
        trace = game.record()
        dice = [1+d["raw"]%6 for d in trace["events"][0]["draws"] if d["accepted"]]
        margin = [ax+x-cw-y for x, y in zip(dice[::2], dice[1::2], strict=True)]
        require(not any(margin[:-1]) and margin[-1] and
                game.state["winner"] == ("AX" if margin[-1] > 0 else "CW"), "AJ_ROLL")
        tied += len(margin)-1
        require(replay(orders, start, seed, trace).state == game.state, "AJ_REPLAY")
        records.append([gt, leader, german, seed, trace])
    return dict(combinations=len(records), ties=tied, anchor=digest(records)), records


if __name__ == "__main__":
    print(json.dumps(run()[0], sort_keys=True))
