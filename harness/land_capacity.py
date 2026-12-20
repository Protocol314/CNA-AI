"""AI. Local boundary checks against the earlier terrain and CP transcriptions."""
from itertools import product
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "harness")]
from land import column, stacking
from land.kernel import digest, require
from land_terrain import _tables


def _unit(stack, side="AX", at="x", **fields):
    return dict(side=side, at=at, stack=stack, kind="line", motor=True, combat=True,
                parent="", on_route=True, size="battalion", defense=0, cohesion=0) | fields


def run():
    rules, table = _tables()
    records = []
    for land, row in rules["terrain"].items():
        ceiling = row[3]
        for size, road, transit, forced in product(range(ceiling+3), (False, True),
                                                    (False, True), (False, True)):
            units = {"a": _unit(size, on_route=road), "b": _unit(1, on_route=False)}
            expected = ((transit and not forced) or size + 1 <= ceiling) and (
                not road or size <= table[12][4])
            try:
                stacking.check(units, "x", ceiling, rules["route_stack"], rules["company_max"],
                               transit=transit, forced=forced, city=land == "city")
                actual = True
            except ValueError as exc:
                require(str(exc).startswith("ILLEGAL_"), "AI_MISSING")
                actual = False
            require(actual == expected, "AI_CAPACITY")
            records.append([land, size, road, transit, forced, actual])
    stack_cases = len(records)
    for size, defense, assisted, edge, ally in product(
            range(rules["zoc_stack"]+3), range(rules["zoc_strength"]+3),
            (False, True), ("", "major", "sea", "cliff_up"), (False, True)):
        units = {"v": _unit(size, "CW", "y", defense=defense)}
        if assisted:
            units["w"] = _unit(1, "CW", "y", defense=1)
        if ally:
            units["u"] = _unit(1)
        s = dict(units=units, rules=rules, cells={"x": "clear", "y": "clear"},
                 edges=[["y", "x", edge, "", "normal"]])
        expected = not ally and not edge and size + assisted > rules["zoc_stack"] and (
            defense + assisted >= rules["zoc_strength"])
        require(column.zones(s, "AX", "x") == (["y"] if expected else []), "AI_CONTROL")
        records.append([size, defense, assisted, edge, ally, expected])
    return dict(stack=stack_cases, control=len(records)-stack_cases, anchor=digest(records)), records


if __name__ == "__main__":
    print(json.dumps(run()[0], sort_keys=True))
