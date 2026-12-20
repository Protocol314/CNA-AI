"""BM. Review a fixed force projection. No new arrivals, points or equipment."""
from copy import deepcopy
import re

from .kernel import canonical, digest, integer, require, token
from .schedule import _date, _ids

name = "BM/service-ledger-v1"


def _members(units):
    require(type(units) is dict and units, "BM_ROSTER")
    faces, groups, members = set(),set(),{}
    for uid,u in units.items():
        require(token(uid) and type(u) is dict and set(u) == {"faces","group","parent","first","hold"}
                and token(u["group"]) and u["group"] not in units
                and (u["parent"] == "" or token(u["parent"]) and u["parent"] in units)
                and type(u["hold"]) is bool, "BM_UNIT")
        _date(u["first"])
        ids = _ids(u["faces"])
        require(ids and not ids & faces, "BM_PHYSICAL")
        faces.update(ids)
        groups.add(u["group"])
        members.setdefault(u["group"],set()).add(uid)
        members[uid] = {uid}
    for uid,u in units.items():
        p = u["parent"]
        if p:
            require(not units[p]["parent"] and units[p]["group"] == u["group"], "BM_BRANCH")
            members[p].add(uid)
    return members


def _scope(e,members,units):
    target = e["target"]
    require(token(target) and target in members, "BM_UNKNOWN")
    extra,omit = _ids(e["add"]),_ids(e["exclude"])
    base = members[target]
    require(omit <= units.keys() and extra <= units.keys() and not extra & base
            and all(members[u] < base for u in omit), "BM_SCOPE")
    excluded = set()
    for k in omit:
        require(not excluded & members[k],"BM_OVERLAP")
        excluded.update(members[k])
    return (base-excluded) | extra


def _qualifies(check):
    require(type(check) is list and len(check) == 3 and type(check[0]) is bool
            and integer(check[1]) and integer(check[2],1) and check[1] <= check[2], "BM_FACT")
    return check[0] and 4*check[1] >= 3*check[2]


def _plan(v):
    require(type(v) is dict and set(v) == {"proof","units","events"} and token(v["proof"])
            and re.fullmatch("[0-9a-f]{64}",v["proof"])
            and type(v["events"]) is list and v["events"], "BM_INPUT")
    units = v["units"]
    members = _members(units)
    taken,seen,past,out,lost = set(),set(),{},{},set()
    plan,at = [],[0,0]
    for e in v["events"]:
        require(type(e) is dict and set(e) == {"id","at","target","exclude","prior","add","kind","checks"}
                and token(e["id"]) and e["id"] not in seen and type(e["checks"]) is dict, "BM_EVENT")
        _date(e["at"])
        key,checks,prior = e["id"],e["checks"],_ids(e["prior"])
        require(at <= e["at"], "BM_CLOCK")
        if at < e["at"]:
            taken.clear()
        at = e["at"]
        scope = _scope(e,members,units)
        require(scope and not taken & scope, "BM_SIMULTANEOUS")
        taken.update(scope)
        seen.add(key)
        due = {u for u in scope if units[u]["first"] <= at}
        held = {u for u in due if units[u]["hold"]}
        eligible = due-held
        yes,no,back = [],[],{}
        if e["kind"] == "withdraw":
            live = eligible-out.keys()-lost
            require(not prior and checks.keys() == live and set(e["add"]) <= live, "BM_WITHDRAW")
            past[key] = due
            for uid in sorted(live):
                if _qualifies(checks[uid]):
                    out[uid] = key
                    yes.append(uid)
                else:
                    lost.add(uid)
                    no.append(uid)
        else:
            require(e["kind"] == "return" and not checks and not e["add"] and prior
                    and all(k in past and scope & past[k] for k in prior), "BM_RETURN")
            for uid in sorted(eligible):
                if out.get(uid) in prior:
                    back[uid] = out.pop(uid)
        plan.append(dict(id=key,departed=yes,lost=no,returned=back,held=sorted(held)))
    return plan


def _compile(v):
    try:
        return _plan(v)
    except (KeyError,TypeError,IndexError,AttributeError) as exc:
        raise ValueError("BM_SCHEMA") from exc


def opening(v, *, expected):
    require(digest(v) == expected, "BM_MANIFEST")
    plan = _compile(v)
    return dict(source=deepcopy(v), manifest=expected, plan=plan, seal=digest([expected,plan]),
                log=[], away={}, lost={}, phase="OPEN")


def validate(s):
    require(type(s) is dict and set(s) == {"source","manifest","plan","seal","log","away","lost","phase"}
            and digest(s["source"]) == s["manifest"] and s["seal"] == digest([s["manifest"],s["plan"]])
            and type(s["plan"]) is list and s["plan"] and type(s["log"]) is list
            and canonical(s["plan"][:len(s["log"])]) == canonical(s["log"]), "BM_STATE")
    away,lost = {},{}
    for entry in s["log"]:
        require(type(entry) is dict and set(entry) == {"id","returned","departed","held","lost"}
                and token(entry["id"]) and type(entry["returned"]) is dict, "BM_ENTRY")
        for k in ("departed","lost","held"):
            _ids(entry[k])
        for k,v in entry["returned"].items():
            require(away.pop(k,None) == v, "BM_ABSENT")
        away.update(dict.fromkeys(entry["departed"],entry["id"]))
        lost.update(dict.fromkeys(entry["lost"],entry["id"]))
    require(away == s["away"] and lost == s["lost"] and not away.keys() & lost.keys()
            and s["phase"] == ("REVIEWED" if len(s["log"]) == len(s["plan"]) else "OPEN"),
            "BM_LEDGER")


def validate_initial(s):
    require(not s["log"] and canonical(_compile(s["source"])) == canonical(s["plan"]), "BM_ROOT")


def observe(s, actor):
    return dict(next=s["plan"][len(s["log"])]["id"] if actor == "CW" and s["phase"] == "OPEN" else None)


def choices(s, actor):
    key = observe(s,actor)["next"]
    if key is not None:
        yield "process",[key]


def apply(s, actor, op, args, dice):
    require((op,args) in choices(s,actor), "BM_ORDER")
    entry = deepcopy(s["plan"][len(s["log"])])
    for uid in entry["returned"]:
        del s["away"][uid]
    for field,result in (("departed","away"),("lost","lost")):
        for uid in entry[field]:
            s[result][uid] = entry["id"]
    s["log"].append(entry)
    if len(s["log"]) == len(s["plan"]):
        s["phase"] = "REVIEWED"
