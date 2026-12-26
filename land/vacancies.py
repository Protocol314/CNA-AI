"""CD. Trace the difference between filling a slot and resurrecting a counter.

The closed fixture begins with an authenticated pre-casualty list of direct
battalions. Current attachments, later reassignments and loss causes are
separate facts. No law of automatic reattachment is assumed.
"""
from copy import deepcopy

from . import accounts as cp, hierarchy, organization, refit
from .calendar import _date
from .kernel import SIDES, canonical, digest, integer, require, token

name = "CD/organization-loss-v1"


def _facts(v):
    require(type(v) is dict and v.keys() == {"at","node","base","members","small","cause",
            "units","actor","points","rules"} and v["node"] == "III.C.1" and _date(v["at"])
            and v["actor"] in SIDES,"CD_CONTEXT")
    base,u,members = (v[k] for k in ("base","units","members"))
    hierarchy.validate(u)
    require(token(base) and base in u and u[base]["kind"] == "hq" and
            u[base]["level"] == "brigade" and u[base]["attached"] is None
            and u[base]["assigned"] is None and not u[base].get("withdrawn")
            and type(members) is list and members and all(token(k) and k in u and
            u[k]["level"] == "battalion" for k in members) and members == sorted(set(members)),
            "CD_MEMBERS")
    require(all(x["side"] == v["actor"] and token(x["physical"]) and "cadre" not in x and
                type(x.get("fixed",False)) is bool and integer(x["steps"]) and
                integer(x["maximum"],1) and x["maximum"] >= x["steps"] and
                (x["assigned"] != base or k in members) and
                (k not in members or x["assigned"] is not None)
                for k,x in u.items()) and len({x["physical"] for x in u.values()}) == len(u),
            "CD_INVENTORY")
    limits = v["small"]
    require(type(limits) is list and len(limits) == 2 and all(integer(n,1) for n in limits)
            and limits[0] <= limits[1] and type(v["cause"]) is dict and
            set(v["cause"]) == {k for k,x in u.items() if not x["steps"]}
            and all(token(c) for c in v["cause"].values()),"CD_CAUSE")
    require(all(x["steps"] or not x.get("withdrawn") for x in u.values())
            and all(x["level"] == "battalion" and x["kind"] != "hq" or
                    x["level"] == "brigade" and x["kind"] == "hq" and (k==base or x["steps"])
                    for k,x in u.items()),"CD_SCOPE")


def _derive(v):
    _facts(v)
    v = deepcopy(v)
    base = v["base"]
    units = deepcopy(v["units"])
    orig = v["members"]
    slots,retired,eligible = {},{},[]
    missing = v["cause"]
    # Check all rows even when the particular cause has no adjudication.
    accounts = refit.opening(units,deepcopy(v["points"]),v["rules"],v["actor"],{"off":{}})
    for row in units.values():
        acc = refit._account(row)
        limit = cp._points["allowance"](acc,v["rules"],movement=False)
        require(acc.spent <= limit or acc.spent.denominator == 1,"UNRESOLVED_FRACTIONAL_DP")
    s = dict(config=v,seal=digest(v),accounts=accounts,retired=retired,eligible=eligible,
             slots=slots,released=[],history=[],orders=[],phase="ORG",reason="")
    if any(c not in ("combat","attrition") for c in missing.values()):
        s.update(phase="BLOCKED",reason="UNRESOLVED_CD_LOSS")
        return s
    if any((base in missing and (units[k]["assigned"] != base or units[k].get("withdrawn")))
           or (units[k]["assigned"] != base and units[k].get("withdrawn")) for k in orig):
        s.update(phase="BLOCKED",reason="UNRESOLVED_CD_FRAME")
        return s
    for k in orig:
        x = units[k]
        slots[k] = k if k not in missing and x["assigned"] == base else None
        if slots[k] and x["attached"] in (None,base) and not x.get("withdrawn"):
            eligible.append(k)
    for k,why in missing.items():
        x = units[k]
        small = v["small"][0] <= x["maximum"] <= v["small"][1]
        verdict = ("HQ" if k == base else "UNRESOLVED_ADD_13" if small else "NO_REBUILD")
        retired[k] = dict(physical=x["physical"],cause=why,verdict=verdict,
                          former=x["assigned"],attachment=x["attached"])
    if missing:
        # §19.22-23 terminate both ends once. AP keeps the physical IDs at
        # zero steps, including the HQ, so its old pool can be retargeted.
        stamp = v["at"]+[1,1]
        events = organization.dissolve(units,sorted(missing),stamp,confirmed=True)["events"]
        units = hierarchy.snapshot(units,events,stamp)
        accounts["units"] = units
        s["released"] = events
    if base in missing:
        slots.update(dict.fromkeys(orig))
        hq = units[base]
        hq["cadre"] = orig.copy()
        a,b = v["rules"]["required"]
        require(refit._eligible(accounts,base,hq) == (len(eligible)*b >= len(orig)*a),"CD_RATIO")
    hierarchy.validate(units)
    return s


