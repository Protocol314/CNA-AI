"""Independent P2-I opening and joint allocation check, through III.G.3.f.

The graph, movement parameters and secondary reading are authenticated by
the caller. The opening is rebuilt from the fixture descriptors alone.
"""
from collections import Counter

import audit_d
from bridge import PARENT, PINS
from custody import check, digest
from fixtures_i import BLOCKED, CASES, LAYOUT


def _opening(p, name, case):
    # Reconstruct the ordered fixture without consulting the submitted roster.
    records = [(key, "AX", "w", n, 2) for key, n in zip("ap", case.west)]
    records.append(("f", "AX", "s", case.south, 2))
    if case.third:
        records.append(("j", "AX", "u", 20, 2))
    records.extend((k, "CW", "x", 10, 2) for k in "bcd"[:case.defenders])
    records.extend((f"t{i}", "CW", at, 10, stack)
                   for i, (at, stack) in enumerate(case.screens))

    units, traits = [], []
    stacks, strength = Counter(), Counter()
    for k, side, at, n, stack in records:
        stacks[at] += stack
        strength[at] += n
        account = dict(cpa=18, spent="0", cohesion=0, training=False)
        units.append(dict(key=k, side=side, at=at, account=account, motor=False, kind="line",
                          size="brigade", stack=stack, defense=n, combat=True, attached=False,
                          engaged=[], fighting=False, on_route=False, voluntary="0", breakdown="0",
                          repeat=True, reserve="", building=False, german=False, parent="",
                          assigned=False, remaining_size=""))
        traits.append(dict(key=k, toe=n, kind="line", barrage=0, anti=0, assault=1,
                           defense=1, ammo=True, italian=False))

    rules = p.dp.movement
    xy = {k: (q, r) for k, q, r in LAYOUT}
    origins = {u["at"] for u in units if u["side"] == "AX"}
    check(max(stacks.values()) <= rules["terrain"]["clear"][3], "LOCK_CAPACITY")
    for at in origins:
        q, r = xy[at]
        projecting = set()
        for v in units:
            h = v["at"]
            a, b = xy[h]
            if (v["side"] == "CW" and max(abs(a-q), abs(b-r), abs(a+b-q-r)) == 1
                    and stacks[h] > rules["zoc_stack"] and strength[h] >= rules["zoc_strength"]):
                projecting.add(h)
        check(projecting == {"x"}, "LOCK_PROJECTION")
    actors = sorted(u["key"] for u in units if u["side"] == "AX")
    defenders = sorted(u["key"] for u in units if u["at"] == "x")
    duties = [dict(side="AX", target="x", projectors=defenders, affected=actors,
                   required=actors, waived=[], forced=[], blocked=[])]
    orders = [dict(side="AX", target="x", kind="ASSAULT", units=actors)]
    segment = dict(units=units, pending=[], stopped=[], moved=[], current="", obligations=defenders,
                   surrendered=[], vacated=[], advance=[], rail_start=[], trains=[], railed=[])
    cursor = dict(gt=1, node=audit_d.START, version=0, os=1, holder="AX", first="AX",
                  active="AX", cycle=1, organized=7, engaged=[])
    initial = dict(cursor=cursor, segment=segment, waiting=[], stance=[], barrage=[], pinned=[],
                   spent=[], assignments=[], probes=[], quotes=[], settled=False, index=0, hold="")
    state = digest([cursor, segment, traits, duties, orders])
    tip = digest(["DEV-LAND-CONVERGE", p.dp.graph.hash, name, case.seed, LAYOUT, state])
    return dict(id=name, profile="DEV-LAND-ASSIGN", parent=name, anchor=PARENT,
                graph_hash=p.dp.graph.hash, readings=PINS, parent_tip=tip, parent_state=state,
                seed=case.seed, traits=traits, orders=orders, duties=duties,
                initial=initial, movement=rules)


class _Lock(audit_d._Audit):
    """Reuse D's event and state comparisons with the I fixture's fixed plans."""
    def __init__(self, p, name, raw):
        case = (CASES | BLOCKED)[name]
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
            if attacker or (u["at"] == "x" and k != case.held):
                self.plans[side].append([k, "x", "CLOSE", u["defense"]])
            else:
                self.plans[side].append([k, "", "WITHHOLD", u["defense"]])

    def verify_rows(self, actor, action, rows):
        expected = self.plans[actor] if action == "ASSIGN" else []
        audit_d._equal(rows, expected, "LOCK_ROWS")

    def classify(self):
        # All attacking counters committed the full pool. Each participating
        # origin owes a single charge. Every occupant of x awaits a final rate.
        self.s["probes"] = [["x", "ASSAULT"]]
        self.s["quotes"] = self.due

    def retreat(self, rows):
        raise ValueError("LOCK_EARLY_RETREAT")

    def engine(self, node):
        if node == audit_d.START + ".e":
            self.s["hold"] = "CLOSE_HANDOFF"
        else:
            check(node in (audit_d.START, "RESOLVE"), "LOCK_AUTO")
        return []


def verify(p, name, reverse, raw, events):
    """Check the fixed seat order, complete evidence and costs before resolution."""
    check(type(name) is str and (name in CASES or name in BLOCKED)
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
