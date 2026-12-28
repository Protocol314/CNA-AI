"""P2-K-PATH. A shortfall may not create the capacity needed to incur it.

Land §§9.35 and 15.82. The host supplies the ordinary-loss and final boards
and certifies the loss quantities and shell thresholds. P2-J checks the
projection and movement on each board. A route must work on both, hex for
hex. Capacity elsewhere cannot justify a newly opened route.
"""
import board
from board import require,token
import retreat_j


def _check(before,base,after,target,required,steps):
    require(type(required) is int and 0<=required<=3,"RETREAT_DISTANCE")
    require(all(type(s) is board.Segment and type(s.units) is tuple
                and all(type(u) is board.Unit for u in s.units) for s in (before,base,after)),
            "RETREAT_STATE")
    defenders = {u.key for u in before.units if u.at==target}
    require(type(steps) is dict and steps.keys()==defenders
            and all(type(n) is int and 0<=n<=required for n in steps.values()),"RETREAT_STEPS")
    ordinary = {u.key:u for u in base.units}
    final = {u.key:u for u in after.units}
    require(final.keys()<=ordinary.keys(),"RETREAT_RESURRECTION")
    require(type(base.obligations) is tuple and type(after.obligations) is tuple and
            all(k in base.obligations for k in after.obligations),"RETREAT_OBLIGATIONS")
    for k in defenders:
        if k not in ordinary:
            # Nominal full travel suppresses refusal on an already eliminated ID.
            require(steps[k]==required,"RETREAT_DEAD_DEPTH")
        elif k not in final:
            require(steps[k]==0,"UNRESOLVED_EXTRA_TIMING")
    for k,u in ordinary.items():
        if k not in defenders:
            require(k in final and final[k].defense==u.defense,"RETREAT_NONDEFENDER")
        if k in final:
            retreat_j._survivor(u,final[k])
    return final.keys() & defenders


def compare(grid,before,base,after,active,origins,target,required,sinks,rules,steps):
    """Return exact-depth plans for each snapshot and the legal intersection."""
    survivors = _check(before,base,after,target,required,steps)

    def exact(seg):
        plans = retreat_j.options(grid,before,seg,active,origins,target,required,sinks,rules)
        return tuple(p for p in plans if all(len(path)==steps[k] for k,path in p))

    first = exact(base)
    last = first if base==after else exact(after)
    # The only disappearing rows were stationary. Retain every other path,
    # including its counter ID, to test the actual proposed movement.
    projected = {tuple(row for row in p if row[0] in survivors) for p in first}
    legal = tuple(p for p in last if p in projected)
    return first,last,legal


def options(grid,before,base,after,active,origins,target,required,sinks,rules,steps):
    """Only exact final plans that are already possible after ordinary losses."""
    return compare(grid,before,base,after,active,origins,target,required,sinks,rules,steps)[2]


def apply(grid,before,base,after,active,origins,target,required,sinks,rules,steps,plan):
    """Charge surviving counters once, from their final accounts."""
    require(type(plan) is tuple and len(plan)<=3 and all(
            type(r) is tuple and len(r)==2 and token(r[0]) and type(r[1]) is tuple
            and len(r[1])<=3 and all(token(h) for h in r[1]) for r in plan),"RETREAT_PLAN")
    _,final,legal = compare(grid,before,base,after,active,origins,target,required,sinks,rules,steps)
    require(plan in final,"RETREAT_PLAN")
    require(plan in legal,"UNRESOLVED_CAUSAL_CAPACITY")
    return retreat_j.apply(grid,before,after,active,origins,target,required,sinks,rules,plan)
