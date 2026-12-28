"""§§8.5, 13 and 28.22 on the closed, clear P2-Y map.

The writer supplies the moving side, prior positions, reaction queue,
activation history and fire pins. Only [counter, path] comes from a seat.
These operations settle abandonment. The host resolves entry into older
escape groups and opens the next decision window.
"""
from copy import deepcopy
from dataclasses import replace
from fractions import Fraction

import board
import convoy_w
from custody import check
import move_v
import points


MAX_PATH = 3


def triggers(before,after,q,rules,key,assault=""):
    """Determine eligibility once per actual phasing step, before any reactions."""
    check(board.token(key) and key in before["units"] and key not in before["guards"],
          "Z_TRIGGER")
    actor = before["units"][key]["side"]
    grid,prior = move_v._position(before,q,rules,actor)
    _,now = move_v._position(after,q,rules,actor)
    mover = now.unit(key)
    check(actor==mover.side and grid.adjacent(prior.unit(key).at,mover.at)
          and after["moved"] and after["moved"][-1]==key,"Z_TRIGGER")
    check(assault=="" or board.token(assault) and now.unit(assault).side!=actor
          and grid.adjacent(mover.at,now.unit(assault).at),"Z_ASSAULT")
    # §28.22 is the existing Q development exception to §8.53a.
    # This flag is local to eligibility. A guard still walks at infantry cost.
    possible = set(before["motorized"])|before["guards"].keys()
    return sorted(t.key for t in prior.units if t.key in possible
                  and board.eligible(grid,prior,mover,replace(t,motor=True),rules,assault))


def _window(s,q,rules,actor,op,pending,used,pinned,cap):
    check(type(op) is str and op in ("REACT","RETREAT") and type(cap) is int and cap>0,
          "Z_MANEUVER")
    check(not s["pending"],"Z_RESPONSE_INTAKE")
    grid,seg = move_v._position(s,q,rules,actor)
    active = {u.key for u in seg.units if u.side==actor}-set(used)-set(pinned)
    if op=="REACT":
        check(s["moved"] and seg.unit(s["moved"][-1]).side!=actor,"Z_TRIGGER")
        mover = seg.unit(s["moved"][-1])
        active &= set(pending) & (set(s["motorized"])|s["guards"].keys())
        active = {k for k in active if not seg.unit(k).engaged
                  and grid.adjacent(mover.at,seg.unit(k).at)}
        seg = replace(seg,current=mover.key,pending=tuple(sorted(active)))
    return grid,seg,sorted(active)


def _withdraw(grid,seg,s,u,path,rules,cap):
    """Charge break-off once. §8.17 does not spend the guard's own-turn budget."""
    start = u.account.spent
    adjacent = u.key in s["adjacent_start"]
    if not u.engaged and any(u.key in pair for pair in s["contact"]) and not board.zone(
            grid,seg,u.side,u.at,rules):
        u = replace(u,account=points.spend(u.account,Fraction(rules["break_contact"]),rules))
    # A temporary movement ledger prevents debit against voluntary *own*
    # movement. Only the new account and position survive this projection.
    u = replace(u,voluntary=Fraction())
    for i,dest in enumerate(path):
        seg,u,halt = board._cross(grid,seg,u,dest,"",rules,reaction=False)
        check(adjacent or len(path)==1 or u.account.spent-start<=cap,"RETREAT_LIMIT")
        check(not halt or i+1==len(path),"RETREAT_STOP")
        seg = replace(seg,moved=(u.key,))
    board.stack(grid,seg,u,rules)
    return u


def _quote(s,grid,seg,rules,actor,op,key,path,cap):
    u = seg.unit(key)
    check(u.at not in path,"Z_REVISIT")
    motor = key in s["motorized"] and key not in s["guards"]
    if motor:
        u = replace(u,motor=True)
        seg = seg.update(u)
    if op=="REACT":
        # Q guards do not enter projected zones, even where already occupied.
        if key in s["guards"]:
            check(all(not board.zone(grid,seg,actor,d,rules) for d in path),"GUARD_CONTROL")
        result = board.react(grid,seg,actor,key,tuple((d,"") for d in path),rules)
        check(not result.surrendered,"UNRESOLVED_REACTION_SURRENDER")
        v = result.unit(key)
    else:
        v = _withdraw(grid,seg,s,u,path,rules,cap)
    check(v.account.spent.denominator==1 and not points.incapacitated(v.account,rules),
          "UNRESOLVED_RESPONSE_COST")
    return v


def _commit(s,q,rules,v):
    out = deepcopy(s)
    key = v.key
    unit = out["units"][key]
    old = unit["at"]
    unit.update(at=v.at,spent=str(v.account.spent),cohesion=v.account.cohesion)
    for name in ("engaged","contact"):
        out[name] = [pair for pair in out[name] if key not in pair]
    if v.breakdown:
        ledger = out["reaction_bp"]
        ledger[key] = str(Fraction(ledger.get(key,0))+v.breakdown)
    if key in out["guards"]:
        out["guards"][key]["assigned"] = False
    # Vacancy from a response is only usable in the ensuing movement segment.
    occupied = {x["at"] for x in out["units"].values()}
    out["vacated"] = sorted((set(out["vacated"])|{old})-occupied)
    return convoy_w.settle(out,q,rules)


def step(s,q,rules,actor,op,args,*,pending=(),used=(),pinned=(),cap=4):
    grid,seg,active = _window(s,q,rules,actor,op,pending,used,pinned,cap)
    check(type(args) is list and len(args)==2 and board.token(args[0]) and args[0] in active,
          "Z_RESPONDER")
    key,path = args
    check(type(path) is list and 1<=len(path)<=MAX_PATH
          and all(board.token(h) and h in grid.tiles for h in path)
          and len(set(path))==len(path),"Z_RESPONSE_PATH")
    return _commit(s,q,rules,_quote(s,grid,seg,rules,actor,op,key,path,cap))


def _paths(grid,at):
    tiles = sorted(grid.tiles)
    frontier = [[at]]
    for _ in range(MAX_PATH):
        frontier = [p+[h] for p in frontier for h in tiles
                    if h not in p and grid.adjacent(p[-1],h)]
        for path in frontier:
            yield path[1:]


def options(s,q,rules,actor,op,*,pending=(),used=(),pinned=(),cap=4):
    """Enumerate at most 6 + 30 + 150 simple paths per eligible unit."""
    if s["pending"]:
        return
    grid,seg,active = _window(s,q,rules,actor,op,pending,used,pinned,cap)
    for key in active:
        # Departure settlement of the last guard depends on the origin
        # and the other side's sites. Either all destinations release it or
        # none do. The host filters encounters along each particular path.
        release = s["guards"].get(key,{}).get("assigned",False)
        for path in _paths(grid,seg.unit(key).at):
            try:
                v = _quote(s,grid,seg,rules,actor,op,key,path,cap)
            except ValueError:
                continue
            if release:
                try:
                    _commit(s,q,rules,v)
                except ValueError:
                    break
                release = False
            yield [key,path]
