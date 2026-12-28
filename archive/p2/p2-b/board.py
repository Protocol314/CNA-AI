"""Finite axial fixture boards and pure P2-B movement transitions."""
from dataclasses import dataclass, replace
from fractions import Fraction
from types import MappingProxyType
import re

import points
from points import Account
import terrain

SIDES = ("AX","CW")
ZERO = Fraction()
KINDS = {"line","recon","motor_recon","light_truck","motorcycle","convoy","engineer"}
SIZES = ("company","battalion","brigade","division")
REVERSE = {"up":"down","down":"up","cliff_up":"cliff_down","cliff_down":"cliff_up"}


def require(condition,code):
    if not condition:
        raise ValueError(code)


def token(key):
    return type(key) is str and re.fullmatch(r"[a-zA-Z0-9_-]{1,40}",key)


@dataclass(frozen=True,slots=True)
class Tile:
    key: str
    q: int
    r: int
    land: str = "clear"
    rain: bool = False
    mine: str = ""
    west: bool = False


@dataclass(frozen=True,slots=True)
class Link:
    a: str
    b: str
    obstacle: str = ""
    way: str = ""
    unresolved: bool = False


def distance(a,b):
    q,r = a.q-b.q,a.r-b.r
    return max(abs(q),abs(r),abs(q+r))


class Board:
    """All ordinary adjacencies are implicit only on this closed synthetic grid."""

    def __init__(self,tiles,links):
        grid = {t.key:t for t in tiles}
        require(grid and len(grid)==len(tiles)==len({(t.q,t.r) for t in tiles}),"DUPLICATE_TILE")
        for t in tiles:
            require(token(t.key) and type(t.q) is int and type(t.r) is int and
                    type(t.rain) is bool and type(t.west) is bool and t.mine in ("",*SIDES),"TILE")
        ways = {}
        for e in links:
            require(e.a in grid and e.b in grid and distance(grid[e.a],grid[e.b])==1 and
                    (e.a,e.b) not in ways and type(e.unresolved) is bool,"EDGE")
            require(e.way in ("","road","track","rail") and
                    e.obstacle in ("","ridge","up","down","cliff_up","cliff_down","wadi",
                                   "major","minor","sea","lake"),"EDGE_TYPE")
            ways[e.a,e.b] = e
            ways[e.b,e.a] = replace(e,a=e.b,b=e.a,obstacle=REVERSE.get(e.obstacle,e.obstacle))
        self.tiles = MappingProxyType(grid)
        self.links = MappingProxyType(ways)

    def edge(self,a,b):
        require(a in self.tiles and b in self.tiles and distance(self.tiles[a],self.tiles[b])==1,
                "NOT_ADJACENT")
        edge = self.links.get((a,b),Link(a,b))
        require(not edge.unresolved,"UNRESOLVED_EDGE")
        return edge

    def adjacent(self,a,b):
        return distance(self.tiles[a],self.tiles[b])==1


@dataclass(frozen=True,slots=True)
class Unit:
    key: str
    side: str
    at: str
    account: Account
    motor: bool = False
    kind: str = "line"
    size: str = "battalion"
    stack: int = 1
    defense: int = 0
    combat: bool = True
    attached: bool = False
    engaged: tuple = ()
    fighting: bool = False
    on_route: bool = False
    voluntary: Fraction = ZERO
    breakdown: Fraction = ZERO
    repeat: bool = True
    reserve: str = ""
    building: bool = False
    german: bool = False
    parent: str = ""
    assigned: bool = False
    remaining_size: str = ""

    def __post_init__(self):
        require(token(self.key) and self.side in SIDES and token(self.at) and type(self.account) is Account
                and self.kind in KINDS and self.size in SIZES and self.reserve in ("","I","II","R1","R2")
                and type(self.engaged) is tuple and all(token(k) for k in self.engaged),"UNIT")
        require(all(type(x) is bool for x in (self.motor,self.combat,self.attached,self.fighting,
                    self.on_route,self.repeat,self.building,self.german,self.assigned)) and
                all(type(x) is int and x>=0 for x in (self.stack,self.defense)) and
                all(type(x) is Fraction and x>=0 for x in (self.voluntary,self.breakdown))
                and self.voluntary<=self.account.spent,"UNIT_STATE")
        require((self.parent=="" or token(self.parent)) and self.remaining_size in ("",*SIZES),
                "FORMATION_FIELDS")


