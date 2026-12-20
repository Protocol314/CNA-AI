"""BE. Replayable two-sided short trials on the linked land machinery.

A short deadline can close an incomplete cohort. It never produces a
Group Five victory, base-game qualification or a ranked observation.
"""
from copy import deepcopy

from . import campaign, deployment, operations as ops, scenarios, short_victory
from .kernel import SIDES, canonical, replay, require

name = "BE/short-v1"


def window(s):
    return s["config"]["setup"]["config"]["window"]


def _holder(slot, prior=""):
    choice = slot["initiative"]
    if choice in SIDES:
        return choice
    return prior if choice == "NORMAL" and slot["date"][1] > 1 else ""


def opening(*,setup,seed,receipt,spec,assessment=None):
    end = replay(deployment,setup,seed,receipt).state
    require(end["phase"] == "READY","UNRESOLVED_BE_PLACEMENT")
    w = end["config"]["window"]
    scenarios.validate(w)
    require(w["mode"] == "COMBINED" and type(spec) is dict and spec.get("outcome") is None
            and type(spec.get("ratings")) is dict and spec["ratings"].keys() ==
            {str(i) for i in range(w["start"][0],w["stop"][0]+1)}, "BE_SEPARATION")
    if assessment is not None:
        require(w["case"] in scenarios.CASES and type(assessment) is dict and
                assessment.keys() == {"config","facts"} and type(assessment["config"]) is dict
                and type(assessment["facts"]) is dict and assessment["facts"].keys() ==
                end["placed"].keys(),"BE_ASSESSMENT")
        short_victory.validate(w["case"],assessment["config"])
        require(set(assessment["config"]["sites"]) == end["config"]["board"]["cells"].keys(),
                "BE_OBJECTIVES")
        keys = {"supply"} if w["case"] in ("60.22","60.23") else (
            {"brigade","exempt"} if w["case"] == "63.91" else set())
        require(all(type(x) is dict and x.keys() <= keys for x in assessment["facts"].values()),
                "BE_OUTCOME_OVERRIDE")
        if "supply" in keys:
            for row in assessment["facts"].values():
                paths = row.get("supply",{})
                require(type(paths) is dict and set(paths) <= set(assessment["config"]["sites"])
                        and all(type(tags) is list for tags in paths.values()),"BE_SITE_EVIDENCE")
    c = deepcopy(dict(setup=setup,seed=seed,receipt=receipt,spec=spec,assessment=assessment))
    hand = dict(units=end["placed"],board=end["config"]["board"],limits=end["config"]["limits"],
                link=receipt["tip"])
    slot = scenarios.at(w,0)
    try:
        s = ops._create(c,hand,profile=w["profile"],date=slot["date"],holder=_holder(slot),via=[])
    except (KeyError,TypeError,AttributeError,IndexError) as exc:
        raise ValueError("BE_SCHEMA") from exc
    campaign._begin(s)
    s["assessment"] = None
    validate(s)
    return s


def validate_initial(s):
    require(canonical(s) == canonical(opening(**s["config"])), "BE_REPLAY_ONLY")


def _assess(s):
    proof = s["config"]["assessment"]
    if proof is None:
        return dict(status="UNRESOLVED",reason="UNRESOLVED_BE_INVENTORY",result=None)
    pieces = {}
    for k,p in s["positions"].items():
        row = proof["facts"][k].copy()
        if "supply" in row and p["combat"]:
            if p["at"] not in row["supply"]:
                return dict(status="UNRESOLVED",reason="UNRESOLVED_BE_ROUTE",result=None)
            row["supply"] = row["supply"][p["at"]]
        if "brigade" in row and s["losses"][k]:
            return dict(status="UNRESOLVED",reason="UNRESOLVED_BE_GRADE",result=None)
        pieces[k] = dict(site=p["at"],side=p["side"],combat=p["combat"],
                         toe=s["stats"][k]["toe"],ready=s["stats"][k]["ready"]) | row
    try:
        result = short_victory.evaluate(window(s)["case"],proof["config"],pieces)
    except ValueError as exc:
        if not str(exc).startswith("UNRESOLVED_"):
            raise
        return dict(status="UNRESOLVED",reason=str(exc),result=None)
    return dict(status="DEV",reason="",result=result)


def validate(s):
    require(type(s) is dict and s.get("profile") == "DEV-SHORT" and s.get("terminal") is None
            and s.get("status") in ("RUNNING","BLOCKED","SHORT_COMPLETE"), "BE_PROFILE")
    w = window(s)
    scenarios.validate(w)
    campaign._validate(s,w["start"],w["stop"])
    t = s["turn"]
    if s["status"] == "SHORT_COMPLETE":
        slot = scenarios.at(w,w["length"]-1)
        require([t["gt"],t["os"]] == w["stop"] and t["first"] == t["active"] == ""
                and t["winner"] == s["last"]["holder"] and s["via"][-1:] == ["SHORT_LIMIT"]
                and (slot["initiative"] not in SIDES or slot["initiative"] == t["winner"]),
                "BE_FINAL_ROLES")
        require(s["completed"] == w["length"] and s["date"] == w["stop"] and
                s["node"] == "SHORT_LIMIT" and s["turn"]["phase"] == "DONE" and
                s["turn"]["os"] == w["stop"][1] and canonical(s["assessment"]) == canonical(_assess(s)),
                "BE_END")
    else:
        require(s["assessment"] is None and s["completed"] < w["length"], "BE_NOT_YET")
        slot = scenarios.at(w,s["completed"])
        if slot["initiative"] == "NORMAL" and slot["date"][1] > 1:
            require(t["winner"] == s["last"]["holder"], "BE_CARRY_HOLDER")
        require(s["date"] == slot["date"] and (slot["initiative"] not in SIDES or
                s["turn"]["winner"] == slot["initiative"]), "BE_SLOT")


def _advance(s):
    w = window(s)
    if s["completed"] == w["length"]:
        s["turn"].update(os=w["stop"][1],phase="DONE")
        ops._go(s,"SHORT_LIMIT","SHORT_LIMIT")
        s.update(status="SHORT_COMPLETE",assessment=_assess(s))
        return
    slot = scenarios.at(w,s["completed"])
    holder = _holder(slot,s["turn"]["winner"])
    campaign._clear(s)
    s["date"] = slot["date"]
    s["turn"] = ops._turn(s["config"]["spec"],s["turn"]["units"],*s["date"],holder)
    ops._go(s,"III.A" if holder else "I","SHORT_NEXT")
    require(campaign._carry(s) == s["last"]["carry"],"BE_CARRY")


choices = ops.choices


def observe(s,actor):
    w = window(s)
    return ops.observe(s,actor) | dict(case=w["case"],stop=w["stop"],mode=w["mode"])


def apply(s,actor,op,args,roll):
    campaign._execute(s,actor,op,args,roll,_advance)
