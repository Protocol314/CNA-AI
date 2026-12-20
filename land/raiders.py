"""AU. One raider in a supplied approach window, ending on raid, loss or stop.

Edges are prequoted by the host. Each pool is homogeneous. Movement and
targets outside this window require a new adjudicated position and calendar.
"""
from .kernel import SIDES, canonical, integer, require, token
from .terrain import number

name = "AU/raider-v1"
KINDS = ("field", "planes", "dump", "convoy", "pipe")


def form(donor, rules, *, turn, lost, active, cap):
    """Return the reduced donor for one available, host-identified counter."""
    require(integer(turn, 1) and turn <= 111 and integer(cap, 1) and integer(active) and active < cap
            and integer(rules.get("delay"), 1) and (lost is None or
            integer(lost, 1) and turn - lost >= rules["delay"]), "AU_COOLDOWN")
    require(donor.get("side") in SIDES and donor.get("maximum") is True
            and donor.get("kind") in ("recon", "armored_recon", "armored_car")
            and integer(donor.get("steps"), 1), "AU_DONOR")
    if donor["side"] == "AX":
        require(donor.get("nation") == "DE" and donor["kind"] != "recon", "AU_DSA")
    return dict(donor, steps=donor["steps"]-1)


def spot(rules, die, *, enemy_entry, available, tried):
    require(integer(die, 1) and die <= 6 and type(enemy_entry) is bool and tried is False
            and integer(rules.get("spot"), 1) and rules["spot"] <= 6
            and integer(rules.get("search"), 1), "AU_SEARCH")
    left = number(available) - (rules["search"] if enemy_entry else 0)
    require(left >= 0, "ILLEGAL_AU_SEARCH")
    return dict(spotted=die == rules["spot"], remaining=str(left))


def opening(*, side, at, turn, rules, sites, legs, supplied=False, final=True, hidden=False):
    require(side in SIDES and integer(turn, 1) and turn <= 111 and type(hidden) is bool
            and type(supplied) is bool and type(final) is bool
            and type(sites) is dict and token(at) and at in sites, "AU_POSITION")
    require(type(rules) is dict and all(integer(rules.get(k), 1) for k in
            ("allowance", "cost", "ammo", "fuel", "fraction", "spot", "fatal", "search"))
            and max(rules["spot"], rules["fatal"]) <= 6 and type(rules.get("limits")) is dict
            and all(integer(rules["limits"].get(k), 1) and rules["limits"][k] <= 6
                    for k in KINDS) and all(rules["limits"][k] < rules["fatal"]
                                           for k in ("planes", "dump")), "AU_TABLE")
    for key, cell in sites.items():
        require(token(key) and type(cell) is dict and all(type(cell.get(k, False)) is bool for k
                in ("dummy", "major", "zoc", "occupied", "water", "escorted", "used"))
                and all(integer(cell.get(k, 0)) for k in
                        (*KINDS, "guards", "ammo", "fuel", "replacements"))
                and cell.get("replacements", 0) <= cell.get("convoy", 0)
                and cell.get("pipe", 0) <= 1 and (not cell.get("dummy") or cell.get("dump")),
                "AU_SITE")
    require(type(legs) is list and all(type(row) is list and len(row) == 3
            and token(row[0]) and token(row[1]) and row[0] in sites and row[1] in sites
            and row[0] != row[1] and number(row[2]) > 0 for row in legs)
            and len({tuple(row[:2]) for row in legs}) == len(legs), "AU_EDGE")
    return dict(side=side, at=at, turn=turn, rules=rules, sites=sites, legs=legs, final=final,
                supplied=supplied, spent="0", hidden=hidden, visible=not hidden,
                notices=0, alive=True, done=False,
                hold=None, rolls=[], dummy=None, target=None)


def validate_initial(s):
    require(canonical(s) == canonical(opening(**{k:s[k] for k in
            ("side", "at", "turn", "rules", "sites", "legs", "supplied", "final", "hidden")})),
            "AU_INITIAL")


def validate(s):
    require(number(s["spent"]) <= s["rules"]["allowance"] and s["at"] in s["sites"]
            and all(integer(c.get(k, 0)) for c in s["sites"].values()
                    for k in (*KINDS, "fuel", "ammo")) and (s["alive"] or s["done"])
            and (not s["hold"] or s["done"]), "AU_ACCOUNT")


