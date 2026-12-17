"""P2-L-DUTY. Private CW movement-end assessment for x -> w only.

Land §§8.25, 8.63-.68, 10.31, 15.21-.25 and 15.81. The host certifies
ammunition, current ratings, the movement window and authorization to commit
the whole group. This report is internal evidence, not a seat observation.
The choice to end a cycle at REPEAT belongs to the host.
"""
from dataclasses import replace

from board import require
import duty
import points
import renew


def _participant(u,seg,rules):
    # A reduced battalion still participates at the supplied effective rating.
    require((u.size,u.stack) in (("battalion",1),("company",0)) and u.defense>0
            and u.combat and u.kind=="line" and u.key not in seg.railed and not (
                u.motor or u.on_route or u.attached or u.assigned or u.parent or u.fighting
                or u.reserve or u.building or u.account.training or u.remaining_size
                or points.incapacitated(u.account,rules)),"UNRESOLVED_RETURN_COUNTER")


def assess(grid,seg,rules):
    """Check board.finish(..., 'CW', ...) facts without mutating either side."""
    own,enemy = renew._roster(grid,seg,"CW",rules)
    attackers = tuple(sorted(k for k,u in own.items() if u.at=="x"))
    defenders = sorted(k for k,u in enemy.items() if u.at=="w")
    require(attackers and defenders and grid.adjacent("x","w"),"UNRESOLVED_RETURN_TARGET")
    require(all(u.repeat for u in own.values() if u.at=="x"),"UNRESOLVED_RETURN_REPEAT")
    for u in seg.units:
        _participant(u,seg,rules)
    require(not grid.edge("x","w").obstacle and all(
        t.land=="clear" and not (t.rain or t.mine or t.west) for t in grid.tiles.values()),
        "UNRESOLVED_RETURN_TERRAIN")

    # P2-F separates an existing engagement from projection. Verify reciprocal
    # links on the real board first, including links to background defenders.
    links = sorted([k,v] for k,u in own.items() for v in u.engaged)
    detached = replace(seg,units=tuple(replace(u,engaged=()) for u in seg.units))
    rows = duty.assess(grid,detached,"CW",rules,eligible=attackers)
    for row in rows:
        if row.blocked:
            raise ValueError(row.blocked[0])
        require(row.target=="w" and row.required==attackers and not (row.waived or row.forced),
                "UNRESOLVED_RETURN_COMMITMENT")
    projectors = tuple(sorted(k for r in rows for k in r.projectors))
    require(seg.obligations==projectors,"UNRESOLVED_RETURN_OBLIGATIONS")
    if rows:
        duty.declare(rows,"CW",(("w","ASSAULT"),))
    return dict(mandatory=["w"] if rows else [],optional=[] if rows else ["w"],
                attackers=list(attackers),defenders=defenders,origins=["x"],engaged=links)
