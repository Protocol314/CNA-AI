"""Independent P2-X journal replay using W custody and the second combat tables.

Only the authenticated opening and submitted decisions are inputs. Derive the
target set, invoice, owner allocations, guard movements and phase trace again.
"""
from collections import Counter
from copy import deepcopy

import audit_r
import audit_w
import check_battle_s
import check_convoy_w
import check_move_v
from check_pool_p import _token
import check_routes_x
import check_transfer_w
from custody import check, digest
from scenarios_x import opening
from window_k import _same


_OTHER = {"AX": "CW", "CW": "AX"}


def _account(s):
    """Attribute each dead detail to its original donor once in W's root balance."""
    issued, fallen, guards = s["issued"], s["fallen"], s["guards"]
    check(fallen.keys().isdisjoint(guards)
          and {k: d["donor"] for k, d in guards.items()} | fallen
          == {k: v for k, v in issued.items() if k not in s["returned"]}, "X_ISSUED")
    check(s["orphaned"] == sorted(k for k, d in guards.items() if d["donor"] not in s["units"]),
          "X_ORPHANS")
    booked = Counter()
    for batch in s["receipts"].values():
        if batch["exit"] < 0:
            booked.update(batch["sources"])
    check(dict(booked) == {k: c for k, (_, _, c) in s["ledger"].items() if c}, "X_CUSTODY")
    lines = deepcopy(s["ledger"])
    for k, donor in fallen.items():
        initial, lost, captured = lines.pop(k)
        check(k not in s["units"] and initial == lost == 1 and 0 <= captured <= lost, "X_FALLEN")
        lines[donor][0] += initial
        lines[donor][1] += lost
        lines[donor][2] += captured
    totals = audit_w._account(s | dict(ledger=lines))
    return totals | dict(fallen=len(fallen))


def _register(s, starts):
    """Generate receipts from the settled loss owners and pre-retreat hexes."""
    check(not s["pending"], "X_QUEUE")
    buckets = {}
    for side, rows in s["rounds"][-1]["claims"].items():
        for k, _, count in rows:
            if count:
                buckets.setdefault((_OTHER[side], starts[k]), {})[k] = count
    for i, (owner, origin) in enumerate(sorted(buckets)):
        sources = buckets[owner, origin]
        group = "C" + str(len(s["rounds"])) + owner + str(i)
        s["pending"].append(dict(group=group, owner=owner, origin=origin, sources=sources,
                                 count=sum(sources.values()), spent=0, exit=-1))
    s["orphaned"] = sorted(k for k, d in s["guards"].items() if d["donor"] not in s["units"])


def _report(s, q, rules, actor):
    grid, stacks, zones = check_move_v._snapshot(s, q, rules, actor)
    own = {h for h, stack in stacks.items() if stack[0]["side"] == actor}
    lines = {u["at"] for k, u in s["units"].items() if k not in s["guards"] and u["side"] == actor}
    required = {h for h in zones if not own.isdisjoint(grid[h])}
    check(len(required) <= 2, "UNRESOLVED_MULTIPLE_DUTY")
    check(all(zones.isdisjoint(grid[h]) for h in own - lines), "UNRESOLVED_GUARD_ONLY_DUTY")
    optional = {h for h in stacks.keys() - own - required if not lines.isdisjoint(grid[h])}
    return dict(mandatory=sorted(required), optional=sorted(optional)), grid


def _declare(s, actor, grid, plan):
    check(type(plan) is list and len(plan) <= len(grid), "X_PLAN")
    units = s["units"]
    targets, attackers = set(), set()
    for order in plan:
        check(type(order) is list and len(order) == 2 and all(_token(v) for v in order),
              "X_PLAN_ROW")
        target, key = order
        check(target not in targets and key not in attackers and key not in s["guards"]
              and units[key]["side"] == actor and units[key]["at"] in grid[target], "X_ATTACKER")
        for pair in s["engaged"]:
            if key in pair:
                check(all(units[k]["at"] == target for k in pair if k != key), "X_LOCK")
        targets.add(target)
        attackers.add(key)
    report = s["report"]
    if report["mandatory"]:
        check(targets == set(report["mandatory"]), "X_MANDATORY")
    else:
        check(len(targets) <= 1 and targets <= set(report["optional"]), "X_OPTIONAL")
    s["plan"] = plan