def opening(v,*,expected):
    require(digest(v) == expected,"CD_SOURCE")
    try:
        return _derive(v)
    except (KeyError,IndexError,AttributeError,TypeError) as exc:
        raise ValueError("CD_SCHEMA") from exc


def _active(x,rules):
    return not x["training"] and x["cohesion"] > rules["collapse"]


def _available(accounts,base,kind):
    for k,x in sorted(accounts["units"].items()):
        if (x["level"] == "battalion" and x["kind"] == kind and x["steps"]
                and x["attached"] == base and x["assigned"] is None
                and not x.get("withdrawn") and not x.get("fixed") and _active(x,accounts["rules"])
                and x["at"] == accounts["units"][base]["at"]):
            yield k


def choices(s,actor):
    v = s["config"]
    if actor != v["actor"] or s["phase"] != "ORG":
        return []
    a,base = s["accounts"],v["base"]
    options = []
    for op,args in refit.choices(a,actor):
        if op == "TRAIN":
            if args == ["off"]:
                options.append(["CLOSE",[]])
        elif op in ("REFIT","REBUILD"):
            trial = deepcopy(a)
            refit.apply(trial,actor,op,args,None)
            if all(_active(trial["units"][k],a["rules"]) for k in trial["receipts"][-1]["billed"]):
                options.append([op,args])
        else:
            options.append([op,args])
    if ["HOLD",[]] in options:
        return options
    if a["units"][base]["steps"] and _active(a["units"][base],a["rules"]):
        for slot,member in sorted(s["slots"].items()):
            if member is None:
                kind = v["units"][slot]["kind"]
                options.extend(["REPLACE",[slot,k]] for k in _available(a,base,kind))
    return options


def apply(s,actor,op,args,rng):
    require(canonical([op,args]) in {canonical(x) for x in choices(s,actor)},"CD_COMMAND")
    v,accounts = s["config"],s["accounts"]
    if op == "CLOSE":
        s["phase"] = "DONE"
    elif op == "REPLACE":
        old,new = args
        at = v["at"]+[2,len(s["history"])+1]
        event = dict(time=at,unit=new,relation="assigned",before=None,after=v["base"])
        changed = hierarchy.snapshot(accounts["units"],[event],at)
        accounts["units"] = changed
        s["history"].append(event)
        s["slots"][old] = new
    else:
        refit.apply(accounts,actor,op,args,None)
        if op == "HOLD":
            s.update(phase=accounts["phase"],reason=accounts["reason"])
    s["orders"].append([op,deepcopy(args)])


def observe(s,actor):
    public = dict(phase=s["phase"],actor=s["config"]["actor"])
    if actor == public["actor"]:
        public.update(slots=deepcopy(s["slots"]),eligible=s["eligible"].copy(),
                      retired=deepcopy(s["retired"]),reason=s["reason"],
                      accounts=refit.observe(s["accounts"],actor))
    return public


def validate(s):
    try:
        require(type(s) is dict and type(s["orders"]) is list and
                digest(s["config"]) == s["seal"],"CD_SEAL")
        expected = _derive(s["config"])
        actor = s["config"]["actor"]
        for op,args in s["orders"]:
            apply(expected,actor,op,args,None)
        require(canonical(s) == canonical(expected),"CD_STATE")
    except (AttributeError,TypeError,IndexError,KeyError) as exc:
        raise ValueError("CD_RECORD") from exc


def validate_initial(s):
    validate(s)
    require(not s["orders"],"CD_INITIAL")
