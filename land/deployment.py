"""AZ. Short-scenario land placements on a single approved atlas fragment.

Each player chooses one complete host-reviewed plan. Simultaneous submission
and a stop on conflicting occupation are DEV conventions. No initiative,
campaign orders, fuel, refit or combat is inferred from these plans.
"""
from collections import Counter
from copy import deepcopy

from . import atlas, roster, scenarios
from .kernel import SIDES, canonical, digest, integer, require, token


name = "AZ/short-setup-v1"
_PIECE = {"physical","kind","stack","motor","on_route","combat"}


def _lot(amounts):
    require(type(amounts) is dict and amounts and
            all(k in ("light", "medium", "heavy") and integer(v, 1)
                for k, v in amounts.items()), "AZ_TRUCKS")
    return amounts.items()


def _place(c, units, side, plan):
    own = {k:u for k,u in units.items() if u["side"] == side}
    roots = {k for k,u in own.items() if not u["parent"]}
    require(roots and type(plan) is dict and set(plan) == {"at","loads"}
            and type(plan["at"]) is dict and plan["at"].keys() == roots
            and type(plan["loads"]) is dict and plan["loads"].keys() <= own.keys(),
            "AZ_DEPLOY_PLAN")
    stock = Counter()
    for site, amounts in c["trucks"][side].items():
        for k, n in _lot(amounts):
            stock[site, k] = n
    placed, used = {}, Counter()
    for uid, row in own.items():
        root = uid
        while own[root]["parent"]:
            root = own[root]["parent"]
        site = plan["at"][root]
        require(token(site) and site in row["sites"], "AZ_DEPLOY_SITE")
        if uid in plan["loads"]:
            for k, n in _lot(plan["loads"][uid]):
                used[site, k] += n
        placed[uid] = c["pieces"][uid] | dict(side=side, size=row["level"], at=site,
                        parent=row["parent"], assigned=row["assigned"], over=row["over"],
                        trucks=plan["loads"].get(uid, {}))
    require(used == stock, "AZ_FIRST_LINE")
    atlas.placement(c["board"], placed, c["limits"]["route"], c["limits"]["companies"])
    return placed


def _compile(c, check_window=scenarios.validate):
    check_window(c["window"])
    limits = c["limits"]
    require(type(limits) is dict and set(limits) == {"route","companies"}
            and all(integer(k) for k in limits.values()), "AZ_STACK_SETTINGS")
    units = roster.expand(c["catalog"], c["entries"], approved=c["approved"])
    roster.guard(units, units)
    cells, _ = atlas._checked(c["board"])
    require(type(c["pieces"]) is dict and c["pieces"].keys() == units.keys(), "AZ_MATERIAL")
    physical = set()
    for uid, p in c["pieces"].items():
        require(type(p) is dict and p.keys() == _PIECE and token(p["physical"])
                and p["physical"] not in physical and p["kind"] in ("line","hq","aa")
                and integer(p["stack"]) and all(type(p[k]) is bool for k in
                ("motor","on_route","combat")), "AZ_COUNTER")
        physical.add(p["physical"])
        require(set(units[uid]["sites"]) <= cells.keys(), "UNRESOLVED_AZ_MAP")
    for uid, u in units.items():
        require(not u["parent"] or c["pieces"][uid]["on_route"]
                == c["pieces"][u["parent"]]["on_route"], "UNRESOLVED_AZ_ROUTE")
    plans, stock = c["plans"], c["trucks"]
    require(all(type(d) is dict and set(d) == set(SIDES) and
                all(type(v) is dict for v in d.values()) for d in (plans,stock)), "AZ_PLANS")
    choices_by_side = {}
    for side in SIDES:
        require(plans[side] and all(token(k) for k in plans[side]), "AZ_OPTIONS")
        choices_by_side[side] = {k:_place(c, units, side, p) for k,p in plans[side].items()}
    return units, choices_by_side


def _project(c, picks, check_window=scenarios.validate):
    units, plans = _compile(c, check_window)
    require(type(picks) is dict and picks.keys() <= plans.keys()
            and all(token(k) and k in plans[side] for side,k in picks.items()), "AZ_SELECTION")
    phase, placed, reason = "SETUP", {}, ""
    if len(picks) == len(SIDES):
        a, b = [plans[side][picks[side]] for side in SIDES]
        if {u["at"] for u in a.values()} & {u["at"] for u in b.values()}:
            phase, reason = "BLOCKED", "UNRESOLVED_AZ_OCCUPATION"
        else:
            placed = a | b
            atlas.placement(c["board"], placed, c["limits"]["route"], c["limits"]["companies"])
            phase = "READY"
    # The digest detects config drift after host review. It is not a signature.
    return dict(config=c, seal=digest(c), roster=units, picks=picks, placed=placed,
                phase=phase, reason=reason)


def opening(window, board, catalog, entries, pieces, plans, limits, trucks, *, approved=False):
    config = dict(window=window, board=board, catalog=catalog, entries=entries, pieces=pieces,
                  plans=plans, limits=limits, trucks=trucks, approved=approved)
    return _project(deepcopy(config), {})


def validate(s):
    c = s.get("config")
    require(type(c) is dict and set(c) == {"window","board","catalog","entries","pieces",
            "plans","limits","trucks","approved"} and
            canonical(s) == canonical(_project(c, s.get("picks"))), "AZ_SNAPSHOT")


def validate_initial(s):
    require(not s["picks"], "AZ_GENESIS")


def choices(s, actor):
    if s["phase"] == "SETUP" and actor not in s["picks"]:
        for key in sorted(s["config"]["plans"][actor]):
            yield "PLACE", [key]


def observe(s, actor):
    def mine(key):
        return {k:u for k,u in s[key].items() if u["side"] == actor}
    return dict(window=s["config"]["window"], phase=s["phase"], reason=s["reason"],
                plans=s["config"]["plans"][actor], selected=s["picks"].get(actor),
                roster=mine("roster"), placed=mine("placed"))


def apply(s, actor, op, args, roll):
    require(actor in SIDES and (op, args) in choices(s, actor), "AZ_ILLEGAL")
    s.update(_project(s["config"], s["picks"] | {actor:args[0]}))