@dataclass(frozen=True,slots=True)
class Segment:
    units: tuple
    pending: tuple = ()
    stopped: tuple = ()
    moved: tuple = ()
    current: str = ""
    obligations: tuple = ()
    surrendered: tuple = ()
    vacated: tuple = ()
    advance: tuple = ()
    rail_start: tuple = ()
    trains: tuple = ()
    railed: tuple = ()

    def unit(self,key):
        for u in self.units:
            if u.key==key:
                return u
        raise ValueError("UNKNOWN_UNIT")

    def update(self,u):
        return replace(self,units=tuple(u if v.key==u.key else v for v in self.units))


def ready(board,s,rules):
    require(len({u.key for u in s.units})==len(s.units)>0,"DUPLICATE_UNIT")
    require(all(t.land in rules["terrain"] for t in board.tiles.values()),"UNRESOLVED_TERRAIN")
    for u in s.units:
        require(u.at in board.tiles and not (u.side=="CW" and board.tiles[u.at].west),"UNIT_LOCATION")
        if u.parent:
            p = s.unit(u.parent)
            require(p.side==u.side and p.key!=u.key and not p.parent and
                    (not u.attached or p.at==u.at),"UNRESOLVED_PARENT")
        require(all(x.side==u.side for x in s.units if x.at==u.at),"MIXED_HEX")
        require(all(s.unit(k).side!=u.side and u.key in s.unit(k).engaged and
                    board.adjacent(u.at,s.unit(k).at) for k in u.engaged),"ENGAGEMENT")
        points.allowance(u.account,rules)
        stack(board,s,u,rules)
    return s


def stack(board,s,u,rules,*,transit=False):
    """Road capacity is tested even in transit. Other capacity is a stop check."""
    here = [v for v in s.units if v.at==u.at]
    tile = board.tiles[u.at]
    if u.on_route and any(v.motor and v.on_route for v in here):
        require(sum(v.stack for v in here if v.on_route)<=rules["route_stack"],"ROUTE_CAPACITY")
    if not transit:
        require(sum(v.stack for v in here)<=rules["terrain"][tile.land][3],"STACK_CAPACITY")
        require(tile.land=="city" or sum(v.size=="company" and not v.attached for v in here)
                <=rules["company_max"],"COMPANY_CAPACITY")


def _projects(board,u,target,rules):
    e = board.edge(u.at,target)
    if e.obstacle in ("sea","lake","major","cliff_up","cliff_down"):
        return False
    a,b = board.tiles[u.at],board.tiles[target]
    for way in dict.fromkeys(("",e.way)):
        try:
            terrain.quote(u,a,b,e,way,rules)
            return True
        except ValueError as exc:
            if not str(exc).startswith("ILLEGAL_"):
                raise
    return False


def zone(board,s,side,at,rules,*,friendly_cover=False,exclude=""):
    """Return projecting enemy keys, grouped by hex. Units never cover themselves."""
    if friendly_cover and any(u.at==at and u.key!=exclude and u.side==side and u.combat
                              and not points.incapacitated(u.account,rules) for u in s.units):
        return ()
    groups = {}
    for u in s.units:
        if u.side!=side and u.combat and u.kind!="convoy" and board.adjacent(u.at,at) and not (
                points.incapacitated(u.account,rules)):
            groups.setdefault(u.at,[]).append(u)
    result = []
    for members in groups.values():
        if (sum(v.stack for v in members)>rules["zoc_stack"] and
                sum(v.defense for v in members)>=rules["zoc_strength"]):
            valid = [v for v in members if _projects(board,v,at,rules)]
            if valid and len(valid)!=len(members):
                raise ValueError("UNRESOLVED_MIXED_ZOC")
            result.extend(v.key for v in valid)
    return tuple(sorted(result))


