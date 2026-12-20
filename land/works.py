"""AS. Construction starts in organization and matures at a later opening.

Weather and later interruptions are host receipts, never optional seat
choices. Each listed project operates on one certified tile. The table of
recipes and territorial controls belongs to the host.
"""
from copy import deepcopy
from . import engineers
from .kernel import SIDES, canonical, integer, token, require

name = "AS/works-v1"
_RESOURCES = ("stores", "water", "fuel", "ammo")


def opening(workers, sites, jobs, rules, windows, actor, date):
    require(type(date) is list and len(date) == 2 and integer(date[0], 1) and integer(date[1], 1)
            and date[1] <= 3 and actor in SIDES and type(windows) is list and windows
            and (date[0]-1)*3+date[1]+len(windows)-1 <= 333, "AS_TIME")
    require(integer(rules["hot"]) and type(rules["banned"]) is list
            and integer(rules["facility_cap"], 1), "AS_RULES")
    for k, u in workers.items():
        require(token(k) and u["side"] == actor and u["at"] in sites and integer(u["steps"], 1),
                "AS_ROSTER")
    for k, site in sites.items():
        require(token(k) and site["at"] == k, "AS_SITE")
    for k, job in jobs.items():
        crew = job["crew"]
        require(token(k) and job["at"] in sites and type(crew) is list and crew
                and len(set(crew)) == len(crew) and all(key in workers for key in crew), "AS_ORDER")
    remaining = {k:v["steps"] for k,v in workers.items()}
    for w in windows:
        require(all(k in sites and v in ("normal", "rain", "sand", "hot")
                    for k, v in w["weather"].items()), "AS_WEATHER")
        for uid, e in w["events"].items():
            require(uid in workers and e.keys() <= {"cp", "react", "left", "pin", "loss"}
                    and all(type(e.get(k, False)) is bool for k in ("react", "left", "pin"))
                    and integer(e.get("cp", 0)) and integer(e.get("loss", 0))
                    and (not e.get("left") or e.get("react") or e.get("cp")), "AS_EVENT")
            require(remaining[uid] > 0 and e.get("loss", 0) <= remaining[uid], "AS_STALE")
            remaining[uid] = 0 if e.get("left") else remaining[uid]-e.get("loss", 0)
    s = dict(workers=workers, sites=sites, jobs=jobs, rules=rules, windows=windows, actor=actor,
             date=date, index=0, phase="C", current={}, locked=[], history=[], heated=[], used=[])
    validate(s)
    return s


def validate_initial(s):
    require(canonical(s) == canonical(opening(**{k:s[k] for k in
        ("workers", "sites", "jobs", "rules", "windows", "actor", "date")})), "AS_USE_REPLAY")


def validate(s):
    for site in s["sites"].values():
        require(all(integer(site[r]) for r in _RESOURCES), "AS_STOCK")
    crew = [u for k in s["current"] for u in s["jobs"][k]["crew"]]
    require(len(crew) == len(set(crew)) and set(crew) <= s["workers"].keys(), "AS_TWICE")
    require(set(s["locked"]) <= set(crew) and len(set(s["locked"])) == len(s["locked"]), "AS_BUSY")


def _weather(s, at):
    return s["windows"][s["index"]]["weather"].get(at, "normal")


def _quote(s, k):
    job, r = s["jobs"][k], s["rules"]
    kind, at, crew = job["kind"], job["at"], job["crew"]
    require(kind not in r["banned"] and kind != "dump", "UNRESOLVED_AS_RECIPE")
    require(set(crew) <= s["workers"].keys(), "AS_WORKER")
    site = s["sites"][at]
    result = engineers.authorize({u:s["workers"][u] for u in crew}, site, kind, r)
    start = k not in s["current"]
    for other in s["current"]:
        if k == other:
            continue
        active = s["jobs"][other]
        require(set(crew).isdisjoint(active["crew"]), "AS_OVERLAP")
        pair = {kind, active["kind"]}
        require(at != active["at"] or (kind != active["kind"] and "fort" not in pair
                and not pair <= {"mine", "dummy"} and not pair <= {"facility", "dismantle"}), "AS_RESERVED")
    if start:
        require(_weather(s, at) not in ("rain", "sand"), "AS_STORM")
        if kind == "facility" and not site.get("facility_major"):
            count = sum(v["facility"] and not v.get("facility_major") for v in s["sites"].values())
            count += sum(s["jobs"][i]["kind"] == "facility"
                         and not s["sites"][s["jobs"][i]["at"]].get("facility_major")
                         for i in s["current"])
            require(count < r["facility_cap"], "AS_FACILITIES")
    recipe = kind
    if kind == "rail" and site["rail"] == "damaged":
        recipe = "rail_repair"
    if kind == "facility" and site.get("facility_major"):
        recipe = "facility_repair"
    if kind == "dismantle":
        refund = r.get("returns")
        require(type(refund) is dict and set(refund) == {"stores", "fuel"}
                and all(integer(n) for n in refund.values()), "UNRESOLVED_AS_RETURNS")
    require(recipe not in r["banned"] and recipe in r["supplies"]
            and type(r["supplies"][recipe]) is dict, "UNRESOLVED_AS_COST")
    require(kind != "rail" or len(crew) == 1 or "rail_joint" not in r["banned"], "UNRESOLVED_AS_RAIL")
    cost = r["supplies"][recipe].copy() if start else {}
    require(all(field in _RESOURCES and integer(n) for field, n in cost.items()), "AS_RATE")
    if _weather(s, at) == "hot" and at not in s["heated"]:
        cost["water"] = cost.get("water", 0)+r["hot"]
    require(all(site[field] >= n for field,n in cost.items()), "AS_SUPPLIES")
    return cost, result["duration"]


