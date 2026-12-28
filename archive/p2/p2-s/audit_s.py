"""Replay P2-S from the secondary camp ledger and the submitted commands.

Rebuild the pre-assault arrivals, occupied hexes at every retreat step and
loss claims before accepting any capture receipt. Never load a host state
from a command or from the reported closing snapshot.
"""
from copy import deepcopy

import audit_r as prior
import check_battle_s as combat
import check_guard_q as guard
from check_pool_p import _token
from custody import check, digest
from window_k import _same


_PROFILE = "DEV-LAND-GUARD-SPLIT"
_PARENT = "9d1a834f57b390ce41bf002468785476410cd7e5163d485b4a91592b875ecdeb"
_MALFORMED = (AttributeError, KeyError, TypeError, IndexError, ArithmeticError, RecursionError)


def _open(p, row):
    q, camp, lots, graph = prior._prior(p, row)
    seed = row["seed"]
    check(type(seed) is int and 0 <= seed < 65536, "SPLIT_SEED")
    guards = {k: {f: d[f] for f in ("donor", "group", "assigned", "voluntary")}
              for k, d in camp["detail"].items()}
    s = dict(units=prior._formation(camp), guards=guards, groups=camp["groups"],
             sites=camp["sites"], escapes=camp["escapes"], lots=lots, losses={},
             engaged=[], opened=q["opened"].copy(), index=0)
    header = dict(id=row["id"], profile=_PROFILE, parent=_PARENT, origin=q["id"],
                  receipt=q["hash"], seed=seed, initial=digest(s))
    check(_same({k: row[k] for k in header}, header), "SPLIT_HEADER")
    return header, q, s, graph


def _withdraw(q, s, graph, rules, journal):
    retired = {e["args"][0] for e in q["commands"] if e["action"] == "RETREAT"}
    forced = set()
    if q["plan"] == "PIN":
        at = s["units"]["g1"]["at"]
        event = journal.events[journal.i]
        if event["action"] == "STAY":
            forced.add(at)
            journal.accept("CW", "WITHDRAW", "STAY", [], s)
        else:
            args = event["args"]
            check(type(args) is list and len(args) == 2 and args[0] == "g1"
                  and type(args[1]) is list and len(args[1]) == 1, "SPLIT_WITHDRAW")
            after = guard.step(q["state"], "CW", "RETREAT", args, rules, trigger={"pinned": False})
            s["units"] = prior._formation(after)
            s["guards"]["g1"]["assigned"] = False
            for key in ("groups", "sites", "escapes"):
                s[key] = after[key]
            prior._lots(s, q["state"]["layout"], rules)
            prior._vacancy(s, at)
            retired.add("g1")
            journal.accept("CW", "WITHDRAW", "RETREAT", args, s)

    at, pressure = prior._targets(s["units"], graph, rules)
    required = forced | pressure
    arrivals = {h: sorted(retired.intersection(keys)) for h, keys in at.items()
                if not retired.isdisjoint(keys)}
    # §13.28. No unsupported all-arrival assault. A mixed hex can defend
    # with its residents and take percentage losses against the whole pool.
    excluded = {h for h, keys in at.items() if retired.issuperset(keys)}
    check(len(required) <= 1 and required.isdisjoint(excluded), "UNRESOLVED_WITHDRAWAL_TARGET")
    return dict(mandatory=sorted(required), optional=sorted(at.keys()-required-excluded),
                excluded=sorted(excluded), arrivals=arrivals, opened=s["opened"].copy())


def _walk(s, paths, rules):
    """Validate a simultaneous position at each tick, including stopped units."""
    prior._capacity(s, rules)
    cost = int(rules["terrain"]["clear"][0])
    for step in range(max(map(len, paths.values()), default=0)):
        for k, path in paths.items():
            if k not in s["units"] or step >= len(path):
                continue
            u = s["units"][k]
            paid = int(u["spent"])
            available = max(0, u["cpa"]-paid)
            u.update(at=path[step], spent=str(paid+cost),
                     cohesion=u["cohesion"]-max(0, cost-available))
            if k in s["guards"]:
                s["guards"][k]["assigned"] = False
        prior._capacity(s, rules)


def _routes(s, layout, target, required, args, rules):
    # The only AX counter occupies the original attack hex. Increasing
    # separation at each step also keeps every arrival outside its zone.
    cells = {k: (q, r) for k, q, r in layout}

    def distance(a, b):
        q, r = (x-y for x, y in zip(cells[a], cells[b]))
        return max(abs(q), abs(r), abs(q+r))

    source = s["units"]["r"]["at"]
    keys = sorted(k for k, u in s["units"].items() if u["at"] == target)
    check("w" not in (source, target) and 1 <= required <= 3 and type(args) is list
          and len(args) == len(keys), "SPLIT_PLAN")
    paths = {}
    for k, order in zip(keys, args, strict=True):
        check(type(order) is list and len(order) == 2 and _token(order[0]) and order[0] == k
              and type(order[1]) is list and len(order[1]) <= required, "SPLIT_ORDER")
        path = order[1]
        at = target
        for i, dest in enumerate(path, 1):
            check(_token(dest) and dest in cells and distance(at, dest) == 1
                  and distance(dest, source) == i+1
                  and distance(dest, "w") == distance(target, "w")-i, "SPLIT_DIRECTION")
            at = dest
        paths[k] = path
    _walk(deepcopy(s), paths, rules)
    return paths


