"""Read-only, private AC -> AD experiment. No source readings in public output."""
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from land import ac_bridge, remount
from land.kernel import Session, digest, replay, require


def run():
    records, stats = [], Counter()
    for key, row in sorted(ac_bridge.repairs(ROOT).items()):
        owner = row["side"]
        stats["returns"] += row["returned"]
        stats["parents"] += 1
        # New synthetic route, independent of the original board and any P3 stocks.
        for fuel in (0, row["returned"]+1):
            initial = remount.opening(row, fuel=fuel, mount_cost=2, truck_cpa=13,
                                      links=[[row["at"], "next", 4, 2]])
            h = Session(remount, initial)
            assigned = min(row["required"]-row["ready"], row["returned"])
            enough = row["ready"]+assigned == row["required"]
            can_move = enough and fuel >= assigned
            orders = []
            if assigned:
                orders.append(("ASSIGN", [assigned]))
            if enough:
                orders.append(("MOUNT", []))
            if assigned and fuel >= assigned:
                orders.append(("ISSUE", []))
            orders.append(("END_ORG", []))
            orders.append(("MOVE", ["next"]) if can_move else ("HOLD", []))
            for i, (op, args) in enumerate(orders):
                if op == "HOLD":
                    require(not any(a == "MOVE" for a, _ in h.candidates(owner)), "MOVEMENT_LEAK")
                h.submit(f"ad.{i}", i, owner, op, args)
            end = h.state
            require((end["at"] == "next") == can_move and end["mounted"] == enough
                    and end["spent"] == 2*enough + 4*can_move and end["bp"] == 2*can_move
                    and end["cohesion"] == row["cohesion"]
                    and end["fuel"] == (fuel-assigned if fuel >= assigned else fuel), "AD_REFERENCE")
            record = h.record()
            require(replay(remount, initial, 0, record).state == end, "AD_REPLAY")
            stats["moved" if can_move else "short_fuel" if enough else "short_lift"] += 1
            stats["orders"] += h.version
            records.append(dict(source=key, initial=initial, seed=0, record=record))
    return dict(stats, paths=len(records), anchor=digest(records)), records


if __name__ == "__main__":
    print(json.dumps(run()[0], sort_keys=True))
