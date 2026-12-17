"""§§8.2, 8.6, 10.24, 15.81. Reuse ordinary movement in the ensuing segment.

The host authenticates both checkpoints, any earlier vacancy evidence and
the contact list. None are seat arguments. An advance is an exception to
one crossing restriction, never an additional action or a CP allowance.
"""
from dataclasses import replace
from fractions import Fraction

import board
from board import require, token
import points


def _keys(keys,allowed,code):
    require(type(keys) is tuple and all(token(k) and k in allowed for k in keys)
            and len(set(keys))==len(keys),code)


def _check(grid,segment,active):
    require(type(active) is str and active in board.SIDES,"ACTIVE_SIDE")
    require(type(grid) is board.Board and type(segment) is board.Segment
            and type(segment.units) is tuple and all(type(u) is board.Unit for u in segment.units),
            "MOVEMENT_STATE")
    _keys(segment.advance,grid.tiles,"ADVANCE_HEX")


def prepare(grid,before,after,active,rules,*,prior=()):
    """Prepare the next movement window without moving, charging or recovering.

    before and after straddle the preceding combat. prior contains the
    authenticated earlier reaction/retreat vacancies in that cycle only.
    A previous advance flag alone cannot renew the exception. A hex still
    occupied by part of the original stack was not vacated.
    """
    for seg in (before,after):
        _check(grid,seg,active)
        require(not (seg.pending or seg.current or seg.stopped or seg.moved or seg.vacated),
                "MOVEMENT_OPEN")
        board.ready(grid,seg,rules)
    _keys(prior,grid.tiles,"VACANCY_EVIDENCE")
    require(not after.obligations,"COMBAT_OPEN")
    for unit in after.units:
        old = before.unit(unit.key)
        require(unit.side==old.side,"SIDE_CHANGED")
        if unit.side==active:
            require(unit.at==old.at and unit.repeat==old.repeat,"ACTIVE_HISTORY")
    departed = {u.at for u in before.units if u.side!=active}
    occupied = {u.at for u in after.units}
    return replace(after,advance=tuple(sorted((departed|set(prior))-occupied)))


def _contact(segment,active,contact):
    _keys(contact,{u.key for u in segment.units if u.side==active and u.combat},"CONTACT_KEYS")


def move(grid,segment,active,key,to,rules,*,way="",contact=()):
    """Apply one paid step. Keep any newly opened reaction for the host.

    Contact from an earlier close assault can occur without a projecting
    zone. The existing movement routine already prices engagement or an
    actual zone, so supplement only the remaining first-step case.
    """
    _check(grid,segment,active)
    _contact(segment,active,contact)
    require(token(key) and token(to) and type(way) is str,"MOVE_FIELDS")
    u = segment.unit(key)
    require(u.side==active,"NOT_OWNER")
    require(not segment.pending,"REACTION_PENDING")
    require(u.kind=="line" and u.combat and not u.parent and not u.assigned
            and not u.attached,"UNRESOLVED_MOVER")
    if key in contact and key not in segment.moved and not u.engaged and not board.zone(
            grid,segment,active,u.at,rules):
        extra = Fraction(rules["break_contact"])
        paid = points.spend(u.account,extra,rules)
        segment = segment.update(replace(u,account=paid,voluntary=u.voluntary+extra))
    moved = board.move(grid,segment,active,key,to,rules,way=way)
    return moved,board.charge(u,moved.unit(key),way)


def options(grid,segment,active,rules,*,contact=()):
    """Enumerate validated ordinary and vacancy steps, not reaction orders."""
    _check(grid,segment,active)
    _contact(segment,active,contact)
    if segment.pending:
        return []
    choices = []
    for u in segment.units:
        if u.side!=active:
            continue
        for dest in grid.tiles:
            if not grid.adjacent(u.at,dest):
                continue
            link = grid.links.get((u.at,dest))
            for way in dict.fromkeys(("",link.way if link else "")):
                try:
                    move(grid,segment,active,u.key,dest,rules,way=way,contact=contact)
                except ValueError:
                    continue
                choices.append([u.key,dest,way])
    return sorted(choices)


def finish(grid,segment,active,rules):
    """Expire the exception and record proximity before the next combat.

    The new 'advance' field can contain only this segment's reaction
    vacancies. A counter that already lost its §8.23 eligibility cannot
    regain it merely by waiting out a subsequent movement segment.
    """
    _check(grid,segment,active)
    done = board.finish(grid,segment,active,rules)
    locked = {u.key for u in segment.units if u.side==active and not u.repeat}
    return replace(done,units=tuple(replace(u,repeat=False) if u.key in locked else u
                                    for u in done.units))
