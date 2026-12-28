"""P2-I-PATH. Joint or separate defender routes in a clear synthetic corridor.

Land §§9.35, 10.23/.26 and 15.82. Whole counters travel together for an
identical path. Different routes may not share even an intermediate hex.
Every defender, including a withheld one, gets an explicit route. The host
certifies the combat origins and supply destinations and settles any losses,
vacancy recovery and outstanding obligations.
"""
from itertools import product

import board
from board import distance, require, token
import withdraw_h


# Development bounds, not printed movement or stacking limits.
_MAX_DEFENDERS = 3
_MAX_COMBINATIONS = 4096


def _scope(grid,seg,active,origins,target,required,sinks,rules):
    require(type(grid) is board.Board and type(seg) is board.Segment and type(seg.units) is tuple
            and all(type(u) is board.Unit for u in seg.units),"RETREAT_STATE")
    require(type(required) is int and 0<=required<=3,"RETREAT_DISTANCE")
    require(type(active) is str and active in board.SIDES and token(target)
            and target in grid.tiles,"RETREAT_TARGET")
    require(type(origins) is tuple and 1<=len(origins)<=6
            and all(token(k) and k in grid.tiles and grid.adjacent(k,target) for k in origins)
            and len(set(origins))==len(origins),"RETREAT_ORIGINS")
    require(type(sinks) is tuple and sinks and
            all(token(k) and k in grid.tiles and k!=target and k not in origins for k in sinks)
            and len(set(sinks))==len(sinks),"RETREAT_SUPPLY")
    require(not (seg.current or seg.pending or seg.stopped or seg.moved),"UNRESOLVED_MOVEMENT")
    require(all(t.land=="clear" and not (t.rain or t.mine or t.west) for t in grid.tiles.values())
            and all(not (e.unresolved or e.way or e.obstacle) for e in grid.links.values()),
            "UNRESOLVED_RETREAT_TERRAIN")
    board.ready(grid,seg,rules)
    attackers = {u.at for u in seg.units if u.side==active and u.combat}
    defending = [u for u in seg.units if u.at==target]
    require(all(k in attackers for k in origins) and defending
            and all(u.side!=active for u in defending),"RETREAT_PARTIES")
    require(len(defending)<=_MAX_DEFENDERS,"UNRESOLVED_RETREAT_LIMIT")
    for u in defending:
        require(u.combat and u.kind=="line" and u.key not in seg.railed
                and not (u.motor or u.on_route or u.attached or u.assigned or u.parent
                         or u.reserve or u.building or u.account.training or u.fighting)
                and not any(v.parent==u.key for v in seg.units)
                and all(seg.unit(k).at in origins for k in u.engaged),"UNRESOLVED_RETREAT_GROUP")
    keys = tuple(sorted(u.key for u in defending))
    paths = _paths(grid,origins,target,required,sinks)
    require(len(paths)**len(keys)<=_MAX_COMBINATIONS,"UNRESOLVED_RETREAT_LIMIT")
    return keys,paths


def _paths(grid,origins,target,required,sinks):
    """Only shortest paths to a nearest sink, increasing every separation."""
    start = grid.tiles[target]
    enemies = tuple(grid.tiles[k] for k in origins)
    destinations = tuple(grid.tiles[k] for k in sinks)
    nearest = min(distance(start,t) for t in destinations)
    goals = tuple(t for t in destinations if distance(start,t)==nearest)
    paths = [()]

    def visit(at,prefix):
        depth = len(prefix)+1
        if depth>min(required,nearest):
            return
        for tile in grid.tiles.values():
            if (distance(at,tile)==1 and all(distance(a,tile)==depth+1 for a in enemies)
                    and any(distance(tile,t)==nearest-depth for t in goals)):
                path = (*prefix,tile.key)
                paths.append(path)
                visit(tile,path)

    visit(start,())
    return tuple(paths)


def _groups(plan):
    routes = {}
    touched = set()
    for key,path in plan:
        if not path:
            continue
        if path not in routes:
            if touched.intersection(path):
                return None
            touched.update(path)
            routes[path] = []
        routes[path].append(key)
    return tuple((tuple(keys),path) for path,keys in routes.items())


def _advance(grid,seg,groups,rules):
    """§§6, 8.64-.67, 9.35. Reuse P2-H's transit checks and exact step costs."""
    charges = []
    for i in range(max((len(path) for _,path in groups),default=0)):
        entries = []
        for keys,path in groups:
            if i<len(path):
                result = withdraw_h._step(grid,seg,keys,path[i],rules)
                if result is None:
                    return None
                seg,rows = result
                entries.extend(rows)
        charges.extend(sorted(entries,key=lambda r:r["unit"]))
    return seg,charges


def options(grid,seg,active,origins,target,required,sinks,rules):
    """Enumerate the bounded plan set, shortest total travel first."""
    keys,paths = _scope(grid,seg,active,origins,target,required,sinks,rules)
    legal = {}

    def feasible(group):
        # Disjoint routes never alter each other's transit capacity or cover.
        # Departures only remove engagement links. A surrender blocks this scope.
        if group not in legal:
            legal[group] = _advance(grid,seg,(group,),rules) is not None
        return legal[group]

    plans = []
    for routes in product(paths,repeat=len(keys)):
        plan = tuple(zip(keys,routes))
        groups = _groups(plan)
        if groups is not None and all(feasible(group) for group in groups):
            plans.append(plan)
    return tuple(sorted(plans,key=lambda p:(sum(len(path) for _,path in p),p)))


def apply(grid,seg,active,origins,target,required,sinks,rules,plan):
    """Validate all keys and steps against current occupancy before publishing."""
    keys,paths = _scope(grid,seg,active,origins,target,required,sinks,rules)
    require(type(plan) is tuple and len(plan)==len(keys),"RETREAT_PLAN")
    for key,row in zip(keys,plan):
        require(type(row) is tuple and len(row)==2 and token(row[0]) and row[0]==key
                and type(row[1]) is tuple and len(row[1])<=required
                and all(token(k) for k in row[1]) and row[1] in paths,"RETREAT_PLAN")
    groups = _groups(plan)
    require(groups is not None,"RETREAT_SHARED_TRANSIT")
    result = _advance(grid,seg,groups,rules)
    require(result is not None,"RETREAT_BLOCKED")
    return result
