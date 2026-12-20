"""AV. Paired charts, calendar disagreement, fleet duty, and uncoupled port probes."""
from itertools import product, permutations
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from land_mixed import _read
from land import fleet, portage, weather
from land.kernel import Session, digest, replay, require


def settings():
    pin = "15ba70cc86a8a1a399118393c28eb57eb105011b8960e8080046630110234694"
    a, b = [_read("p2-av/reader-" + k, pin) for k in ("a", "b")]
    d = _read("p2-av/calendar-r", "d8df51a4e0b080d2618f2350b6e2b459b5dbdf9c47686746f4fc1dfdfd32d6dc")
    return dict(a, faces=len(a["zones"])), b, d


def _transfer(values, i, j, load):
    ports = {}
    for key, idx in (("p", i), ("q", j)):
        level, incoming, outgoing, tons = values[idx]
        ports[key] = dict(side="CW", open=True, level=level, max_level=level,
                          incoming=incoming, outgoing=outgoing, throughput=tons, shipped=0,
                          remaining=100, space=50)
    unit = dict(at="p", start="p", cpa=12, spent=0, stack=1, load=load, side="CW")
    s = portage.opening(units={"u":unit}, ports=ports, plans={"m":["p","q",["u"]]})
    h = Session(portage, s)
    legal = ["TRANSFER", ["m"]] in h.candidates("CW")
    require(legal == (load <= min(values[i][2] or 0, values[j][1] or 0)), "AV_PORT")
    if legal:
        h.submit("1", 0, "CW", "TRANSFER", ["m"])
        require(replay(portage, s, 0, h.record()).state == h.state, "AV_PORT_REPLAY")
    return [i, j, load, legal, h.record()["tip"]]


def _fleet(rules):
    ship = dict(gun=5, maximum=5, aa=7, heavy=True)
    sea = {"bay":dict(coastal=True, distance=9, adjacent=["rear"])}
    stages = 1 + max(rules["barrage_wait"], rules["recovery"], rules["repair_period"])
    hits = [dict(stage=1, at="bay", ship="h", kind="air", damage=1)]
    s = fleet.opening({"h":ship}, sea, rules, hits=hits, stages=stages)
    h = Session(fleet, s)
    for n in range(stages):
        h.submit(f"a{n}", h.version, "CW", "ASSIGN", ["h","HOME" if n else "bay"])
        if n == 0:
            h.submit("b", h.version, "CW", "BARRAGE", ["h","rear"])
        h.submit(f"e{n}", h.version, "CW", "END_FLEET", [])
    require(replay(fleet, s, 0, h.record()).state == h.state and
            h.state["ships"]["h"]["gun"] == ship["maximum"], "AV_DUTY")
    return h.record()


def run():
    rules, b, d = settings()
    dates, pairs, transfers = [], [], []
    for gt in range(1, 112):
        try:
            verdict = weather.reconcile(rules, d["calendar"], gt)
        except ValueError as exc:
            verdict = str(exc)
            require(verdict in ("UNRESOLVED_AV_CONFLICT", "UNRESOLVED_AV_DATE"), "AV_DATE")
        dates.append([gt, verdict])
    faces = range(1, rules["faces"] + 1)
    for name, row in b["weather"].items():
        for x,y in product(faces, repeat=2):
            expected, = [k for k,(lo,hi) in row.items() if lo <= x*10+y <= hi]
            kind = weather.read(rules, name, [x,y])
            require(expected == kind, "AV_READER")
            for zones in b["zones"] if kind in ("rain", "sand") else [weather.SECTIONS]:
                cells = [dict(section=v, kind="land") for v in weather.SECTIONS]
                actual = [weather.localize(kind, zones, c) for c in cells]
                require(actual == [kind if c["section"] in zones else "normal" for c in cells],
                        "AV_SECTION")
                pairs.append([name, x, y, kind, zones, actual])
    ports = d["ports"]
    for i, j in permutations(range(len(ports)), 2):
        maximum = min(ports[i][2] or 0, ports[j][1] or 0)
        for load in sorted({1, max(1, maximum), maximum+1}):
            transfers.append(_transfer(ports, i, j, load))
    duty = _fleet(d["fleet"])
    records = [dates, pairs, transfers, duty]
    return dict(pairs=len(b["weather"])*len(faces)**2, regional=len(pairs),
                conflicting=sum(tag.endswith("CONFLICT") for _,tag in dates),
                missing=sum(tag.endswith("DATE") for _,tag in dates),
                boundaries=len(transfers), accepted=sum(row[3] for row in transfers),
                fleet_orders=len(duty["events"]), anchor=digest(records)), records


if __name__ == "__main__":
    print(json.dumps(run()[0], sort_keys=True))
