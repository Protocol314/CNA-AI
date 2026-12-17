"""Ordinary clear-terrain movement and the lifetime of §8.53 commitments."""
from copy import deepcopy
from dataclasses import replace

import board
from custody import check
import maneuver_z
import move_v
import points
import pursuit
import terrain
import wear_aa


def step(s,q,rules,actor,args):
    key,dest = args[:2]
    enemy = args[2] if len(args)==3 else ""
    check(len(args) in (2,3) and all(board.token(k) for k in args),"AA_STEP")
    grid,seg = move_v._window(s,q,rules,actor)
    check(key in s["eligible"] and key not in s["guards"] and wear_aa.available(s,key),"AA_MOVER")
    path = s["walk"].get(key,())
    check(dest not in path and len(path)<=move_v.MAX_STEPS,"AA_LENGTH")
    motor = key in s["motorized"]
    if motor:
        seg = seg.update(replace(seg.unit(key),motor=True))
    contact = (key,) if any(key in edge for edge in s["contact"]) else ()
    moved,_ = pursuit.move(grid,seg,actor,key,dest,rules,contact=contact)
    u = moved.unit(key)
    check(not (moved.surrendered or moved.pending or points.incapacitated(u.account,rules)),
          "UNRESOLVED_MOVE_EVENT")
    board.stack(grid,moved,u,rules)
    out = deepcopy(s)
    if enemy:
        target = seg.unit(enemy)
        check(target.side!=actor and target.combat and grid.adjacent(dest,target.at),"AA_PLEDGE")
        check(not any(h==target.at for _,_,h in s["pledges"]),"UNRESOLVED_SHARED_PLEDGE")
        check(len(s["pledges"])<2,"UNRESOLVED_MULTIPLE_DUTY")
        out["pledges"].append([key,enemy,target.at])
    out["units"][key].update(at=dest,spent=str(u.account.spent),cohesion=u.account.cohesion)
    for field in ("contact","engaged"):
        out[field] = [pair for pair in out[field] if key not in pair]
    out["walk"].setdefault(key,[seg.unit(key).at]).append(dest)
    out.update(moved=list(moved.moved),stopped=sorted(set(moved.stopped)|({key} if enemy else set())),
               opened=[h for h in s["opened"] if h!=dest],
               vacated=[h for h in s["vacated"] if h!=dest])
    wear_aa.travel(out,s,rules,"MOVE",[[key,[dest]]])
    out["responders"] = [j for j in maneuver_z.triggers(s,out,q,rules,key,enemy)
                         if wear_aa.available(out,j)]
    return out


def candidates(s,q,rules,actor):
    grid,seg = move_v._window(s,q,rules,actor)
    for key in s["eligible"]:
        if key not in s["units"] or key in s["stopped"] or not wear_aa.available(s,key):
            continue
        for h in sorted(grid.tiles):
            if not grid.adjacent(seg.unit(key).at,h):
                continue
            yield [key,h]
            if len(s["pledges"])<2:
                for j,v in sorted(s["units"].items()):
                    if v["side"]!=actor and grid.adjacent(h,v["at"]):
                        yield [key,h,j]


def moved_target(s,key):
    # Invalidate by identity on departure even if a later step returns.
    s["lapsed"].extend(p for p in s["pledges"] if p[1]==key)
    s["pledges"] = [p for p in s["pledges"] if p[1]!=key]


def report(s,q,rules,side):
    grid,seg = move_v._position(s,q,rules,side)
    tied = set(s["pinned"])
    lines = {u.at for u in seg.units if u.side==side and u.key not in tied
             and u.key not in s["guards"]}
    must = set()
    for unit in seg.units:
        if unit.side==side and unit.key not in tied:
            projections = board.zone(grid,seg,side,unit.at,rules)
            check(not projections or unit.at in lines,"UNRESOLVED_GUARD_ONLY_DUTY")
            must.update(seg.unit(j).at for j in projections)
    for k,j,h in s["pledges"]:
        check(k not in tied and seg.unit(j).at==h and grid.adjacent(seg.unit(k).at,h),
              "UNRESOLVED_PRIOR_DECLARATION")
        must.add(h)
    check(len(must)<=2,"UNRESOLVED_MULTIPLE_DUTY")
    near = {u.at for u in seg.units if u.side!=side and any(grid.adjacent(h,u.at) for h in lines)}
    return dict(mandatory=sorted(must),optional=sorted(near-must))


def check_retreat(s,before,q,rules,plan):
    """The X travel kernel is exact only on the shared flat CP tariff.

    Independently quote the vehicle path on the surviving roster. No
    movement, debit or wear is attributed to a destroyed counter.
    """
    grid,seg = move_v._position(s,q,rules,next(iter(s["units"].values()))["side"])
    for k,path in plan:
        if not path or k not in s["units"] or k not in s["motorized"]:
            continue
        check(wear_aa.available(before,k),"UNRESOLVED_NOT_READY")
        u = replace(seg.unit(k),motor=True)
        origin = before["units"][k]["at"]
        for dest in path:
            cp,bp = terrain.quote(u,grid.tiles[origin],grid.tiles[dest],grid.edge(origin,dest),"",rules)
            check(cp==rules["terrain"]["clear"][0] and bp==rules["terrain"]["clear"][2],
                  "UNRESOLVED_RETREAT_TARIFF")
            origin = dest
        check(origin==u.at,"AA_ROUTE")