def eligible(board,before,mover,target,rules,assault=""):
    """Use the position before the triggering step for pre-existing control."""
    if (not target.combat or not mover.combat or target.side==mover.side or
            not board.adjacent(mover.at,target.at) or not target.motor or
            target.fighting or target.engaged or not target.account.cpa or
            points.incapacitated(target.account,rules)):
        return False
    if zone(board,before,target.side,target.at,rules):
        return False
    if assault==target.key and mover.account.cpa-target.account.cpa>=rules["pin_delta"]:
        exempt = (mover.size=="battalion" and target.size=="division" or
                  mover.size=="company" and target.size in ("brigade","division"))
        if not exempt:
            return False
    return True


def _cross(board,s,u,to,way,rules,*,reaction):
    require(token(to) and type(way) is str and way in ("","road","track","rail"),"MOVE_FIELDS")
    edge = board.edge(u.at,to)
    require(not any(v.side!=u.side and v.at==to for v in s.units),"ENEMY_OCCUPIED")
    require(not u.attached,"UNRESOLVED_DETACHMENT")
    require(not any(x.parent==u.key and x.attached for x in s.units),"UNRESOLVED_GROUP_MOVE")
    require(not u.fighting,"IN_COMBAT")
    require(u.reserve not in ("I","II"),"UNRESOLVED_RESERVE_EXCEPTION")
    require(u.kind!="convoy","UNRESOLVED_CONVOY")
    points.validate_activity(u.account,rules,"MOVE")
    cost,bp = terrain.quote(u,board.tiles[u.at],board.tiles[to],edge,way,rules)
    source_zoc = zone(board,s,u.side,u.at,rules,exclude=u.key)
    dest_zoc = zone(board,s,u.side,to,rules,friendly_cover=True)
    if reaction:
        require(not dest_zoc,"REACTION_INTO_ZOC")
    else:
        require(not u.account.training and not u.building,"BUSY")
        require(u.repeat,"REPEAT_RANGE")
        require(not source_zoc or not dest_zoc or to in s.advance,"ZOC_TO_ZOC")
        if u.key not in s.moved:
            if u.engaged:
                cost += rules["disengage"]
            elif source_zoc:
                cost += rules["break_contact"]
        require(u.combat or not dest_zoc,"NONCOMBAT_ZOC")
    own = u.voluntary + (ZERO if reaction else cost)
    if not reaction:
        if u.account.cpa<=rules["nonmotor_max"] and not u.motor:
            require(own<=u.account.cpa*Fraction(rules["voluntary_factor"]),"VOLUNTARY_LIMIT")
        if u.reserve in ("R1","R2"):
            cap = u.account.cpa if u.reserve=="R1" else u.account.cpa//2
            require(own<=cap,"RELEASE_LIMIT")
    account = points.spend(u.account,cost,rules)
    v = replace(u,at=to,account=account,voluntary=own,engaged=(),on_route=way in ("road","track"),
                breakdown=u.breakdown+(bp if u.motor and u.kind!="motorcycle" else ZERO))
    result = s.update(v)
    for key in u.engaged:
        other = result.unit(key)
        result = result.update(replace(other,engaged=tuple(k for k in other.engaged if k!=u.key)))
    stack(board,result,v,rules,transit=True)
    return result,v,bool(dest_zoc)


def _surrender(board,s,mover,rules):
    if not mover.combat:
        return s
    lost = tuple(u.key for u in s.units if u.side!=mover.side and
                 points.surrender(u.account,rules,enemy_entered_adjacent=board.adjacent(mover.at,u.at)))
    if not lost:
        return s
    require(not any(v.parent in lost and v.key not in lost for v in s.units),
            "UNRESOLVED_PARENT_SURRENDER")
    live = tuple(replace(u,engaged=tuple(k for k in u.engaged if k not in lost))
                 for u in s.units if u.key not in lost)
    return replace(s,units=live,surrendered=s.surrendered+lost,
                   current="" if s.current in lost else s.current,
                   pending=() if s.current in lost else tuple(k for k in s.pending if k not in lost),
                   stopped=tuple(k for k in s.stopped if k not in lost),
                   moved=tuple(k for k in s.moved if k not in lost),
                   obligations=tuple(k for k in s.obligations if k not in lost))

