"""AP. Organization-time absorption followed by the OS training receipt.

Only certified, assigned stocks already at their destination can be spent.
The end receipt includes later CP expenditures supplied by the host. It
cannot feed a graduation back into the earlier organization window.
"""
from copy import deepcopy
from fractions import Fraction
from . import accounts, instruction
from .kernel import SIDES, canonical, integer, token, require

name = "AP/refit-v1"
_ACCEPTS = {"infantry":"infantry", "hq":"infantry", "engineer":"infantry",
            "tank":"tank", "gun":"gun", "recon":"recon"}


def opening(units, points, rules, actor, schools):
    s = dict(units=units, points=points, rules=rules, actor=actor, schools=schools,
             receipts=[], log=[], transfers=[], phase="ORG",
             balance={k:p["count"] for k,p in points.items()})
    require(actor in SIDES and type(schools) is dict and {} in schools.values()
            and all(token(k) and type(v) is dict for k, v in schools.items()), "AP_SCHOOL")
    require(all(integer(rules[k], 1) for k in ("block", "cost", "hq_points", "hq_strength"))
            and type(rules["required"]) is list and len(rules["required"]) == 2
            and all(integer(n, 1) for n in rules["required"])
            and rules["required"][0] <= rules["required"][1], "AP_RATES")
    require(all(u["side"] == actor for u in [*units.values(), *points.values()]), "AP_OWNER")
    for plan in schools.values():
        require(all(token(k) and type(v) is str for k, v in plan.items()), "AP_ENROLLMENT")
    for k, u in units.items():
        for relation in ("assigned", "attached"):
            node, seen = k, set()
            while node is not None:
                require(node in units and node not in seen, "AQ_ATTACHMENT_CHAIN")
                seen.add(node)
                node = units[node].get(relation)
        require(u["kind"] in _ACCEPTS and u.get("attached") != k and u.get("assigned") != k
                and type(u.get("withdrawn", False)) is bool,
                "AP_KIND")
        accounts._points["allowance"](_account(u), rules)
        if "cadre" in u:
            keys = u["cadre"]
            require(u["kind"] == "hq" and type(keys) is list and keys and k not in keys
                    and all(token(j) for j in keys) and len(set(keys)) == len(keys), "AP_CADRE")
    for r in points.values():
        require(r["to"] in units and r["kind"] == _ACCEPTS[units[r["to"]]["kind"]], "AP_DESTINATION")
    validate(s)
    return s


def _account(u):
    return accounts._points["Account"](u["cpa"], u["cohesion"], accounts._cost(u["spent"]), u["training"])


def validate(s):
    instruction.validate(s["units"], s["points"], s["rules"])
    remaining = s["balance"].copy()
    for row in s["receipts"]:
        remaining[row["stock"]] -= row["count"]
    require(all(n >= 0 for n in remaining.values()) and {k:n for k,n in remaining.items() if n}
            == {k:p["count"] for k,p in s["points"].items()}, "AP_INVENTORY")


def validate_initial(s):
    require(canonical(s) == canonical(opening(**{k:s[k] for k in
            ("units", "points", "rules", "actor", "schools")})), "AP_USE_REPLAY")


def _eligible(s, key, hq):
    keys = hq.get("cadre", [])
    eligible = [u for k, u in s["units"].items() if k in keys and u["steps"]
                and not u.get("withdrawn") and u.get("attached") is None
                and u.get("assigned") in (None, key)]
    a, b = s["rules"]["required"]
    return bool(keys) and len(eligible)*b >= len(keys)*a


