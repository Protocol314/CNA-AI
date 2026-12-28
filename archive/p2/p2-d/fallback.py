"""§13 voluntary non-phasing movement, distinct from §10.36 and REACT."""
from dataclasses import replace
from fractions import Fraction

import board
from board import require, token
import points


def move(grid, seg, side, paths, rules, cap, *, pinned=()):
    """Validate the whole ordered batch before returning a new segment."""
    require(side in board.SIDES and type(cap) is int and cap > 0 and
            type(paths) is tuple and 0 < len(paths) <= len(seg.units)
            and not (seg.moved or seg.pending or seg.current), "RETREAT_BATCH")
    seen, charges = set(), []
    for row in paths:
        require(type(row) is tuple and len(row) == 2, "RETREAT_ROW")
        key, path = row
        require(token(key) and key not in seen and key not in pinned and
                type(path) is tuple and 0 < len(path) <= 128 and all(map(token,path)),
                "RETREAT_PATH")
        seen.add(key)
        u = seg.unit(key)
        require(u.side == side and u.kind == "line" and u.combat and not
                (u.motor or u.assigned or u.parent or u.reserve or key in seg.railed),
                "UNRESOLVED_RETREAT_UNIT")
        adjacent = any(v.side != side and v.combat and grid.adjacent(u.at,v.at) for v in seg.units)
        start, initial = u.at, u.account.spent
        for i, dest in enumerate(path):
            require(dest != start and dest not in path[:i], "RETREAT_LOOP")
            require(not grid.edge(u.at,dest).obstacle and
                    all(grid.tiles[h].land == "clear" and not
                        (grid.tiles[h].mine or grid.tiles[h].rain) for h in (u.at,dest)),
                    "UNRESOLVED_RETREAT_TERRAIN")
            # Share movement accounting, including contact and engagement, but
            # neither the advance exception nor a fresh reaction window.
            transit = replace(seg, moved=(key,) if i else (), advance=())
            nxt, v, stop = board._cross(grid,transit,u,dest,"",rules,reaction=False)
            require(adjacent or len(path) == 1 or v.account.spent-initial <= Fraction(cap),
                    "RETREAT_LIMIT")
            require(i == len(path)-1 or not (stop or points.incapacitated(v.account,rules)),
                    "RETREAT_STOP")
            require(not any(e.side != side and grid.adjacent(e.at,dest) and
                            points.incapacitated(e.account,rules) for e in seg.units),
                    "UNRESOLVED_RETREAT_SURRENDER")
            charges.append(board.charge(u,v,""))
            seg, u = replace(seg,units=nxt.units), v
        board.stack(grid,seg,u,rules)
    return seg, tuple(charges)
