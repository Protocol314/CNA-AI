"""AM. One accepted infantry surrender, including later contacts and recaptures.

The host supplies an eligible recipient, cleared undirected links, water
receipts and the sequence of convoy, escape and external movement windows.
A site moves as a whole. Guard details keep their parent and road account.
"""
from collections import Counter
from heapq import heappop, heappush
from . import morale
from .kernel import SIDES, canonical, integer, token, require

name = "AP/custody-v2"
_STATES = ("held", "free", "wait", "training", "lost")


def opening(units, edges, windows, rules, *, owner, at, recipient, contest=None):
    s = dict(units=units, edges=edges, windows=windows, rules=rules, owner=owner, at=at,
             recipient=recipient, contest=contest, decision={}, phase="CHECK" if contest else "OFFER",
             index=0, guards={}, lots={}, initial={}, serial=0, history=[], details=[], reason="")
    if contest is not None:
        require(type(contest) is dict and set(contest) == {"rules", "table", "attacker", "defender"}
                and all(type(v) is dict for v in contest.values()), "AM_CONTEST")
        settings = contest["rules"]
        require(all(type(settings.get(k)) is int for k in ("faces", "min_morale", "max_morale",
                    "low_row", "high_row", "surrender_row", "forced_row", "ratio", "fallback"))
                and 2 <= settings["faces"] < 10, "AM_MORALE_RULES")
        for party in ("attacker", "defender"):
            spec = contest[party]
            require(set(spec) == {"base", "cohesion"}
                    and all(type(v) is int for v in spec.values()), "AM_PARTY")
    require(owner in SIDES and token(recipient) and recipient in units and token(at), "AM_PARTIES")
    require(all(integer(rules.get(k), 1) for k in ("maximum", "threshold", "capacity", "convoy",
                "guard", "recovery", "dry_divisor", "accept")), "AM_RULE")
    seen = set()
    for a, b, price in edges:
        key = tuple(sorted((a, b)))
        require(token(a) and token(b) and a != b and key not in seen and integer(price, 1), "AM_EDGE")
        seen.add(key)
    require(units[recipient]["side"] != owner and units[recipient]["at"] in _near(s, at), "AM_RECIPIENT")
    require(integer(units[recipient].get("receive_limit")), "AP_ACCEPTANCE_BUDGET")
    where = {}
    for k, u in units.items():
        require(token(k) and u["side"] in SIDES and token(u["at"]) and _near(s, u["at"])
                and where.setdefault(u["at"], u["side"]) == u["side"] and integer(u["spent"])
                and integer(u["steps"], 1) and u["steps"] <= 200, "AM_UNIT")
    require(where.get(at) == owner and _intake(s) <= rules["maximum"], "AM_INTAKE")
    require(type(windows) is list and windows and windows[0] == ["CONVOY"], "AM_WINDOWS")
    for row in windows:
        require(type(row) is list and row and (row in (["CONVOY"], ["WALK"])
                or row[0] == "CLOSE" and len(row) == 3 and type(row[1]) is list
                and all(token(k) for k in row[1]) and type(row[2]) is bool
                or row[0] == "ENTRY" and len(row) == 3 and row[1] in units and token(row[2])),
                "AM_EVENT")
    return s


def _intake(s):
    return sum(u["steps"] for u in s["units"].values() if u["at"] == s["at"])


def _near(s, at):
    return {b if a == at else a:n for a, b, n in s["edges"] if at in (a, b)}


def _home(s, at):
    goals = {u["at"] for u in s["units"].values() if u["side"] == s["owner"]}
    pending, visited, result = [(0, at)], set(), []
    while pending:
        cost, k = heappop(pending)
        if k in visited:
            continue
        visited.add(k)
        if k in goals:
            result.append((cost, k))
        for dst, price in _near(s, k).items():
            if dst not in visited:
                heappush(pending, (cost+price, dst))
    return result


def _captor(s):
    return "CW" if s["owner"] == "AX" else "AX"


def totals(s):
    return {q:sum(lot["count"] for lot in s["lots"].values() if lot["status"] == q) for q in _STATES}


def sites(s):
    data = {}
    for lot in s["lots"].values():
        if lot["status"] == "held":
            row = data.setdefault(lot["at"], dict(count=0, guards=0))
            row["count"] += lot["count"]
    for at, row in data.items():
        row["camp"] = row["count"] > s["rules"]["threshold"]
        row["guards"] = sum(g["steps"] for g in s["guards"].values() if g["at"] == at)
    return data


def validate_initial(s):
    require(canonical(s) == canonical(opening(**{k:s[k] for k in
            ("units", "edges", "windows", "rules", "owner", "at", "recipient", "contest")})),
            "AM_USE_REPLAY")


