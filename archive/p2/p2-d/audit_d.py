"""Independent replay of the five sealed P2-C corridor handoffs.

The caller authenticates the parent and supplies its initial state, traits,
movement rules and the separate B reading. Reconstruct the entire next state
from orders, never from logged results. No production combat code is used.
"""
from collections import Counter, defaultdict
from copy import deepcopy
from fractions import Fraction
from hashlib import sha256
from itertools import combinations
import re
from struct import pack

from custody import digest


START = "III.G.3"
JOINT = {
    START + ".a": ("POSITION", "stance", START + ".b"),
    START + ".b": ("BARRAGE", "barrage", "RESOLVE"),
    START + ".d": ("ASSIGN", "assignments", START + ".e"),
}
AUTO = {
    START: ("NEXT", "NEXT", START + ".a"),
    "RESOLVE": ("RESOLVE", "NEXT", START + ".c"),
    START + ".e": ("NONE", "NONE", START + ".f"),
    START + ".f": ("NONE", "NONE", "III.G.4"),
}
GRID = {f"h{i}": (i, 0) for i in range(7)} | {"bend": (1, 1)}
STREAM = b"CNA-AI/land-barrage/sha256-byte/v1\0"


def _check(ok, reason):
    if not ok:
        raise ValueError(reason)


def _equal(value, expected, reason):
    """JSON round trips must not turn boolean flags into integers or vice versa."""
    _check(type(value) is type(expected), reason)
    if type(value) is dict:
        _check(value.keys() == expected.keys(), reason)
        for key in expected:
            _equal(value[key], expected[key], key)
    elif type(value) is list:
        _check(len(value) == len(expected), reason)
        for item, need in zip(value, expected):
            _equal(item, need, reason)
    else:
        _check(value == expected, reason)


def _adjacent(a, b):
    q, r = GRID[a]
    x, y = GRID[b]
    return max(abs(q-x), abs(r-y), abs(q+r-x-y)) == 1


