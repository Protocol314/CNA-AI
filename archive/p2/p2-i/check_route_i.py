"""P2-I-QA-PATH. Independent count by corridor and stopping depth.

For the fixed clear fan only. The ledger authenticates starting accounts,
supply ends, terrain and unit classes. No movement engine is used here.
"""
from collections import Counter
from itertools import product

from custody import check


_EAST = ("e1","e2","E")
_NORTH = ("n1","n2","N")


def plans(units,origins,required,rules):
    """Each occupied corridor has exactly one stopping depth under §9.35."""
    check(type(required) is int and 0<=required<=3,"CHECK_DISTANCE")
    check(type(origins) is tuple and len(set(origins))==len(origins)
          and set(origins) in ({"w","s"},{"w","s","u"}),"CHECK_ORIGINS")
    capacity = rules["terrain"]["clear"][3]
    check(type(capacity) is int and capacity>0,"CHECK_CAPACITY")
    loads = Counter()
    for u in units.values():
        pos = u["at"]
        check(type(u["stack"]) is int and u["stack"]>0 and
              type(u["toe"]) is int and 0<u["toe"]<=u["maximum"],"CHECK_COUNTER")
        if u["side"]=="AX":
            check(pos in origins,"CHECK_SOURCE")
        else:
            check(u["side"]=="CW" and pos in ("x","e1","e2","n1","n2"),"CHECK_SCREEN")
        loads[pos] += u["stack"]
    keys = sorted(k for k,u in units.items() if u["at"]=="x")
    check(keys in (["b","c"],["b","c","d"]) and all(units[k]["stack"]==2 for k in keys)
          and all(loads[o] for o in origins) and max(loads.values())<=capacity,"CHECK_FAN")

    # From u=(-1,1), n1=(0,1) is still one hex away. Only the east
    # corridor increases separation from all three sources (§15.82).
    corridors = ((),_EAST) if "u" in origins else ((),_EAST,_NORTH)

    def stops(route,moving):
        if not moving:
            return ((),)
        # The first overload closes both this stop and every farther one.
        end = next((i for i,h in enumerate(route[:required])
                    if loads[h]+moving>capacity),required)
        return tuple(route[:depth] for depth in range(1,end+1))

    choices = []
    for allocations in product(corridors,repeat=len(keys)):
        east = stops(_EAST,2*allocations.count(_EAST))
        north = stops(_NORTH,2*allocations.count(_NORTH))
        for e,n in product(east,north):
            selected = {():(),_EAST:e,_NORTH:n}
            choices.append(tuple((k,selected[r]) for k,r in zip(keys,allocations)))
    return tuple(sorted(choices,key=lambda p:(sum(len(r) for _,r in p),p)))


def steps(plan,rules):
    """Movement ledger for a plan already accepted by plans()."""
    price = str(rules["terrain"]["clear"][0])
    return [dict(unit=k,origin=path[i-1] if i else "x",to=path[i],way="",cp=price,bp="0")
            for i in range(3) for k,path in plan if i<len(path)]
