"""P2-M-MOVE. CW repeat movement from a settled, clear P2-L board.

Land §§6.14, 6.21-.26, 8.2, 8.6, 10.2-.3 and 15.81. The host certifies
the REPEAT decision and the surviving participant pairs. Orders only specify
the moving counters and the sequence of ordinary steps. No vacancy exception,
reaction, combat allocation or automatic discharge of a target is assumed.
"""
import board
from board import require,token
import points
import pursuit
import renew


def _roster(grid,seg,rules):
    own,enemy = renew._roster(grid,seg,"CW",rules)
    require(not (seg.pending or seg.current or seg.moved or seg.stopped
                 or seg.surrendered or seg.vacated or seg.advance or seg.rail_start
                 or seg.trains or seg.railed),"UNRESOLVED_MOVEMENT_STATE")
    require(all(t.land=="clear" and not (t.rain or t.mine or t.west) for t in grid.tiles.values())
            and all(not (e.unresolved or e.obstacle or e.way) for e in grid.links.values()),
            "UNRESOLVED_MOVEMENT_TERRAIN")
    for u in seg.units:
        require(u.combat and u.kind=="line" and u.defense>0
                and (u.size,u.stack) in (("battalion",1),("company",0))
                and not (u.motor or u.on_route or u.breakdown or u.assigned or u.attached
                         or u.parent or u.remaining_size or u.fighting or u.building
                         or u.reserve or u.account.training),"UNRESOLVED_MOVEMENT_COUNTER")
        require(not points.incapacitated(u.account,rules),"UNRESOLVED_COLLAPSE")
    return own,enemy


def _near(grid,u,enemy,rules):
    return any(board.distance(grid.tiles[u.at],grid.tiles[v.at])<=rules["repeat_radius"]
               for v in enemy.values())


def may_move(grid,seg,rules):
    """Eligible at the opening of the repeat segment. Individual steps still need review."""
    own,enemy = _roster(grid,seg,rules)
    require(seg.obligations==(),"COMBAT_OPEN")
    return sorted(k for k,u in own.items()
                  if u.repeat and u.account.cpa and _near(grid,u,enemy,rules))


def travel(grid,seg,rules,orders,*,participants=()):
    """Return the closed movement segment and one JSON record per paid step."""
    available = set(may_move(grid,seg,rules))
    contacts = renew.contacts(grid,seg,"CW",rules,participants)
    require(type(orders) is list and len(orders)<=len(available),"MOVE_ORDERS")
    journal = []
    for row in orders:
        require(type(row) is list and len(row)==2 and token(row[0])
                and type(row[1]) is list and 1<=len(row[1])<=128
                and all(token(h) for h in row[1]),"MOVE_PATH")
        key,path = row
        require(key in available,"NOT_MOBILE")
        available.remove(key)
        for target in path:
            old = seg.unit(key)
            # P2-F supplements non-projecting contact on the first departure.
            # board.move charges actual zones and engagement, and enforces stops.
            seg,charge = pursuit.move(grid,seg,"CW",key,target,rules,contact=contacts)
            current = seg.unit(key)
            require(not (seg.pending or seg.surrendered),"UNRESOLVED_MOVEMENT_EVENT")
            require(not points.incapacitated(current.account,rules),"UNRESOLVED_COLLAPSE")
            journal.append(dict(key=key,origin=old.at,target=target,cost=charge["cp"],
                                spent=str(current.account.spent),cohesion=current.account.cohesion,
                                broken=sorted(old.engaged)))
    finished = board.finish(grid,seg,"CW",rules)
    return board.ready(grid,finished,rules),journal


def assess(grid,finished_seg,rules):
    """Group current duties and voluntary candidates by target, before assignment."""
    own,enemy = _roster(grid,finished_seg,rules)
    projectors = set()
    adjacent = {}
    for u in own.values():
        require(u.repeat==_near(grid,u,enemy,rules),"STALE_REPEAT")
        projectors.update(board.zone(grid,finished_seg,"CW",u.at,rules))
        for v in enemy.values():
            if grid.adjacent(u.at,v.at):
                adjacent.setdefault(v.at,set()).add(u.at)
    require(finished_seg.obligations==tuple(sorted(projectors)),"STALE_OBLIGATIONS")
    mandatory = {enemy[k].at for k in projectors}
    return dict(mandatory=sorted(mandatory),optional=sorted(adjacent.keys()-mandatory),
                origins={h:sorted(adjacent[h]) for h in sorted(adjacent)},
                engaged=sorted([k,j] for k,u in own.items() for j in u.engaged))
