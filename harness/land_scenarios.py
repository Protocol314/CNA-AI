"""AZ. Local-only comparison of short clocks, deployment samples and AJ timing.

Only aggregate checks and anchors are released. The two PDFs duplicate pages.
Reader A and B are visual readings, not two editions. Trial counters stand
in for formation heads. A sample does not reconstruct a complete scenario.
"""
from collections import Counter
from itertools import product
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from land_catalog import LOCAL, _raw, index
from land_calendar import ledger
from land_borders import _load
from land_mixed import _read
from land_terrain import _tables
from land import atlas, deployment, muster, orders, scenarios, short_orders
from land.kernel import SIDES, Session, digest, replay, require
from tests_land.test_deployment import sample
from tests_land.test_short_orders import pulse


def _sources():
    cat = index("sources", 13)
    for label, name in [("scenarios", "Scenarios"), ("air-logistics-rules", "AirGameRules"),
                        ("maps", "Maps"), ("errata-1979-09", "ERR")]:
        original, = (LOCAL/"originals").rglob("*"+name+"*.pdf")
        _raw(original, cat[label]["sha256"])
    pages = cat["scenarios"]["pages"]
    parent = cat["air-logistics-rules"]["pages"]
    offset = len(parent)-len(pages)
    for i in range(1, len(pages)+1):
        require(pages[f"scenarios:{i}"] == parent[f"air-logistics-rules:{i+offset}"], "AZ_PDF")
    decisions = index("register", 13)
    for k in ("OA-3","SEP-103-1","SEP-104-1","SEP-105-1","SEP-106-1","SEP-107-1",
              "SEP-108-1","SEP-109-1","SEP-110-1","SEP-110-2"):
        require(not decisions[k]["applied"] and decisions[k]["strict"] == "UNRESOLVED",
                "AZ_EDITION")
    return len(pages)


def _pair(key, sha):
    first, second = (_read("p2-az/"+key+"-"+letter, sha) for letter in "ab")
    require(first == second, "AZ_DISAGREE")
    return first


def _windows():
    read = _pair("reader", "fee728dbf6ce2bca8911fac911908b064cb4db16913591fa8573243e1b9400d5")
    calendar = _read("p2-az/calendar-r",
                     "cbb79bbe543b26597911b70f1fc4ac136d7f6a6a2cda7445ca3279902d43dc58")
    sites = read.pop("sites")
    conflicts, dates, examples = [], [], {}
    disputed = calendar.pop("body")
    require(read.keys() == calendar.keys() == set(scenarios.CASES), "AZ_INVENTORY")
    for k, (start, end, holder, through) in read.items():
        row = dict(case=k, start=start, ends=disputed.get(k, [end]), calendar=calendar[k],
                   holder=holder, through=through, later="ROLL" if k == "62.2" else "NORMAL")
        if k in disputed:
            try:
                scenarios.window(**row)
            except ValueError as exc:
                require(str(exc) == "UNRESOLVED_AZ_END", "AZ_CONFLICT")
                conflicts.append(k)
            else:
                raise ValueError("AZ_ACCEPTED_CONFLICT")
        options = ["CALENDAR"] if k in disputed else [""]
        if k in disputed and len(row["ends"]) == 1:
            options.append("TEXT")
        for pick, roll, mode in product(options, [False, True] if holder.endswith("?") else [False],
                                        scenarios.MODES):
            w = scenarios.window(**row, select=pick, roll=roll, mode=mode)
            # Independent inclusive subset of the full calendar.
            expected = [[gt,os] for gt in range(1,112) for os in (1,2,3)
                        if start <= [gt,os] <= w["stop"]]
            actual = [scenarios.at(w, i) for i in range(w["length"])]
            require([r["date"] for r in actual] == expected
                    and [r["final"] for r in actual] == [False]*(len(expected)-1)+[True],
                    "AZ_DATES")
            dates.append([w, digest(actual)])
            if not roll and mode == "COMBINED" and pick != "TEXT":
                examples[k] = w
    require(len({w["seal"] for w, _ in dates}) == len(dates), "AZ_MIXED")
    return examples, sites, dates, conflicts


def _verify_sites(examples, sites):
    keys = _pair("ids", "af0b03b78d8cda8e3f8a92a89d5846dc3f8fa82adde7304bd9f774bca80e0b7c")
    land = _pair("map", "f16e6f34dc23b08b91c623b1118311aaa09ee33bc153121877dd4663b765de8b")
    seam = {site:r for r in index("seams").values() for site in r["slots"] if site}
    events, subjects, faces, _ = ledger()
    view = muster.scan(subjects, faces, index("oa"), events)
    names = {}
    for uid, v in view.items():
        names.setdefault((v["side"], subjects[uid]["key"]), []).append(uid)

    def candidate(side, label):
        uid, = names[side, label]
        item = {k:view[uid][k] for k in ("side","physical","at","hold","activated")}
        return item | dict(id=uid)
    report, used = [], set()
    for (group, side, site), label, terrain in zip(sites, keys, land, strict=True):
        entry = candidate(side, label)
        key = (group, entry["physical"])
        require(key not in used and terrain in ("LAND", "COAST"), "AZ_PROBE")
        used.add(key)
        windows = [w for k,w in examples.items() if k.startswith(str(group)+".")]
        status, = set(scenarios.check_ids(w, [entry])[entry["id"]] for w in windows)
        if site in seam:
            require(seam[site]["hold"] == "H01" and not seam[site]["placement"], "AZ_H01")
        report.append([site, entry, status, terrain, site in seam])
    return report, candidate


