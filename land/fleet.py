"""AV. Bounded CW fleet assignments, bombardment, exposure and port duty.

The host supplies the sea-range and adjacency map, calendar, eligible targets,
and pre-adjudicated conditional damage events. A stage's exposure is applied
after simultaneous assignments and before the DEV bombardment window. Gun
ratings are current. AA ratings are nominal and scaled exactly on demand.
"""
from copy import deepcopy
from fractions import Fraction

from .kernel import integer, require, token

name = "AV/fleet-v1"
_PORTS = ("HOME", "AWAY")
_PRICES = ("range", "sea_limit", "recovery", "barrage_wait", "away_limit",
           "repair_period", "far_divisor")


def aa(ship):
    """AA remains available during refit. Never round fractional strength here."""
    require(type(ship) is dict and integer(ship.get("maximum"), 1)
            and integer(ship.get("gun")) and ship["gun"] <= ship["maximum"]
            and integer(ship.get("aa")), "AV_RATINGS")
    return Fraction(ship["gun"] * ship["aa"], ship["maximum"])


def air_attack(kind, location, target, *, assigned):
    """Only aircraft assigned to a ship attack mission may attack in their hex."""
    require(token(kind) and token(location) and token(target) and type(assigned) is bool,
            "AV_AIR_MISSION")
    return assigned and location == target and kind in ("bomber", "fighter_bomber", "torpedo")


def fixed_fire(gun, origin, target, seaward, *, used_land=False, removed=False):
    """Fixed Italian ship. The host supplies only adjacent hexes across sea edges."""
    require(integer(gun, 1) and token(origin) and token(target) and type(seaward) is list
            and all(token(h) and h != origin for h in seaward)
            and len(seaward) == len(set(seaward)), "AV_FIXED_SITE")
    require(used_land is False and removed is False
            and (target == origin or target in seaward), "ILLEGAL_AV_FIXED_FIRE")
    return gun


def coastal_fire(batteries, minimum, divisor):
    """Quote bomb-equivalent strength for committed, co-located batteries."""
    require(type(batteries) is list and batteries and integer(minimum, 1)
            and integer(divisor, 1), "AV_BATTERIES")
    total = Fraction()
    for b in batteries:
        require(type(b) is dict and integer(b.get("raw"), 1)
                and integer(b.get("vulnerability")) and type(b.get("emplaced")) is bool
                and b.get("used_land") is False
                and (b["emplaced"] or b["vulnerability"] >= minimum), "ILLEGAL_AV_GUN")
        total += Fraction(b["raw"], 1 if b["emplaced"] else divisor)
    return total


def chariot(planned, rules, *, campaign, used):
    """Absolute due OS, including the interval after the planning window."""
    require(campaign is True and used is False and type(rules) is dict
            and integer(rules.get("first"), 1) and integer(rules.get("delay"), 1)
            and integer(planned, rules["first"]), "ILLEGAL_AV_CHARIOT")
    return planned + rules["delay"]


def opening(ships, sea, rules, *, hits=None, stages=1):
    require(type(ships) is dict and all(type(v) is dict for v in ships.values()), "AV_ROSTER")
    fleet = {}
    for uid, ship in ships.items():
        aa(ship)
        row = dict(at="HOME", sea=0, debt=0, cooldown=0, progress=0,
                   locked=2 * ship["gun"] < ship["maximum"]) | deepcopy(ship)
        fleet[uid] = row
    s = dict(ships=fleet, sea=deepcopy(sea), rules=deepcopy(rules), stage=1,
             stages=stages, hits=deepcopy([] if hits is None else hits), orders={},
             shots=[], losses=[], done=False)
    validate(s)
    validate_initial(s)
    return s


def _survivors(s):
    return {k for k, u in s["ships"].items() if u["gun"]}


