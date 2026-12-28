"""Rebuild the two submissions using the private P2-D secondary reading.

This reader deliberately avoids the primary menu, lookup and RNG functions.
"""
from copy import deepcopy
from hashlib import sha256
import json

import board
import check_escape_o
from custody import LOCAL,check,pinned


_SECOND = "a89aadfb46a2712d35a2286c80f45bae752db6a24c54150aa4c73a74528da219"
_DOMAIN = b"CNA-AI/land-barrage/sha256-byte/v1\0"


def _roll(seed,cursor,unit,count,line):
    n = line["faces"]
    check(n==6 and line["order"]=="first_tens" and line["truck_roll"] is True,
          "AA_READ_BARRAGE_FORMAT")
    raw,dice = [],[]
    while len(dice)<4:
        check(len(raw)<256,"AA_READ_BARRAGE_LIMIT")
        sample = sha256(_DOMAIN+seed.to_bytes(8,"big")+cursor.to_bytes(8,"big")).digest()[0]
        cursor += 1
        raw.append(sample)
        if sample<n*(256//n):
            dice.append(sample%n+1)
    boundary = divmod(line["none_last_by_points"][count-1],10)
    value = "PIN" if tuple(dice[:2])>boundary else "NONE"
    return cursor,dict(unit=unit,points=count,dice=dice,raw=raw,result=value)


def step(s,q,rules,actor,args,seed):
    waiting = s["barrage_orders"]
    check(type(actor) is str and actor in ("AX","CW") and type(waiting) is dict
          and actor not in waiting and set(waiting)<={"AX","CW"} and not s["pending"]
          and not s["pinned"],"AA_READ_BARRAGE_ACTOR")
    cursor = s["barrage_index"]
    check(type(seed) is type(cursor) is int and 0<=seed<2**63 and 0<=cursor<2**64-512,
          "AA_READ_BARRAGE_CURSOR")
    live,support = s["units"],s["support"]
    check(type(support) is dict and type(s["barrages"]) is list,"AA_READ_BARRAGE_SUPPORT")
    orders = deepcopy(waiting|{actor:args})
    assigned,affected = {},set()
    for side,group in orders.items():
        check(type(group) is list and len(group) in (0,1),"AA_READ_BARRAGE_GROUP")
        if not group:
            continue
        row, = group
        check(type(row) is list and len(row)==3,"AA_READ_BARRAGE_ROW")
        name,key,count = row
        check(board.token(name) and name in support and name not in live and board.token(key)
              and key in live and key not in s["guards"] and key not in s["motorized"]
              and key not in assigned and type(count) is int,"AA_READ_BARRAGE_ROLE")
        origin,target = support[name],live[key]
        check(type(origin) is dict and origin["side"]==side and target["side"]!=side
              and target["toe"]>0 and type(origin["points"]) is int
              and 1<=count<=origin["points"]<=4,"AA_READ_BARRAGE_ALLOCATION")
        start,goal = origin["at"],target["at"]
        graph = check_escape_o._map(q["state"]["layout"],[],start)
        check(goal in graph[start] and any(v["at"]==start and v["side"]==side
              and v["cohesion"]>rules["collapse"] for v in live.values()),"AA_READ_BARRAGE_HEX")
        assigned[key] = count
        affected.update(k for k,v in live.items() if v["at"]==start or v["at"]==goal)

    draft = deepcopy(s)
    if len(orders)==1:
        draft["barrage_orders"] = orders
        return draft
    rolls,pins = [],[]
    if assigned:
        line = json.loads(pinned(LOCAL/"p2-d"/"second.json",_SECOND))["line"]
        for key in sorted(assigned):
            cursor,row = _roll(seed,cursor,key,assigned[key],line)
            rolls.append(row)
            if row["result"]=="PIN":
                pins.append(key)
    draft["barrages"].append(dict(orders=dict(sorted(orders.items())),rolls=rolls,
                                  affected=sorted(affected),pinned=pins.copy(),
                                  index_start=s["barrage_index"],index_end=cursor))
    draft.update(pinned=pins,barrage_index=cursor,barrage_orders={})
    return draft
