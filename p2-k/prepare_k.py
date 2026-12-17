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
from source_k import PROFILE


@dataclass(frozen=True,slots=True)
class Case:
    seed: int
    depths: tuple
    lot: str = ""
    defense: tuple = (10,10)
    west: tuple = (20,)
    south: int = 20
    screens: tuple = ()


FULL = (("n1",3),("n1",3))
# Pre-existing, assigned stock. Never choose its destination after the retreat.
CASES = {
    "short": Case(70,((1,2),(2,1)),"n1"),
    "threshold": Case(796,((1,2),(0,2)),"n1"),
    "packed": Case(61,((1,2),),"n1",west=(30,),south=30,screens=FULL),
    "flank": Case(25,((0,1,2),(1,2,0)),"x",(10,10,10),(30,),30),
    "long": Case(137,((1,3),(2,3)),"n1",west=(40,),south=40),
    "prisoners": Case(46,((0,1),),"x"),
    "removed": Case(32,((0,1),),west=(60,),south=60),
    "shared": Case(25,((1,1,2),),defense=(10,10,10),west=(30,),south=30),
    "forced": Case(52,((1,2),),screens=(("n2",3),("n2",3))),
}
BLOCKED = {
    "fraction": Case(796,((1,2),),defense=(6,14)),
    "circular": Case(796,((1,2),),screens=FULL),
    "duty": Case(52,((0,2),),west=(10,10)),
}
STOPS = {"fraction":"UNRESOLVED_REFUSAL_ROUNDING",
         "circular":"UNRESOLVED_CAUSAL_CAPACITY","duty":"UNRESOLVED_CW_DUTY"}
ALL = CASES | BLOCKED


def counters(case):
    for k,n in zip("ap",case.west):
        yield k,"AX","w",n,1
    yield "f","AX","s",case.south,1
    for k,n in zip("bcd",case.defense):
        yield k,"CW","x",n,1
    for i,(at,n) in enumerate(case.screens):
        yield "t"+str(i),"CW",at,10,n


def fixture(p,name):
    check(type(name) is str and name in ALL,"SAMPLE")
    case = ALL[name]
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
    tip = digest([PROFILE,p.dp.graph.hash,name,case.seed,case.depths,case.lot,LAYOUT,state])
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
