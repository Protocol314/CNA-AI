"""P2-H-EXIT. Joint defender retreat in a closed, clear synthetic corridor.

Land §§6.11/.14/.21-.22/.26, 8.64-.67, 9.35, 10.23/.26 and 15.82.
The host certifies supply destinations,
settles losses for the untraveled distance and owns combat obligations. Only
direct, equal-cost routes away from the single attacking hex are supported.
No splitting, movement phase, reaction, automatic vacancy or recovery effects.
"""
from dataclasses import replace

import board
from board import distance, require, token
import points
import terrain


def _group(grid,seg,active,origin,target,required,sinks,rules):
    require(type(required) is int and 0<=required<=3,"RETREAT_DISTANCE")
    require(active in board.SIDES and token(origin) and token(target) and
            origin in grid.tiles and target in grid.tiles and grid.adjacent(origin,target),
            "RETREAT_ENDPOINTS")
    require(type(sinks) is tuple and sinks and
            all(token(k) and k in grid.tiles and k not in (target,origin) for k in sinks)
            and len(sinks)==len(set(sinks)),"RETREAT_SUPPLY")
    require(not (seg.current or seg.pending or seg.stopped or seg.moved),"UNRESOLVED_MOVEMENT")
    require(all(t.land=="clear" and not (t.rain or t.mine or t.west) for t in grid.tiles.values())
            and all(not (e.unresolved or e.way or e.obstacle) for e in grid.links.values()),
            "UNRESOLVED_RETREAT_TERRAIN")
    board.ready(grid,seg,rules)
    defenders = [u for u in seg.units if u.at==target]
    require(any(u.at==origin and u.side==active and u.combat for u in seg.units)
            and defenders and all(u.side!=active for u in defenders),"RETREAT_PARTIES")
    for u in defenders:
        require(u.combat and u.kind=="line" and u.key not in seg.railed and
                not (u.motor or u.on_route or u.attached or u.assigned or u.parent or
                     u.reserve or u.building or u.account.training or u.fighting)
                and not any(v.parent==u.key for v in seg.units)
                and all(seg.unit(k).at==origin for k in u.engaged),"UNRESOLVED_RETREAT_GROUP")
    return tuple(sorted(u.key for u in defenders))


def _step(grid,seg,keys,to,rules):
    group = [seg.unit(k) for k in keys]
    side = group[0].side
    if any(u.at==to and u.side!=side for u in seg.units):
        return None
    if board.zone(grid,seg,side,to,rules,friendly_cover=True):
        return None
    if any(not u.account.cpa or points.incapacitated(u.account,rules) for u in group):
        return None

    # §9.35 forbids overload even in transit. Test the simultaneous arrival
    # before spending points, without using ordinary movement's transit rule.
    def relocate(u):
        if u.key in keys:
            return replace(u,at=to,engaged=())
        if any(k in keys for k in u.engaged):
            return replace(u,engaged=tuple(k for k in u.engaged if k not in keys))
        return u

    after = replace(seg,units=tuple(relocate(u) for u in seg.units))
    try:
        board.stack(grid,after,after.unit(keys[0]),rules)
    except ValueError as error:
        if str(error) in ("STACK_CAPACITY","COMPANY_CAPACITY"):
            return None
        raise
    # An entry that would remove an enemy changes its host-owned roster.
    require(not any(u.side!=side and grid.adjacent(to,u.at)
                    and points.surrender(u.account,rules,enemy_entered_adjacent=True)
                    for u in seg.units),"UNRESOLVED_RETREAT_SURRENDER")
    charges = []
    for u in group:
        cp,bp = terrain.quote(u,grid.tiles[u.at],grid.tiles[to],grid.edge(u.at,to),"",rules)
        require(not bp,"UNRESOLVED_RETREAT_BREAKDOWN")
        moved = replace(after.unit(u.key),account=points.spend(u.account,cp,rules))
        charges.append(board.charge(u,moved,""))
        after = after.update(moved)
    return board.ready(grid,after,rules),charges


def _outcomes(grid,seg,active,origin,target,required,sinks,rules):
    keys = _group(grid,seg,active,origin,target,required,sinks,rules)
    start = grid.tiles[target]
    attacker = grid.tiles[origin]
    supply = tuple(grid.tiles[k] for k in sinks)
    nearest = min(distance(start,t) for t in supply)
    goals = tuple(t for t in supply if distance(start,t)==nearest)
    outcomes = {(): (seg,[])}

    def extend(at,path):
        if len(path)==required:
            return
        before,charges = outcomes[path]
        for tile in grid.tiles.values():
            if distance(at,tile)!=1 or distance(attacker,tile)!=len(path)+2:
                continue
            if not any(distance(tile,t)==nearest-len(path)-1 for t in goals):
                continue
            result = _step(grid,before,keys,tile.key,rules)
            if result is not None:
                after,entries = result
                route = (*path,tile.key)
                outcomes[route] = after,charges+entries
                extend(tile,route)

    extend(start,())
    return outcomes


def options(grid,seg,active,origin,target,required,sinks,rules):
    """All supported prefixes, including staying for the §15.82 penalty."""
    outcomes = _outcomes(grid,seg,active,origin,target,required,sinks,rules)
    return tuple(sorted(outcomes,key=lambda p:(len(p),p)))


def apply(grid,seg,active,origin,target,required,sinks,rules,path):
    """Recheck against current occupancy and return the immutable result and charges."""
    require(type(path) is tuple and len(path)<=3 and all(token(k) for k in path),"RETREAT_PATH")
    outcomes = _outcomes(grid,seg,active,origin,target,required,sinks,rules)
    require(path in outcomes,"RETREAT_PATH")
    return outcomes[path]