def _post(s, battle, claims, target, paths, rules, layout):
    units = s["units"]
    for side, rows in claims.items():
        check(sum(n for k, n, c in rows) == battle["due"][side]
              and sum(c for k, n, c in rows) == battle["captured"][side], "SPLIT_DUE")
        for k, n, c in rows:
            check(k not in s["losses"] and units[k]["side"] == side
                  and 0 <= c <= n <= units[k]["toe"] and n > 0, "SPLIT_DEBIT")
            s["losses"][k] = [n, c]
    for k, cost in battle["charges"].items():
        u = units[k]
        u["spent"] = str(int(u["spent"])+cost-battle["refunds"][k])
        u["cohesion"] = battle["paid_levels"][k]-battle["penalty"][u["side"]]
        u["toe"] -= s["losses"].get(k, (0, 0))[0]
        if not u["toe"]:
            del units[k]
            s["guards"].pop(k, None)
        elif k not in s["guards"]:
            prior._rank(u)
    check("r" in units or not any(path for k, path in paths.items() if k in units),
          "UNRESOLVED_EMPTY_ORIGIN")
    _walk(s, paths, rules)
    linked = len(battle["surrender"]) == 2 or battle["result"] and battle["result"]["engaged"]
    if linked and "r" in units:
        s["engaged"] = [["r", k] for k in sorted(units) if units[k]["at"] == target]
    prior._vacancy(s, target)
    prior._cover(s, layout, rules)


def _declare(p, header, s, report, journal, layout):
    args = journal.events[journal.i]["args"]
    check(type(args) is list and len(args) <= 1 and all(_token(h) for h in args)
          and (args == report["mandatory"] or not report["mandatory"]
               and args and args[0] in report["optional"]), "SPLIT_TARGET")
    if not args:
        journal.accept("AX", "DECLARE", "DECLARE", [], s)
        return "", None, {}
    target, = args
    retired = tuple(report["arrivals"].get(target, ()))
    inputs = p, header["seed"], 0, s["units"], target, retired
    battle, menu = combat.roll(*inputs)
    s["index"] = battle["index_end"]
    journal.accept("AX", "DECLARE", "DECLARE", args, s)
    paths = {}
    rules = p.dp.movement
    if battle["result"] and battle["result"]["retreat"] > 0:
        orders = journal.events[journal.i]["args"]
        paths = _routes(s, layout, target, battle["result"]["retreat"], orders, rules)
        prior_rolls = battle["rolls"]
        battle, menu = combat.roll(*inputs, paths=paths)
        check(battle["index_end"] == s["index"] and _same(prior_rolls, battle["rolls"]),
              "SPLIT_RETREAT_STREAM")
        journal.accept("CW", "ROUTE", "ROUTE", orders, s)
    claims = {}
    for _ in ("AX", "CW"):
        event = journal.events[journal.i]
        side, loss = event["actor"], event["args"]
        check(type(side) is str and side in ("AX", "CW") and side not in claims
              and any(_same(choice, loss) for choice in menu[side]), "SPLIT_CLAIM")
        claims[side] = loss
        if len(claims) == 2:
            _post(s, battle, claims, target, paths, rules, layout)
        journal.accept(side, "CLAIM", "CLAIM", loss, s)
    return target, battle, claims


def verify(p, row):
    """Validate all windows, command versions and balances through a single END."""
    try:
        header, q, s, graph = _open(p, row)
        commands = row["commands"]
        # One withdrawal, a declaration, a plan, two claims, up to two
        # transfers or two orders per existing guard, and an acknowledgment.
        check(type(commands) is list and 2 <= len(commands) <= 6+max(2, 2*len(s["guards"])),
              "SPLIT_LENGTH")
        journal = prior._Journal(header, commands)
        rules = p.dp.movement
        layout = q["state"]["layout"]
        report = _withdraw(q, s, graph, rules, journal)
        target, battle, claims = _declare(p, header, s, report, journal, layout)
        if any(c for n, c in s["losses"].values()):
            import check_transfer_s as transfer

            transfer.accept(s, q, rules, target, journal)
            journal.accept("CW", "REDEPLOY", "END", [], s)
            totals = transfer.totals(q, s)
        else:
            prior._redeploy(s, target, graph, rules, layout, journal)
            totals = prior._totals(q, s)
        check(journal.i == len(commands), "SPLIT_TAIL")
        expected = header | dict(commands=commands, state=s, report=report, target=target,
                                 battle=battle, claims=claims, totals=totals)
        tip = digest(expected)
        check(_same(row, expected | dict(hash=tip)), "SPLIT_REPLAY")
        return tip
    except _MALFORMED as exc:
        raise ValueError("SPLIT_SCHEMA") from exc


def verify_stop(p, row):
    """Prove the secondary table blocks the proposed declaration before commit."""
    try:
        header, q, s, graph = _open(p, row)
        commands = row["commands"]
        check(type(commands) is list and len(commands) <= 1, "STOP_LENGTH")
        journal = prior._Journal(header, commands)
        report = _withdraw(q, s, graph, p.dp.movement, journal)
        target = row["target"]
        check(journal.i == len(commands) and _token(target)
              and target in (report["mandatory"] or report["optional"]), "STOP_CHOICE")
        retired = tuple(report["arrivals"].get(target, ()))
        try:
            combat.roll(p, header["seed"], 0, s["units"], target, retired)
        except ValueError as error:
            check(str(error) in ("UNRESOLVED_CRT_GAP", "UNRESOLVED_MORALE_GAP"), "STOP_REASON")
            body = header | dict(commands=commands, report=report, target=target, reason=str(error),
                                 index=s["index"], tip=journal.tip, unchanged=digest(s))
            check(_same(row, body | dict(hash=digest(body))), "STOP_REPLAY")
            return row["hash"]
        raise ValueError("STOP_RESOLVED")
    except _MALFORMED as exc:
        raise ValueError("STOP_SCHEMA") from exc
