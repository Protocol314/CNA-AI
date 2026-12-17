"""Consume a complete, single-turn structural trace using a caller-supplied outline."""

_ANCHORS = (
    "I", "II", "III", "III.A", "III.C", "III.C.1", "III.C.2", "III.C.3",
    "III.D", "III.F", "III.G", "III.G.1", "III.G.2", "III.G.3.b", "III.G.3.c",
    "III.G.3.f", "III.G.4", "III.H", "III.J", "III.K", "III.K.2", "III.L",
    "IV", "V", "VI",
)
_AUXILIARY = {"REACT", "REPEAT", "RESOLVE", "HANDOFF", "LIMIT"}
_OTHER = {"AX": "CW", "CW": "AX"}


def check_trace(printed: list[str], events: list[dict]) -> None:
    """Check structural fields only, with every event describing its pre-state."""
    if (type(printed) is not list or len(printed) != 40
            or any(type(s) is not str or not s for s in printed)
            or len(set(printed)) != len(printed) or _AUXILIARY.intersection(printed)
            or tuple(key for key in printed if key in _ANCHORS) != _ANCHORS):
        raise ValueError("invalid outline")
    if type(events) is not list or not events or type(events[0]) is not dict:
        raise ValueError("missing turn")
    gt = events[0].get("gt")
    if type(gt) is not int or not 1 <= gt <= 111:
        raise ValueError("invalid turn")
    pos = {key: n for n, key in enumerate(printed)}
    cursor = stage = cycle = 0
    holder = first = active = ""
    target = "I"

    def consume(expected):
        nonlocal cursor, target
        if target != expected or cursor == len(events):
            raise ValueError(f"unexpected transition at event {cursor}")
        event = events[cursor]
        if type(event) is not dict:
            raise ValueError(f"invalid event {cursor}")
        for field, value in (("node", expected), ("gt", gt), ("os", stage),
                             ("holder", holder), ("first", first),
                             ("active", active), ("cycle", cycle)):
            actual = event.get(field)
            if type(actual) is not type(value) or actual != value:
                raise ValueError(f"invalid {field} at event {cursor}")
        target = event.get("target")
        choice = event.get("choice")
        if type(target) is not str or type(choice) is not str:
            raise ValueError(f"invalid transition fields at event {cursor}")
        cursor += 1
        return choice

    def span(start, stop):
        for key in printed[pos[start]:pos[stop]]:
            consume(key)

    while True:
        choice = consume("I")
        if choice == "TIE":
            continue
        if gt == 1 and cursor == 1:
            choice = choice.removeprefix("PRESET_")
        if choice not in _OTHER:
            raise ValueError("invalid initiative result")
        holder = choice
        break
    span("II", "III")
    for marker in ("III", "IV", "V"):
        consume(marker)
        stage += 1
        order = consume("III.A")
        if order not in ("FIRST", "SECOND"):
            raise ValueError("invalid side order")
        first = holder if order == "FIRST" else _OTHER[holder]
        for key in printed[pos["III.A"] + 1:pos["III.C"]]:
            consume(key)

        pending = {"III.C.1": "III.C.2", "III.C.2": "III.C.3", "III.C.3": "III.D"}
        consume("III.C")
        while pending:
            if target not in pending:
                raise ValueError("missing or repeated organization segment")
            span(target, pending.pop(target))
            consume("III.C")
        span("III.D", "III.F")

        for active in (first, _OTHER[first]):
            cycle = 1
            consume("III.F")
            while True:
                consume("III.G")
                consume("III.G.1")
                while target == "REACT":
                    consume("REACT")
                    consume("III.G.1")
                span("III.G.2", "III.G.3.c")
                consume("RESOLVE")
                span("III.G.3.c", "III.G.3.f")
                if consume("III.G.3.f") not in ("ASSAULT", "NONE"):
                    raise ValueError("invalid assault choice")
                consume("III.G.4")
                repeat = consume("REPEAT")
                if repeat == "END":
                    break
                if repeat != "AGAIN":
                    raise ValueError("invalid cycle choice")
                cycle += 1
            consume("III.H")
            if active == "CW":
                consume("III.J")
            span("III.K", "IV")
            consume("HANDOFF")
        first = active = ""
        cycle = 0
    consume("VI")
    if cursor != len(events) or target != ("LIMIT" if gt == 111 else "I"):
        raise ValueError("invalid turn boundary")


