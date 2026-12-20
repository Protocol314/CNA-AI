"""AZ. Replay a READY deployment into AJ for a bounded no-action timing test.

The clock does not process reinforcements, resource changes or victory.
Initial CPA, motor transport allowances and initiative ratings are explicit
host-owned fixture data. Receiving stock never changes motorization here.
"""
from copy import deepcopy

from . import deployment, orders, scenarios
from .kernel import SIDES, canonical, digest, integer, replay, require

name = "AZ/short-clock-v1"
_FIELDS = {"side","parent","size","cpa","transport","cohesion","spent","training"}
_CONFIG = {"initial","seed","receipt","units","rules","ratings","reserve_dp"}
_ORDER = {"units","rules","offers","cycles","ratings","reserve_dp","gt","os","cycle",
          "portion","scores","winner","first","active","reserve","used","attacks","released","phase"}
_RULES = {"bonus_limit","collapse","idle_gain","vacate_gain","static_cpa"}


def _turn(c, window, index, units, previous=""):
    slot = scenarios.at(window, index)
    gt, os = slot["date"]
    turn = orders.opening(units, c["rules"], {}, cycles=1, preset="",
                          ratings=c["ratings"][str(gt)], reserve_dp=c["reserve_dp"], gt=gt)
    turn["os"] = os
    holder = slot["initiative"]
    if holder == "NORMAL":
        holder = previous if os > 1 else ""
    if holder in SIDES:
        turn.update(phase="FIRST", winner=holder)
    return turn


def opening(initial, seed, receipt, units, rules, ratings, reserve_dp):
    end = replay(deployment, initial, seed, receipt).state
    require(end["phase"] == "READY", "AZ_NOT_READY")
    window = end["config"]["window"]
    require(type(rules) is dict and rules.keys() == _RULES and
            all(type(n) is int for n in rules.values()) and integer(reserve_dp, 1), "AZ_RULES")
    require(type(units) is dict and units.keys() == end["placed"].keys(), "AZ_COHORT")
    for k,u in units.items():
        p = end["placed"][k]
        require(type(u) is dict and set(u) == _FIELDS and u["side"] == p["side"]
                and integer(u["size"]) and u["size"] == p["stack"]
                and (p["motor"] or u["transport"] is None)
                and u["parent"] == (p["parent"] or None) and u["spent"] == "0", "AZ_COHORT")
    turns = range(window["start"][0], window["stop"][0]+1)
    require(type(ratings) is dict and ratings.keys() == set(map(str, turns))
            and all(type(v) is dict and set(v) == set(SIDES)
                    and all(type(n) is int for n in v.values()) for v in ratings.values()),
            "AZ_RATINGS")
    c = deepcopy(dict(initial=initial, seed=seed, receipt=receipt, units=units,
                      rules=rules, ratings=ratings, reserve_dp=reserve_dp))
    return dict(config=c, seal=digest(c), window=window, index=0,
                turn=_turn(c, window, 0, deepcopy(units)))


def validate_initial(s):
    require(canonical(s) == canonical(opening(**s["config"])), "AZ_CLOCK_REPLAY")


def validate(s):
    require(type(s) is dict and s.keys() == {"config","seal","turn","window","index"}
            and type(s["turn"]) is dict and s["turn"].keys() == _ORDER and integer(s["index"])
            and type(s["config"]) is dict and s["config"].keys() == _CONFIG
            and type(s["config"]["ratings"]) is dict
            and s["seal"] == digest(s["config"]),
            "AZ_CLOCK_STATE")
    turn = s["turn"]
    slot = scenarios.at(s["window"], s["index"])
    require(type(turn["rules"]) is dict and turn["rules"].keys() == _RULES
            and canonical(turn["rules"]) == canonical(s["config"]["rules"])
            and type(turn["units"]) is dict and all(type(u) is dict and u.keys() == _FIELDS
                for u in turn["units"].values()) and type(turn["ratings"]) is dict
            and canonical(turn["ratings"]) == canonical(s["config"]["ratings"].get(str(turn["gt"])))
            and turn["offers"] == {} and turn["cycles"] == 1, "AZ_CLOCK_BINDING")
    require([turn["gt"], turn["os"]] == slot["date"] and
            (turn["phase"] != "DONE" or slot["final"]), "AZ_CLOCK_DATE")
    orders.validate(turn)


def choices(s, actor):
    yield from orders.choices(s["turn"], actor)


def observe(s, actor):
    return orders.observe(s["turn"], actor) | dict(index=s["index"], profile="DEV-SHORT")


def apply(s, actor, op, args, roll):
    t = s["turn"]
    close = op == "END" and t["portion"] == 1
    current_os = t["os"]
    orders.apply(t, actor, op, args, roll)
    if close:
        if s["index"]+1 == s["window"]["length"]:
            t.update(os=current_os, phase="DONE")
        else:
            s["index"] += 1
            s["turn"] = _turn(s["config"], s["window"], s["index"], t["units"], t["winner"])
