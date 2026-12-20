"""AR. Batch keyed candidate arrivals by actual date, using synthetic ports.

The probe isolates the calendar handoff from every map, route and approval
question. It does not select historical destinations.
"""
from collections import defaultdict
from copy import deepcopy
from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from land_calendar import ledger
from land import convoys
from land.kernel import SIDES, digest, replay, require, Session
from tests_land.test_convoys import booking


def run():
    _, subjects, faces, starts = ledger()
    batches, uncertain = defaultdict(list), 0
    for k, event in starts.items():
        if event["kind"] != "arrive":
            continue
        if faces[subjects[k]["entry"]["face"]]["status"] == "POSSIBLE":
            uncertain += 1
            continue
        batches[event["at"][0]].append(event)
    records, count = [], 0
    for gt, events in sorted(batches.items()):
        prototype = booking()
        ports = prototype["ports"]
        for p in ports.values():
            p.update(space=len(events), throughput=0)
        menu = {side:{"default":[]} for side in SIDES}
        cargo, receipts, later = {}, {}, {}
        for e in events:
            side, key = e["side"], e["id"]
            menu[side]["default"].append(key)
            lot = prototype["cargo"]["u"] | dict(subject=e["subject"], due=e["at"], side=side,
                                                  route=["A" if side == "AX" else "C"])
            cargo[key] = lot
            receipts[key] = convoys.receipt(key, lot, "ARRIVED")
            if e["at"][1] != 1:
                later[str(e["at"][1])] = deepcopy(ports)
        start = convoys.opening([gt, 1], ports, prototype["rules"], cargo, menu,
                                {side:{"default":[]} for side in SIDES}, {}, receipts, later)
        h = Session(convoys, start)
        for step in range(2):
            for side in SIDES:
                h.submit(str(h.version), h.version, side, "PLAN", ["default"])
        for e in sorted(events, key=lambda e:(e["at"], e["id"])):
            key = e["id"]
            h.submit(str(h.version), h.version, e["side"], "LAND", [key, cargo[key]["route"][0]])
            require(h.state["landed"][key]["at"] == e["at"], "AR_WINDOW")
            count += 1
        require(h.state["phase"] == "DONE" and h.state["tonnage"] == 0 and
                replay(convoys, start, 0, h.record()).state == h.state, "AR_LANDING")
        records.append([gt, h.record()])
    return dict(receipts=count, turns=len(records), uncertain=uncertain, anchor=digest(records)), records


if __name__ == "__main__":
    print(json.dumps(run()[0], sort_keys=True))