def move(board,s,side,key,to,rules,*,way="",assault="",_probe=False):
    require(not s.pending,"REACTION_PENDING")
    u = s.unit(key)
    require(u.side==side and key not in s.stopped,"NOT_MOBILE")
    require(key not in s.moved or key==s.current,"MOVE_ALREADY_ENDED")
    if s.current and key!=s.current:
        stack(board,s,s.unit(s.current),rules)
    require(type(assault) is str and (not assault or
            (u.combat and s.unit(assault).side!=side and s.unit(assault).combat and to in board.tiles
             and board.adjacent(to,s.unit(assault).at))),"ASSAULT_TARGET")
    result,mover,stopped = _cross(board,s,u,to,way,rules,reaction=False)
    result = _surrender(board,result,mover,rules)
    if assault:
        require(any(x.key==assault for x in result.units),"SURRENDERED_TARGET")
        stopped = True
    pending = tuple(v.key for v in result.units if eligible(board,s,mover,v,rules,assault))
    if stopped or points.incapacitated(mover.account,rules):
        stack(board,result,mover,rules)
        result = replace(result,stopped=s.stopped+(key,))
    result = replace(result,pending=pending,current=key,moved=tuple(dict.fromkeys((*s.moved,key))),
                     obligations=tuple(sorted(set(result.obligations)|({assault} if assault else set()))))
    try:
        stack(board,result,mover,rules)
    except ValueError as exc:
        if _probe or pending or str(exc) not in ("STACK_CAPACITY","COMPANY_CAPACITY"):
            raise
        # A single step may transit a full hex only if a legal stopping hex
        # is still reachable on the next step, without a pending interruption.
        for dest in board.tiles:
            if board.adjacent(to,dest):
                link = board.links.get((to,dest))
                for mode in dict.fromkeys(("",link.way if link else "")):
                    try:
                        move(board,result,side,key,dest,rules,way=mode,_probe=True)
                        return result
                    except ValueError:
                        continue
        raise ValueError("UNRESOLVED_TRANSIT_STOP") from exc
    return result


def _detach(s,u,rules):
    # A single assigned non-HQ element. The trusted fixture must attest that
    # the parent's size is unchanged and another element sets the lower CPA.
    require(u.parent and u.assigned and u.size in ("company","battalion"),"UNRESOLVED_DETACHMENT")
    p = s.unit(u.parent)
    require(p.at==u.at and p.side==u.side and not p.attached and p.key not in s.railed and
            p.remaining_size==p.size and p.size in ("division","brigade") and
            p.account.cpa<u.account.cpa and not p.fighting and not p.engaged and
            sum(x.attached and x.parent==p.key for x in s.units)==1,"UNRESOLVED_PARENT_STATUS")
    amount = Fraction(rules["detach"])
    p = replace(p,account=points.spend(p.account,amount,rules),remaining_size="")
    u = replace(u,account=points.spend(u.account,amount,rules),attached=False)
    require(not points.incapacitated(p.account,rules),"UNRESOLVED_PARENT_STATUS")
    return s.update(p).update(u),u


def react(board,s,side,key,path,rules,*,charges=None):
    require(key in s.pending and side==s.unit(key).side and side!=s.unit(s.current).side,"NOT_REACTOR")
    require(type(path) is tuple and 0<len(path)<=128,"REACTION_PATH")
    u = s.unit(key)
    require(key not in s.railed,"UNRESOLVED_RAIL_AFTER")
    if u.attached:
        s,u = _detach(s,u,rules)
    start = u.at
    audit = []
    for step in path:
        require(type(step) is tuple and len(step)==2,"REACTION_STEP")
        before = u
        s,u,_ = _cross(board,s,u,*step,rules,reaction=True)
        audit.append(charge(before,u,step[1]))
        s = _surrender(board,s,u,rules)
    stack(board,s,u,rules)
    require(u.at!=start,"REACTION_NO_CHANGE")
    free = not any(v.at==start for v in s.units)
    if charges is not None:
        charges.extend(audit)
    return replace(s,pending=tuple(k for k in s.pending if k!=key),
                   obligations=tuple(k for k in s.obligations if k!=key),
                   vacated=tuple(sorted(set(s.vacated)|({start} if free else set()))))