def validate(s):
    balance = Counter()
    for lot in s["lots"].values():
        require(integer(lot["count"], 1) and lot["status"] in _STATES
                and integer(lot["spent"]) and lot["spent"] <= s["rules"]["convoy"], "AM_LOT")
        balance[lot["source"]] += lot["count"]
    require(dict(balance) == s["initial"], "AM_BALANCE")
    require(all(r["count"] <= s["rules"]["maximum"] for r in sites(s).values()), "AM_CAPACITY")
    for k, g in s["guards"].items():
        require(k in s["units"] and s["units"][k]["side"] == _captor(s)
                and integer(g["steps"], 1) and g["steps"] + s["units"][k]["steps"] == g["original"]
                and integer(g["spent"]) and g["spent"] <= s["rules"]["guard"], "AM_GUARD")


def _new(s, lot, n, state):
    s["serial"] += 1
    key = str(s["serial"])
    s["lots"][key] = lot | dict(count=n, status=state)
    return key


def _escape(s, key, number):
    lot = s["lots"][key]
    if number < lot["count"]:
        lot["count"] -= number
        key = _new(s, lot, number, "free")
        lot = s["lots"][key]
    lot["status"] = "free"
    contacts = _home(s, lot["at"])
    if contacts and contacts[0][0] <= s["rules"]["recovery"]:
        require(len(contacts) == 1 or contacts[1][0] > contacts[0][0], "UNRESOLVED_AM_TIE")
        lot.update(status="wait", at=contacts[0][1])
    s["history"].append(["ESCAPE", key, number])


def _accept(s, *, voluntary=True):
    receiver = s["units"][s["recipient"]]
    # §17.54 acceptance is specific to a voluntary surrender. A morale
    # result relies on the combat invoice and must not bill this cost again.
    if voluntary:
        receiver["spent"] += s["rules"]["accept"]
    for key, unit in sorted(list(s["units"].items())):
        if unit["at"] == s["at"]:
            n = unit["steps"]
            s["initial"][key] = n
            del s["units"][key]
            _new(s, dict(source=key, at=receiver["at"], spent=0), n, "held")
    s["phase"] = "CONVOY"


def _rows(s, at):
    return [k for k, v in s["lots"].items() if v["at"] == at and v["status"] == "held"]


def _march(s, src, dst):
    price = _near(s, src)[dst]
    r, locations = s["rules"], sites(s)
    require(all(u["at"] != dst or u["side"] == _captor(s) for u in s["units"].values()),
            "AM_OCCUPIED")
    require(not any(lot["at"] == dst and lot["status"] == "free"
                    for lot in s["lots"].values()), "UNRESOLVED_AM_GUARD_ENTRY")
    room = locations[src]["guards"]*r["capacity"]
    require(room and min(locations[src]["count"], room)+locations.get(dst, {}).get("count", 0)
            <= r["maximum"], "AM_ROOM")
    for g in s["guards"].values():
        if g["at"] == src:
            require(g["spent"]+price <= r["guard"], "AM_GUARD_CP")
            g.update(at=dst, spent=g["spent"]+price)
    # DEV: fill escort spaces in capture order. Keep every origin's balance.
    for key in sorted(_rows(s, src), key=int):
        lot = s["lots"][key]
        n = min(room, lot["count"])
        if n < lot["count"]:
            _escape(s, key, lot["count"]-n)
        if n:
            require(lot["spent"]+price <= r["convoy"], "AM_CP")
            lot.update(at=dst, spent=lot["spent"]+price)
            room -= n


def choices(s, actor):
    phase = s["phase"]
    if phase == "OFFER" and actor == s["owner"]:
        u = s["units"][s["recipient"]]
        if u["spent"] + s["rules"]["accept"] <= u["receive_limit"]:
            yield "SURRENDER", []
        yield "KEEP", []
    if phase == "CHECK" and actor == _captor(s):
        yield "TEST", []
    if phase == "ACCEPT" and actor == _captor(s):
        yield "ACCEPT", []
    if phase == "CONVOY" and actor == _captor(s):
        from copy import deepcopy
        locations = sites(s)
        for k, u in sorted(s["units"].items()):
            if u["side"] != actor:
                continue
            guard = s["guards"].get(k)
            if guard:
                if guard["at"] == u["at"]:
                    yield "RETURN", [k]
            elif u["at"] in locations and u["spent"] <= s["rules"]["guard"]:
                for n in range(1, u["steps"]):
                    if [k, n] not in s["details"]:
                        yield "DETAIL", [k, n]
        for src in sorted(locations):
            for dst in sorted(_near(s, src)):
                try:
                    _march(deepcopy(s), src, dst)
                except ValueError:
                    continue
                yield "MARCH", [src, dst]
        yield "END", []
    if phase == "WALK" and actor == s["owner"]:
        for k, lot in sorted(s["lots"].items()):
            if lot["status"] != "free":
                continue
            home = _home(s, lot["at"])
            if home:
                for dst, price in sorted(_near(s, lot["at"]).items()):
                    if (dst in sites(s) or any(g["at"] == dst for g in s["guards"].values())
                            or any(u["side"] != actor and u["at"] == dst for u in s["units"].values())):
                        continue
                    after = _home(s, dst)
                    if after and after[0][0] < home[0][0] and lot["spent"]+price <= s["rules"]["convoy"]:
                        yield "WALK", [k, dst]
        yield "END", []
    if phase in ("ENTRY", "CLOSE") and actor == _captor(s):
        yield "TICK", []


