"""Independent wear audit for the sealed corridor samples.

The movement engine supplies adjudicated edge costs. This module uses only
the second reading's inclusive ceilings and cumulative ordered-pair caps.
Movement legality, the phase graph and outer hashes are verified separately.
"""
from bisect import bisect_left
from collections import Counter
from fractions import Fraction
from hashlib import sha256


STREAM = "CNA-AI/wear/sha256-byte/v1"


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _same(got, expected, reason):
    """Compare plain records without accepting bool as int or integral floats."""
    _require(type(got) is type(expected), reason)
    if type(expected) is dict:
        _require(got.keys() == expected.keys(), reason)
        for key, item in expected.items():
            _same(got[key], item, reason)
    elif type(expected) is list:
        _require(len(got) == len(expected), reason)
        for a, b in zip(got, expected):
            _same(a, b, reason)
    else:
        _require(got == expected, reason)


class _Audit:
    def __init__(self, case, b, movement):
        self.b = b
        self.movement = movement
        if movement is not None:
            _require(all(type(movement[k]) is int for k in ("zoc_strength", "zoc_stack", "collapse")),
                     "movement thresholds")
        self.heat = {"normal": 0, "hot": b["hot"]}[case["weather"]]
        setup = case["setup"]
        seed = setup["seed"]
        _require(type(seed) is int and 0 <= seed < 2**63, "seed")
        self.prefix = STREAM.encode() + bytes(1) + seed.to_bytes(8, "big")
        self.index = 0
        self.units = {v["key"]: v for v in setup["units"]}
        _require(len(self.units) == len(setup["units"]) and
                 all(v["breakdown"] == "0" for v in self.units.values()), "initial BP")
        self.tiles = {v["key"]: (v["q"], v["r"]) for v in setup["tiles"]}
        self.at = {k: v["at"] for k, v in self.units.items()}
        self.bp = dict.fromkeys(self.units, Fraction())
        self.stocks = {s["key"]: s.copy() for s in case["stocks"]}
        expected = {k for k, v in self.units.items() if v["motor"] and v["kind"] != "motorcycle"}
        _require(self.stocks.keys() == expected and len(self.stocks) == len(case["stocks"]), "roster")
        self.initial = {}
        for key, stock in self.stocks.items():
            _same(stock["checked"], -1, "initial column")
            _require(type(stock["ready"]) is int and stock["ready"] > 0, "initial stock")
            kind = {"line": "rated", "light_truck": "truck", "motor_recon": "recon"}[
                self.units[key]["kind"]]
            bar = stock["bar"]
            _require(stock["kind"] == kind and type(bar) is int, "class")
            if kind == "rated":
                lo, hi = b["bar_range"]
                _require(lo <= bar <= hi, "rating")
            else:
                _same(bar, b["bar"][kind], "rating")
            self.initial[key] = stock["ready"]
        self.marked = Counter()
        self.waiting = []
        self.trip = None
        self.stops = []
        self.phase = "MOVE"

    def snapshot(self, units):
        _require(type(units) is dict and units.keys() == self.at.keys(), "presence")
        for key, record in units.items():
            _require(record["side"] == self.units[key]["side"]
                     and record["motor"] is self.units[key]["motor"], "identity")
            _require(record["at"] == self.at[key] and record["breakdown"] == str(self.bp[key]),
                     "location or BP")

    def near(self, key):
        # In the sealed motor samples only a lone small counter can face
        # a large enemy. The short approach is straight and unobstructed.
        q, r = self.tiles[self.at[key]]
        for other, loc in self.at.items():
            u = self.units[other]
            if (u["side"] != self.units[key]["side"] and u["combat"]
                    and u["size"] in ("brigade", "division")):
                x, y = self.tiles[loc]
                if max(abs(q-x), abs(r-y), abs(q+r-x-y)) <= 2:
                    _require(len(self.at) == 2, "unsupported origin screening")
                    return True
        return False

    def finish(self):
        if self.trip:
            self.stops.append(self.trip)
            self.trip = None

    def ends_move(self, key, e):
        # Only the sealed clear corridor is supported. Rebuild pressure
        # before a reactor leaves its hex, using surviving point strength.
        if e["args"].get("assault"):
            return True
        rules = self.movement
        if rules is None:
            return False  # A competing stop before DONE requires the thresholds.
        units = e["after_units"]
        if units[key]["cohesion"] <= rules["collapse"]:
            return True
        q, r = self.tiles[self.at[key]]
        stacks, strength = Counter(), Counter()
        for other, loc in self.at.items():
            u = self.units[other]
            if other == key or not u["combat"] or units[other]["cohesion"] <= rules["collapse"]:
                continue
            if u["side"] == self.units[key]["side"]:
                if loc == self.at[key]:
                    return False
                continue
            x, y = self.tiles[loc]
            if u["kind"] == "convoy" or max(abs(q-x), abs(r-y), abs(q+r-x-y)) != 1:
                continue
            stacks[loc] += u["stack"]
            value = u["defense"]
            if other in self.stocks:
                value = Fraction(value * self.stocks[other]["ready"], self.initial[other])
            strength[loc] += value
        return any(stacks[k] > rules["zoc_stack"] and strength[k] >= rules["zoc_strength"]
                   for k in stacks)

    def move(self, e):
        action, args, costs = e["action"], e["args"], e["costs"]
        _require(self.phase == "MOVE" and type(costs) is list and costs, "motion")
        key = costs[0]["unit"]
        if action == "MOVE" and self.trip and self.trip["unit"] != key:
            self.finish()
        if action == "WITHDRAW":
            _require(not self.units[key]["motor"] and self.units[key]["side"] == e["actor"],
                     "withdrawal class")
            _same([c["to"] for c in costs], args["path"], "withdrawal path")
        else:
            _require(key == args["unit"] and self.units[key]["side"] == e["actor"], "mover")
            path = [[args["to"], args.get("way", "")]] if action == "MOVE" else args["path"]
            _same([[c["to"], c["way"]] for c in costs], path, "path")
        origin = self.at[key]
        near = self.near(key) if key in self.stocks else False
        spent = Fraction(e["before_units"][key]["spent"])
        for c in costs:
            _require(c["unit"] == key and c["origin"] == self.at[key] and
                     c["to"] in self.tiles and c["to"] != self.at[key], "edge")
            amount = Fraction(c["bp"])
            cp = Fraction(c["cp"])
            _require(c["cp"] == str(cp) and cp > 0, "movement cost")
            spent += cp
            _require(c["bp"] == str(amount) and amount >= 0 and
                     (key in self.stocks or not amount), "charge")
            self.at[key] = c["to"]
            self.bp[key] += amount
        # No combined detachment or load actions are present in this profile.
        _same(e["after_units"][key]["spent"], str(spent), "movement total")
        if key in self.stocks:
            stop = dict(unit=key, origin=origin, at=self.at[key], bp=str(self.bp[key]), near=near)
            if action == "REACT":
                _require(not self.trip or self.movement is not None, "movement thresholds")
                self.stops.append(stop)
            elif self.trip:
                self.trip.update(at=stop["at"], bp=stop["bp"])
            else:
                self.trip = stop
            if action == "MOVE" and self.ends_move(key, e):
                self.finish()

    def pair(self):
        faces = self.b["faces"]
        draws, dice = [], []
        for _ in range(2):
            for _ in range(64):
                byte = int(sha256(self.prefix + self.index.to_bytes(8, "big")).hexdigest()[:2], 16)
                batch, face = divmod(byte, faces)
                valid = batch < 256 // faces
                draws.append(dict(index=self.index, raw=byte, accepted=valid))
                self.index += 1
                if valid:
                    dice.append(face + 1)
                    break
            else:
                raise ValueError("draw exhaustion")
        return draws, dice

    def adjudicate(self, stop, version, additions):
        b, key = self.b, stop["unit"]
        stock = self.stocks[key]
        ready = stock["ready"]
        bp = Fraction(stop["bp"])
        raw = bisect_left(b["ceilings"][:-1], bp)
        _require(ready > 0 and raw >= stock["checked"], "invalid stop")
        col = 0
        if bp > b["threshold"]:
            col = max(0, min(len(b["ceilings"])-1, raw + self.heat + stock["bar"]))
        start = self.index
        draws, dice, percent, broken = [], [], 0, 0
        if col and raw > stock["checked"]:
            draws, dice = self.pair()
            rank = bisect_left(b["last_pair"][col], int("".join(map(str, dice))))
            percent = b["percent"][rank]
            if ready != 1 or percent != b["single_ignore"]:
                broken = (ready * percent + 99) // 100
                if percent == b["alternate"]["percent"]:
                    alt = ready * Fraction(b["alternate"]["ratio"])
                    _require(broken == -(-alt.numerator // alt.denominator), "rounding conflict")
        after = stock | {"ready": ready-broken, "checked": raw or -1}
        self.stocks[key] = after
        if broken:
            at, origin = stop["at"], stop["origin"]
            if stop["near"] and at != origin:
                self.waiting.append(dict(unit=key, at=at, origin=origin, amount=broken))
            else:
                additions.append(dict(unit=key, at=at, amount=broken, version=version))
            if not after["ready"]:
                del self.at[key]
        return dict(stop=stop, raw=raw, column=col, before=stock, after=after, percent=percent,
                    broken=broken, stream=STREAM, start=start, end=self.index, draws=draws, dice=dice)

    def place(self, e, additions):
        _require(self.phase == "ACK" and self.waiting, "unexpected placement")
        item = self.waiting.pop(0)
        key = item["unit"]
        n = e["args"]["origin_count"]
        _same(e["args"], dict(unit=key, origin_count=n), "placement fields")
        _require(e["actor"] == self.units[key]["side"] and type(n) is int
                 and item["amount"] <= 2*n and n <= item["amount"], "placement")
        for at, amount in ((item["origin"], n), (item["at"], item["amount"]-n)):
            if amount:
                additions.append(dict(unit=key, at=at, amount=amount, version=e["version"]))

    def visit(self, e):
        self.snapshot(e["before_units"])
        checks, additions = [], []
        action = e["action"]
        if action in ("MOVE", "REACT", "WITHDRAW"):
            self.move(e)
        else:
            _same(e["costs"], [], "extra cost")
        for key in e["lost"]:
            _require(key not in self.stocks, "stock loss outside samples")
            del self.at[key]
        if action == "DONE":
            _require(self.phase == "MOVE", "duplicate stop")
            self.finish()
            self.phase = "CHECK"
        elif action == "CHECK":
            _require(self.phase == "CHECK" and e["node"] == "III.G.2" and e["actor"] == "ENGINE",
                     "unexpected check")
            checks = [self.adjudicate(stop, e["version"], additions) for stop in self.stops]
            self.stops.clear()
            self.phase = "ACK"
        elif action == "PLACE":
            self.place(e, additions)
        elif e["node"] == "III.G.2":
            _require(action == "ACK" and self.phase == "ACK" and not self.waiting, "check pending")
            self.phase = "MOVE"
        close = e["node"] == "HANDOFF" and e["target"] in ("IV", "V", "VI")
        _same(e["closed"], close, "stage boundary")
        if close:
            _require(not self.trip and not self.stops and self.phase == "MOVE", "unclosed journey")
            self.bp = dict.fromkeys(self.bp, Fraction())
            self.stocks = {k: s | {"checked": -1} for k, s in self.stocks.items()}
        for item in additions:
            self.marked[item["unit"]] += item["amount"]
        for key, stock in self.stocks.items():
            due = sum(a["amount"] for a in self.waiting if a["unit"] == key)
            _require(stock["ready"] + self.marked[key] + due == self.initial[key], "conservation")
        self.snapshot(e["after_units"])
        for field, expected in (("checks", checks), ("additions", additions), ("waiting", self.waiting),
                                ("stock", list(self.stocks.values())), ("wear_index", self.index)):
            _same(e[field], expected, field)


def verify(case: dict, events: list[dict], b: dict, movement: dict | None = None) -> int:
    """Verify a complete sample. Overlapping journeys require movement thresholds."""
    pos = -1
    try:
        _require(type(events) is list and events, "empty ledger")
        audit = _Audit(case, b, movement)
        for pos, event in enumerate(events):
            _same(event["version"], pos, "version")
            audit.visit(event)
            _require((event["node"] == "VI" or bool(event["hold"])) == (pos == len(events)-1),
                     "incomplete or extra events")
        _require(not audit.trip and not audit.stops and not audit.waiting and audit.phase == "MOVE",
                 "outstanding check")
        return audit.index
    except (KeyError, IndexError, TypeError, ValueError, ZeroDivisionError, OverflowError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) else "malformed input"
        raise ValueError(f"wear event {pos}: {reason}") from exc