def _post(s, k, count, rebuild):
    p = s["points"][k]
    rules, units = s["rules"], s["units"]
    j = p["to"]
    u = units[j]
    require(accounts._cost(p["spent"]) <= u["cpa"], "UNRESOLVED_AQ_POINT_COLLAPSE")
    require(p["kind"] == _ACCEPTS[u["kind"]] and p["at"] == u["at"] and p["trained"]
            and p["count"] >= count and not u["training"], "AP_UNAVAILABLE")
    if rebuild:
        require(not u["steps"] and u["kind"] == "hq" and _eligible(s, j, u), "AP_NO_CADRE")
        increase = rules["hq_strength"]
    else:
        require(u["steps"] and count % rules["block"] == 0, "UNRESOLVED_AP_PARTIAL")
        increase = count
    require(u["steps"]+increase <= u["maximum"], "AP_MAXIMUM")
    parent = u.get("attached")
    require(parent is None or parent in units and units[parent]["steps"] and not units[parent].get("withdrawn")
            and units[parent]["at"] == u["at"], "UNRESOLVED_AP_PARENT")
    require(count % rules["block"] == 0, "UNRESOLVED_AP_ODD")
    due = count//rules["block"] * rules["cost"]
    billed = [j] if parent is None else [j, parent]
    for key in billed:
        row = units[key]
        before = _account(row)
        require(not before.training and not accounts._points["incapacitated"](before, rules), "AP_INACTIVE")
        after = accounts._points["spend"](before, Fraction(due), rules, movement=False)
        row.update(cohesion=after.cohesion, spent=str(after.spent))
    u["steps"] += increase
    p["count"] -= count
    if not p["count"]:
        del s["points"][k]
    s["receipts"].append(dict(stock=k, unit=j, count=count, strength=increase, billed=billed, cp=due))


def choices(s, actor):
    if s["phase"] != "ORG" or actor != s["actor"]:
        return
    if any(accounts._cost(p["spent"]) > s["units"][p["to"]]["cpa"] for p in s["points"].values()):
        yield "HOLD", []
        return
    for k, p in sorted(s["points"].items()):
        u = s["units"][p["to"]]
        if u.get("withdrawn") or not u["steps"] and (u["kind"] != "hq" or not _eligible(s, p["to"], u)):
            targets = [j for j, v in sorted(s["units"].items()) if v["steps"]
                       and not v.get("withdrawn") and _ACCEPTS[v["kind"]] == p["kind"]
                       and accounts._cost(p["spent"]) <= v["cpa"]]
            if not targets:
                yield "HOLD", []
            for j in targets:
                yield "RETARGET", [k, j]
            return
    for k, p in sorted(s["points"].items()):
        u = s["units"][p["to"]]
        restore = not u["steps"]
        block = s["rules"]["block"]
        amounts = [s["rules"]["hq_points"]] if restore else range(
            block, min(p["count"], u["maximum"]-u["steps"])+1, block)
        for n in amounts:
            try:
                _post(deepcopy(s), k, n, restore)
            except ValueError:
                continue
            yield ("REBUILD", [k]) if restore else ("REFIT", [k, n])
    for key, plan in sorted(s["schools"].items()):
        if any((s["units"][k].get("withdrawn") or s["units"][k]["cohesion"] <= s["rules"]["collapse"])
               for k in [*plan, *plan.values()] if k in s["units"]):
            continue
        try:
            instruction.advance(s["units"], s["points"], s["rules"], plan)
        except ValueError:
            continue
        yield "TRAIN", [key]


def observe(s, actor):
    if actor != s["actor"]:
        return dict(phase=s["phase"])
    return {k:s[k] for k in ("units", "points", "phase", "receipts", "log")}


def apply(s, actor, op, args, roll):
    if op == "HOLD":
        s.update(phase="BLOCKED", reason="UNRESOLVED_AP_DESTINATION")
    elif op == "RETARGET":
        k, j = args
        p = s["points"][k]
        s["transfers"].append([k, p["to"], j, p["count"]])
        p["to"] = j
    elif op == "TRAIN":
        plan = s["schools"][args[0]]
        units, points, log = instruction.advance(s["units"], s["points"], s["rules"], plan)
        involved = set(plan).union(plan.values())
        for k, u in units.items():
            if u["steps"] and not u.get("withdrawn"):
                account = _account(u | dict(training=u["training"] or k in involved))
                after = accounts._points["close"](account, s["rules"])
                u.update(spent="0", cohesion=after.cohesion, training=False)
        for p in points.values():
            p["spent"] = "0"
        s.update(units=units, points=points, log=log, phase="DONE")
    else:
        _post(s, args[0], s["rules"]["hq_points"] if op == "REBUILD" else args[1], op == "REBUILD")
