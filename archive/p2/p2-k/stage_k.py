"""Host-side board effects along the authenticated quiet structural cycle."""
from dataclasses import replace
from fractions import Fraction

import board
import chain_f
from custody import check,digest
import gateway
import org_j
import phase
import points
import window_k


def cursor(data):
    return phase.Cursor(**(data|dict(engaged=tuple(data["engaged"]))))


def handoff(p,grid,closing):
    g,rules = p.dp.graph,p.dp.movement
    seg = board.ready(grid,gateway.segment(closing["segment"]),rules)
    check(not (seg.pending or seg.obligations or seg.current or seg.moved or seg.stopped
               or any(u.engaged for u in seg.units)),"UNRESOLVED_OPEN_DUTY")
    start = cursor(closing["cursor"])
    events = window_k.trace(g,start)
    snaps = {}
    for e in events:
        key = e["node"],e["choice"]
        if key==("HANDOFF","SWAP"):
            seg = replace(seg,advance=())
            snaps["swapped"] = chain_f.plain(seg)
        elif key==("III.G.1","DONE"):
            seg = board.finish(grid,seg,"CW",rules)
            check(not seg.obligations,"UNRESOLVED_CW_DUTY")
            snaps["quiet"] = chain_f.plain(seg)
        elif key==("HANDOFF","OS2"):
            seg = board.end_stage(seg,rules)
            snaps["closed"] = chain_f.plain(seg)
        elif key==("IV","NEXT"):
            seg = board.begin_stage(grid,seg)
    check(set(snaps)=={"swapped","quiet","closed"},"WINDOW_EFFECTS")
    snaps["opening"] = chain_f.plain(board.ready(grid,seg,rules))
    return events,snaps,seg,cursor(events[-1]["after"])


def replenishment(p,grid,closing,seg,lot):
    """Certified pre-existing lot. No new arrivals at the organization window."""
    if not lot:
        return "NO_LOT",None
    check("b" in closing["units"],"UNRESOLVED_RECIPIENT")
    u = seg.unit("b")
    old = closing["units"]["b"]
    check(u.side=="CW" and u.account.spent==0 and not u.parent and u.defense==old["toe"],
          "RECIPIENT")
    if u.at!=lot:
        return "REMOTE",None
    if old["maximum"]-u.defense<2:
        return "INSUFFICIENT_LOSS",None
    rules = p.dp.movement
    state = org_j.setup((org_j.Counter("b","CW",u.at,old["maximum"],u.defense,cpa=u.account.cpa),),
                        pools=(org_j.Pool("pool","CW",lot,"b",2,trained=True,paid=True),))
    changed = org_j.replenish(state,"CW","III.C.1","b","pool",2,rules)
    account = points.spend(u.account,Fraction(changed.unit("b").spent),rules,movement=False)
    reduced = org_j.shell(changed,"b")
    new = replace(u,account=account,defense=changed.unit("b").toe,
                  size="company" if reduced else "battalion",stack=0 if reduced else 1)
    try:
        proposed = board.ready(grid,seg.update(new),rules)
    except ValueError as exc:
        if str(exc)!="STACK_CAPACITY":
            raise
        return "UNRESOLVED_REBUILD_CAPACITY",None
    check(changed.pool("pool").amount==0 and new.defense==u.defense+2,"STOCK")
    return "AVAILABLE",proposed


def prepare(p,grid,closing,lot):
    events,snaps,seg,at = handoff(p,grid,closing)
    status,proposed = replenishment(p,grid,closing,seg,lot)
    snaps.update(stock=2 if lot else 0,status=status,final=snaps["opening"])
    evidence = (dict(at=lot,recipient="b",amount=2,owner="CW",trained=True,
                     assignment="PREPAID_FIXTURE") if lot else None)
    draft = dict(source=digest(closing),lot=lot,opening_stock=evidence,events=events,snapshots=snaps)
    return draft,proposed,at


def finish(p,draft,proposed,at,args):
    check(type(args) is list and (args==[] or
          (proposed is not None and args==["b",2] and type(args[1]) is int)),"ORGANIZE")
    snaps = draft["snapshots"].copy()
    if args:
        snaps.update(stock=0,status="ABSORBED",final=chain_f.plain(proposed))
    # AX has explicitly passed in this scripted joint window.
    event = window_k.finish(p.dp.graph,replace(at,version=at.version+1))
    return draft|dict(snapshots=snaps,finish=event)


def prior_windows(p):
    """Screen archived J combat ends for this quiet script, without adding stock."""
    from fixtures_i import LAYOUT
    grid = board.Board(tuple(board.Tile(*r) for r in LAYOUT),())
    outcomes = []
    for row in p.parent["episodes"]:
        entry = dict(id=row["id"],source=row["hash"])
        try:
            _,_,seg,at = handoff(p,grid,row["closing"])
        except ValueError as exc:
            check(str(exc) in ("UNRESOLVED_OPEN_DUTY","UNRESOLVED_CW_DUTY"),"INHERITANCE")
            entry.update(status=str(exc))
        else:
            entry.update(status="QUIET_ELIGIBLE",node=at.node,opening=digest(chain_f.plain(seg)))
        outcomes.append(entry)
    return outcomes
