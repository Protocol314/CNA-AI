"""Live markers, immediate recovery and paid clear-ground movement in one OS."""
from copy import deepcopy
from dataclasses import replace
from fractions import Fraction
from itertools import combinations

import board
import convoy_u
from custody import check
import escort_t
import points
import pursuit
import roster_r


def aftermath(s,old,target,participants,number,rules):
    """Apply §6.24 once at settlement. Keep earlier pairs until actual separation."""
    live = s["units"]
    remaining = {k for k,u in live.items() if u["at"]==target}
    if "r" not in live:
        s.update(contact=[],engaged=[])
        return
    if not remaining:
        u = live["r"]
        start = points.Account(u["cpa"],u["cohesion"],Fraction(u["spent"]))
        u["cohesion"] = points.recover(start,rules,vacated=True).cohesion
        s["awards"].append([number,target,"r",start.cohesion,u["cohesion"]])
    # New details drawn after the result do not acquire somebody else's marker.
    present = {k for k,u in live.items() if k in participants and u["at"]==target}
    held = {k for _,k in old if k in remaining}
    held.update(k for _,k in s["engaged"] if k in present)
    touched = {k for _,k in s["contact"] if k in live}
    s["engaged"] = [["r",k] for k in sorted(held)]
    s["contact"] = [["r",k] for k in sorted((touched|present)-held)
                    if k not in participants or k in present]


def step(s,q,rules,actor,key,dest):
    """Pay for one step, including §10.24 entries. Never move a POW here."""
    grid,seg = roster_r._board(s,q,rules)
    convoy_u._links(s,grid)
    check((actor=="AX" and key=="r") or (actor=="CW" and key in s["guards"]),"U_MOVER")
    contact = (key,) if any(key in pair for pair in s["contact"]) else ()
    moved,_ = pursuit.move(grid,replace(seg,advance=tuple(s["opened"])),actor,key,dest,rules,
                           contact=contact)
    check(not (moved.pending or moved.surrendered),"UNRESOLVED_MOVE_EVENT")
    out = deepcopy(s)
    u = moved.unit(key)
    out["units"][key].update(at=dest,spent=str(u.account.spent),cohesion=u.account.cohesion)
    if key in out["guards"]:
        out["guards"][key].update(assigned=False,voluntary=int(u.voluntary))
    for field in ("contact","engaged"):
        out[field] = [pair for pair in s[field] if key not in pair]
    return escort_t.settle(out,q,rules)


def retirements(s,q,rules):
    """§13. Two simultaneous counters at most. No friendly covered ZOC exception."""
    grid,seg = roster_r._board(s,q,rules)
    hostile = {u.at for u in seg.units if u.side=="AX"}
    for dest in sorted(grid.tiles.keys()-hostile):
        if board.zone(grid,seg,"CW",dest,rules):
            continue
        near = sorted(u.key for u in seg.units if u.side=="CW" and grid.adjacent(u.at,dest))
        for n in (1,2):
            for keys in combinations(near,n):
                out = deepcopy(s)
                try:
                    for k in keys:
                        u = seg.unit(k)
                        contact = any(k in pair for pair in s["contact"])
                        fee = rules["disengage"] if u.engaged else (
                            rules["break_contact"] if contact or board.zone(grid,seg,"CW",u.at,rules) else 0)
                        cost = Fraction(rules["terrain"]["clear"][0])+fee
                        paid = points.spend(u.account,cost,rules)
                        out["opened"].append(u.at)
                        out["units"][k].update(at=dest,spent=str(paid.spent),cohesion=paid.cohesion)
                        if k in out["guards"]:
                            out["guards"][k]["assigned"] = False
                    for field in ("contact","engaged"):
                        out[field] = [pair for pair in s[field] if set(keys).isdisjoint(pair)]
                    escort_t.settle(out,q,rules)
                except ValueError:
                    continue
                yield [list(keys),dest],out


def required(s,q,rules,actor):
    """Do not let a guard-only or multiple-target duty become a quiet handoff."""
    grid,seg = roster_r._board(s,q,rules)
    sources = set()
    for u in seg.units:
        if u.side==actor:
            keys = board.zone(grid,seg,actor,u.at,rules)
            check(not keys or u.key=="r","UNRESOLVED_GUARD_DUTY")
            sources.update(seg.unit(k).at for k in keys)
    check(len(sources)<=1 and "w" not in sources,"UNRESOLVED_TARGET")
    if sources and s["engaged"]:
        check(all(seg.unit(k).at in sources for _,k in s["engaged"]),"UNRESOLVED_LOCK")
    return sorted(sources)


def near(s,q,rules):
    grid,seg = roster_r._board(s,q,rules)
    return ("r" in s["units"] and any(u.side=="CW" and
            board.distance(grid.tiles[u.at],grid.tiles[seg.unit("r").at])<=rules["repeat_radius"]
            for u in seg.units))


def close(s,rules):
    """Save the final paid ledger before clearing stage-only balances and markers."""
    out = deepcopy(s)
    final = dict(units={},groups={k:g["spent"] for k,g in s["groups"].items()},
                 voluntary={k:g["voluntary"] for k,g in s["guards"].items()},
                 engaged=s["engaged"],contact=s["contact"])
    for k,u in out["units"].items():
        a = points.Account(u["cpa"],u["cohesion"],Fraction(u["spent"]))
        paid = points.close(a,rules)
        final["units"][k] = [u["spent"],u["cohesion"],paid.cohesion]
        u.update(spent=str(paid.spent),cohesion=paid.cohesion)
    for g in out["groups"].values():
        g["spent"] = 0
    for g in out["guards"].values():
        g["voluntary"] = 0
    out.update(engaged=[],contact=[],opened=[],closing=final)
    return out
