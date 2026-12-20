"""BK. Opening site proposals and a separate event-by-event verifier."""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from land_siting import archive, raw
from land_mixed import _read
from land import atlas, engine, site_orders, siting
from land.kernel import SIDES, canonical, digest, integer, require, token


_BH = "ffc369b3f94236aaf410c596a38e021d74d3300c506ebcc2572c6f748859471f"
_A = "d510154a8d5d2f24d1fb484631a3104d691fb387a0a2b93b97d31387790f1273"
_B = "9fd10da1c7d264ca5284b68b0d869974362ab60a259333ca4b7e98db2522fbc3"
_INPUT = "3b78f1df195a63e4569a3b2dd2e9bb456aed832706a77b9a87450a0b57b158ae"


def _breadth(center, distance):
    sites = {center}
    for _ in range(distance):
        more = set()
        for k in sites:
            i,j = int(k[1:3]),int(k[3:])
            for r in (i-1,i,i+1):
                for c in (j-1,j,j+1):
                    t = k[0]+f"{r:02}{c:02}"
                    if atlas.printed_neighbors(k,t):
                        more.add(t)
        sites |= more
    return sites


def inputs():
    first = _read("p2-bk/points-a",_A)
    second = _read("p2-bk/points-b",_B)
    record, roster = archive("BH",_BH)
    basis,proof = raw()
    require(proof == record and siting.resolve(basis,expected=roster["evidence"]) == roster,
            "BK_SITING")
    require(first.keys() == second.keys() == {"libya","split","names","radius","training"}
            and all(first[k] == second[k] for k in first if k != "libya")
            and first["training"] is True, "BK_READINGS")
    surface = {k:v for k,v in basis["surface"].items() if v != "HOLD"}
    require(len(first["libya"]) == 2 and not surface.keys() & set(first["libya"]), "BK_SAMPLES")
    for k in first["libya"]:
        require(k[0] == "B" and any(a <= int(k[1:3]) <= b and c <= int(k[3:]) <= d
                for a,b,c,d in second["libya"]), "BK_INTERIOR")
        surface[k] = "LAND"
    units = roster["units"]
    labels = first["names"]
    mixed, = {p["row"] for p in units.values() if p["mode"] == "MIXED"}
    split, = [k for k,v in units.items() if v["role"] == "SPLIT"]
    region, = {p["primary"][0] for p in units.values()
               if p["mode"] == "NAME" and p["primary"][0] not in labels}
    disk, = {p["primary"][0] for p in units.values() if p["mode"] == "RADIUS"}
    center,radius = disk.split("+")
    require(_breadth(center,int(radius)) == set(first["radius"])
            and len(first["radius"]) == 37 and set(first["radius"].values()) == {"L"},
            "BK_DISTANCE")
    for k in first["radius"]:
        require(surface.get(k,"LAND") == "LAND", "BK_SURFACE")
        surface[k] = "LAND"
    require(len(labels) == 5 and sorted(map(len,labels.values())) == [1,1,1,2,5]
            and sum(v == ["BOX"] for v in labels.values()) == 2
            and any(sorted(p["primary"]) in labels.values() for p in units.values()
                    if p["mode"] == "CHOICE"), "BK_LABELS")
    for values in labels.values():
        for k in values:
            if k != "BOX":
                surface.setdefault(k,"LAND")
    return dict(roster=roster,surface=surface,names=labels,areas={region:first["libya"]},
                train=[mixed],split={split:first["split"]},proof=digest([_BH,_A,_B])), first


def _options(data, first, p):
    labels = set()
    for text in p["primary"]:
        if text in first["names"]:
            v = first["names"][text]
            labels.update(v if v != ["BOX"] else ["BOX/"+text])
        elif p["mode"] == "RADIUS":
            labels.update(first["radius"])
        elif p["mode"] == "REGION":
            labels.update(k for k in data["surface"] if k.startswith(text))
        elif text in data["areas"]:
            labels.update(first["libya"])
        else:
            labels.add(text)
    return sorted(labels)