def _fragment(w, report, candidate, rates):
    spec = _pair("fragment", "db1f53086c223c7b65928b13e5a1edc7b4f440c8cf2715d4c5e800534c1ba77d")
    previous = _load()[1]["explicit"]
    cells, chart, entries, pieces = {}, {}, [], {}
    stock = {side:{} for side in SIDES}
    plans = {side:{"default":dict(at={}, loads={})} for side in SIDES}
    for site, ground, values in spec["lots"]:
        person, = [p for h,p,status,kind,held in report
                   if h == site and status == "CANDIDATE" and kind == "LAND" and not held]
        side = person["side"]
        cell = dict(sheet=site[0], number=site[1:], land=ground, limit=rates["terrain"][ground][3])
        r, col = int(site[1:3]), int(site[3:])
        cells[site] = dict(cell, q=col-(r+1)//2, r=r)
        lot = {k:v for k,v in zip(("light","medium","heavy"), values, strict=True) if v}
        stock[side][site] = lot
        peers = [person]
        if side == "CW":
            peers.append(candidate(side, spec["extra"]))
        check = scenarios.check_ids(w, peers)
        require(set(check.values()) == {"CANDIDATE"}, "AZ_FACE")
        for p in peers:
            uid = p["id"]
            # Formation proxies deliberately have synthetic sizes, flags and accounts.
            chart[uid] = dict(side=side, level="battalion", assigned=None, limit=0)
            entries.append(dict(id=uid, sites=[site]))
            pieces[uid] = dict(physical=p["physical"], stack=1, kind="line",
                               on_route=False, motor=False, combat=True)
            plans[side]["default"]["at"][uid] = site
        for i, (k, n) in enumerate(lot.items()):
            plans[side]["default"]["loads"].setdefault(peers[i%len(peers)]["id"], {})[k] = n
    a,b,x,y,obstacle,link = previous
    require((cells[a]["land"], cells[b]["land"]) == (x,y) and not obstacle and not link,
            "AZ_AW_PAIR")

    def reading():
        return dict(cells=cells, edges=[[a,b,obstacle,link],[b,a,obstacle,link]])

    board = atlas.build(reading(), reading())
    return deployment.opening(w, board, chart, entries, pieces, plans,
                    dict(route=rates["route_stack"], companies=rates["company_max"]), stock,
                    approved=True)


def _session(initial, seed, rates, scenario):
    place = Session(deployment, initial, seed)
    for camp in (SIDES if seed%2 else SIDES[::-1]):
        place.submit(camp, place.version, camp, "PLACE", ["default" if scenario else "two"])
    require(place.state["phase"] == "READY", "AZ_READY")
    w = initial["config"]["window"]
    units = {k:dict(side=p["side"], parent=p["parent"] or None, cpa=8, spent="0",
                    size=p["stack"], cohesion=0, training=False, transport=None)
             for k,p in place.state["placed"].items()}
    ratings = {str(i):orders.ratings(rates, i, leader=False, german=False)
               for i in range(w["start"][0], w["stop"][0]+1)}
    rules = {k:rates[k] for k in ("bonus_limit", "collapse", "idle_gain", "vacate_gain", "static_cpa")}
    initial_turn = short_orders.opening(initial, seed, place.record(), units, rules, ratings, 2)
    h = Session(short_orders, initial_turn, seed)
    for i in range(w["length"]):
        gt, os, side = pulse(h)
        require((gt-w["start"][0])*3+os-w["start"][1] == i and side in SIDES, "AZ_CLOCK")
        if [gt,os] <= w["through"]:
            require(side == w["holder"].removesuffix("?"), "AZ_PRIORITY")
    require(h.state["turn"]["phase"] == "DONE" and not any(h.candidates(k) for k in SIDES)
            and [gt, os] == w["stop"], "AZ_FINISH")
    record = h.record()
    require(replay(short_orders, initial_turn, seed, record).state == h.state, "AZ_REPLAY")
    return [w["case"], seed, scenario, place.record(), record]


def run():
    pages = _sources()
    windows, sites, dates, conflicts = _windows()
    report, candidate = _verify_sites(windows, sites)
    rates, _ = _tables()
    sessions = []
    for seed, (key, w) in enumerate(windows.items()):
        source = key.startswith("60.")
        if source:
            start = _fragment(w, report, candidate, rates)
        else:
            start = deployment.opening(**(sample() | dict(window=w)))
        sessions.append(_session(start, seed, rates, source))
    records = [report, dates, conflicts] + sessions
    return dict(pages=pages, variants=len(windows), blocked=len(conflicts), profiles=len(dates),
                sites=len(report), seam=sum(r[-1] for r in report),
                terrain=dict(Counter(r[3] for r in report)), ids=dict(Counter(r[2] for r in report)),
                sampled=sum(r[2] for r in sessions), stages=sum(w["length"] for w in windows.values()),
                orders=sum(len(item["events"]) for r in sessions for item in r[-2:]),
                anchor=digest(records)), records


if __name__ == "__main__":
    print(json.dumps(run()[0], sort_keys=True))
