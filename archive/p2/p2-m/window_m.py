"""P2-M CW renewal and OS closure from an authenticated P2-L REPEAT."""
from dataclasses import asdict, replace

from custody import check
import flow_l
import phase
import window_k


def _entry(graph, cursor):
    check(type(cursor) is phase.Cursor and type(cursor.cycle) is int and cursor.cycle >= 1,
          "M_CYCLE")
    expected = replace(window_k._START, node="REPEAT", active="CW",
                       cycle=cursor.cycle, engaged=phase.BOTH)
    window_k._entry(graph, cursor, expected)


def _decision(graph, cursor, choice):
    actors, enabled = graph.options(cursor)
    check(actors == ("CW",) and choice in enabled, "M_CHOICE")
    edge = enabled[choice]
    nxt = replace(phase.EFFECTS[edge.effect](cursor),
                  node=edge.target, version=cursor.version + 1)
    graph.options(nxt)
    return nxt, dict(node=cursor.node, choice=choice, target=nxt.node,
                     actors=list(actors), version=nxt.version,
                     after=asdict(nxt) | {"engaged": list(nxt.engaged)})


def edges(graph, cursor, combat):
    _entry(graph, cursor)
    check(type(combat) is bool, "M_COMBAT")
    expected = replace(cursor, cycle=cursor.cycle + 1, version=cursor.version + 13)
    cursor, line = _decision(graph, cursor, "AGAIN")
    rows = [line]
    for _ in range(12):
        if cursor.node == "III.G.3.f" and combat:
            cursor, line = _decision(graph, cursor, "ASSAULT")
        else:
            cursor, line = window_k._step(graph, cursor)
        rows.append(line)
    check(cursor == expected, "M_RENEWAL")
    return rows


def end(graph, cursor):
    _entry(graph, cursor)
    at, line = _decision(graph, cursor, "END")
    return [line, *flow_l.tail(graph, at)]


def audit(graph, cursor, kind, events):
    """Replay against prescribed node, actor and effect tables without graph execution."""
    _entry(graph, cursor)
    check(type(kind) is str and kind in ("combat", "quiet", "end"), "M_KIND")
    if kind == "end":
        script = (("REPEAT", "END", ("CW",)),) + flow_l._SCRIPTS["tail"]
        final = "III.C.1"
    else:
        common = flow_l._COMMON if kind == "combat" else window_k._ROUTE[9:19]
        script = (("REPEAT", "AGAIN", ("CW",)),) + window_k._ROUTE[7:9] + common
        final = "REPEAT"
    check(type(events) is list and len(events) == len(script), "M_LENGTH")
    for i, (node, choice, actors) in enumerate(script):
        check(cursor.node == node, "M_NODE")
        target = script[i+1][0] if i+1 < len(script) else final
        effect, changes = flow_l._effect(cursor, choice)
        window_k._check_edge(graph, cursor, actors, choice, target, effect)
        cursor = replace(cursor, node=target, version=cursor.version + 1, **changes)
        expected = dict(node=node, choice=choice, target=target,
                        actors=list(actors), version=cursor.version,
                        after=asdict(cursor) | {"engaged": list(cursor.engaged)})
        check(window_k._same(events[i], expected), f"M_EVENT_{i}")
    return cursor