def _destinations(s, uid):
    ship, rules = s["ships"][uid], s["rules"]
    at = ship["at"]
    # A booked transfer can require a mobile incumbent to return home.
    # A ship below the departure threshold always reserves its remote slot.
    reserved = sum(s["orders"].get(k) == "AWAY" or
                   (k not in s["orders"] and u["at"] == "AWAY" and u["locked"])
                   for k, u in s["ships"].items() if k != uid and u["gun"])
    room = reserved < rules["away_limit"]
    if at == "AWAY":
        return (["AWAY"] if room else []) + ([] if ship["locked"] else ["HOME"])
    if ship["cooldown"] or ship["locked"]:
        return ["HOME"]
    if at != "HOME" and ship["sea"] >= rules["sea_limit"]:
        return ["HOME"]
    options = ["HOME"]
    if at == "HOME":
        if room:
            options.append("AWAY")
        if ship["debt"]:
            return options
    return options + sorted(key for key, cell in s["sea"].items()
                            if cell["distance"] <= rules["range"])


def validate(s):
    require(type(s) is dict and integer(s.get("stages"), 1)
            and integer(s.get("stage"), 1) and s["stage"] <= s["stages"]
            and type(s.get("done")) is bool and (not s["done"] or s["stage"] == s["stages"]),
            "AV_CLOCK")
    r, sea, fleet = s.get("rules"), s.get("sea"), s.get("ships")
    require(type(r) is dict and all(integer(r.get(k), 1) for k in _PRICES)
            and type(sea) is dict and type(fleet) is dict and fleet, "AV_RULES")
    for loc, cell in sea.items():
        require(token(loc) and loc not in _PORTS and type(cell) is dict
                and integer(cell.get("distance")) and type(cell.get("coastal")) is bool
                and type(cell.get("adjacent")) is list
                and all(token(h) and h != loc for h in cell["adjacent"])
                and len(set(cell["adjacent"])) == len(cell["adjacent"]), "AV_SEA")
    away = 0
    for key, ship in fleet.items():
        aa(ship)
        require(token(key) and type(ship.get("heavy")) is bool and type(ship.get("locked")) is bool
                and token(ship.get("at")) and (ship["at"] in _PORTS or ship["at"] in sea)
                and all(integer(ship.get(k)) for k in ("debt", "cooldown", "sea", "progress")),
                "AV_SHIP")
        at = ship["at"]
        require(at in _PORTS or sea[at]["distance"] <= r["range"], "AV_RANGE")
        away += int(at == "AWAY" and ship["gun"] > 0)
        require(ship["sea"] <= r["sea_limit"] and bool(ship["sea"]) == (at in sea)
                and ship["debt"] >= r["recovery"] * ship["sea"]
                and ship["cooldown"] <= r["barrage_wait"]
                and (not ship["cooldown"] or at != "AWAY")
                and ship["progress"] < r["repair_period"]
                and (not ship["progress"] or (at == "HOME" and 0 < ship["gun"] < ship["maximum"])),
                "AV_DUTY")
        if 2 * ship["gun"] != ship["maximum"]:
            require(ship["locked"] == (2 * ship["gun"] < ship["maximum"]), "AV_LOCK")
    require(away <= r["away_limit"] and type(s.get("orders")) is dict
            and s["orders"].keys() <= _survivors(s), "AV_ORDERS")
    positioned = _assigned(s)
    for k, dest in s["orders"].items():
        # Once committed, debt and damage constrain the next assignment.
        if positioned:
            require(dest == fleet[k]["at"], "AV_POSITION")
        else:
            require(dest in _destinations(s, k), "AV_DESTINATION")
    require(sum(dest == "AWAY" for dest in s["orders"].values()) <= r["away_limit"],
            "AV_REMOTE_CAPACITY")
    require(all(type(s.get(k)) is list for k in ("hits", "shots", "losses")), "AV_LOG")
    raids = set()
    for hit in s["hits"]:
        require(type(hit) is dict and integer(hit.get("stage"), 1) and hit["stage"] <= s["stages"]
                and token(hit.get("ship")) and hit["ship"] in fleet
                and token(hit.get("at")) and (hit["at"] in _PORTS or hit["at"] in sea)
                and hit.get("kind") in ("air", "coast", "fixed", "chariot")
                and integer(hit.get("damage")), "AV_HIT")
        if hit["kind"] == "chariot":
            require(hit["at"] == "HOME", "ILLEGAL_AV_CHARIOT_SITE")
            raids.add(hit["stage"])
    require(len(raids) <= 1, "ILLEGAL_AV_REPEAT_RAID")