class _Audit:
    def __init__(self, raw, second):
        self.sample = raw["id"]
        self.prev = digest(raw)
        self.ids = set()
        self.seed = raw["seed"]
        self.b = second
        self.rules = raw["movement"]
        self.s = deepcopy(raw["initial"])
        self.cursor = self.s["cursor"]
        self.seg = self.s["segment"]
        self.units = {u["key"]: u for u in self.seg["units"]}
        self.cards = {v["key"]: v for v in raw["traits"]}
        self.start_at = {k: u["at"] for k, u in self.units.items()}
        _check(raw["profile"] == "DEV-LAND-ASSIGN" and self.cursor["node"] == START
               and self.cursor["active"] == "AX" and type(self.cursor["version"]) is int
               and self.cursor["version"] > 0 and not any(self.seg[k]
                     for k in ("pending", "current", "stopped", "moved"))
               and re.fullmatch("[0-9a-f]{64}", raw["parent_tip"])
               and type(self.seed) is int and 0 <= self.seed < 2**64, "handoff")
        _check(len(self.units) == len(self.seg["units"]) == len(raw["traits"])
               and self.cards.keys() == self.units.keys(), "roster")
        roster = {"a": "h1", "b": "h2"}
        if "g" in self.units:
            roster.update(g="bend", b2="h2")
        _equal(self.start_at, roster, "corridor")
        self.targets = sorted(k for k, at in roster.items() if at == "h2")
        _equal(self.seg["obligations"], self.targets, "obligations")
        for k, u in self.units.items():
            t = self.cards[k]
            _check(u["side"] == ("CW" if k in self.targets else "AX")
                   and u["combat"] is True and u["kind"] == "line"
                   and not any(u[f] for f in ("assigned", "attached", "parent", "fighting",
                                              "engaged", "reserve", "building"))
                   and u["account"]["training"] is False
                   and u["account"]["cohesion"] > self.rules["collapse"]
                   and t["kind"] == ("gun" if k == "g" else "line")
                   and type(t["toe"]) is int and t["toe"] > 0, "counter")
        if "g" in self.cards:
            _check(self.cards["g"]["barrage"] == second["line"]["divisor"]
                   and self.cards["g"]["toe"] <= len(self.targets), "support capacity")
        self.support = "g" in self.cards and self.cards["g"]["toe"] == len(self.targets)
        expected = dict(side="AX", target="h2", kind="HOLD_OFF" if self.support else "ASSAULT",
                        units=["g" if self.support else "a"])
        _equal(raw["orders"], [expected], "declaration")
        for name in ("waiting", "stance", "barrage", "pinned", "spent", "assignments",
                     "probes", "quotes"):
            _equal(self.s[name], [], name)
        _equal(self.s["index"], 0, "stream")
        _equal(self.s["settled"], False, "settled")
        _equal(self.s["hold"], "", "hold")

    def verify_rows(self, actor, action, rows):
        own = {k for k, u in self.units.items() if u["side"] == actor}
        _check(all(row and row[0] in own for row in rows), "side")
        if action == "POSITION":
            if "g" in own:
                _check(rows in ([["g", "FRONT"]], [["g", "BACK"]]), "stance")
            else:
                _equal(rows, [], "stance")
            return
        stance = dict(self.s["stance"])
        if action == "BARRAGE":
            recipients = set()
            used = 0
            for k, to, n in rows:
                card = self.cards[k]
                _check(k == "g" and card["ammo"] and card["barrage"] > 0
                       and to in self.targets and to not in recipients
                       and type(n) is int and n > 0, "barrage")
                recipients.add(to)
                used += n
            if "g" in own:
                cap = self.cards["g"]["toe"]
                _check(used <= cap and (not self.support or used == cap)
                       and (stance["g"] == "FRONT" or len(rows) <= 1), "support")
            return
        seen, totals, fan = set(), Counter(), defaultdict(set)
        for k, to, role, n in rows:
            _check((k, to, role) not in seen and type(n) is int and n > 0, "share")
            seen.add((k, to, role))
            totals[k] += n
            if role == "WITHHOLD":
                _equal(to, "", "withheld")
                continue
            _check((not self.support or actor=="CW") and k not in self.s["spent"] and k not in self.s["pinned"]
                   and stance.get(k) != "BACK" and self.cards[k]["ammo"]
                   and (role == "CLOSE" or role == "ANTI" and self.cards[k]["anti"] > 0),
                   "eligibility")
            origin = self.units[k]["at"]
            if actor == "AX":
                _check(any(self.units[m]["at"] == to for m in self.targets)
                       and _adjacent(origin, to), "opposing hex")
                if role == "CLOSE":
                    fan[k].add(to)
            else:
                _check(to == origin and any(v["side"] == "AX" and _adjacent(origin, v["at"])
                                            for v in self.units.values()), "own hex")
        _check(all(_adjacent(x, y) for group in fan.values() for x, y in combinations(group, 2)),
               "fan")
        _check(dict(totals) == {k: self.cards[k]["toe"] for k in own}, "allocation total")
        if actor == "AX" and not self.support:
            if self.occupied():
                _check("h2" in fan["a"], "missing assault")
            else:
                _check(all(row[2] == "WITHHOLD" for row in rows), "vacated target")

    def occupied(self):
        return any(self.units[k]["at"] == "h2" for k in self.targets)

    def resolve(self):
        line = self.b["line"]
        points = Counter()
        for key, target, n in self.s["barrage"]:
            power, rem = divmod(n * self.cards[key]["barrage"], line["divisor"])
            _check(not rem and 0 < power <= len(line["none_last_by_points"]), "band")
            points[target] += power
        rolls = []
        faces = line["faces"]
        _check(line["order"] == "first_tens" and line["truck_roll"] is True
               and type(faces) is int and 1 < faces < 10, "roll format")
        for key in sorted(points):
            dice, raw = [], []
            while len(dice) < 4:
                _check(len(raw) < 256, "stream exhaustion")
                byte = sha256(STREAM + pack(">QQ", self.seed, self.s["index"])).digest()[0]
                self.s["index"] += 1
                raw.append(byte)
                if byte < 256 - 256 % faces:
                    dice.append(1 + byte % faces)
            boundary = line["none_last_by_points"][points[key]-1]
            result = "NONE" if dice[:2] <= list(divmod(boundary, 10)) else "PIN"
            if result == "PIN":
                self.s["pinned"].append(key)
            rolls.append(dict(unit=key, points=points[key], dice=dice, raw=raw, result=result))
        return rolls

    def debit(self, key, amount, *, moving=False):
        unit = self.units[key]
        account = unit["account"]
        prior = Fraction(account["spent"])
        ceiling = account["cpa"] or self.rules["static_cpa"]
        penalty = max(0, amount - max(0, ceiling - prior))
        _check(Fraction(penalty).denominator == 1, "fractional penalty")
        account["cohesion"] -= int(penalty)
        account["spent"] = str(prior + amount)
        if moving:
            voluntary = Fraction(unit["voluntary"]) + amount
            if ceiling <= self.rules["nonmotor_max"]:
                _check(voluntary <= ceiling * Fraction(self.rules["voluntary_factor"]),
                       "voluntary cap")
            unit["voluntary"] = str(voluntary)
            unit["on_route"] = False

    def retreat(self, rows):
        # Each CW counter starts next to a single AX counter in each
        # neighboring AX hex. Those small stacks exert no zone in this set.
        ax = [u for u in self.units.values() if u["side"] == "AX"]
        _check(rows and all(u["stack"] <= self.rules["zoc_stack"] for u in ax), "scope")
        price, _, _, capacity = self.rules["terrain"]["clear"]
        seen, charges = set(), []
        for key, path in rows:
            unit = self.units[key]
            _check(key in self.targets and key not in seen and key not in self.s["pinned"]
                   and not unit["motor"] and unit["account"]["cpa"]
                   and type(path) is list and 0 < len(path) < len(GRID)
                   and len(set(path + [unit["at"]])) == len(path) + 1, "retreat")
            seen.add(key)
            for to in path:
                origin = unit["at"]
                _check(_adjacent(origin, to) and not any(v["at"] == to for v in ax)
                       and unit["account"]["cohesion"] > self.rules["collapse"], "path")
                self.debit(key, Fraction(price), moving=True)
                unit["at"] = to
                charges.append(dict(unit=key, origin=origin, to=to, way="",
                                    cp=str(Fraction(price)), bp="0"))
            _check(sum(u["stack"] for u in self.units.values() if u["at"] == unit["at"])
                   <= capacity, "capacity")
        self.s["spent"] = sorted(seen)
        return charges

    def classify(self):
        """Calculate participation and costs per hex, retaining both snapshots."""
        attacking = defaultdict(set)
        totals, anti = Counter(), set()
        for key, to, role, n in self.s["assignments"]:
            if role == "ANTI":
                anti.add((key, to))
            elif role == "CLOSE" and key not in self.targets:
                totals[key] += n
                attacking[to].add(key)

        rates = self.b["costs"]
        due = {}
        for _, key, _ in self.s["barrage"]:
            due["g"] = rates["attack"]
            # Rate for an ordinary incoming barrage alone remains disputed.
            for k in self.targets:
                if self.start_at[k] == self.start_at[key]:
                    due[k] = rates["defend"] if self.support else None
        for key, to in anti:
            if key not in self.targets:
                due[key] = rates["attack"]
                for k in self.targets:
                    if self.units[k]["at"] == to:
                        due[k] = rates["defend"]
        for to, group in sorted(attacking.items()):
            share = Fraction(sum(totals[k] for k in group), sum(self.cards[k]["toe"] for k in group))
            small = share < Fraction(self.b["probe_fraction"])
            self.s["probes"].append([to, "PROBE" if small else "ASSAULT"])
            for key in group:
                due.setdefault(key, rates["probe"] if small else rates["attack"])
            for key in self.targets:
                if self.units[key]["at"] == to:
                    due[key] = rates["defend"] if self.s["barrage"] else None
        self.s["quotes"] = [dict(unit=k, cp=due[k]) for k in sorted(due)]
        if attacking and anti:
            self.s["hold"] = "ANTI_HANDOFF"
        elif not self.support and not self.occupied():
            self.s["hold"] = "UNRESOLVED_VACATED"

    def engine(self, node):
        if node == "RESOLVE":
            return self.resolve()
        if node == START + ".e" and self.s["probes"]:
            small = any(role == "PROBE" for _, role in self.s["probes"])
            defended = any(k in self.targets and role=="CLOSE" and target=="h2"
                           for k,target,role,_ in self.s["assignments"])
            self.s["hold"] = "UNRESOLVED_PROBE_TIME02" if small else (
                "CLOSE_HANDOFF" if defended else "NO_DEFENSE_HANDOFF")
        if node == START + ".f":
            _check(self.support, "incomplete commitment")
            for q in self.s["quotes"]:
                _check(type(q["cp"]) is int, "pending cost")
                self.debit(q["unit"], q["cp"])
            self.s.update(hold="SEGMENT_COMPLETE", settled=True, pinned=[])
            self.seg["obligations"] = []
        return []

    def visit(self, event):
        _check(type(event) is dict and not self.s["hold"], "extra event")
        before = digest(self.s)
        node, version = self.cursor["node"], self.cursor["version"]
        token, actor, args = event["id"], event["actor"], event["args"]
        _check(type(token) is str and re.fullmatch("[A-Za-z0-9_-]{1,40}", token)
               and (actor, token) not in self.ids and type(args) is list
               and all(type(row) is list for row in args), "command")
        self.ids.add((actor, token))
        rolls, charges = [], []
        if node in AUTO:
            action, choice, target = AUTO[node]
            _check(actor == "ENGINE" and token == f"auto{version}" and not args, "automatic")
            rolls = self.engine(node)
        elif node in JOINT:
            action, field, target = JOINT[node]
            _check(actor in ("AX", "CW"), "seat")
            self.verify_rows(actor, action, args)
            if not self.s["waiting"]:
                self.s["waiting"] = [[actor, sorted(args)]]
                choice, target = "", node
            else:
                side, first = self.s["waiting"].pop()
                _check(side != actor, "duplicate seat")
                self.s[field] = sorted(first + args)
                choice = "ACK"
                if action == "ASSIGN":
                    self.classify()
        else:
            _check(node == START + ".c" and actor == "CW", "window")
            target = START + ".d"
            action = choice = "RETREAT" if args else "PASS"
            if args:
                charges = self.retreat(args)
        self.cursor.update(node=target, version=version + 1)
        expected = dict(sample=self.sample, prev=self.prev, before=before, after=digest(self.s),
                        state=self.s, version=version + 1, actor=actor, id=token, action=action,
                        args=args, node=node, choice=choice, target=target, rolls=rolls, charges=charges)
        self.prev = digest(expected)
        _equal(event, expected | {"hash": self.prev}, "event")


def verify(raw, events, second):
    """Return the independently computed tip or reject incomplete or forged input."""
    pos = -1
    try:
        _check(type(events) is list and events, "empty trace")
        audit = _Audit(raw, second)
        for pos, event in enumerate(events):
            audit.visit(event)
        _check(audit.s["hold"] and not audit.s["waiting"], "incomplete trace")
        return audit.prev
    except (TypeError, KeyError, IndexError, ArithmeticError, AttributeError, ValueError,
            RecursionError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) else "malformed input"
        raise ValueError(f"combat event {pos}: {reason}") from exc
