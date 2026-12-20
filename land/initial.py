"""BA. Full-length land development setup, isolated from unapproved source data.

inventory() is a non-playable review ledger. Only the separate fixture API
supports commands. Profile, sequence and initiative are bound before play.
"""
from copy import deepcopy
import re
import sys

from . import deployment
from .calendar import _date
from .initial_roster import _location, _SITE
from .kernel import SIDES, canonical, digest, integer, replay, require, token

name = "BA/group-five-v1"
_FIRST = [1,1]
_LAST = [111,3]
_LOCS = ("airfields","strips","basins","water")


def _hash(value):
    return type(value) is str and re.fullmatch("[0-9a-f]{64}", value) is not None


def _line(values, n, missing=False):
    require(type(values) is list and len(values) == n and
            all(integer(v) or missing and v is None for v in values), "BA_AMOUNT")


def _context(c):
    require(type(c) is dict and c.keys() == {"fleet","fleet_move","lanes","aa","port","radius",
            "dummies","malta","cw","initiative","first","last","fuel","maintenance"}, "BA_CONTEXT")
    for k, n in (("fleet",3),("aa",3),("radius",2),("dummies",2)):
        _line(c[k], n)
    lanes = c["lanes"]
    require(_date(c["first"]) and c["first"] == _FIRST and _date(c["last"]) and c["last"] == _LAST
            and _date(c["fleet_move"]) and c["initiative"] in SIDES
            and type(lanes) is list and lanes and all(integer(i,1) for i in lanes)
            and len(lanes) == len(set(lanes)) and integer(c["port"])
            and all(integer(c[k], 1) and c[k] <= 12 for k in ("malta","cw"))
            and c["fuel"] is True and c["maintenance"] is False, "BA_SPECIAL")


def _air(batch, remote):
    require(type(batch) is dict and type(batch["air"]) is list and batch["air"], "BA_AIR")
    _line(batch["pilots"], 2 if remote else 3)
    for row in batch["air"]:
        _line(row, 3 if remote else 2)
        require(row[1] <= row[0], "BA_READY")
    if remote:
        require(set(batch) == {"air","pilots","aa","capacity"} and integer(batch["aa"])
                and integer(batch["capacity"]) and sum(r[2] for r in batch["air"])
                <= batch["capacity"], "BA_OFF_MAP")
    else:
        require(set(batch) == {"air","pilots","land","sgsu","reserve","supply"}
                and integer(batch["sgsu"]), "BA_ON_MAP")


def _entries(rows, order, reading, surface):
    require(type(rows) is dict and rows and type(order) is list and all(map(token,order))
            and len(order) == len(rows) and set(order) == set(rows), "BA_ORDER")
    coords = {k for row in rows.values() for k in row["sites"] if _SITE.fullmatch(k)}
    require(type(surface) is dict and set(surface) == coords and all(v in ("LAND","COAST","HOLD")
            for v in surface.values()), "BA_TERRAIN")
    first = {}
    for side in SIDES:
        batch = reading[side]
        _air(batch, False)
        for k, width in (("supply",4),("reserve",3)):
            require(type(batch[k]) is list and batch[k], "BA_MATERIAL")
            for lot in batch[k]:
                _line(lot, width, k == "supply")
        keys = [key for key in order if rows[key]["side"] == side]
        require(keys and type(batch["land"]) is list and len(keys) == len(batch["land"]), "BA_LENGTH")
        for key, item in zip(keys, batch["land"], strict=True):
            sites = rows[key]["sites"]
            require(type(sites) is list and sites and all(map(token, sites)) and type(item) is list
                    and len(item) == 4, "BA_HEX")
            require(rows[key]["mode"] == _location(sites), "BA_MODE")
            fixed = rows[key]["mode"] == "SINGLE"
            require(not fixed or len(sites) == 1 and sites[0] in surface, "BA_COORD")
            require(item[0] == (sites[0] if fixed else None), "BA_JOIN")
            counts = item[1:]
            if counts == [None]*3:
                counts = None
            else:
                _line(counts,3)
            blocked = sorted({surface[s] for s in sites if surface.get(s) == "HOLD"})
            if not fixed:
                blocked.append("CHOICE_OR_ZONE")
            if counts is None:
                blocked.append("UNMARKED")
            first[key] = dict(side=side, sites=sites, counts=counts, blocked=blocked)
    require(first.keys() == rows.keys(), "BA_SIDES")
    return first


