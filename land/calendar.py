"""AQ. Host-approved schedule with explicit, identity-preserving withdrawal receipts.

Dates are preordered. Sites, substitutions and free entry opportunities are
certified before the run. This slice covers named events and point lots.
"""
from .kernel import SIDES, canonical, integer, require, token
from .refit import _ACCEPTS

name = "AQ/calendar-v1"


def _date(stamp):
    return (type(stamp) is list and len(stamp) == 2 and all(integer(n, 1) for n in stamp)
            and stamp[0] <= 111 and stamp[1] <= 3)


def opening(units, events, limits, exits, minimum):
    s = dict(units=units, events=events, limits=limits, exits=exits, minimum=minimum,
             index=0, receipts={}, points={}, phase="READY", reason="", transfers=[])
    require(events and type(events) is list and type(exits) is list and
            all(x in limits for x in exits) and type(minimum) is list and len(minimum) == 2
            and all(integer(n, 1) for n in minimum) and minimum[0] <= minimum[1], "AQ_RULE")
    require(all(token(k) and integer(v, 1) for k,v in limits.items()), "AQ_LIMIT")
    seen, previous = {}, []
    for e in events:
        key, subject, kind = e["id"], e["subject"], e["kind"]
        require(token(key) and key not in seen and subject in units and _date(e["at"])
                and previous <= e["at"] and e["side"] == units[subject]["side"]
                and type(e["approved"]) is bool and e["inherit_members"] is False
                and type(e["exclusions"]) is list and kind in ("initial", "arrive", "withdraw",
                     "return", "stock", "replace", "attach"), "AQ_EVENT")
        if kind in ("arrive", "initial", "return", "stock"):
            require(type(e["sites"]) is list and all(v in limits for v in e["sites"])
                    and len(e["sites"]) == len(set(e["sites"])), "AQ_SITES")
        if kind == "withdraw":
            subs = e["substitutes"]
            require(type(subs) is list and len(subs) == len(set(subs))
                    and subject not in subs and e["side"] == "CW" and all(
                        k in units and units[k]["side"] == e["side"] and
                        units[k]["kind"] == units[subject]["kind"] for k in subs), "AQ_SUBSTITUTES")
        if kind == "return":
            p = seen.get(e["previous"])
            require(p and p["kind"] == "withdraw" and p["subject"] == subject
                    and p["at"] < e["at"], "AQ_PREVIOUS")
        if kind == "stock":
            require(e["category"] in ("infantry", "gun", "recon", "tank") and
                    e["category"] == _ACCEPTS.get(units[subject]["kind"]) and
                    integer(e.get("weight"), 1) and integer(e["count"], 1)
                    and key not in units, "AQ_STOCK")
        previous, seen[key] = e["at"], e
    validate(s)
    return s


def validate_initial(s):
    require(canonical(s) == canonical(opening(**{k:s[k] for k in
            ("units", "events", "limits", "exits", "minimum")})), "AQ_USE_REPLAY")


def _room(s, site, side):
    occupants = [u for u in [*s["units"].values(), *s["points"].values()] if u["at"] == site]
    if any(u["side"] != side for u in occupants):
        return -1
    return s["limits"][site]-sum(u["weight"] for u in occupants)


def validate(s):
    require(len(s["receipts"]) == s["index"] <= len(s["events"]), "AQ_LOG")
    for k,u in s["units"].items():
        require(token(k) and u["side"] in SIDES and token(u["kind"]) and integer(u["weight"])
                and integer(u["maximum"], 1) and integer(u["steps"]) and u["steps"] <= u["maximum"]
                and u["status"] in ("reserve", "live", "off", "lost"), "AQ_COUNTER")
        if u["status"] == "live":
            require(u["at"] in s["limits"] and u["steps"] and _room(s,u["at"],u["side"]) >= 0,
                    "AQ_SITE")
        else:
            require(u["at"] == "" and (u["status"] == "lost") == (u["steps"] == 0), "AQ_RESERVE")


def _pending(s):
    return sorted(k for k,p in s["points"].items()
                  if s["units"][p["to"]]["status"] in ("lost", "off"))