def _targets(cell):
    if cell.get("major"):
        return
    if cell.get("dump"):
        yield "dump"
    if cell.get("guards"):
        return
    field = cell.get("field") and not cell.get("used")
    if field:
        yield "field"
    if cell.get("planes"):
        yield "planes"
        if field:
            yield "both"
    if cell.get("pipe"):
        yield "pipe"
    if cell.get("convoy") and not cell.get("escorted"):
        yield "convoy"


def choices(s, actor):
    if actor != s["side"] or s["done"]:
        return
    here, r = s["sites"][s["at"]], s["rules"]
    if not s["supplied"] and here.get("water") and all(
            here.get(k, 0) >= r[k] for k in ("ammo", "fuel")):
        yield "DRAW", []
    if s["supplied"]:
        for start, dest, price in s["legs"]:
            spare = r["allowance"] - number(s["spent"]) - number(price)
            if start != s["at"] or spare < 0:
                continue
            cell = s["sites"][dest]
            if not (cell.get("occupied") or cell.get("guards") or
                    any(cell.get(k) for k in KINDS if k != "pipe")):
                yield "MOVE", [dest]
            # Spotting versus a simultaneous raid in enemy control remains open.
            if not cell.get("zoc"):
                for kind in _targets(cell):
                    if spare >= r["cost"]*(1 + (kind == "both")):
                        yield "RAID", [dest, kind]
    yield "END", []


def observe(s, actor):
    if actor != s["side"]:
        public = dict(at=s["at"], alive=s["alive"]) if s["visible"] else {}
        return dict(public, notices=s["notices"])
    out = {k:s[k] for k in ("at", "spent", "supplied", "alive", "done", "hold", "target")}
    if s["dummy"] is not None:
        out["dummy"] = s["dummy"]
    return out


def _raid(s, kind, die):
    c, r = s["sites"][s["at"]], s["rules"]
    guarded = c.get("guards", 0)
    if kind == "dump" and guarded:
        score = die() + die()
        if score == guarded:
            s["hold"] = "UNRESOLVED_AU_GUARD_TIE"
            return
        if score < guarded:
            s["alive"] = False
            return
    if kind == "convoy" and c.get("replacements"):
        if c["replacements"] == c["convoy"]:
            s["alive"] = False
        else:
            s["hold"] = "UNRESOLVED_AU_MIXED_CARGO"
        return
    if kind == "field":
        c["used"] = True
    d = die()
    if d == r["fatal"] and (kind == "planes" or kind == "dump" and guarded):
        s["alive"] = False
        return
    if kind == "dump":
        s["dummy"] = c.get("dummy", False)
        if s["dummy"]:
            return
    if d <= r["limits"][kind]:
        if kind in ("dump", "planes"):
            loss, remainder = divmod(c[kind], r["fraction"])
            if remainder:
                s["hold"] = "UNRESOLVED_AU_FRACTION"
                return
        else:
            loss = 1
        c[kind] -= loss


def apply(s, actor, op, args, roll):
    def die():
        d = roll(6)
        s["rolls"].append(d)
        return d

    r = s["rules"]
    if op == "DRAW":
        for k in ("ammo", "fuel"):
            s["sites"][s["at"]][k] -= r[k]
        s["supplied"] = True
        return
    if op == "END":
        s["done"] = True
        if s["final"] and not s["supplied"] and not s["sites"][s["at"]].get("water"):
            s["alive"] = False
        return
    end = args[0]
    price = next(number(v) for a, b, v in s["legs"] if a == s["at"] and b == end)
    s["at"], s["spent"] = end, str(number(s["spent"])+price)
    if op == "MOVE":
        exposed = False
        if s["sites"][end].get("zoc"):
            s["notices"] += 1
            exposed = spot(r, die(), enemy_entry=False, available=0, tried=False)["spotted"]
        s["visible"] = bool(exposed)
        if exposed:
            s.update(alive=False, done=True)
        return
    target = args[1]
    s.update(visible=True, target=target, done=True)
    for kind in (["field", "planes"] if target == "both" else [target]):
        s["spent"] = str(number(s["spent"]) + r["cost"])
        _raid(s, kind, die)