def inventory(*, rows, order, reading, context, surface, evidence):
    """Preserve source ordinal as row ID for heterogeneous stores and aircraft.

    COAST means some water in the printed hex, including rivers. It cannot
    establish a port, control, passage or initial deployment permission.
    """
    require(_hash(evidence) and type(reading) is dict and
            set(reading) == {*SIDES, "MT", *_LOCS}, "BA_EVIDENCE")
    _context(context)
    try:
        first = _entries(rows, order, reading, surface)
        _air(reading["MT"], True)
        for k in _LOCS:
            values = reading[k]
            require(type(values) is list and values and all(v is None or _SITE.fullmatch(v)
                    for v in values), "BA_FACILITY")
            numbered = [v for v in values if v]
            require(len(numbered) == len(set(numbered)), "BA_SITE_DUPLICATE")
    except (TypeError, KeyError, AttributeError) as exc:
        raise ValueError("BA_MISSING") from exc
    data = dict(phase="INITIAL_REVIEW", canonical=None, strict="BLOCKED", activated=False,
                evidence=evidence, order=order, surface=surface, first_line=first, assets=reading,
                special=context, unverified=["OOB","STACKING","ATTACHMENTS","AIR","LOGISTICS",
                                              "NAVAL","EDITION","PLACEMENT"])
    return deepcopy(data) | {"review":digest(data)}


def _window(w):
    require(type(w) is dict and set(w) == {"profile","start","end","initiative","provenance",
            "ranked","abstract","strict"} and w["profile"] == "DEV-CAMPAIGN"
            and _date(w["start"]) and w["start"] == _FIRST and _date(w["end"]) and w["end"] == _LAST
            and w["initiative"] in SIDES and _hash(w["provenance"]) and w["ranked"] is False
            and w["abstract"] is False and w["strict"] is False, "BA_PROFILE")


def opening(*, board, catalog, entries, pieces, plans, limits, trucks, initiative, provenance,
            approved=False):
    w = dict(profile="DEV-CAMPAIGN", start=_FIRST.copy(), end=_LAST.copy(), initiative=initiative,
             ranked=False, abstract=False, strict=False, provenance=provenance)
    c = dict(window=w, board=board, catalog=catalog, entries=entries, pieces=pieces,
             plans=plans, limits=limits, trucks=trucks, approved=approved)
    return deployment._project(deepcopy(c), {}, _window)


def validate(s):
    require(type(s) is dict and type(s.get("config")) is dict and set(s["config"]) == {
        "board","catalog","entries","pieces","plans","limits","trucks","approved","window"},
        "BA_PLAYABLE")
    require(canonical(s) == canonical(deployment._project(s["config"], s.get("picks"), _window)),
            "BA_SEAL")


def validate_initial(s):
    require(not s["picks"], "BA_RESTART")


choices = deployment.choices


def observe(s, actor):
    info = deployment.observe(s, actor)
    info["window"] = {k:v for k,v in info["window"].items() if k != "provenance"}
    return info


def apply(s, actor, op, args, roll):
    require((op,args) in choices(s, actor), "BA_ACTION")
    s.update(deployment._project(s["config"], s["picks"] | {actor:args[0]}, _window))


def handoff(start, seed, trace):
    """Verify both private submissions before passing a roster to the host."""
    end = replay(sys.modules[__name__], start, seed, trace).state
    require(end["phase"] == "READY", "UNRESOLVED_BA_PLACEMENT")
    w = end["config"]["window"]
    return dict(profile=w["profile"], strict=False, clock=w["start"], initiative=w["initiative"],
                units=end["placed"], board=end["config"]["board"], limits=end["config"]["limits"],
                source=w["provenance"], link=trace["tip"])
