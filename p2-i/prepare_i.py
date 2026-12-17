"""Group contact obligations by the single target, then lock both sides through P2-D."""
from dataclasses import replace

import allocation
import board
import bridge
import combat
from custody import check,digest
import duty
from fixtures_i import BLOCKED,CASES,LAYOUT,counters
import phase
import points
from source_i import PROFILE


def fixture(p,name):
    check(type(name) is str and (name in CASES or name in BLOCKED),"SAMPLE")
    case = (CASES|BLOCKED)[name]
    grid = board.Board(tuple(board.Tile(*r) for r in LAYOUT),())
    units,traits = [],[]
    for k,side,at,n,size in counters(case):
        units.append(board.Unit(k,side,at,points.Account(18),size="brigade",stack=size,defense=n))
        traits.append(allocation.Trait(k,n))
    seg = board.ready(grid,board.Segment(tuple(units)),p.dp.movement)
    seg = board.finish(grid,seg,"AX",p.dp.movement)
    actors = tuple(sorted(u.key for u in units if u.side=="AX"))
    targets = tuple(sorted(u.key for u in units if u.at=="x"))
    duties = duty.assess(grid,seg,"AX",p.dp.movement,eligible=actors)
    check(seg.obligations==targets and len(duties)==1 and not duties[0].blocked
          and duties[0].required==actors and duties[0].projectors==targets,"DUTIES")
    orders = duty.declare(duties,"AX",(("x","ASSAULT"),))
    cur = phase.Cursor(1,node=combat.G,os=1,holder="AX",first="AX",active="AX",cycle=1,organized=7)
    state = digest([combat.plain(cur),combat.plain(seg),
                    *([combat.plain(v) for v in group] for group in (traits,duties,orders))])
    tip = digest([PROFILE,p.dp.graph.hash,name,case.seed,LAYOUT,state])
    return bridge.Start(name,tip,state,case.seed,grid,cur,seg,tuple(traits),orders,duties)


def lock(p,name,reverse=False):
    check(type(reverse) is bool,"LOCK_ORDER")
    start = fixture(p,name)
    case = (CASES|BLOCKED)[name]
    dp = replace(p.dp,starts={name:start})
    session = combat.Session(dp,name,name)
    for index in range(7):
        session.auto_advance()
        actors,actions = session.window()
        side = actors[-1 if reverse else 0]
        action = actions[0]
        check(action in ("POSITION","BARRAGE","PASS","ASSIGN"),"PHASE")
        args = []
        if action=="ASSIGN":
            for t in start.traits:
                unit = start.segment.unit(t.key)
                if unit.side!=side:
                    continue
                take = unit.side=="AX" or unit.at=="x" and t.key!=case.held
                args.append([t.key,"x" if take else "","CLOSE" if take else "WITHHOLD",t.toe])
            args.sort()
        session.seat(side).submit("lock"+str(index),session.version,action,args)
    session.auto_advance()
    s = session.state
    check(s.hold=="CLOSE_HANDOFF" and s.probes==(("x","ASSAULT"),) and not s.waiting
          and s.cursor.node=="III.G.3.f" and s.cursor.version==10,"HANDOFF")
    return start,session


def replay(p,name,raw,events):
    dp = replace(p.dp,starts={name:fixture(p,name)})
    return combat.replay(dp,raw,events)
