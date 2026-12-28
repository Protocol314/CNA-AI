"""P2-X. Split post-combat retreats on the clear W roster.

The host certifies the target, supply sinks and outstanding battle locks.
It chooses a pre-loss option, pays combat invoices and removes casualties
and their links before travel. Custody and vacancy settlement stay with it.
"""
from copy import deepcopy
from itertools import product

import board
import escape_o
from board import require,token
import path_i
import points
import move_v
import roster_s
import withdraw_h


def _locations(grid,values,origin,target):
    return (type(values) in (list,tuple)
            and all(token(k) and k in grid.tiles and k not in (origin,target) for k in values)
            and len(set(values))==len(values))


def options(s,q,rules,actor,attacker,target,distance,sinks,locked=()):
    """Choose a path per whole counter, including a zero-step refusal."""
    grid,seg = move_v._position(s,q,rules,actor)
    require(type(distance) is int and 1<=distance<=3,"RETREAT_DISTANCE")
    require(token(attacker)
            and attacker in s["units"] and attacker not in s["guards"]
            and seg.unit(attacker).side==actor,"RETREAT_ATTACKER")
    origin = seg.unit(attacker).at
    require(token(target) and target in grid.tiles and grid.adjacent(origin,target),"RETREAT_TARGET")
    require(sinks and _locations(grid,sinks,origin,target),"RETREAT_SUPPLY")
    require(_locations(grid,locked,origin,target),"RETREAT_LOCKS")
    keys = sorted(u.key for u in seg.units if u.at==target)
    require(keys and seg.unit(keys[0]).side!=actor,"RETREAT_PARTIES")
    require(len(keys)<=4,"UNRESOLVED_RETREAT_LIMIT")
    paths = [p for p in path_i._paths(grid,(origin,),target,distance,sinks)
             if not set(locked).intersection(p)]
    require(len(paths)**len(keys)<=4096,"UNRESOLVED_RETREAT_LIMIT")

    # Distance from the origin increases every step. No moving defender
    # can supply pre-existing cover for a simultaneous or later arrival.
    side = seg.unit(keys[0]).side
    blocked = {u.at for u in seg.units if u.side==actor}
    for at in sorted({h for p in paths for h in p}-blocked):
        if board.zone(grid,seg,side,at,rules,friendly_cover=True):
            blocked.add(at)
    allowed = sorted((p for p in paths if blocked.isdisjoint(p)),key=lambda p:(len(p),p))
    for choices in product(allowed,repeat=len(keys)):
        plan = dict(zip(keys,choices))
        if roster_s._fits(s["units"],plan,rules):
            yield [[k,list(p)] for k,p in plan.items()]


def _survivors(grid,live,plan):
    require(type(plan) is list and 1<=len(plan)<=4,"RETREAT_PLAN")
    paths = {}
    previous = ""
    for row in plan:
        require(type(row) is list and len(row)==2 and token(row[0])
                and previous<row[0],"RETREAT_COUNTER")
        previous,path = row
        require(type(path) is list and len(path)<=3
                and all(token(h) and h in grid.tiles for h in path)
                and len(set(path))==len(path),"RETREAT_PATH")
        if previous in live:
            paths[previous] = path
    if paths:
        start = live[next(iter(paths))]["at"]
        require(set(paths)=={k for k,u in live.items() if u["at"]==start},"RETREAT_ROSTER")
        for path in paths.values():
            require(start not in path and all(grid.adjacent(a,b) for a,b in zip([start]+path,path)),
                    "RETREAT_PATH")
    return {k:p for k,p in paths.items() if p}


def travel(s,q,rules,plan):
    """Post a previously selected plan only to surviving defenders."""
    live = s["units"]
    if not live:
        require(live=={} and not (s["guards"] or s["engaged"] or s["contact"]),"RETREAT_ROSTER")
        _survivors(escape_o._grid(q["state"]["layout"]),live,plan)
        return deepcopy(s)
    grid,seg = move_v._position(s,q,rules,next(iter(live.values()))["side"])
    steps = _survivors(grid,live,plan)
    # Shared prefixes and convergent paths both require a single stack check
    # on arrival. Each destination is farther out than every departure hex.
    for i in range(max(map(len,steps.values()),default=0)):
        groups = {}
        for k,path in steps.items():
            if i<len(path):
                groups.setdefault(path[i],[]).append(k)
        for dest,keys in sorted(groups.items()):
            moved = withdraw_h._step(grid,seg,tuple(keys),dest,rules)
            require(moved is not None,"RETREAT_BLOCKED")
            seg,_ = moved
            require(not any(points.incapacitated(seg.unit(k).account,rules) for k in keys),
                    "UNRESOLVED_COLLAPSE")

    out = deepcopy(s)
    for k in steps:
        u = seg.unit(k)
        out["units"][k].update(at=u.at,spent=str(u.account.spent),cohesion=u.account.cohesion)
        if k in out["guards"]:
            out["guards"][k]["assigned"] = False
    for tag in ("engaged","contact"):
        out[tag] = [pair for pair in out[tag] if not any(k in steps for k in pair)]
    return out