def charge(before,after,way):
    return dict(unit=before.key,origin=before.at,to=after.at,way=way,
                cp=str(after.account.spent-before.account.spent),
                bp=str(after.breakdown-before.breakdown))


def finish(board,s,side,rules):
    require(not s.pending,"REACTION_PENDING")
    if s.current:
        stack(board,s,s.unit(s.current),rules)
    obligations = set(s.obligations)
    units = []
    for u in s.units:
        if u.side==side:
            near = any(v.side!=side and v.combat and distance(board.tiles[u.at],board.tiles[v.at])
                       <=rules["repeat_radius"] for v in s.units)
            u = replace(u,repeat=near)
            if u.combat:
                obligations.update(zone(board,s,u.side,u.at,rules))
        units.append(u)
    return replace(s,units=tuple(units),obligations=tuple(sorted(obligations)),moved=(),
                   current="",stopped=(),advance=s.vacated,vacated=())


def begin_stage(board,s):
    stations = {a for (a,_),edge in board.links.items() if edge.way=="rail" and not edge.unresolved}
    first = tuple((u.key,u.at) for u in s.units if u.at in stations)
    return replace(s,rail_start=first)


def rail(board,s,keys,path,rules):
    """One CW stack on a completed linear east-west fixture line. No cargo."""
    require(type(keys) is tuple and keys and all(token(k) for k in keys) and len(set(keys))==len(keys)
            and type(path) is tuple and path and all(token(k) for k in path),"RAIL_FIELDS")
    riders = [s.unit(k) for k in keys]
    start = riders[0].at
    require(sum(u.stack for u in riders)<=rules["rail_limit"],"RAIL_LIMIT")
    for u in riders:
        require(u.side=="CW" and u.at==start and (u.key,start) in s.rail_start and
                not u.account.spent and u.key not in s.railed,"RAIL_START")
        require(not (u.attached or u.building or u.account.training or u.engaged or u.reserve or
                     u.fighting or u.kind=="convoy" or any(x.parent==u.key and x.attached
                     for x in s.units)),"UNRESOLVED_RAIL_CLASS")
        points.validate_activity(u.account,rules,"MOVE")
        require(u.account.cohesion>=0,"UNRESOLVED_RAIL_RECOVERY")
    stations = {a for (a,_),e in board.links.items() if e.way=="rail"}
    cut = [board.tiles[u.at].q for u in s.units if u.at in stations and u.side=="AX" and u.combat]
    direction = None
    previous = start
    for pos in (start,*path):
        require(pos in stations and not any(u.at==pos and u.side=="AX" for u in s.units),"RAIL_OCCUPIED")
        require(not board.tiles[pos].west,"ILLEGAL_WEST")
        require(not board.tiles[pos].mine,"UNRESOLVED_RAIL_MINE")
        require(not zone(board,s,"CW",pos,rules),"RAIL_ZOC")
        require(not cut or board.tiles[pos].q>max(cut),"RAIL_CUT")
        if pos==start and direction is None and previous==start:
            continue
        edge = board.edge(previous,pos)
        require(edge.way=="rail","RAIL_BROKEN")
        require(not edge.obstacle,"UNRESOLVED_RAIL_CROSSING")
        delta = board.tiles[pos].q-board.tiles[previous].q
        require(abs(delta)==1 and direction in (None,delta),"RAIL_DIRECTION")
        direction,previous = delta,pos
    require(start not in path and direction and direction not in s.trains and
            len(s.trains)<rules["rail_directions"],"RAIL_USED")
    for u in riders:
        s = s.update(replace(u,at=path[-1],on_route=False))
    stack(board,s,s.unit(keys[0]),rules)
    return replace(s,trains=s.trains+(direction,),railed=s.railed+keys)


def end_stage(s,rules):
    require(not s.pending and not s.obligations and not s.moved,"UNFINISHED_STAGE")
    units = tuple(replace(u,account=points.close(u.account,rules),voluntary=ZERO,
                          breakdown=ZERO,repeat=True,reserve="") for u in s.units)
    return Segment(units,surrendered=s.surrendered)
