"""Group contact obligations by the single target, then lock both sides through P2-D."""
from dataclasses import replace

import allocation
import board
import bridge
import combat
from custody import check,digest
import duty
from fixtures_i import LAYOUT
from dataclasses import dataclass
import phase
import points
from source_j import PROFILE


@dataclass(frozen=True,slots=True)
class Case:
    seed: int
    defense: tuple
    west: tuple = (10,10)
    south: int = 20
    screens: tuple = ()
    stand: bool = False


NARROW = (("e1",3),("e1",2),("n1",3),("n1",2))
CASES = {
    "gone": Case(1,(3,17),(3,17),screens=NARROW),
    "reduced": Case(1,(4,16),(4,16),screens=NARROW),
    "relief": Case(1,(4,16),(4,16)),
    "half": Case(1,(6,14),(6,14),screens=NARROW),
    "links": Case(8,(10,10),(1,19)),
    "capture": Case(32,(5,15)),
    "penalty": Case(541,(8,12)),
    "long": Case(17,(1,19),(30,30),60),
    "three": Case(1,(3,9,18)),
    "stand": Case(1,(5,15),stand=True),
    "split": Case(52,(10,10),screens=tuple((h[0]+"2",n) for h,n in NARROW)),
}


def counters(case):
    for k,n in zip("ap",case.west):
        yield k,"AX","w",n,1
    yield "f","AX","s",case.south,1
    for k,n in zip("bcd",case.defense):
        yield k,"CW","x",n,1
    for i,(at,n) in enumerate(case.screens):
        yield "t"+str(i),"CW",at,10,n


def fixture(p,name):
    check(type(name) is str and name in CASES,"SAMPLE")
    case = CASES[name]
    grid = board.Board(tuple(board.Tile(*r) for r in LAYOUT),())
    units,traits = [],[]
    for k,side,at,n,size in counters(case):
        units.append(board.Unit(k,side,at,points.Account(18),size="battalion" if size==1 else "brigade",stack=size,defense=n))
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
                take = unit.side=="AX" or unit.at=="x"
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