def _prepare(s, actor, attacker, target, price, rules):
    live = s["units"]
    origin = live[attacker]["at"]
    if origin not in s["paid"]:
        members = sorted(k for k, u in live.items() if u["at"] == origin)
        for k in members:
            u = live[k]
            prior = int(u["spent"])
            u["spent"] = str(prior + price)
            u["cohesion"] -= max(0, price - max(0, u["cpa"] - prior))
            check(u["cohesion"] > rules["collapse"], "UNRESOLVED_COLLAPSE")
        s["paid"][origin] = members
    check(attacker in s["paid"][origin] and live[attacker]["side"] == actor, "X_PREPAID")
    defenders = {k for k, u in live.items() if u["at"] == target}
    lines, details = sorted(defenders - s["guards"].keys()), sorted(defenders & s["guards"].keys())
    check(1 <= len(defenders) <= 4 and len(lines) <= 2
          and all(live[k]["side"] != actor for k in defenders), "X_DEFENDERS")
    aliases = {"r": attacker, **dict(zip(("b", "c"), lines))}
    aliases.update({"g" + str(i): k for i, k in enumerate(details, 1)})
    # The role adapter has already debited the entire stack. A zero account
    # keeps actual morale and incurs no second overage in the single-attack table.
    roster = {alias: live[key] | dict(side="CW") for alias, key in aliases.items()}
    roster["r"].update(side="AX", spent="0")
    return aliases, roster


def _post(s, q, rules):
    turn = s["rounds"][-1]
    b, aliases = turn["battle"], turn["aliases"]
    live = s["units"]
    starts = {k: u["at"] for k, u in live.items()}
    for side, rows in turn["claims"].items():
        role = "AX" if side == turn["side"] else "CW"
        check(sum(n for _, n, c in rows) == b["due"][role]
              and sum(c for _, n, c in rows) == b["captured"][role], "X_INVOICE")
        for k, n, c in rows:
            check(live[k]["side"] == side and 0 <= c <= n <= live[k]["toe"], "X_DEBIT")
            s["ledger"][k][1] += n
            s["ledger"][k][2] += c
            live[k]["toe"] -= n
            if not live[k]["toe"]:
                del live[k]
                if k in s["guards"]:
                    s["fallen"][k] = s["guards"].pop(k)["donor"]
    check(live, "X_EMPTY")
    for alias, k in aliases.items():
        if k not in live:
            continue
        u = live[k]
        role = "AX" if alias == "r" else "CW"
        u["spent"] = str(int(u["spent"]) + b["charges"][alias] - b["refunds"][alias])
        u["cohesion"] = b["paid_levels"][alias] - b["penalty"][role]
        check(u["cohesion"] > rules["collapse"], "UNRESOLVED_COLLAPSE")
        if k not in s["guards"]:
            audit_r._rank(u)
    s["eligible"] = sorted(live.keys() & set(s["eligible"]))
    pairs = {tuple(pair): kind for kind in ("engaged", "contact") for pair in s[kind]
             if all(k in live for k in pair)}
    attacker = turn["attacker"]
    if attacker in live:
        for alias, k in aliases.items():
            if alias == "r" or k not in live:
                continue
            pair = (attacker, k) if turn["side"] == "AX" else (k, attacker)
            if len(b["surrender"]) == 2 or (b["result"] and b["result"]["engaged"]):
                pairs[pair] = "engaged"
            else:
                pairs.setdefault(pair, "contact")
    for kind in ("engaged", "contact"):
        s[kind] = [list(pair) for pair in sorted(pairs) if pairs[pair] == kind]
    if turn["route"]:
        free = {lot["at"] for lot in s["lots"] if lot["phase"] == "FREE"}
        check(all(free.isdisjoint(path) for k, path in turn["route"] if k in live),
              "UNRESOLVED_RETREAT_ENTRY")
        s = check_routes_x.travel(s, q, rules, turn["route"])
        live = s["units"]
    target = turn["target"]
    if all(u["at"] != target for u in live.values()):
        s["opened"].append(target)
        if attacker in live:
            before = live[attacker]["cohesion"]
            after = min(rules["bonus_limit"], before + rules["vacate_gain"])
            live[attacker]["cohesion"] = after
            s["awards"].append([1, target, attacker, before, after])
    s["resolved"].append(target)
    s = check_convoy_w.settle(s, q, rules)
    _register(s, starts)
    return s


