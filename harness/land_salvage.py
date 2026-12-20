"""Local exercise of unrepaired AC quantities under synthetic contact windows."""
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from land import ac_bridge, salvage
from land.kernel import Session, digest, replay, require


def run():
    rows, stats = [], Counter()
    for key, lots in sorted(ac_bridge.remnants(ROOT).items()):
        if not lots:
            stats["already_fixed"] += 1
            continue
        sites = sorted({r[2] for r in lots})
        graph = [[a, b, 1] for a in ["entry", "return"] for b in sites]
        own = lots[0][1]
        other = "AX" if own == "CW" else "CW"
        windows = [dict(os=i, side=side, location=at, qualified=True, protected=[],
                        reach=1, mode="CONTACT", blocked=[])
                   for i, side, at in [(1, other, "entry"), (2, own, "return")]]
        windows.append(dict(os=2, side=own, mode="SERVICE", depots=[], blocked=[], budget=3,
                            field=sites, results=[1, 1]))
        initial = salvage.opening(graph, lots, windows)
        h = Session(salvage, initial)
        for actor in (other, own):
            for i in range(len(lots)):
                h.submit(f"{h.version}", h.version, actor, "TAKE", [i, []])
        for op, args in ([["END_TOW", []]] +
                         [["REPAIR", [site, "OWN" if own == "AX" else "ALL"]] for site in sites] +
                         [["END_REPAIR", []]]):
            h.submit(f"{h.version}", h.version, own, op, args)
        end = h.state
        total = sum(r[-1] for r in lots)
        require(sum(m["qty"] for m in end["lots"]) == total-len(sites)
                and sum(c["qty"] for c in end["captures"]) == 2*total
                and all(m["owner"] == own for m in end["released"] + end["lots"]),
                "AE_INDEPENDENT")
        record = h.record()
        require(replay(salvage, initial, 0, record).state == end, "AE_REPLAY")
        stats.update(dict(broken=total, released=len(sites), remaining=total-len(sites),
                          exchanges=len(end["captures"]), orders=h.version))
        rows.append(dict(key=key, initial=initial, record=record, seed=0))
    return dict(stats, anchor=digest(rows), paths=len(rows)), rows


if __name__ == "__main__":
    print(json.dumps(run()[0], sort_keys=True))