def _sufficient(s, key):
    u = s["units"][key]
    n,d = s["minimum"]
    return u["steps"] * d >= u["maximum"] * n


def _menu(s, e):
    kind, key = e["kind"], e["subject"]
    u = s["units"][key]
    if not e["approved"] or e["exclusions"] or e.get("group") is not None:
        return
    if kind == "withdraw" and u["status"] == "live":
        if u["at"] in s["exits"] and _sufficient(s, key):
            yield "WITHDRAW", [key]
        elif not _sufficient(s, key):
            eligible = [k for k in e["substitutes"] if s["units"][k]["status"] == "live"
                        and s["units"][k]["at"] in s["exits"] and _sufficient(s, k)]
            if eligible:
                for k in sorted(eligible):
                    yield "WITHDRAW", [k]
            else:
                yield "MISS", []
        else:
            yield "MISS", []
    if kind == "return":
        ref = e["previous"]
        receipt = s["receipts"][ref]
        if any(row.get("used") == ref for row in s["receipts"].values()):
            return
        if receipt["action"] == "MISS" and u["status"] == "lost":
            yield "NO_RETURN", []
            return
        if receipt["action"] != "WITHDRAW" or receipt["unit"] != key or u["status"] != "off":
            return
    if kind in ("initial", "arrive") and u["status"] != "reserve":
        return
    if kind in ("initial", "arrive", "return"):
        for site in e["sites"]:
            if _room(s, site, e["side"]) >= u["weight"]:
                yield "ENTER", [site]
    if kind == "stock" and u["status"] not in ("lost", "off"):
        for site in e["sites"]:
            if _room(s, site, e["side"]) >= e["weight"]:
                yield "DELIVER", [site]


def choices(s, actor):
    if s["phase"] == "ASSIGN":
        key = _pending(s)[0]
        p = s["points"][key]
        if p["side"] == actor:
            options = [k for k,u in sorted(s["units"].items()) if u["side"] == actor
                       and u["status"] == "live" and _ACCEPTS.get(u["kind"]) == p["kind"]]
            for k in options:
                yield "RETARGET", [key, k]
            if not options:
                yield "HOLD", []
    if s["phase"] == "READY":
        e = s["events"][s["index"]]
        if e["side"] == actor:
            yield from list(_menu(s, e)) or [("HOLD", [])]


def observe(s, actor):
    current = s["events"][s["index"]] if s["phase"] == "READY" else {}
    return dict(phase=s["phase"], at=current.get("at"),
                due=current["id"] if current.get("side") == actor else None,
                units={k:u for k,u in s["units"].items() if u["side"] == actor},
                stocks={k:p for k,p in s["points"].items() if p["side"] == actor})


def apply(s, actor, op, args, roll):
    if op == "HOLD":
        s.update(phase="BLOCKED", reason="UNRESOLVED_AQ_EVENT")
        return
    if op == "RETARGET":
        stock, dst = args
        s["transfers"].append([stock, s["points"][stock]["to"], dst, s["index"]])
        s["points"][stock]["to"] = dst
        if not _pending(s):
            s["phase"] = "DONE" if s["index"] == len(s["events"]) else "READY"
        return
    e = s["events"][s["index"]]
    key = args[0] if op == "WITHDRAW" else e["subject"]
    u = s["units"][key]
    if op == "WITHDRAW":
        u.update(status="off", at="")
    elif op == "MISS":
        u.update(status="lost", at="", steps=0)
    elif op == "ENTER":
        u.update(status="live", at=args[0])
    elif op == "DELIVER":
        s["points"][e["id"]] = dict(kind=e["category"], at=args[0], side=actor,
                                    weight=e["weight"], count=e["count"], trained=False,
                                    progress=0, spent="0", to=key)
    row = dict(action=op, unit=key, at=e["at"], args=args)
    if e["kind"] == "return":
        row["used"] = e["previous"]
    s["receipts"][e["id"]] = row
    s["index"] += 1
    if _pending(s):
        s["phase"] = "ASSIGN"
    elif s["index"] == len(s["events"]):
        s["phase"] = "DONE"