class Reader(audit_r._Journal):
    def __init__(self, p, row):
        self.p, self.rules = p, p.dp.movement
        self.base, self.s, self.q, self.side = opening(p, row["id"])
        self.trace = []
        super().__init__(self.base, row["commands"])

    def mark(self, node, action):
        self.trace.append([self.i, self.side, 1, node, action])

    def event(self, window, action, args=None, actor=None):
        self.accept(actor or self.side, window, action, [] if args is None else args, self.s)

    def declare(self):
        self.s["report"], grid = _report(self.s, self.q, self.rules, self.side)
        for node, op in (("III.G.1", "DONE"), ("III.G.2", "ACK"), ("III.G.3", "NEXT"),
                         ("III.G.3.a", "ACK"), ("III.G.3.b", "ACK"), ("RESOLVE", "NEXT"),
                         ("III.G.3.c", "PASS")):
            self.mark(node, op)
        self.event("MOVE", "STOP")
        args = self.events[self.i]["args"]
        _declare(self.s, self.side, grid, args)
        if args:
            self.event("DECLARE", "DECLARE", args)
        self.mark("III.G.3.d", "ACK")
        self.mark("III.G.3.e", "NONE")
        if args:
            self.event("LOCK", "LOCK", actor=_OTHER[self.side])
        else:
            self.mark("III.G.3.f", "NONE")
            self.mark("III.G.4", "ACK")
            self.event("DECLARE", "DECLARE")

    def close_battle(self):
        if not self.s["pending"] and len(self.s["resolved"]) == len(self.s["plan"]):
            self.mark("III.G.3.f", "ASSAULT")
            self.mark("III.G.4", "ACK")

    def transfers(self, combat):
        while self.s["pending"]:
            owner = self.s["pending"][0]["owner"]
            args = self.events[self.i]["args"]
            self.s = check_transfer_w.step(self.s, self.q, self.rules, owner, args)
            if args[1] == "FORM":
                future = self.s["plan"][len(self.s["resolved"]):]
                check(all(self.s["units"][args[2]]["at"] != h and k != args[2] for h, k in future),
                      "X_RESERVED_ATTACKER")
            if combat:
                self.close_battle()
            self.event("TRANSFER", "TRANSFER", args, owner)

    def fight(self):
        s = self.s
        i = len(s["resolved"])
        target, key = s["plan"][i]
        price = self.p.second["combat"]["costs"]["attack"]
        aliases, roster = _prepare(s, self.side, key, target, price, self.rules)
        inputs = self.p, self.base["seed"], s["index"], roster, target
        b, menu = check_battle_s.roll(*inputs)
        b["charges"]["r"] = 0
        turn = dict(side=self.side, target=target, attacker=key, aliases=aliases,
                    battle=b, claims={}, route=[])
        s["rounds"].append(turn)
        s["index"] = b["index_end"]
        self.event("FIGHT", "FIGHT")
        if b["result"] and b["result"]["retreat"]:
            plan = self.events[self.i]["args"]
            locked = tuple(h for h, _ in s["plan"][i+1:])
            check_routes_x.validate(s, self.q, self.rules, self.side, key, target,
                                    b["result"]["retreat"], ("E", "N"), plan, locked)
            routes = dict(plan)
            paths = {a: routes[k] for a, k in aliases.items() if a != "r"}
            updated, menu = check_battle_s.roll(*inputs, paths=paths)
            check(updated["index_end"] == s["index"] and _same(updated["rolls"], b["rolls"]),
                  "X_RETREAT_STREAM")
            updated["charges"]["r"] = 0
            turn.update(route=plan, battle=updated)
            self.event("ROUTE", "ROUTE", plan, _OTHER[self.side])
        for last in (False, True):
            event = self.events[self.i]
            owner, args = event["actor"], event["args"]
            check(owner in _OTHER and owner not in turn["claims"], "X_CLAIM_OWNER")
            role = "AX" if owner == self.side else "CW"
            check(any(_same(args, sorted([aliases[a], n, c] for a, n, c in rows))
                      for rows in menu[role]), "X_CLAIM")
            turn["claims"][owner] = args
            if last:
                self.s = _post(s, self.q, self.rules)
                self.close_battle()
            self.event("CLAIM", "CLAIM", args, owner)
        self.transfers(True)

    def stage(self):
        self.declare()
        while len(self.s["resolved"]) < len(self.s["plan"]):
            self.fight()
        self.mark("REPEAT", "END")
        self.s.update(eligible=[], opened=[])
        self.event("REPEAT", "FINISH")
        while self.events[self.i]["action"] == "ESCORT":
            old, args = self.s, self.events[self.i]["args"]
            self.s = check_convoy_w.step(old, self.q, self.rules, self.side, "ESCORT", args)
            audit_w.Reader.entry(self, old, args[2])
            self.event("CONVOY", "ESCORT", args)
            self.transfers(False)
        first = self.side
        self.mark("III.H", "ACK")
        if first == "CW":
            self.mark("III.J", "ACK")
        self.mark("III.K", "NEXT")
        self.mark("III.K.1", "ACK")
        self.mark("III.K.2", "ACK")
        self.mark("III.L", "SKIP" if self.s["plan"] else "PASS")
        self.mark("HANDOFF", "SWAP")
        self.side = _OTHER[first]
        self.mark("III.F", "ACK")
        self.mark("III.G", "NEXT")
        self.s["eligible"] = sorted(k for k, u in self.s["units"].items()
                                    if u["side"] == self.side and k not in self.s["guards"])
        self.event("CONVOY", "PASS", actor=first)


def verify(p, row):
    try:
        check(type(row) is dict and type(row["commands"]) is list
              and 4 <= len(row["commands"]) <= 48, "X_LENGTH")
        reader = Reader(p, row)
        reader.stage()
        check(reader.i == len(reader.events), "X_TAIL")
        result = reader.base | dict(commands=reader.events, trace=reader.trace, state=reader.s,
                                    boundary="III.G.1", totals=_account(reader.s))
        check(_same(result | dict(hash=digest(result)), row), "X_RECORD")
        return row["hash"]
    except (AttributeError, KeyError, IndexError, TypeError, ArithmeticError,
            RecursionError, StopIteration) as exc:
        raise ValueError("X_SCHEMA") from exc