_JOINT = {"II.A", "II.B", "III.C.1", "III.C.2.b", "III.C.3.b", "III.G.2",
          "III.G.3.a", "III.G.3.b", "III.G.3.d", "III.G.3.e"}
_ACTIVE = {"III.F", "III.G.1", "III.G.3.f", "III.G.4", "REPEAT",
           "III.H", "III.K.1", "III.K.2"}
_RESPONDER = {"REACT", "III.G.3.c"}
_BRANCHES = {
    "III.C": {"ONE": "III.C.1", "TWO": "III.C.2", "THREE": "III.C.3", "ADVANCE": "III.D"},
    "III.G.1": {"CONTACT": "REACT", "DONE": "III.G.2"},
    "REACT": {"PASS": "III.G.1", "REACT": "III.G.1"},
    "III.G.3.c": {"PASS": "III.G.3.d", "RETREAT": "III.G.3.d"},
}


def check_windows(events: list[dict]) -> None:
    """Check actors and participation independently of check_trace's node walk."""
    if type(events) is not list or not events:
        raise ValueError("missing windows")
    engaged = set()
    for i, event in enumerate(events):
        if type(event) is not dict or any(type(event.get(k)) is not str for k in
                                          ("node", "active", "holder", "choice", "target")):
            raise ValueError(f"invalid window fields at event {i}")
        actors = event.get("actors")
        if type(actors) is not list or any(type(actor) is not str for actor in actors):
            raise ValueError(f"invalid actors at event {i}")
        node, choice, active = event["node"], event["choice"], event["active"]
        if node in _BRANCHES and _BRANCHES[node].get(choice) != event["target"]:
            raise ValueError(f"crossed choice window at event {i}")
        if node in ("III", "IV", "V"):
            engaged.clear()
        if (node in _ACTIVE or node in _RESPONDER or node in ("III.G.3.e", "III.L")) and active not in _OTHER:
            raise ValueError(f"invalid active side at event {i}")
        if node == "III.G.3.e":
            if choice not in ("NONE", "ACTIVE", "OTHER", "BOTH"):
                raise ValueError(f"invalid participation at event {i}")
            if choice in ("ACTIVE", "BOTH"):
                engaged.add(active)
            if choice in ("OTHER", "BOTH"):
                engaged.add(_OTHER[active])
        if node == "III.G.3.f":
            if choice == "ASSAULT":
                engaged.add(active)
            elif choice != "NONE":
                raise ValueError(f"invalid assault choice at event {i}")

        expected = ["ENGINE"]
        if node == "I" or (node == "III.C" and choice != "ADVANCE"):
            expected = ["FIXTURE"]
        elif node in ("III.A", "III.B"):
            if event["holder"] not in _OTHER:
                raise ValueError(f"invalid holder at event {i}")
            expected = [event["holder"]]
        elif node in _JOINT:
            expected = ["AX", "CW"]
        elif node in ("III.E.1", "III.E.2", "III.J"):
            expected = ["CW"]
        elif node in _RESPONDER:
            expected = [_OTHER[active]]
        elif node in _ACTIVE:
            expected = [active]
        elif node == "III.L":
            if active in engaged:
                if choice != "SKIP":
                    raise ValueError(f"engaged patrol at event {i}")
            else:
                if choice not in ("PASS", "PATROL"):
                    raise ValueError(f"missing patrol decision at event {i}")
                expected = [active]
        if actors != expected:
            raise ValueError(f"wrong actor list at event {i}")