def audit(data,first,checkpoint,seed):
    """Use the private source sets and event receipts, without the order handlers."""
    raw_units = data["roster"]["units"]
    state = deepcopy(checkpoint["start"])
    cards = state["cards"]
    options = {k:_options(data,first,p) for k,p in raw_units.items()}
    require(checkpoint["domain"] == "BK/site-selection-v1" and checkpoint["profile"] == "DEV-LAND"
            and integer(checkpoint["seed"]) and checkpoint["seed"] == seed
            and digest(data) == _INPUT and state["source"] == canonical(data).decode("ascii")
            and state["seal"] == digest([_INPUT,cards]) and cards.keys() == raw_units.keys()
            and state["picks"] == {} and state["manifest"] == _INPUT,
            "BK_COHORT")
    queues = {z:[] for z in SIDES}
    for k,p in sorted(raw_units.items()):
        row = cards[k]
        require(row["options"] == options[k] and row["holds"] == p["source_holds"]
                and all(row[t] == p[t] for t in ("row","physical","side"))
                and row["training"] == (p["mode"] == "MIXED")
                and row["sample"] == (p["mode"] == "REGION" or p["primary"][0] in data["areas"]),
                "BK_OPTIONS")
        if p["role"] == "SPLIT":
            n,base,at,total = first["split"]
            require(row["reserve"] == dict(at=at,companies=n,total=total,points=None)
                    and options[k] == [base] and p["detached"] == [at], "BK_SPLIT")
        else:
            require(not row["reserve"], "BK_DUPLICATION")
        if len(options[k]) > 1:
            queues[p["side"]].append(k)
    tip = digest([checkpoint[k] for k in ("profile","domain","seed","start")])
    log = checkpoint["record"]
    require(log["root"] == tip and integer(log["cursor"]) and log["cursor"] == 0, "BK_ROOT")
    seen = set()
    for i,ev in enumerate(log["events"]):
        uid,place = ev["args"]
        q = queues[ev["actor"]]
        require(ev["action"] == "prefer" and integer(ev["version"]) and ev["version"] == i
                and token(ev["id"]) and ev["id"] not in seen
                and ev["before"] == tip and ev["draws"] == [] and q and q.pop(0) == uid
                and place in options[uid], "BK_RECEIPT")
        seen.add(ev["id"])
        state["picks"][uid] = place
        require(ev["after"] == digest(state), "BK_TRANSITION")
        tip = digest(ev)
    require(tip == log["tip"] and digest(state) == log["state"]
            and not any(queues.values()), "BK_TIP")
    return state


def run():
    data, first = inputs()
    initial = site_orders.opening(data,expected=_INPUT)
    cards = initial["cards"]
    records, totals = [], Counter()
    for i in (0,1):
        game = engine.Engine(site_orders.name,initial,i)
        for actor in (SIDES if not i else reversed(SIDES)):
            while menu := game.candidates(actor):
                action,args = menu[0 if i == 0 else -1]
                require(all(item[1][0] == args[0] for item in menu), "BK_QUEUE")
                game.submit("bk-"+str(game.version),game.version,actor,action,args)
                totals[actor] += 1
        cp = game.checkpoint()
        result = site_orders.summary(game.state)
        require(audit(data,first,cp,i) == game.state == engine.restore(cp,expected=digest(cp)).state
                and not game.disposition().strict and not game.disposition().ranked
                and len({p["physical"] for p in result.values()}) == len(result) == 285, "BK_REPLAY")
        records.append(dict(checkpoint=cp,proposed=result))
    a,b = [r["proposed"] for r in records]
    different = sum(a[k]["main"] != b[k]["main"] for k in a)
    require(different*2 == sum(totals.values()), "BK_INDEPENDENCE")
    return dict(objects=len(cards), choices=different, fixed=len(cards)-different,
                options=sum(len(c["options"]) for c in cards.values()),
                samples=sum(c["sample"] for c in cards.values()),
                offmap=sum(c["options"][0].startswith("BOX/") for c in cards.values()),
                training=sum(c["training"] for c in cards.values()),
                divided=sum(c["reserve"] is not None for c in cards.values()),
                commands=dict(totals), replayed=len(records), sites=len(data["surface"]),
                activated=0, anchor=digest(records)),records


if __name__ == "__main__":
    print(json.dumps(run()[0],sort_keys=True))