def observe(s, actor):
    result = dict(phase=s["phase"], units={k:u for k, u in s["units"].items() if u["side"] == actor})
    if actor == _captor(s):
        result.update(guards=s["guards"], sites=sites(s))
    else:
        result.update(escapes={k:v for k,v in s["lots"].items() if v["status"] == "free"})
    return result


def _tick(s):
    kind, *data = s["windows"][s["index"]]
    if kind == "ENTRY":
        k, dst = data
        require(k in s["units"] and k not in s["guards"], "UNRESOLVED_AM_ENTRY_UNIT")
        unit = s["units"][k]
        require(dst in _near(s, unit["at"]), "UNRESOLVED_AM_ENTRY_LINK")
        friendly = unit["side"] == s["owner"]
        if not friendly:
            require(not any(u["at"] == dst for u in s["units"].values())
                    and not any(g["at"] == dst for g in s["guards"].values())
                    and dst not in sites(s), "UNRESOLVED_AM_MIXED")
        else:
            require(not any(u["side"] != s["owner"] and u["at"] == dst
                            for u in s["units"].values()) and dst not in sites(s)
                    and not any(g["at"] == dst for g in s["guards"].values()), "UNRESOLVED_AM_CONTACT")
        unit.update(at=dst, spent=unit["spent"]+_near(s, unit["at"])[dst])
        for key, lot in list(s["lots"].items()):
            if lot["status"] == "free" and lot["at"] == dst:
                if friendly:
                    lot["status"] = "wait"
                else:
                    child = _new(s, lot, lot["count"], "held")
                    del s["lots"][key]
                    s["history"].append(["RECAPTURE", key, child])
        require(all(r["count"] <= s["rules"]["maximum"] for r in sites(s).values()),
                "UNRESOLVED_AM_RECAPTURE_OVERFLOW")
    if kind == "CLOSE":
        watered, month = data
        for lot in list(s["lots"].values()):
            lot["spent"] = 0
            if lot["status"] == "wait" and month:
                lot["status"] = "training"
            elif lot["status"] == "free" and lot["at"] not in watered:
                d = s["rules"]["dry_divisor"]
                lost = (lot["count"]+d-1)//d
                if lost == lot["count"]:
                    lot["status"] = "lost"
                else:
                    lot["count"] -= lost
                    _new(s, lot, lost, "lost")
        for u in [*s["units"].values(), *s["guards"].values()]:
            u["spent"] = 0
    for at, site in sites(s).items():
        if not site["guards"] and (kind == "CONVOY" or s["index"]+1 == len(s["windows"])
                                   or s["windows"][s["index"]+1] != ["CONVOY"]):
            for key in _rows(s, at):
                _escape(s, key, s["lots"][key]["count"])
    s["index"] += 1
    s["details"].clear()
    s["phase"] = "DONE" if s["index"] == len(s["windows"]) else s["windows"][s["index"]][0]


def _contest(s, roll):
    spec = s["contest"]
    results = []
    for role in ("attacker", "defender"):
        r = spec["rules"] | dict(defending=role == "defender")
        # Automatic surrender uses no random draw.
        if spec[role]["cohesion"] <= r["low_row"]:
            results.append(dict(rating=0, shift=0, surrender=True))
        else:
            results.append(morale.adjudicate(spec["table"], **spec[role], rules=r,
                           dice=[roll(r["faces"]) for _ in range(2)]))
    s["decision"] = morale.resolve(*results)
    if s["decision"]["surrendered"] == "DEFENDER":
        _accept(s, voluntary=False)
    else:
        require(s["decision"]["surrendered"] != "ATTACKER", "UNRESOLVED_AM_REVERSE_HANDOFF")
        s["phase"] = "DONE"


def apply(s, actor, op, args, roll):
    from copy import deepcopy
    draft = deepcopy(s)
    try:
        if op == "TEST":
            _contest(draft, roll)
        elif op == "SURRENDER":
            draft["phase"] = "ACCEPT"
        elif op == "KEEP":
            draft["phase"] = "DONE"
        elif op == "ACCEPT":
            _accept(draft)
        elif op == "DETAIL":
            k, n = args
            u = draft["units"][k]
            draft["guards"][k] = dict(steps=n, at=u["at"], original=u["steps"], spent=u["spent"])
            u["steps"] -= n
            draft["details"].append([k, n])
        elif op == "RETURN":
            k, = args
            u = draft["units"][k]
            g = draft["guards"].pop(k)
            u.update(steps=u["steps"]+g["steps"], spent=max(u["spent"], g["spent"]))
        elif op == "MARCH":
            _march(draft, *args)
            draft["details"].clear()
        elif op == "WALK":
            key, dst = args
            lot = draft["lots"][key]
            price = _near(draft, lot["at"])[dst]
            lot.update(at=dst, spent=lot["spent"]+price)
            if _home(draft, dst)[0][0] == 0:
                lot["status"] = "wait"
        else:
            _tick(draft)
    except ValueError as exc:
        if not str(exc).startswith("UNRESOLVED"):
            raise
        s.update(phase="BLOCKED", reason=str(exc))
        return
    s.update(draft)
