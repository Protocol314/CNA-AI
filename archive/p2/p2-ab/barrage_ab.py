"""AB-FIRE. Apply §12.46 independently to a designated line's own transport.

The AA engine already draws the ordered second pair, including discarded
bytes. Preserve its stream, orders, pin and affected-hex records. The host
settles the requested loss against live attached stock after both orders.
"""
from itertools import product
import json

import barrage_aa
import board
from custody import LOCAL,check,pinned


PINS = {"fire-A":"d2b4b7e4c632676a7d18ba4e9d430f8297911f4e2afee0a59d8ef7a1d78c0a38",
        "fire-B":"78c6ab4f2537dd3a591881d85c30de4467839e2f65ce6448ea872d55b7201049"}


def lookup(table,points,pair):
    check(type(points) is type(pair) is int and 1<=points<=4 and
          all(1<=d<=6 for d in divmod(pair,10)),"AB_TRUCK_ROLL")
    cells = [loss for lo,hi,ranges in table["bands"] if lo<=points<=hi
             for first,last,loss in ranges if first<=pair<=last]
    check(len(cells)==1 and type(cells[0]) is int and cells[0] in (0,1),
          "UNRESOLVED_TRUCK_CELL")
    return cells[0]


def readings():
    a,b = (json.loads(pinned(LOCAL/"p2-ab"/(key+".json"),PINS[key])) for key in ("fire-A","fire-B"))
    check(a["section"]==b["section"]=="12.6" and a["target"]==b["target"]=="truck"
          and a["refs"]==b["refs"] and a["order"]=="first_tens" and b["faces"]==6
          and len(b["none_last"])==4,"AB_TRUCK_SOURCE")
    for n,limit in enumerate(b["none_last"],1):
        for x,y in product(range(1,7),repeat=2):
            check(lookup(a,n,10*x+y)==int(10*x+y>limit),"AB_TRUCK_READINGS")
    return a,b


def _lines(s):
    # The inherited AA target filter keeps excluding equipment without an
    # authenticated truck account. A dismounted line can retain its account.
    carriers = s.get("transport")
    check(type(carriers) is dict and all(board.token(k) for k in carriers),"AB_TRUCK_ROSTER")
    return s|dict(motorized=[k for k in s["motorized"] if k not in carriers])


def options(s,q,rules,actor):
    yield from barrage_aa.options(_lines(s),q,rules,actor)


def step(s,q,rules,actor,args,seed):
    draft = barrage_aa.step(_lines(s),q,rules,actor,args,seed)
    draft["motorized"] = s["motorized"].copy()
    if draft["barrage_orders"]:
        return draft
    event = draft["barrages"][-1]
    rolls = [r for r in event["rolls"] if r["unit"] in s["transport"]]
    event["destroyed"] = {}
    if rolls:
        table,_ = readings()
        for row in rolls:
            x,y = row["dice"][2:]
            event["destroyed"][row["unit"]] = lookup(table,row["points"],10*x+y)
    return draft