def validate_initial(s):
    require(s["stage"] == 1 and not any(s[k] for k in ("orders", "shots", "losses", "done")),
            "AV_START")


def _assigned(s):
    return s["orders"].keys() == _survivors(s)


def choices(s, actor):
    if actor != "CW" or s["done"]:
        return
    if not _assigned(s):
        for uid in sorted(_survivors(s) - s["orders"].keys()):
            for dest in _destinations(s, uid):
                yield "ASSIGN", [uid, dest]
        return
    fired = {shot["ship"] for shot in s["shots"] if shot["stage"] == s["stage"]}
    for uid in sorted(_survivors(s) - fired):
        u = s["ships"][uid]
        cell = s["sea"].get(u["at"])
        if cell and cell["coastal"]:
            yield "BARRAGE", [uid, u["at"]]
            if u["heavy"]:
                for h in sorted(cell["adjacent"]):
                    yield "BARRAGE", [uid, h]
    yield "END_FLEET", []


def _position(s):
    r = s["rules"]
    for uid, dest in s["orders"].items():
        u = s["ships"][uid]
        transit = u["at"] in _PORTS and dest in _PORTS and u["at"] != dest
        u["at"] = dest
        if dest in s["sea"]:
            u["debt"] += r["recovery"]
            u["sea"] += 1
        else:
            u["sea"] = 0
            if not transit:
                u["debt"] = max(0, u["debt"] - 1)
                u["cooldown"] = max(0, u["cooldown"] - 1)
        if dest == "HOME" and not transit and u["gun"] < u["maximum"]:
            u["progress"] += 1
            if u["progress"] == r["repair_period"]:
                u["progress"] = 0
                u["gun"] += 1
                if 2 * u["gun"] > u["maximum"]:
                    u["locked"] = False
        else:
            u["progress"] = 0
    for hit in s["hits"]:
        uid = hit["ship"]
        u = s["ships"][uid]
        if hit["stage"] != s["stage"] or u["at"] != hit["at"] or not u["gun"]:
            continue
        _damage(s,uid,hit["kind"],hit["damage"])


def _damage(s,uid,kind,amount):
    """Assigned exposure and a player-allocated loss share one sinking rule."""
    u = s["ships"][uid]
    require(uid in s["orders"] and u["gun"] and integer(amount),"AV_DAMAGE")
    loss = min(u["gun"],amount)
    u["gun"] -= loss
    if 2*u["gun"]<u["maximum"]:
        u["locked"] = True
    if not u["gun"]:
        u["progress"] = 0
        del s["orders"][uid]
    s["losses"].append(dict(stage=s["stage"],ship=uid,kind=kind,loss=loss))


def apply(s, actor, op, args, roll):
    if op == "ASSIGN":
        uid, dest = args
        s["orders"][uid] = dest
        if _assigned(s):
            _position(s)
    elif op == "BARRAGE":
        uid, target = args
        u = s["ships"][uid]
        divisor = 1 if target == u["at"] else s["rules"]["far_divisor"]
        s["shots"].append(dict(stage=s["stage"], ship=uid, target=target,
                               strength=str(Fraction(u["gun"], divisor))))
        u["cooldown"] = s["rules"]["barrage_wait"]
    else:
        s["orders"].clear()
        if s["stage"] == s["stages"]:
            s["done"] = True
        else:
            s["stage"] += 1


def observe(s, actor):
    view = dict(stage=s["stage"], done=s["done"], shots=deepcopy(s["shots"]))
    if actor == "CW":
        view["ships"] = {uid: deepcopy(u) | dict(actual_aa=str(aa(u)))
                         for uid, u in s["ships"].items()}
        view["orders"] = s["orders"].copy()
    return view
