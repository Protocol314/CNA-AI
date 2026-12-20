"""AR. Sealed GT commitments and an indivisible arrival-window handoff.

The upstream host owns route authorization, bombing, delays and conversion
to integral loading units. Receipts bind to lots. They are not proof that
a voyage happened. The kernel never shows them to a planner in advance.
"""
from collections import Counter
from .kernel import SIDES, canonical, digest, integer, require, token
from . import berths

name = "AR/convoy-v1"


def receipt(key, lot, result):
    require(result in ("ARRIVED", "LOST", "DELAYED"), "AR_OUTCOME")
    return dict(key=key, result=result, binding=digest([key, lot, result]))


def _lot(lot):
    if not lot["scheduled"]:
        return lot
    if lot["kind"] == "reinforcement" and lot["side"] == "AX":
        return lot | dict(load=0, diversion_load=lot.get("diversion_load", lot["load"]))
    return lot | dict(load=0)


def _window(s, lot):
    stage = lot["due"][1]
    return s["ports"] if stage == s["date"][1] else s["later"][str(stage)]


def _shipping(s, side, keys, coastal):
    weight, lanes, occupied = 0, {}, set()
    for key in keys:
        lot = s["cargo"][key]
        require(lot["side"] == side and (lot["kind"] == "coastal") == coastal, "AR_OWNER")
        if coastal:
            ship = lot["ship"]
            src = _window(s, lot)[lot["origin"]]
            require(src["side"] == side and src["open"] and src["efficient"]
                    and lot["origin"] not in lot["route"], "AR_ORIGIN")
            if side == "AX":
                usage = (ship, lot["due"][1])
                require(ship in s["ships"] and usage not in occupied and
                        lot["tons"] <= s["ships"][ship], "AR_SHIP")
                occupied.add(usage)
            else:
                require(not ship, "AR_CW_SHIP")
        elif side == "AX" and not lot["scheduled"]:
            require(token(lot["lane"]) and len(lot["route"]) == 1, "AR_FIXED_LANE")
            weight += lot["tons"]
            require(lanes.setdefault(lot["lane"], lot["route"]) == lot["route"], "AR_LANE_SPLIT")
    require(weight <= s["rules"]["tonnage"] and len(lanes) <= s["rules"]["lane_limit"], "AR_TONNAGE")
    return weight


def opening(date, ports, rules, cargo, plans, coast, ships, receipts, later=None):
    require(type(date) is list and len(date) == 2 and integer(date[0], 1) and date[0] <= 111
            and integer(date[1], 1) and date[1] == 1, "AR_DATE")
    require(integer(rules["tonnage"]) and integer(rules["lane_limit"]) and
            all(token(k) and integer(n, 1) for k,n in ships.items()), "AR_QUOTA")
    s = dict(date=date, ports=ports, rules=rules, cargo=cargo, plans=plans, coast=coast,
             ships=ships, receipts=receipts, phase="II.A", seals={}, tonnage=0,
             queue=[], outcomes={}, landed={}, diverted=[], reason="", prior_ports={},
             later={} if later is None else later)
    require(type(s["later"]) is dict and all(k in ("2", "3") and p.keys() == ports.keys()
            for k,p in s["later"].items()), "AR_WINDOWS")
    require(cargo and cargo.keys() == receipts.keys(), "AR_MANIFEST")
    owners = {}
    for key, lot in cargo.items():
        require(token(key) and token(lot["subject"]) and type(lot["due"]) is list
                and len(lot["due"]) == 2 and all(integer(n, 1) for n in lot["due"])
                and lot["due"][0] == date[0] and (lot["due"][1] == 1 or str(lot["due"][1]) in s["later"])
                and owners.setdefault(lot["subject"], lot["side"]) == lot["side"]
                and integer(lot["tons"], 1) and type(lot["scheduled"]) is bool
                and type(lot["ship"]) is type(lot["lane"]) is str, "AR_CARGO")
        require(lot["route"] and (lot["kind"] != "coastal" or lot["origin"] in ports)
                and (not lot["scheduled"] or lot["kind"] in ("reinforcement", "return", "stock"))
                and (lot["kind"] not in ("reinforcement", "return") or lot["scheduled"]),
                "AR_PROFILE")
        require(not lot["lane"] or lot["side"] == "AX" and not lot["scheduled"]
                and lot["kind"] != "coastal", "AR_LANE")
        require(not lot["ship"] or lot["kind"] == "coastal", "AR_SLOT")
        require(lot["scheduled"] or integer(lot["load"], 1), "AR_UNPRICED")
        berths.sites(lot, _window(s, lot), rules)
        result = receipts[key]["result"]
        require(receipts[key] == receipt(key, lot, result)
                and (not lot["scheduled"] or result == "ARRIVED"), "AR_RECEIPT")
    for group in (plans, coast):
        require(set(group) == set(SIDES), "AR_PLANS")
        for side, menu in group.items():
            require(type(menu) is dict and 0 < len(menu) <= 64, "AR_PLAN_LIMIT")
            for k, ids in menu.items():
                require(token(k) and type(ids) is list and all(i in cargo for i in ids)
                        and len(set(ids)) == len(ids), "AR_PLAN")
                _shipping(s, side, ids, group is coast)
    for side in SIDES:
        mandatory = {k for k,lot in cargo.items() if lot["side"] == side and lot["scheduled"]}
        for a in plans[side].values():
            for b in coast[side].values():
                require(mandatory <= set(a) and len({cargo[k]["subject"] for k in a+b}) == len(a+b),
                        "AR_IDENTITY")
                outgoing = Counter()
                for k in b:
                    outgoing[cargo[k]["due"][1], cargo[k]["origin"]] += cargo[k]["load"]
                for (stage, p), n in outgoing.items():
                    src = (ports if stage == 1 else s["later"][str(stage)])[p]
                    require(n <= src.get("outbound", src["throughput"]), "AR_DEPARTURE")
    return s


