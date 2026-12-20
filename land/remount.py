"""Next-OS slice for a single designated truck-borne unit after P2-AC.

Only the host quotes the fixture's fuel issue, loading cost, truck allowance
and a first leg. Supply routes and the next breakdown roll are separate windows.
"""
from .kernel import SIDES, integer, require, token

name = "AD/return-v1"


def opening(row, *, fuel, mount_cost, truck_cpa, links, designated=True, parent_present=True):
    s = {k: row[k] for k in ("side", "unit", "at", "parent", "initial", "required",
                              "ready", "returned", "broken", "destroyed", "cohesion")}
    s.update(phase="III.C.1", assigned=0, free=s["returned"], mounted=False,
             initial_fuel=fuel, fuel=fuel, issued=0, spent=0, bp=0, links=links,
             mount_cost=mount_cost, truck_cpa=truck_cpa, designated=designated,
             parent_present=parent_present, origin=s["at"])
    validate(s)
    return s


def validate(s):
    require(s["side"] in SIDES and all(token(s[k]) for k in ("unit", "at", "origin", "parent"))
            and s["phase"] in ("III.C.1", "III.G.1", "III.G.2", "STOP"), "AD_SCOPE")
    require(all(integer(s[k]) for k in ("initial", "required", "ready", "free", "broken",
            "destroyed", "assigned", "returned", "initial_fuel", "issued", "fuel",
            "spent", "mount_cost", "truck_cpa", "bp")) and s["required"] and s["truck_cpa"]
            and type(s["cohesion"]) is int, "AD_COUNTS")
    require(all(type(s[k]) is bool for k in ("mounted", "parent_present", "designated")),
            "AD_AUTHORITY")
    require(s["ready"] + s["free"] + s["destroyed"] + s["broken"] == s["initial"]
            and s["assigned"] + s["free"] == s["returned"] and s["assigned"] <= s["ready"],
            "AD_BALANCE")
    require(s["initial_fuel"] == s["fuel"] + s["issued"] and s["issued"] <= s["assigned"]
            and s["spent"] <= s["truck_cpa"], "AD_BUDGET")
    require(not s["mounted"] or s["ready"] >= s["required"], "AD_CAPACITY")
    require(not (s["assigned"] or s["mounted"]) or (s["designated"] and s["parent_present"]),
            "AD_OWNERSHIP")
    require(type(s["links"]) is list and all(type(r) is list and len(r) == 4 and
            token(r[0]) and token(r[1]) and r[0] != r[1] and integer(r[2], 1)
            and integer(r[3]) for r in s["links"]), "AD_LINK")
    require(len({(r[0], r[1]) for r in s["links"]}) == len(s["links"]), "AD_DUPLICATE_LINK")
    if s["phase"] == "III.G.2":
        require(s["mounted"] and s["issued"] == s["assigned"] and
                [s["origin"], s["at"], s["spent"]-s["mount_cost"], s["bp"]] in s["links"],
                "AD_MOVEMENT")
    else:
        require(s["origin"] == s["at"] and not s["bp"] and
                s["spent"] == (s["mount_cost"] if s["mounted"] else 0), "AD_ORIGIN")


def observe(s, actor):
    return dict(phase=s["phase"], units=[{k: s[k] for k in
                ("unit", "at", "ready", "free", "spent", "mounted", "fuel", "issued")}]
                if actor == s["side"] else [])


def choices(s, actor):
    if actor != s["side"]:
        return
    if s["phase"] == "III.C.1":
        if s["designated"] and s["parent_present"] and not s["mounted"]:
            for n in range(1, 1 + min(s["free"], s["required"]-s["ready"])):
                yield "ASSIGN", [n]
            if s["ready"] >= s["required"] and s["mount_cost"] <= s["truck_cpa"]:
                yield "MOUNT", []
        need = s["assigned"]-s["issued"]
        if 0 < need <= s["fuel"]:
            yield "ISSUE", []
        yield "END_ORG", []
    elif s["phase"] == "III.G.1":
        if s["mounted"] and s["issued"] == s["assigned"]:
            for origin, dest, cp, _ in s["links"]:
                if s["at"] == origin and cp + s["spent"] <= s["truck_cpa"]:
                    yield "MOVE", [dest]
        yield "HOLD", []


def apply(s, actor, op, args, roll):
    if op == "ASSIGN":
        s["assigned"] += args[0]
        s["free"] -= args[0]
        s["ready"] += args[0]
    elif op == "ISSUE":
        s["fuel"] -= s["assigned"]-s["issued"]
        s["issued"] = s["assigned"]
    elif op == "MOUNT":
        s["mounted"] = True
        s["spent"] = s["mount_cost"]
    elif op == "END_ORG":
        s["phase"] = "III.G.1"
    elif op == "MOVE":
        _, s["at"], cost, s["bp"] = next(r for r in s["links"]
                                           if r[:2] == [s["at"], args[0]])
        s["spent"] += cost
        s["phase"] = "III.G.2"
    else:
        require(op == "HOLD", "AD_ACTION")
        s["phase"] = "STOP"
