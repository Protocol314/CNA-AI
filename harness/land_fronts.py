"""AL. Full ordered-dice cross-product for the sealed close-assault sheet.

No OCR, tables or per-cell outcomes are written to the public tree.
"""
from collections import Counter
from dataclasses import asdict
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "harness")]
from land import encounter, theater
from land.kernel import digest, replay, require
from land_mixed import tables, _read, mixed


def _approval():
    path = ROOT / "reference_pack/.local/p1-r13/review-013/register-001.jsonl"
    raw = path.read_bytes()
    require(sha256(raw).hexdigest() ==
            "d4560b0ff1c0f3b3010047084e4294d3fd64da1095968086f1d38408fc894ce7", "AL_REGISTER")
    row, = [r for r in map(json.loads, raw.splitlines()) if r["id"] == "SEP-034-1"]
    require(row["status"] == "APPLIED_PRIVATE" and row["strict"] == "UNRESOLVED", "AL_SCOPE")


def _independent(b, over, col, x, y):
    base = col < len(b["bands"])
    i = col if base else col-len(b["bands"])
    t = b if base else over
    band, lo, hi = b["defense_gap"]
    label = t["bands"][i]
    if label == band and lo <= 10*y[0]+y[1] <= hi:
        return None
    fix = b["erratum"]

    def loss(role, dice):
        pair = 10*dice[0]+dice[1]
        valid = []
        for percent, entries in t[role].items():
            low = entries[i]
            if role == "defense_min" and label == fix["band"] and int(percent) == fix["percent"]:
                require(low == fix["from"], "AL_CORRECTION")
                low = fix["to"]
            if low and low <= pair:
                valid.append(int(percent))
        return min(valid)
    a, d = sum(x), sum(y)
    options = ("retreat_one", "retreat_two", "retreat_three")
    distance = [n for n, name in enumerate(options, 1) if format(d, "x") in t[name][i]]
    require(len(distance) <= 1, "AL_RETREAT")
    return dict(loss_a=loss("attack_min", x), loss_d=loss("defense_min", y),
                capt_a=a <= t["attacker_capture_max"][i], capt_d=d <= t["defender_capture_max"][i],
                engaged=not distance and format(a, "x") in t["engage"][i],
                retreat=distance[0] if distance else 0)


def _continuations(t):
    anchor = json.loads((ROOT / "harness/land-results/AK.json").read_bytes())["local"]["anchor"]
    path = ROOT / ("reference_pack/.local/p2-ak/run-"+anchor[:16]+"/replay.jsonl")
    prior = list(map(json.loads, path.read_bytes().splitlines()))
    require(digest(prior) == anchor, "AL_PARENT")
    f, a = t["barrage"], t["anti"]
    for row in prior:
        if row[0] != "E":
            continue
        _, seed, trace = row
        s = mixed()
        s.update(tables=t, active="AX" if seed % 2 else "CW")
        for u in s["units"].values():
            if u["gun"]:
                u["gun"] = (1+seed%f["columns"][-1][1])*f["divisor"]
            if u["anti"]:
                u["anti"] = (1+seed%len(a["rows"][0][2]))*a["divisor"]
        end = replay(encounter, s, seed, trace).state
        if end["reason"] != "UNRESOLVED_AK_EMPTY_CLOSE":
            continue
        try:
            case = theater.classify(end)["case"]
        except ValueError as exc:
            require(str(exc).startswith("UNRESOLVED"), "AL_CLASSIFY")
            case = str(exc)
        yield ["AL", seed, case]


def run():
    _approval()
    t = tables()
    table = t["close"]
    b = _read("p2-e/reading-B", "10c5975009f9b0b55d8157164807d6f424fd0f78fa2b20405dbb3d418f11abf3")
    over = _read("p2-e/overrun-B", "7d905c562134bd0487efb584ef1a8b6de865f84d38e41b249a64df21cb8ec7c1")
    require([x["hi"] for x in table["columns"]] == b["bands"]+over["bands"], "AL_BANDS")
    pairs = list(product(range(1, 1+len(table["prisoners"])), repeat=2))
    records, missing = [], set()
    gaps = 0
    for col, x, y in product(range(len(table["columns"])), pairs, pairs):
        expected = _independent(b, over, col, x, y)
        try:
            actual = asdict(encounter.clash["read"](col, x, y, table, corrected=True))
        except ValueError as exc:
            require(str(exc) == "UNRESOLVED_CRT_GAP", "AL_UNEXPECTED")
            actual = None
            gaps += 1
            missing.add((col, y))
        require(actual == expected, "AL_DIFFERENCE")
        records.append([col, list(x), list(y), actual])
    total = len(records)
    old = list(_continuations(t))
    counts = Counter(row[-1] for row in old)
    records.extend(old)
    return dict(pairs=total, matched=total-gaps, gaps=gaps, cells=len(missing),
                parent=dict(counts), anchor=digest(records)), records


if __name__ == "__main__":
    print(json.dumps(run()[0], sort_keys=True))
