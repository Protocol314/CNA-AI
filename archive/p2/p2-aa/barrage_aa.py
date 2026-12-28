"""§12 response window for the clear, untransported line profile.

Support is a scenario allowance at a friendly position, outside the line
roster. The host owns activation, the two sealed submissions, the stream
seed and the later §11 invoices. An order may only name a source, a single
identified opposing line and the number of its available points to assign.
"""
from copy import deepcopy

import barrage
import board
import bridge
from custody import check
import escape_o


def _window(s,actor):
    check(type(actor) is str and actor in board.SIDES,"AA_BARRAGE_ACTOR")
    waiting = s["barrage_orders"]
    check(type(waiting) is dict and len(waiting)<=1 and waiting.keys()<=set(board.SIDES)
          and not s["pending"] and not s["pinned"],"AA_BARRAGE_WINDOW")
    check(type(s["support"]) is dict and type(s["barrages"]) is list
          and type(s["barrage_index"]) is int and 0<=s["barrage_index"]<2**64-512,
          "AA_BARRAGE_STREAM")
    return waiting


def _targets(s,q,rules,actor):
    grid = escape_o._grid(q["state"]["layout"])
    live = s["units"]
    excluded = set(s["guards"])|set(s["motorized"])
    for src,card in sorted(s["support"].items()):
        check(board.token(src) and src not in live and type(card) is dict
              and card["side"] in board.SIDES and card["at"] in grid.tiles
              and type(card["points"]) is int and 1<=card["points"]<=4,
              "UNRESOLVED_BARRAGE_PROFILE")
        at = card["at"]
        if card["side"]!=actor or not any(u["side"]==actor and u["at"]==at
                                        and u["cohesion"]>rules["collapse"] for u in live.values()):
            continue
        for k,u in sorted(live.items()):
            if (u["side"]!=actor and k not in excluded and u["toe"]>0
                    and grid.adjacent(at,u["at"])):
                for n in range(1,card["points"]+1):
                    yield [[src,k,n]]


def options(s,q,rules,actor):
    """Do not condition the other side's options on the sealed first order."""
    if actor not in _window(s,actor):
        yield []
        yield from _targets(s,q,rules,actor)


def _validate(s,q,rules,actor,rows):
    check(type(rows) is list and len(rows)<=1,"AA_BARRAGE_ORDER")
    if rows:
        item = rows[0]
        check(type(item) is list and len(item)==3 and board.token(item[0])
              and board.token(item[1]) and type(item[2]) is int
              and rows in _targets(s,q,rules,actor),"AA_BARRAGE_ORDER")


def step(s,q,rules,actor,args,seed):
    """Return a detached draft. No individual roll can modify later eligibility."""
    waiting = _window(s,actor)
    check(actor not in waiting,"AA_BARRAGE_DUPLICATE")
    check(type(seed) is int and 0<=seed<2**63,"AA_BARRAGE_SEED")
    orders = waiting|{actor:args}
    for side,rows in orders.items():
        _validate(s,q,rules,side,rows)
    out = deepcopy(s)
    if len(orders)<2:
        out["barrage_orders"] = deepcopy(orders)
        return out

    # Reuse P2-D's reconciled private bands and stream. Always retain the
    # second pair. No attached vehicles or unresolved results enter here.
    rows = sorted((row for group in orders.values() for row in group),key=lambda row:row[1])
    rolls,affected = [],set()
    start = index = s["barrage_index"]
    if rows:
        _,table,_ = bridge.readings()
        for src,k,points in rows:
            index,dice,raw = barrage.roll(seed,index,table["faces"])
            result = bridge.lookup(table,points,10*dice[0]+dice[1])
            rolls.append(dict(unit=k,points=points,dice=dice,raw=raw,result=result))
            affected.update((s["support"][src]["at"],s["units"][k]["at"]))
    pins = [r["unit"] for r in rolls if r["result"]=="PIN"]
    out.update(barrage_orders={},barrage_index=index,pinned=pins)
    out["barrages"].append(dict(
        orders={side:deepcopy(orders[side]) for side in board.SIDES},
        rolls=rolls,pinned=pins.copy(),index_start=start,index_end=index,
        affected=sorted(k for k,u in s["units"].items() if u["at"] in affected)))
    return out
