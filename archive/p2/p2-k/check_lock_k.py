"""Reconstruct the P2-D handoff from independent starting-card records."""
import audit_d
import check_lock_i
from custody import check,digest
from fixtures_i import Case,LAYOUT
from prepare_k import ALL as CASES
from source_k import PROFILE


def _opening(p,name,case):
    # Reuse the I clear-board layout. Re-certify pressure on x after
    # replacing its counters and change the tip to the J profile.
    shell = Case(case.seed,west=case.west,south=case.south,
                 defenders=len(case.defense),screens=case.screens)
    raw = check_lock_i._opening(p,name,shell)
    seg = raw["initial"]["segment"]
    strength = dict(zip("bcd",case.defense))
    check(len(strength)>raw["movement"]["zoc_stack"] and
          sum(strength.values())>=raw["movement"]["zoc_strength"],"PRESSURE")
    for u,t in zip(seg["units"],raw["traits"],strict=True):
        if u["at"] in ("w","s","x"):
            u.update(size="battalion",stack=1)
        if u["key"] in strength:
            u["defense"] = t["toe"] = strength[u["key"]]
    s = digest([raw["initial"]["cursor"],seg,raw["traits"],raw["duties"],raw["orders"]])
    return raw|dict(parent_state=s,parent_tip=digest([PROFILE,p.dp.graph.hash,name,case.seed,case.depths,case.lot,LAYOUT,s]))


class _Lock(check_lock_i._Lock):
    """The P2-D event reader is independent from the P2-D game host."""
    def __init__(self, p, name, raw):
        case = CASES[name]
        expected = _opening(p, name, case)
        audit_d._equal(raw, expected, "LOCK_OPENING")
        self.prev, self.sample, self.ids = digest(expected), name, set()
        self.s = expected["initial"]
        self.seg, self.cursor = self.s["segment"], self.s["cursor"]
        self.b = p.second["combat"]
        self.plans = {"AX": [], "CW": []}
        self.due = []
        for u in sorted(self.seg["units"], key=lambda v: v["key"]):
            k, side = u["key"], u["side"]
            attacker = side == "AX"
            if attacker or u["at"] == "x":
                quote = self.b["costs"]["attack"] if attacker else None
                self.due.append(dict(unit=k, cp=quote))
            if attacker or u["at"] == "x":
                self.plans[side].append([k, "x", "CLOSE", u["defense"]])
            else:
                self.plans[side].append([k, "", "WITHHOLD", u["defense"]])


def verify(p, name, reverse, raw, events):
    """Check the fixed seat order, complete evidence and costs before resolution."""
    check(type(name) is str and name in CASES
          and type(reverse) is bool and type(events) is list and len(events) == 10,
          "LOCK_SCOPE")
    try:
        audit = _Lock(p, name, raw)
        first, last = ("CW", "AX") if reverse else ("AX", "CW")
        seats = (first, last, first, last, "CW", first, last)
        command = 0
        for event in events:
            if audit.cursor["node"] not in audit_d.AUTO:
                check(event["actor"] == seats[command] and event["id"] == f"lock{command}",
                      "LOCK_ORDER")
                command += 1
            audit.visit(event)
        check(command == len(seats) and audit.cursor["node"] == "III.G.3.f"
              and audit.s["hold"] == "CLOSE_HANDOFF" and not audit.s["waiting"],
              "LOCK_INCOMPLETE")
        return audit.prev
    except (KeyError, TypeError, IndexError, AttributeError, RecursionError) as exc:
        raise ValueError("LOCK_SCHEMA") from exc
