"""CB. Fresh equal-seed short clocks, with all source readings and commands kept local."""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_campaign import Walk
from land_mixed import _read
from land_scenarios import _sources, _windows
from land_season_clock import _A, _B
from land_siting import archive
from land import deployment, engine, short_dates as dates, short_game, transition_audit
from land.kernel import SIDES, canonical, digest, require


_BE = "5e65a0d5b9fc733df41def9c0b159c7a8a82b1ee0b86148e17eec625eaeb770d"


def plan():
    _sources()
    a = _read("p2-cb/duration","dbc39a7078d8038c10b49c960cb108e0a8239dd3124fd88475f5954eda650faa")
    b = _read("p2-cb/track","1e6d686cf41c0fb5fdc272307413b1989adcd73f05a49502f633a2a57389118d")
    require(a["reader"] == "duration" and b["reader"] == "track" and
            canonical(a["reading"]) == canonical(b["reading"]),"CB_EDITIONS")
    views = [_read("p2-bq/dates-"+k,pin)["dates"] for k,pin in zip("ab",(_A,_B),strict=True)]
    require(views[0] == views[1] and len(views[0]) == 111,"CB_WEEKS")
    v = a["reading"] | dict(weeks=views[0])
    p = dates.reconcile(v,expected=digest(v))
    old = [w for w,_ in _windows()[2] if w["case"].startswith("63.") and w["mode"] == "COMBINED"]
    require(len({w["seal"] for w in old}) == len(old) == 6,"CB_SELECTION")
    current = []
    for roll in (False,True):
        current.append(dates.choose(p,"63.91",roll=roll))
        for option in ("CALENDAR","TEXT"):
            current.append(dates.choose(p,"63.92",roll=roll,policy=option))
    require(sorted(map(digest,old)) == sorted(map(digest,current)),"CB_AZ")
    return p,current


def _identity(cp):
    # Both profiles differ in deadline and the last required turn key.
    # Compare the entire deployment input and all common capability tables.
    start = cp["start"]
    c = start["config"]
    require(c["seed"] == cp["seed"],"CB_START_SEED")
    d = deepcopy(c["setup"]["config"])
    d.pop("window")
    spec = deepcopy(c["spec"])
    w = c["setup"]["config"]["window"]
    stop = min(w["calendar"][1],w["stop"],*w["ends"])
    for by_gt in (spec["ratings"],spec["weather"]["dev_rows"]):
        require(set(by_gt) == {str(i) for i in range(w["start"][0],w["stop"][0]+1)},"CB_RATINGS")
        for i in range(stop[0]+1,w["stop"][0]+1):
            del by_gt[str(i)]
    require(c["assessment"] is None,"CB_SHORT_ONLY")
    material = {k:x for k,x in start.items() if k not in ("config","seal","link","history")}
    return digest([d,spec,list(dates.commands(c["receipt"]["events"])),material])


def _receipt(r):
    groups = []
    actions = []
    handoffs = 0
    cp = r["package"]
    for event in cp["record"]["events"]:
        actions.append(event)
        if event["action"] == "HANDOFF":
            handoffs += 1
            if handoffs%2 == 0:
                close = r["seals"][len(groups)]
                material = {k:v for k,v in close.items() if k != "previous"}
                orders,draws = dates.commands(actions)
                groups.append(dict(at=close["at"],holder=close["holder"],first=close["first"],
                                   effects=digest(material),commands=orders,draws=draws))
                actions = []
    raw,_ = transition_audit._random(cp["seed"],cp["record"]["events"])
    require(not actions and len(groups)*2 == handoffs and
            len(groups) == len(r["seals"]) and cp["record"]["cursor"] == raw,"CB_CLOCK")
    return dict(window=short_game.window(cp["start"]),seed=cp["seed"],
                origin=_identity(cp),close=groups,reason=r["assessment"]["reason"])


def _drive(template,seed):
    prior = template["package"]
    c = deepcopy(prior["start"]["config"])
    w = short_game.window(prior["start"])
    deployment_test = engine.Engine(deployment.name,c["setup"],seed)
    for event in c["receipt"]["events"]:
        deployment_test.submit(event["id"],event["version"],event["actor"],event["action"],event["args"])
    c.update(seed=seed,receipt=deployment_test.record())
    trial = Walk(short_game,short_game.opening(**c),seed)
    policy = ["ROLL" if w["roll"] else w["holder"][:-1]]+["NORMAL"]*(w["length"]-1)
    for i in range(w["length"]):
        trial.stage(SIDES[(seed+i)%2],move=True)
    require(trial.s["status"] == "SHORT_COMPLETE" and trial.s["date"] == w["stop"]
            and not trial.s["terminal"] and not any(trial.game.candidates(side) for side in SIDES)
            and trial.s["assessment"]["reason"] == "UNRESOLVED_BE_INVENTORY","CB_STOP")
    result = trial.verify(start=w["start"],stop=w["stop"],policy=policy)
    r = result | dict(window=w["seal"],assessment=trial.s["assessment"])
    if prior["seed"] == seed:
        require(canonical(r) == canonical(template),"CB_BE")
    return r


def run():
    p,windows = plan()
    witnesses = _read("p2-cb/witnesses","7ce0e15cb3decb73e13f9928d0ae5f40ad0e7a332c0ef93a9d75c8dc71c60055")
    require(len(witnesses) == 4,"CB_RECEIPTS")
    sealed = archive("BE",_BE)
    be = {v["window"]:v for v in sealed if "window" in v}
    require(len(be) == 11 and len({be[w["seal"]]["package"]["seed"] for w in windows}) == 6,
            "CB_PARENT")
    variants = {(w["case"],w["roll"],w["select"]):be[w["seal"]] for w in windows}
    records,checks = [],[]
    for roll in (False,True):
        short = variants["63.91",roll,"CALENDAR"]
        s = _drive(short,short["package"]["seed"])
        records.append(dict(reading=p["seal"],source=digest(short),trial=s,closing=_receipt(s)))
        branches = [variants["63.92",roll,k] for k in ("TEXT","CALENDAR")]
        for source in branches:
            seed = source["package"]["seed"]
            a,b = [_drive(branch,seed) for branch in branches]
            x,y = _receipt(a),_receipt(b)
            diff = dates.boundary(p,x,y,expected=witnesses[str(seed)])
            require(diff["longer"] == "CALENDAR" and diff["extra"] == [p["long"]["CALENDAR"]],
                    "CB_DISTANCE")
            checks.append(diff)
            for r,summary,ref in zip((a,b),(x,y),branches,strict=True):
                records.append(dict(reading=p["seal"],source=digest(ref),trial=r,
                                    closing=summary,comparison=diff))
    return dict(originals=len(variants),executed=len(records),pairs=len(checks),
                stages=sum(len(r["closing"]["close"]) for r in records),
                common=sum(x["shared"] for x in checks),different=sum(len(x["extra"]) for x in checks),
                blocked=dict(Counter(r["closing"]["reason"] for r in records)),
                commands=sum(len(r["trial"]["package"]["record"]["events"]) for r in records),
                strict_grants=0,anchor=digest(records)),records


if __name__ == "__main__":
    print(json.dumps(run()[0],sort_keys=True))
