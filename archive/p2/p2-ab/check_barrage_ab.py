"""Secondary §12.46 reading. No imports from the AB or AA writers."""
import json

import board
import check_barrage_aa
from custody import LOCAL,check,pinned


PINS = {"fire-A":"d2b4b7e4c632676a7d18ba4e9d430f8297911f4e2afee0a59d8ef7a1d78c0a38",
        "fire-B":"78c6ab4f2537dd3a591881d85c30de4467839e2f65ce6448ea872d55b7201049"}


def trucks(table,n,dice):
    check(type(n) is int and 1<=n<=len(table["none_last"]) and len(dice)==2
          and all(type(face) is int and 1<=face<=table["faces"] for face in dice),
          "AB_READ_TRUCK_DICE")
    return int(tuple(dice)>divmod(table["none_last"][n-1],10))


def step(s,q,rules,actor,args,seed):
    check(type(s.get("transport")) is dict and all(map(board.token,s["transport"])),
          "AB_READ_TRUCK_ROSTER")
    restricted = set(s["motorized"])-s["transport"].keys()
    state = check_barrage_aa.step(s|dict(motorized=sorted(restricted)),q,rules,actor,args,seed)
    state["motorized"] = list(s["motorized"])
    if len(state["barrages"])==len(s["barrages"]):
        return state
    event = state["barrages"][-1]
    by_id = {r["unit"]:r for r in event["rolls"]}
    losses = {}
    for orders in event["orders"].values():
        for _,key,count in orders:
            if key not in s["transport"]:
                continue
            table = json.loads(pinned(LOCAL/"p2-ab/fire-B.json",PINS["fire-B"]))
            check(table["target"]=="truck" and table["section"]=="12.6"
                  and table["faces"]==6 and len(table["none_last"])==4,"AB_READ_TRUCK_SOURCE")
            roll = by_id[key]
            check(roll["points"]==count and len(roll["dice"])==4,"AB_READ_TRUCK_PAIR")
            losses[key] = trucks(table,count,roll["dice"][-2:])
    event["destroyed"] = dict(sorted(losses.items()))
    return state
