"""AF. One hex's broken vehicles, using host-supplied ratings and tariffs.

An attempt commits its costs and its die before a legal distribution is chosen.
Weight is a field-truck constraint only. No destroyed hulls or mobile workshops.
"""
from copy import deepcopy
from .kernel import SIDES, require, integer, token

name = "AF/workshop-v1"
FAMILIES = ("TRUCK", "RECCE", "TANK", "GUN")


def percentage(n, rate, exception):
    require(integer(n, 1) and integer(rate) and rate <= 100 and
            (exception is None or integer(exception) and exception <= 100), "AF_RATE")
    if n == 1 and rate == exception:
        return 0
    return (n * rate + 99) // 100


def opening(*, side, weather, site, at, lots, rules):
    s = deepcopy(dict(side=side, weather=weather, site=site, at=at, lots=lots, rules=rules,
                      initial=[m["n"] for m in lots], balance=[site["fuel"], site["stores"]],
                      pending=None, history=[], returned=[], done=False))
    validate(s)
    return s


def validate(s):
    r, site = s["rules"], s["site"]
    require(s["side"] in SIDES and token(s["at"]) and
            s["weather"] in ("CLEAR", "HOT", "RAIN", "SAND"), "AF_SLOT")
    require(site["kind"] in ("NONE", "TEMP", "MAJOR") and all(type(site[k]) is bool
            for k in ("occupied", "neutralized", "city", "support", "enemy_zone")), "AF_SITE")
    faces, corrections = r["faces"], r["correction"]
    require(integer(faces, 2) and faces <= 256 and corrections and corrections[0] == 0
            and all(integer(x) for x in corrections) and integer(site["damage"])
            and site["damage"] < len(corrections) and (site["city"] or not site["damage"]),
            "AF_CITY")
    require(len(r["price"]) == 2 and all(integer(x, 1) for x in r["price"])
            and integer(r["tank_fuel"], 1) and integer(r["no_single"]) and r["no_single"] <= 100
            and all(integer(x, 1) for x in r["size"].values()), "AF_TARIFF")
    require(set(r["field"]) == set(FAMILIES), "AF_TYPES")
    require(set(r["single_rows"]) <= {"TANK", "GUN", "TEMP", "MAJOR"}, "AF_MARKS")
    for k, table in list(r["field"].items()) + [(k, r[k]) for k in ("TEMP", "MAJOR")]:
        needed = faces if k in FAMILIES else faces + max(corrections)
        require(len(table) >= needed and all(integer(n) and n <= 100 for n in table), "AF_TABLE")
        require(all(integer(i, 1) and i <= len(table) and table[i-1] == r["no_single"]
                    for i in r["single_rows"].get(k, [])), "AF_MARKS")
    require(0 < len(s["lots"]) <= 24 and len(s["lots"]) == len(s["initial"]), "AF_BOUND")
    for i, m in enumerate(s["lots"]):
        require(m["family"] in FAMILIES and m["nation"] in ("CW", "DE", "IT")
                and m["owner"] in SIDES and token(m["kind"]) and token(m["at"])
                and type(m["towed"]) is type(m["attempted"]) is bool
                and (m["family"] != "TRUCK" or m["kind"] in r["size"]), "AF_UNIT")
        require(integer(m["n"]) and integer(s["initial"][i], 1)
                and m["n"] + sum(x["n"] for x in s["returned"] if x["index"] == i)
                == s["initial"][i] <= 256, "AF_STRENGTH")
    orders = s["history"] + ([s["pending"]] if s["pending"] else [])
    for ids in groups(s):
        paths = visits = 1
        for i in ids:
            paths *= s["lots"][i]["n"] + 1
            visits += paths
        require(visits <= 50000, "UNRESOLVED_AF_DISTRIBUTION")
    spent = set()
    for row in orders:
        require(row["ids"] and all(integer(i) and i < len(s["lots"]) for i in row["ids"])
                and integer(row["qty"], 1) and row["qty"] <= sum(s["initial"][i] for i in row["ids"])
                and row["mode"] in _methods(s) and integer(row["die"], 1)
                and row["die"] <= faces, "AF_ATTEMPT")
        expected = _quote(s, row["ids"], row["mode"], row["qty"], row["die"])
        require(all(row[k] == v and type(row[k]) is type(v) for k, v in expected.items()),
                "AF_QUOTE")
        for i in row["ids"]:
            require(i not in spent and s["lots"][i]["attempted"], "AF_REPEAT")
            spent.add(i)
    for j, k in enumerate(("fuel", "stores")):
        require(integer(site[k]) and site[k]+sum(row["cost"][j] for row in orders) ==
                s["balance"][j], "AF_STOCK")