def validate_initial(s):
    require(canonical(s) == canonical(opening(**{k:s[k] for k in
        ("date", "ports", "rules", "cargo", "plans", "coast", "ships", "receipts", "later")})),
        "AR_USE_REPLAY")


def validate(s):
    require(s["phase"] in ("II.A", "II.B", "III.D", "DONE", "BLOCKED"), "AR_PHASE")
    require(all(integer(p["throughput"]) and integer(p["space"]) and integer(p.get("outbound", 0))
                for p in s["ports"].values()), "AR_CAPACITY")
    require(not set(s["outcomes"]).intersection(s["queue"]) and
            set(s["landed"]) == {k for k,v in s["outcomes"].items() if v == "ARRIVED"}, "AR_POST")


def _plan(s):
    return s["plans"] if s["phase"] == "II.A" else s["coast"]


def _status(s, key):
    lot = s["cargo"][key]
    if lot["lane"] and any(s["ports"][p]["side"] != lot["side"] for p in lot["route"]):
        return "CANCELLED"
    return s["receipts"][key]["result"]


def _ports(s, key):
    lot, rules = _lot(s["cargo"][key]), s["rules"]
    for site in berths.sites(lot, s["ports"], rules):
        if not lot["scheduled"] and not s["ports"][site]["efficient"]:
            continue
        if lot["kind"] == "reinforcement" and lot["side"] == "AX" and site == rules["diversion"]:
            prior = [s["cargo"][k] for k in s["diverted"]]
            combined = {attr:lot[attr]+sum(u[attr] for u in prior)
                        for attr in ("battalions", "companies", "trucks")}
            if site not in berths.sites(lot | combined, s["ports"], rules):
                continue
        yield site


def choices(s, actor):
    if s["phase"] in ("II.A", "II.B"):
        if actor not in s["seals"].get(s["phase"], {}):
            for key in sorted(_plan(s)[actor]):
                yield "PLAN", [key]
    if s["phase"] == "III.D":
        key = s["queue"][0]
        if actor != s["cargo"][key]["side"]:
            return
        if _status(s, key) != "ARRIVED":
            yield "POST", [key]
        else:
            sites = list(_ports(s, key))
            for site in sites:
                yield "LAND", [key, site]
            if not sites:
                yield "HOLD", [key]


def observe(s, actor):
    own = {k for k,v in s["cargo"].items() if v["side"] == actor}
    return dict(phase=s["phase"], date=s["date"],
                selected={k:v[actor] for k,v in s["seals"].items() if actor in v},
                outcomes={k:v for k,v in s["outcomes"].items() if k in own},
                landed={k:v for k,v in s["landed"].items() if k in own})


def _begin(s):
    keys = []
    for side in SIDES:
        a = s["plans"][side][s["seals"]["II.A"][side]]
        b = s["coast"][side][s["seals"]["II.B"][side]]
        keys.extend(a+b)
        s["tonnage"] += _shipping(s, side, a, False)
        for key in b:
            lot = s["cargo"][key]
            p = _window(s, lot)[lot["origin"]]
            field = "outbound" if "outbound" in p else "throughput"
            p[field] -= lot["load"]
    # Resolution order cannot depend on private losses or delays.
    s.update(queue=sorted(keys, key=lambda k:(s["cargo"][k]["due"][1], k)))
    _next(s)


def _next(s):
    if not s["queue"]:
        s["phase"] = "DONE"
        return
    stage = s["cargo"][s["queue"][0]]["due"][1]
    if s["date"][1] != stage:
        s["prior_ports"][str(s["date"][1])] = s["ports"]
        s.update(date=[s["date"][0], stage], ports=s["later"].pop(str(stage)), diverted=[])
    s["phase"] = "III.D"


def apply(s, actor, op, args, roll):
    if op == "PLAN":
        votes = s["seals"].setdefault(s["phase"], {})
        votes[actor] = args[0]
        if len(votes) == 2:
            if s["phase"] == "II.A":
                s["phase"] = "II.B"
            else:
                _begin(s)
        return
    if op == "HOLD":
        s.update(phase="BLOCKED", reason="UNRESOLVED_AR_PLACEMENT")
        return
    key = s["queue"].pop(0)
    lot = _lot(s["cargo"][key])
    if op == "LAND":
        site = args[1]
        s["ports"] = berths.land(s["ports"], lot, site, s["rules"])
        s["landed"][key] = dict(site=site, subject=lot["subject"], cp=0, at=s["date"])
        if lot["kind"] == "reinforcement" and actor == "AX" and site == s["rules"]["diversion"]:
            s["diverted"].append(key)
    s["outcomes"][key] = _status(s, key)
    _next(s)
