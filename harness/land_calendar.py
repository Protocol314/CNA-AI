"""AQ. Project real keys and dates into isolated, synthetic deadline forks.

No schedule approval changes. Neither geography nor the success of actual
withdrawals is inferred from this probe.
"""
from collections import Counter
from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from land_catalog import index, rows
from land import calendar, schedule
from land.kernel import Session, replay, require, digest


def ledger():
    subjects, faces, oa = index("subjects"), index("faces"), index("oa")
    ordered = schedule.link(rows("events"), subjects, index("contexts"), index("mentions"))
    starts = {}
    for event in ordered:
        key = event["subject"]
        row = subjects[key]
        if row["scope"] != "ROW_REFERENCE" or event["kind"] not in ("arrive", "initial"):
            continue
        entry = row["entry"]
        require(key not in starts and entry["start"] == event["id"] and entry["at"] == event["at"]
                and faces[entry["face"]]["subject"] == oa[entry["oa"]]["subject"] == key
                and entry["side"] == event["side"] and not entry["applied"], "AQ_START")
        starts[key] = event
    return ordered, subjects, faces, starts


def _probe(initial, due, back, success):
    uid = initial["subject"]
    require(initial["at"] < due["at"] < back["at"] and due["subject"] == back["subject"] == uid
            and not due["exclusions"] and not back["exclusions"], "AQ_INTERVAL")
    # Only a test projection of the subject's own lifecycle. No group effects.
    unit = dict(status="reserve", at="", kind="infantry", side=initial["side"],
                maximum=7, steps=7, weight=1)
    common = dict(side=unit["side"], subject=uid, approved=True, exclusions=[], inherit_members=False)
    events = [common | {k:e[k] for k in ("kind", "at", "id")} for e in (initial, due, back)]
    events[0].update(sites=["city", "late"])
    events[1].update(substitutes=[])
    events[2].update(previous=due["id"], sites=["city"])
    start = calendar.opening({uid:unit}, events, {"city":2, "late":2}, ["city"], [3, 5])
    h = Session(calendar, start)
    h.submit("a", 0, unit["side"], "ENTER", ["city" if success else "late"])
    for tick in (1, 2):
        [order] = h.candidates(unit["side"])
        h.submit(str(tick), tick, unit["side"], *order)
    require(h.state["units"][uid]["status"] == ("live" if success else "lost")
            and h.state["phase"] == "DONE" and replay(calendar, start, 0, h.record()).state == h.state,
            "AQ_REPLAY")
    return [uid, success, events, h.record()]


def run():
    events, subjects, faces, starts = ledger()
    by_id = {e["id"]:e for e in events}
    counts = Counter(e["kind"] for e in events)
    records, direct = [], 0
    for e in events:
        records.append([e["id"], e["subject"], e["kind"], e["side"], e["at"], digest(e)])
        if e["kind"] != "return" or e["subject"] not in starts or e["review"] != "DIRECT":
            continue
        earlier, = e["predecessors"]
        subject = subjects[e["subject"]]
        require(faces[subject["entry"]["face"]]["status"] != "POSSIBLE", "AQ_IDENTITY")
        for success in (False, True):
            records.append(_probe(starts[e["subject"]], by_id[earlier], e, success))
        direct += 1
    observed = index("findings", 13)["H02"]["observed"]
    require(len(starts) == observed["indexed_starts"] and
            len(events) == observed["events"] and counts["return"] == observed["conditional_returns"],
            "AQ_PRIOR_TOTAL")
    return dict(counts=dict(counts), keyed=len(starts), subjects=len(subjects),
                uncertain=sum(faces[subjects[k]["entry"]["face"]]["status"] == "POSSIBLE"
                              for k in starts), conditional=direct, replays=2*direct,
                other_returns=counts["return"]-direct, anchor=digest(records)), records


if __name__ == "__main__":
    print(json.dumps(run()[0], sort_keys=True))
