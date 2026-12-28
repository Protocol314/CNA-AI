"""Restricted §10.33–36 feasibility and one nonmotor retreat corridor."""
from dataclasses import replace

import board
from board import require
import duty
import points
import terrain


def validate(case,grid):
    units = {u.key:u for u in case.setup.units}
    require(type(case.support) is tuple and type(case.unable) is tuple and
            all(board.token(key) and key in units for key in case.unable)
            and len(set(case.unable))==len(case.unable)
            and not set(case.unable).intersection((*case.guns,*case.eligible)), "ALTERNATIVES")
    require(type(case.depot) is str and (case.depot in grid.tiles if case.unable else not case.depot),
            "DEPOT")
    assigned = set()
    for item in case.support:
        require(type(item) is tuple and len(item)==3,"SUPPORT")
        key,target,raw = item
        require(board.token(key) and key in case.guns and key not in assigned and
                board.token(target) and target in grid.tiles and type(raw) is int and raw>0 and
                not units[key].motor and grid.adjacent(units[key].at,target), "SUPPORT")
        assigned.add(key)


def capacity(case,grid,s,row,limits,rules):
    """Committed independent counters with attested raw capacity. No rounding dispute."""
    support = [v for v in case.support if v[1]==row.target]
    if not support or row.forced:
        return ()
    targets = [u for u in s.units if u.at==row.target]
    require(targets and all(u.side!=row.side and u.combat and u.kind=="line" and
            u.size=="battalion" and u.stack==1 and not (u.attached or u.parent or u.motor)
            and u.key not in case.guns for u in targets), "UNRESOLVED_EQUIVALENTS")
    for key,target,_ in support:
        require(any(v.key==key for v in s.units),"UNRESOLVED_MISSING_SUPPORT")
        u = s.unit(key)
        require(u.side==row.side and u.combat and not (u.account.spent or u.account.training or
                u.fighting or u.attached or u.building or u.engaged or u.reserve) and
                not points.incapacitated(u.account,rules) and grid.adjacent(u.at,target)
                and not grid.edge(u.at,target).obstacle and
                all(grid.tiles[h].land=="clear" for h in (u.at,target)), "UNRESOLVED_SUPPORT")
    actual,remainder = divmod(sum(v[2] for v in support),limits["strength_divisor"])
    require(not remainder,"UNRESOLVED_ROUNDING")
    return tuple(k for k,_,_ in support) if actual>=len(targets) else ()


def options(case,grid,s,duties,limits,rules):
    """An unknown capability never proves inability. Return options by enemy hex."""
    choices = []
    for row in duties:
        if row.blocked:
            return (), row.blocked[0]
        if not row.required:
            continue
        methods = []
        if not set(case.unable).intersection(row.required):
            methods.append("ASSAULT")
        if capacity(case,grid,s,row,limits,rules):
            methods.append("HOLD_OFF")
        if not methods:
            if (len(duties)!=1 or len(row.required)!=1 or row.forced or row.waived
                    or case.support or case.guns or s.unit(row.required[0]).motor
                    or len(s.units)!=2):
                return (), "UNRESOLVED_RETREAT_SCOPE"
            methods.append("WITHDRAW")
        choices.append((row.target,tuple(methods)))
    return tuple(choices), ""


def declare(s,orders,case,grid,limits,rules):
    require(len(orders)==len(s.methods) and len(dict(orders))==len(orders),"DUTY_INCOMPLETE")
    chosen = dict(orders)
    require(all(chosen.get(key) in allowed for key,allowed in s.methods),"DUTY_METHOD")
    # Each support group is pre-assigned to at most one target. Never use it twice.
    normal = tuple(r for r in s.duties if chosen.get(r.target)!="HOLD_OFF")
    direct = tuple(o for o in orders if o[1]!="HOLD_OFF")
    result = list(duty.declare(normal,s.cursor.active,direct))
    for row in s.duties:
        if chosen.get(row.target)=="HOLD_OFF":
            ids = capacity(case,grid,s.segment,row,limits,rules)
            require(ids and not row.blocked and not row.forced,"HOLD_OFF")
            result.append(duty.Declaration(row.side,row.target,"HOLD_OFF",ids))
    return tuple(sorted(result,key=lambda x:x.target))


def possible(s,case,grid,limits,rules):
    """Do not expose a mandatory order unless a supported path exists."""
    unit = s.segment.unit(s.duties[0].required[0])
    if unit.key not in s.arrivals:
        return False
    paths = [(unit.at,)]
    for _ in range(limits["retreat"]):
        paths = [(*path,k) for path in paths for k in grid.tiles
                 if k not in path and grid.adjacent(path[-1],k)]
    for path in paths:
        try:
            withdraw(s,path[1:],case,grid,limits,rules)
            return True
        except ValueError:
            continue
    return False


def withdraw(s,path,case,grid,limits,rules):
    """Single known corridor, all open ground, no competing paths or transit stacks."""
    row, = s.duties
    key, = row.required
    u = s.segment.unit(key)
    n = limits["retreat"]
    require(key in case.unable and len(path)==n and not u.motor and not row.forced
            and all(k in grid.tiles for k in path) and len({u.at,*path})==n+1,
            "WITHDRAW_PATH")
    require(key in s.arrivals and grid.tiles[u.at].land=="clear","UNRESOLVED_INITIAL_CONTACT")
    segment = s.segment
    origin = grid.tiles[u.at]
    target = grid.tiles[row.target]
    depot = grid.tiles[case.depot]
    costs = []
    for i,k in enumerate(path,1):
        dest = grid.tiles[k]
        edge = grid.edge(u.at,k)
        require(not (edge.way or edge.obstacle or dest.mine or dest.west or dest.rain) and
                dest.land=="clear" and not any(v.at==k for v in segment.units) and
                not board.zone(grid,segment,u.side,k,rules), "WITHDRAW_BLOCKED")
        require(board.distance(dest,origin)==i and
                board.distance(dest,depot)==board.distance(origin,depot)-i and
                board.distance(dest,target)>=board.distance(grid.tiles[u.at],target),
                "WITHDRAW_DIRECTION")
        cp,bp = terrain.quote(u,grid.tiles[u.at],dest,edge,"",rules)
        require(not bp,"UNRESOLVED_RETREAT_WEAR")
        before = u
        u = replace(u,at=k,on_route=False,account=points.spend(u.account,cp,rules))
        costs.append(board.charge(before,u,""))
        segment = segment.update(u)
    require(board.distance(grid.tiles[u.at],target)==n,"WITHDRAW_DISTANCE")
    u = replace(u,account=replace(u.account,cohesion=u.account.cohesion-limits["dp"]))
    segment = replace(segment.update(u),obligations=())
    board.stack(grid,segment,u,rules)
    declaration = duty.Declaration(row.side,row.target,"WITHDRAW",(key,))
    return replace(s,segment=segment,orders=(declaration,),hold="WITHDRAWAL_HANDOFF"),costs
