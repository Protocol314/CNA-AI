"""Private line-counter assessments for a fresh movement/combat cycle.

The host supplies surviving counters, effective defensive ratings and approval
for full-strength assaults. Records are internal evidence, not seat observations.
This module does not debit CP, resolve a combat or erase unit engagement links.
"""
from collections import defaultdict
from dataclasses import replace

import board
from board import require,token
import duty
import points


def _roster(grid,seg,active,rules):
    require(type(grid) is board.Board and type(seg) is board.Segment
            and type(seg.units) is tuple and all(type(u) is board.Unit for u in seg.units)
            and type(active) is str and active in board.SIDES,"RENEW_SCOPE")
    board.ready(grid,seg,rules)
    require(all(len(set(u.engaged))==len(u.engaged) for u in seg.units),"ENGAGEMENT")
    own = {u.key:u for u in seg.units if u.side==active}
    enemy = {u.key:u for u in seg.units if u.side!=active}
    return own,enemy


def _keys(keys,allowed):
    require(type(keys) is tuple and all(token(k) and k in allowed for k in keys)
            and len(set(keys))==len(keys),"RENEW_FACTS")
    return set(keys)


def contacts(grid,seg,active,rules,participants=()):
    """§8.62–68 and §15.81. Snapshot at movement start, never during a step.

    participants contains surviving (friendly, enemy) pairs from actual
    assaults only. A retreat can leave such a pair no longer adjacent.
    """
    own,enemy = _roster(grid,seg,active,rules)
    require(type(participants) is tuple and all(
        type(pair) is tuple and len(pair)==2 and all(token(k) for k in pair)
        and pair[0] in own and pair[1] in enemy
        and own[pair[0]].combat and enemy[pair[1]].combat for pair in participants)
        and len(set(participants))==len(participants),"RENEW_PARTICIPANTS")
    still_near = {k for k,v in participants if grid.adjacent(own[k].at,enemy[v].at)}
    return tuple(sorted(k for k,u in own.items() if u.combat and not u.engaged
                        and (k in still_near or board.zone(grid,seg,active,u.at,rules))))


def _plans(grid,seg,active,rules,eligible,guns):
    own,enemy = _roster(grid,seg,active,rules)
    allowed = _keys(eligible,own)-_keys(guns,own)
    # §8.63 permits engagement without a ZOC. It affects leaving, not
    # projection. Test the normal §10.31 duties on a detached view after
    # verifying all links, never using the OS participation flag as a link.
    view = replace(seg,units=tuple(replace(u,engaged=()) for u in seg.units))
    duties = duty.assess(grid,view,active,rules,guns=guns,eligible=tuple(sorted(allowed)))
    mandatory = set()
    committed = set()
    plans = defaultdict(set)
    for row in duties:
        if row.blocked:
            raise ValueError(row.blocked[0])
        if row.required:
            mandatory.add(row.target)
            plans[row.target].update(row.required)
            committed.update(row.required)

    # §8.25 allows another assault on the same hex even without movement.
    # This profile allocates each authorized counter in full. Do not offer
    # another use of a counter already committed to a mandatory target.
    for key in sorted(allowed-committed):
        u = own[key]
        for v in enemy.values():
            if not grid.adjacent(u.at,v.at):
                continue
            require(not grid.edge(u.at,v.at).obstacle and all(
                    cell.land=="clear" and not cell.mine and not cell.rain
                    for cell in (grid.tiles[u.at],grid.tiles[v.at])),"UNRESOLVED_RENEW_TERRAIN")
            plans[v.at].add(key)
    for key in sorted({k for group in plans.values() for k in group} |
                      {k for k,v in enemy.items() if v.at in plans}):
        u = seg.unit(key)
        require(u.combat and u.kind=="line" and u.stack>0 and not (
                u.attached or u.parent or u.assigned or u.fighting or u.reserve or u.building
                or u.account.training or points.incapacitated(u.account,rules)),
                "UNRESOLVED_RENEW_COUNTER")
    return mandatory,plans


def options(grid,seg,active,rules,*,eligible,guns=()):
    """Return (required, optional) enemy hex IDs at a closed movement window.

    eligible is the host's ammunition and CP authorization. Each optional
    target is an individual candidate, not a promise that all can be combined.
    """
    required,plans = _plans(grid,seg,active,rules,eligible,guns)
    return tuple(sorted(required)),tuple(sorted(plans.keys()-required))


def declare(grid,seg,active,rules,targets,*,eligible,guns=()):
    """§15.21–25. One group per selected hex, each counter committed once."""
    required,plans = _plans(grid,seg,active,rules,eligible,guns)
    chosen = _keys(targets,plans)
    require(required<=chosen,"RENEW_INCOMPLETE")
    used = set()
    rows = []
    for target in sorted(chosen):
        group = plans[target]
        require(used.isdisjoint(group),"UNRESOLVED_RENEW_SPLIT")
        used.update(group)
        rows.append(duty.Declaration(active,target,"ASSAULT",tuple(sorted(group))))
    return tuple(rows)
