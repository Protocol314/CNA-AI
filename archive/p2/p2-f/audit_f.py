"""Independent P2-F journal verifier for the authenticated clear corridor.

The caller checks ancestry and the opening snapshot. Only the selected action,
its arguments and command ID come from each event. Reconstruct all other
fields, including the full state and the continuation of the P2-C wear stream.
"""
from collections import defaultdict
from copy import deepcopy
from fractions import Fraction
from hashlib import sha256
import re

from custody import digest


def _check(ok, reason):
    if not ok:
        raise ValueError("FOLLOW_" + reason)


def _pair(seed, index, faces):
    prefix = b"CNA-AI/wear/sha256-byte/v1\0" + seed.to_bytes(8, "big")
    dice, draws = [], []
    for _ in range(2):
        for _ in range(64):
            value = sha256(prefix + index.to_bytes(8, "big")).digest()[0]
            bucket, face = divmod(value, faces)
            accepted = bucket < 256 // faces
            draws.append(dict(index=index, raw=value, accepted=accepted))
            index += 1
            if accepted:
                dice.append(face + 1)
                break
        else:
            raise ValueError("FOLLOW_STREAM")
    return dice, draws


class _Audit:
    def __init__(self, raw, second):
        self.raw, self.wear = raw, second["wear"]
        self.head, self.ids = digest(raw), set()
        self.s = s = deepcopy(raw["initial"])
        self.seg = seg = s["segment"]
        self.units = {u["key"]: u for u in seg["units"]}
        self.a = self.units["a"]
        self.enemies = [u for u in seg["units"] if u["side"] == "CW"]
        self.xy = {t["key"]: (t["q"], t["r"]) for t in raw["tiles"]}
        self.r = raw["movement"]
        _check(s["cursor"]["node"] == "III.G.4" and s["cursor"]["active"] == "AX"
               and not any(s[k] for k in ("steps", "trip", "hold", "orders", "checked", "pending_marker")),
               "START")
        _check(not any(seg[k] for k in ("obligations", "moved", "pending", "stopped", "current")),
               "OPEN_MOVEMENT")
        _check(all(t["land"] == "clear" and not t["mine"] and not t["rain"] for t in raw["tiles"])
               and len(self.xy) == len(raw["tiles"]), "TERRAIN")
        _check(self.a["side"] == "AX" and self.a["combat"] and raw["eligible"] == ["a"]
               and len(self.units) == len(seg["units"]) and self.enemies
               and not any(u["motor"] for u in self.enemies), "ROSTER")
        self.opening()

    def opening(self):
        # The authenticated predecessors all started with a single occupied
        # defensive hex. A partial departure cannot create a vacancy.
        s = self.s
        empty = all(u["at"] != "h2" for u in self.units.values())
        _check(self.seg["advance"] == (["h2"] if empty else []), "VACANCY")
        _check(set(s["toe"]) == self.units.keys(), "TOE_KEYS")
        _check({t["key"] for t in s["stocks"]} == {k for k,u in self.units.items() if u["motor"]}
               and len(s["stocks"]) == int(self.a["motor"]), "MOTOR_KEYS")
        for stock in s["stocks"]:
            _check(stock["ready"] == s["toe"][stock["key"]], "CARRY")
        contacts = set()
        for key, u in self.units.items():
            n = s["toe"][key]
            _check(type(n) is int and n > 0 and (key in self.raw["guns"] or n == u["defense"]),
                   "STRENGTH")
            links = u["engaged"]
            _check(len(set(links)) == len(links), "DUPLICATE_LINK")
            for other in links:
                v = self.units[other]
                _check(v["side"] != u["side"] and key in v["engaged"]
                       and self.distance(v["at"], u["at"]) == 1, "ENGAGEMENT")
            if u["side"] != "AX" or links or not u["combat"]:
                continue
            if self.zone(u["at"]) or any(
                    k == key and self.distance(u["at"], self.units[target]["at"]) == 1
                    for k, target in self.raw["participants"]):
                contacts.add(key)
        _check(s["contacts"] == sorted(contacts), "CONTACTS")

    def distance(self, start, end):
        x, y = self.xy[start]
        i, j = self.xy[end]
        return max(abs(x-i), abs(y-j), abs(x+y-i-j))

    def zone(self, at):
        # A weak counter can help the entire stack meet both thresholds.
        groups = defaultdict(list)
        for u in self.enemies:
            if (u["combat"] and u["kind"] != "convoy" and self.distance(u["at"], at) == 1
                    and u["account"]["cohesion"] > self.r["collapse"]):
                groups[u["at"]].append(u)
        return {u["key"] for group in groups.values()
                if sum(v["stack"] for v in group) > self.r["zoc_stack"]
                and sum(v["defense"] for v in group) >= self.r["zoc_strength"] for u in group}

    def step(self, args):
        s, seg, a, r = self.s, self.seg, self.a, self.r
        _check(len(args) == 3 and args[0] == "a" and args[2] == "" and s["steps"] < 4,
               "STEP")
        origin, dest = a["at"], args[1]
        account = a["account"]
        _check(a["repeat"] and not seg["stopped"] and account["cpa"] > 0
               and account["cohesion"] > r["collapse"] and self.distance(origin, dest) == 1,
               "MOBILITY")
        occupants = [u for u in self.units.values() if u["at"] == dest]
        _check(all(u["side"] == "AX" for u in occupants), "OCCUPIED")
        foot, motor, wear, capacity = r["terrain"]["clear"]
        _check(a["stack"] + sum(u["stack"] for u in occupants) <= capacity, "STACK")
        cover = any(u["combat"] and u["account"]["cohesion"] > r["collapse"] for u in occupants)
        entrant = not cover and self.zone(dest)
        departure = self.zone(origin)
        _check(not (entrant and departure) or dest in seg["advance"], "ZONE")
        cp = Fraction(motor if a["motor"] else foot)
        bp = Fraction(wear) if a["motor"] else Fraction()
        if not s["steps"]:
            s["trip"] = origin
            if a["engaged"]:
                cp += r["disengage"]
            elif departure or "a" in s["contacts"]:
                cp += r["break_contact"]
        voluntary = Fraction(a["voluntary"]) + cp
        cpa = account["cpa"]
        if not a["motor"] and cpa <= r["nonmotor_max"]:
            _check(voluntary <= cpa * Fraction(r["voluntary_factor"]), "VOLUNTARY")
        old = Fraction(account["spent"])
        penalty = max(0, old+cp-cpa) - max(0, old-cpa)
        _check(penalty.denominator == 1, "FRACTIONAL_DP")
        account["spent"] = str(old + cp)
        account["cohesion"] -= int(penalty)
        for key in a["engaged"]:
            self.units[key]["engaged"].remove("a")
        a.update(at=dest, engaged=[], on_route=False, voluntary=str(voluntary),
                 breakdown=str(Fraction(a["breakdown"]) + bp))
        s["contacts"] = [k for k in s["contacts"] if k != "a"]
        s["steps"] += 1
        seg.update(moved=["a"], current="a")
        if entrant or account["cohesion"] <= r["collapse"]:
            seg["stopped"] = ["a"]
        return dict(unit="a", origin=origin, to=dest, way="", cp=str(cp), bp=str(bp))

    def finish(self):
        due = set()
        for u in self.units.values():
            if u["side"] == "AX":
                u["repeat"] = u["repeat"] and any(
                    v["combat"] and self.distance(u["at"], v["at"]) <= self.r["repeat_radius"]
                    for v in self.enemies)
                if u["combat"]:
                    due.update(self.zone(u["at"]))
        self.seg.update(obligations=sorted(due), moved=[], stopped=[], current="",
                        advance=self.seg["vacated"], vacated=[])

    def check_wear(self):
        s, a, b = self.s, self.a, self.wear
        origin = s["trip"]
        s.update(trip="", checked=True)
        if not (origin and a["motor"]):
            return []
        stock, = s["stocks"]
        _check(stock["key"] == "a" and stock["ready"] == s["toe"]["a"], "STOCK")
        bp = Fraction(a["breakdown"])
        band = next(i for i, upper in enumerate(b["ceilings"]) if upper is None or bp <= upper)
        _check(band >= stock["checked"], "REGRESSION")
        column = max(0, min(band + stock["bar"], len(b["ceilings"])-1)) if band else 0
        start = s["wear_index"]
        draws, dice, pct, loss = [], [], 0, 0
        if column and band > stock["checked"]:
            dice, draws = _pair(self.raw["seed"], start, b["faces"])
            code = 10*dice[0] + dice[1]
            pct = next(p for p, last in zip(b["percent"], b["last_pair"][column]) if code <= last)
            n = stock["ready"]
            if n != 1 or pct != b["single_ignore"]:
                loss = (n*pct + 99) // 100
                if pct == b["alternate"]["percent"]:
                    alt = Fraction(b["alternate"]["ratio"]) * n
                    _check(loss == -(-alt.numerator // alt.denominator), "ROUNDING")
            _check(loss < n, "DEPLETED")
        s["wear_index"] += len(draws)
        stock.update(checked=band or -1, ready=stock["ready"]-loss)
        s["toe"]["a"] -= loss
        a["defense"] -= loss
        if loss:
            near = any(v["combat"] and v["size"] in ("brigade", "division")
                       and self.distance(v["at"], origin) <= 2 for v in self.enemies)
            if near and a["at"] != origin:
                s["pending_marker"] = [origin, a["at"], loss]
            else:
                s["markers"].append(dict(unit="a", at=a["at"], amount=loss,
                                         version=s["cursor"]["version"]))
        return [dict(raw=band, column=column, start=start, end=s["wear_index"],
                     draws=draws, dice=dice, broken=loss, percent=pct)]

    def place(self, args):
        origin, dest, total = self.s["pending_marker"]
        _check(len(args) == 1 and re.fullmatch("[1-9][0-9]*", args[0])
               and len(args[0]) <= len(str(total)), "PLACEMENT_FIELDS")
        n = int(args[0])
        _check(total <= 2*n and n <= total, "PLACEMENT_COUNT")
        for at, count in ((origin, n), (dest, total-n)):
            if count:
                self.s["markers"].append(dict(unit="a", at=at, amount=count,
                                              version=self.s["cursor"]["version"]))
        self.s["pending_marker"] = []

    def declare(self, args):
        # The only authorized attacker is a. A supporting gun may be under
        # pressure on a different hex without making a's order mandatory.
        near = {u["at"] for u in self.enemies if self.distance(u["at"], self.a["at"]) == 1}
        mandatory = {self.units[k]["at"] for k in self.zone(self.a["at"])}
        _check(len(args) <= 1 and mandatory <= set(args) <= near, "TARGETS")
        self.s["orders"] = [dict(side="AX", kind="ASSAULT", target=h, units=["a"]) for h in args]
        self.s["hold"] = "RENEWAL_HANDOFF" if args else "NO_ASSAULT"

    def visit(self, e):
        s = self.s
        _check(not s["hold"], "EXTRA")
        before = digest(s)
        c = s["cursor"]
        node, version = c["node"], c["version"]
        command, action, args = e["id"], e["action"], e["args"]
        _check(type(args) is list and all(type(v) is str for v in args)
               and (action in ("MOVE", "DECLARE", "PLACE") or not args), "ARGUMENTS")
        _check(type(command) is str and re.fullmatch("[a-zA-Z0-9_-]{1,40}", command),
               "COMMAND")
        edges = {
            "III.G.4": {"RELEASE": ("ACK", "REPEAT")},
            "REPEAT": {"AGAIN": ("AGAIN", "III.G"), "END": ("END", "III.H")},
            "III.G": {"NEXT": ("NEXT", "III.G.1")},
            "III.G.1": {"MOVE": ("", "III.G.1"), "DONE": ("DONE", "III.G.2")},
            "III.G.2": ({"PLACE": ("", "III.G.2")} if s["pending_marker"] else
                        {"ACK": ("ACK", "III.G.3")} if s["checked"] else {"CHECK": ("", "III.G.2")}),
            "III.G.3": {"DECLARE": ("", "III.G.3")},
        }
        choice, dest = edges[node][action]
        actor = {"CHECK": "ENGINE", "NEXT": "ENGINE", "ACK": "JOINT"}.get(action, "AX")
        _check((actor, command) not in self.ids and
               (actor != "ENGINE" or command == f"auto{version}"), "DUPLICATE_OR_AUTO")
        self.ids.add((actor, command))
        charges, checks = [], []
        if action == "END":
            self.seg["advance"] = []
            s["hold"] = "PHASE_END"
        elif action == "AGAIN":
            _check(any(u["side"] == "AX" and u["repeat"] for u in self.units.values()), "REPEAT")
            c["cycle"] += 1
        elif action == "MOVE":
            charges.append(self.step(args))
        elif action == "DONE":
            self.finish()
        elif action == "CHECK":
            checks = self.check_wear()
        elif action == "PLACE":
            self.place(args)
        elif action == "DECLARE":
            self.declare(args)
        c.update(node=dest, version=version+1)
        expected = dict(sample=self.raw["id"], prev=self.head, before=before, after=digest(s),
                        state=s, version=c["version"], id=command, actor=actor,
                        action=action, args=args, choice=choice, node=node, target=dest,
                        charges=charges, checks=checks)
        self.head = digest(expected)
        _check(digest(e) == digest(expected | {"hash": self.head}), "EVENT")


def verify(raw, events, second):
    """Audit the exact terminal trace against an externally authenticated start."""
    try:
        _check(type(events) is list and events, "EMPTY")
        audit = _Audit(raw, second)
        for e in events:
            audit.visit(e)
        _check(audit.s["hold"], "TRUNCATED")
        return audit.head
    except (KeyError, IndexError, TypeError, AttributeError, ArithmeticError, StopIteration) as exc:
        raise ValueError("FOLLOW_SCHEMA") from exc
