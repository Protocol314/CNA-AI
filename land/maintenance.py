"""AF. A stopping stack with host-confirmed control through its repair window.

All damage in this slice remains at the stop location. Recovery transport and
changes of ownership are handled by salvage before using a separate workshop.
"""
from copy import deepcopy

from . import wear, workshop
from .kernel import SIDES, require, integer, token

name = "AF/stop-to-repair-v1"
FAMILY = {"truck": "TRUCK", "recon": "RECCE", "tank": "TANK", "sp": "GUN"}


def opening(*, side, at, weather, site, stocks, legs, chart, rules):
    config = dict(side=side, at=at, weather=weather, site=site, rules=rules)
    return deepcopy(dict(phase="STOP", side=side, config=config, stocks=stocks,
                         original={k: x["ready"] for k, x in stocks.items()}, legs=legs,
                         chart=chart, checks=[], chosen=[], work=None))


def validate(s):
    require(s["side"] in SIDES and s["config"]["side"] == s["side"]
            and s["phase"] in ("STOP", "ASSIGN", "WORK", "DONE"), "AF_PHASE")
    require(0 < len(s["stocks"]) <= 16 and s["stocks"].keys() == s["original"].keys()
            and len(s["chosen"]) <= len(s["checks"]), "AF_CHECKS")
    for j, row in enumerate(s["chosen"]):
        require(row in s["checks"][j]["choices"], "AF_APPORTION")
    for k, m in s["stocks"].items():
        require(token(k) and m["kind"] in FAMILY and integer(m["ready"]) and
                m["ready"] + sum(x.get(k, 0) for x in s["chosen"]) == s["original"][k],
                "AF_READY")
    if s["work"]:
        workshop.validate(s["work"])
        require(sum(s["work"]["initial"]) == sum(x["broken"] for x in s["checks"]),
                "AF_HANDOFF")


def observe(s, actor):
    out = {"phase": s["phase"]}
    if actor == s["side"]:
        out["stocks"] = s["stocks"]
        if s["work"]:
            out["repair"] = workshop.observe(s["work"], actor)
    return out


def choices(s, actor):
    if s["side"] != actor or s["phase"] == "DONE":
        return
    if s["phase"] == "STOP":
        yield "CHECK", []
    elif s["phase"] == "ASSIGN":
        for allocation in s["checks"][len(s["chosen"])]["choices"]:
            yield "DISTRIBUTE", [allocation]
    else:
        yield from workshop.choices(s["work"], actor)


def apply(s, actor, op, args, roll):
    if s["phase"] == "WORK":
        workshop.apply(s["work"], actor, op, args, roll)
        if s["work"]["done"]:
            s["phase"] = "DONE"
        return
    if op == "CHECK":
        s["stocks"], s["checks"] = wear.stop(s["stocks"], s["legs"], s["chart"], roll)
    else:
        require(op == "DISTRIBUTE", "AF_OPERATION")
        for key, n in args[0].items():
            s["stocks"][key]["ready"] -= n
        s["chosen"].append(args[0])
    if len(s["chosen"]) < len(s["checks"]):
        s["phase"] = "ASSIGN"
        return
    lots = []
    for k, m in sorted(s["stocks"].items()):
        broken = s["original"][k] - m["ready"]
        if broken:
            lots.append(dict(source=k, nation=m["nation"], family=FAMILY[m["kind"]],
                             kind=m["model"], n=broken, at=s["config"]["at"], owner=actor,
                             towed=False, attempted=False))
    if lots:
        s["work"] = workshop.opening(lots=lots, **s["config"])
        s["phase"] = "WORK"
    else:
        s["phase"] = "DONE"