def choices(s, actor):
    if actor != s["actor"]:
        return
    if s["phase"] == "OPEN":
        yield "OPEN", []
    if s["phase"] != "C":
        return
    for k in sorted(s["jobs"]):
        if k in s["used"]:
            continue
        if k in s["current"]:
            yield "CANCEL", [k]
        try:
            _quote(s, k)
        except ValueError:
            continue
        yield ("CONTINUE" if k in s["current"] else "START"), [k]
    if set(s["current"]) <= set(s["used"]):
        yield "CLOSE", []


def _open(s):
    for k, item in list(s["current"].items()):
        if item["progress"] < item["duration"]:
            continue
        job = s["jobs"][k]
        kind, at = job["kind"], job["at"]
        site = s["sites"][at]
        if kind == "fort":
            site["fort"] += 1
        elif kind in ("mine", "dummy"):
            site.update(mine=True, decoy=kind == "dummy", mine_owner=s["actor"])
        elif kind in ("road", "rail"):
            site[kind] = "intact"
        elif kind == "facility":
            site.update(facility=True, facility_damaged=False)
        elif kind == "dismantle":
            site.update(facility=False, facility_damaged=False)
            for attr, n in s["rules"]["returns"].items():
                site[attr] += n
        else:
            raise ValueError("UNRESOLVED_AS_PROJECT")
        del s["current"][k]
        s["history"].append([s["date"], k, "COMPLETE"])
    s.update(phase="C", used=[], heated=[], locked=[])


def _close(s):
    events = s["windows"][s["index"]]["events"]
    for k, item in list(s["current"].items()):
        job = s["jobs"][k]
        storm = _weather(s, job["at"]) in ("rain", "sand")
        affected = [events.get(uid, {}) for uid in job["crew"]]
        if any(e.get("left") or e.get("loss") for e in affected):
            del s["current"][k]
            state = "RESET"
        elif storm or any(e.get("pin") or e.get("cp") or e.get("react") for e in affected):
            state = "PAUSE"
        else:
            item["progress"] += 1
            state = "WORK"
        s["history"].append([s["date"], k, state])
    for k, e in events.items():
        require(k in s["workers"] and e.get("loss", 0) <= s["workers"][k]["steps"], "AS_STALE")
        u = s["workers"][k]
        u["steps"] -= e.get("loss", 0)
        if not u["steps"] or e.get("left"):
            del s["workers"][k]
    s.update(locked=[], index=s["index"]+1)
    if s["index"] == len(s["windows"]):
        s["phase"] = "DONE"
    else:
        gt, os = s["date"]
        s.update(phase="OPEN", date=[gt+int(os == 3), os%3+1])


def observe(s, actor):
    if s["actor"] == actor:
        return {k:s[k] for k in ("workers", "sites", "current", "locked", "phase", "date")}
    return dict(phase=s["phase"], date=s["date"])


def apply(s, actor, op, args, roll):
    if op == "OPEN":
        _open(s)
    elif op == "CLOSE":
        _close(s)
    else:
        k, = args
        s["used"].append(k)
        if op == "CANCEL":
            del s["current"][k]
            s["history"].append([s["date"], k, op])
            return
        job = s["jobs"][k]
        at = job["at"]
        cost, duration = _quote(s, k)
        for field, n in cost.items():
            s["sites"][at][field] -= n
        if _weather(s, at) == "hot" and at not in s["heated"]:
            s["heated"].append(at)
        s["locked"].extend(job["crew"])
        s["current"].setdefault(k, dict(progress=0, duration=duration))
        s["history"].append([s["date"], k, op, cost])