def groups(s):
    bins = {}
    for i, u in enumerate(s["lots"]):
        if (not u["n"] or u["towed"] or u["attempted"] or u["at"] != s["at"]
                or u["owner"] != s["side"]):
            continue
        band = "ALL" if s["side"] == "CW" else ("CAP" if u["nation"] == "CW" else u["nation"])
        model = u["kind"] if u["family"] in ("TANK", "GUN") else ""
        bins.setdefault((band, u["family"], model), []).append(i)
    return list(bins.values())


def _methods(s):
    f = s["site"]
    if f["occupied"]:
        return
    storm = s["weather"] in ("RAIN", "SAND")
    if not storm and not f["enemy_zone"] and f["support"]:
        yield "FIELD"
    if f["kind"] != "NONE" and not f["neutralized"] and (
            f["kind"] == "MAJOR" or (not storm and (not f["enemy_zone"] or f["city"]))):
        yield f["kind"]


def _price(rules, mode, family):
    if mode != "FIELD":
        return rules["price"]
    # Charging self-propelled guns as tracked vehicles is a DEV assumption.
    return [rules["tank_fuel"] if family in ("TANK", "GUN") else 0, 0]


def _quote(s, ids, mode, qty, die):
    r = s["rules"]
    family = s["lots"][ids[0]]["family"]
    key = family if mode == "FIELD" else mode
    adjusted = die if mode == "FIELD" else die + r["correction"][s["site"]["damage"]]
    table = r["field"][family] if mode == "FIELD" else r[mode]
    result = table[adjusted-1]
    exception = r["no_single"] if adjusted in r["single_rows"].get(key, []) else None
    capacity = result if mode == "FIELD" and family in ("TRUCK", "RECCE") else percentage(
        qty, result, exception)
    cost = [qty*x for x in _price(r, mode, family)]
    return dict(mode=mode, ids=ids, qty=qty, cost=cost, die=die,
                adjusted=adjusted, capacity=capacity)


def _allocations(s, p):
    # Keep maximal legal choices. A heavy point must not be split to fill a gap.
    rows = [s["lots"][i] for i in p["ids"]]
    weights = [s["rules"]["size"][u["kind"]] if p["mode"] == "FIELD"
               and u["family"] == "TRUCK" else 1 for u in rows]
    best, answers, visits = -1, [], 0

    def dfs(i, used, allocation):
        nonlocal best, answers, visits
        visits += 1
        require(visits <= 50000, "UNRESOLVED_AF_DISTRIBUTION")
        if i == len(rows):
            if used > best:
                best, answers = used, []
            if used == best:
                answers.append(allocation)
            return
        limit = min(rows[i]["n"], (p["capacity"] - used) // weights[i])
        for n in range(limit+1):
            dfs(i+1, used + weights[i]*n, allocation + [n])

    dfs(0, 0, [])
    return answers


def observe(s, actor):
    out = dict(done=s["done"])
    if actor == s["side"]:
        out.update(lots=[m for m in s["lots"] if m["owner"] == actor],
                   site=s["site"], pending=s["pending"], returned=s["returned"])
    return out


def choices(s, actor):
    if s["done"] or actor != s["side"]:
        return
    if s["pending"]:
        for option in _allocations(s, s["pending"]):
            yield "RELEASE", option
        return
    for ids in groups(s):
        family = s["lots"][ids[0]]["family"]
        n = sum(s["lots"][i]["n"] for i in ids)
        for mode in _methods(s):
            unit = _price(s["rules"], mode, family)
            if not any(unit):
                yield "TRY", [mode, ids[0], n]
                continue
            max_qty = min([n] + [s["site"][resource] // cost for resource, cost in
                                  zip(("fuel", "stores"), unit) if cost])
            for count in range(1, max_qty + 1):
                yield "TRY", [mode, ids[0], count]
    yield "FINISH", []


def apply(s, actor, op, args, roll):
    if op == "FINISH":
        s["done"] = True
        return
    if op == "RELEASE":
        p = s["pending"]
        for i, n in zip(p["ids"], args, strict=True):
            if n:
                m = s["lots"][i]
                m["n"] -= n
                s["returned"].append(dict(index=i, n=n, owner=actor, at=s["at"], kind=m["kind"],
                                          family=m["family"], nation=m["nation"], assigned=False,
                                          needs_fuel=True, training=False))
        s["history"].append(p | {"allocation": args})
        s["pending"] = None
        return
    require(op == "TRY", "AF_ORDER")
    mode, first, qty = args
    ids = next(g for g in groups(s) if g[0] == first)
    family = s["lots"][first]["family"]
    site, r = s["site"], s["rules"]
    cost = [qty*x for x in _price(r, mode, family)]
    site["fuel"] -= cost[0]
    site["stores"] -= cost[1]
    for i in ids:
        s["lots"][i]["attempted"] = True
    die = roll(r["faces"])
    s["pending"] = _quote(s, ids, mode, qty, die)
    _allocations(s, s["pending"])  # refuse oversized branches before committing the roll
