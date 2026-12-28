"""Single-writer movement development engine over the sealed P2-A topology."""
from copy import deepcopy
from dataclasses import asdict, dataclass, replace
from fractions import Fraction
from threading import RLock

import board
from board import require
from custody import digest
import initiative
import phase

PROFILE = "DEV-LAND-MOVE"
LIMIT = 2048
# Do not accept inferred combat, retreat, or patrol results as commands.
ONLY = {"III.G.3.c":"PASS", "III.G.3.e":"NONE", "III.G.3.f":"NONE", "III.L":"PASS"}


def plain(value):
    if isinstance(value,Fraction):
        return str(value)
    if isinstance(value,dict):
        return {key:plain(v) for key,v in value.items()}
    if isinstance(value,(list,tuple)):
        return [plain(v) for v in value]
    return value


def balances(segment):
    return {u.key:dict(at=u.at,side=u.side,motor=u.motor,voluntary=str(u.voluntary),
                       breakdown=str(u.breakdown),**plain(asdict(u.account))) for u in segment.units}


@dataclass(frozen=True,slots=True)
class Setup:
    name: str
    seed: int
    gt: int
    tiles: tuple
    links: tuple
    units: tuple
    leader_hex: str = ""


@dataclass(frozen=True,slots=True)
class State:
    cursor: phase.Cursor
    segment: board.Segment
    index: int = 0

    def digest(self):
        return digest(plain(asdict(self)))


class Session:
    def __init__(self,graph,rules,setup,*,profile=PROFILE,budget=LIMIT):
        require(profile==PROFILE and type(setup) is Setup,"PROFILE")
        require(type(budget) is int and 0<budget<=LIMIT,"BUDGET")
        require(type(setup.gt) is int and 1<=setup.gt<=111 and board.token(setup.name)
                and type(setup.seed) is int and 0<=setup.seed<2**63,"SETUP")
        require(all(type(v) is tuple for v in (setup.units,setup.tiles,setup.links)),"SETUP_TYPE")
        self._board = board.Board(setup.tiles,setup.links)
        require(setup.leader_hex=="" or setup.leader_hex in self._board.tiles,"LEADER_HEX")
        self._graph = graph
        self._rules = deepcopy(rules)
        self._setup = setup
        self._lock = RLock()
        self._budget = budget
        self._seen = set()
        start = board.ready(self._board,board.Segment(setup.units),rules)
        require(all(not (u.account.spent or u.voluntary or u.breakdown) and u.repeat
                    for u in start.units),"CARRY_IN")
        self._state = State(phase.Cursor(setup.gt),start)
        self._tip = digest([PROFILE,graph.hash,digest(rules),plain(asdict(setup)),self._state.digest()])

    @property
    def state(self):
        with self._lock:
            return self._state

    @property
    def version(self):
        return self.state.cursor.version

    @property
    def tip(self):
        with self._lock:
            return self._tip

    def _window(self,s):
        c = s.cursor
        if c.node=="I":
            return "ENGINE",("ROLL",)
        if c.node=="III.G.1":
            return c.active,("MOVE","DONE")
        if c.node=="III.G.2" and s.segment.obligations:
            return "BLOCKED",()
        if c.node=="III.J":
            return "CW",("ACK","RAIL") if len(s.segment.trains)<self._rules["rail_directions"] else ("ACK",)
        if c.node=="REPEAT" and not any(u.side==c.active and u.repeat for u in s.segment.units):
            return c.active,("END",)
        actors,options = self._graph.options(c)
        if not actors:
            return "LIMIT",()
        if c.node in ONLY and actors!=("ENGINE",):
            return ("JOINT" if len(actors)>1 else actors[0]),(ONLY[c.node],)
        return ("JOINT" if len(actors)>1 else actors[0]),tuple(options)

    def window(self):
        return self._window(self.state)

    def legal_steps(self,actor):
        """Validated single steps. Multi-step reactions and declarations are not enumerated."""
        s = self.state
        owner,options = self._window(s)
        require(owner==actor and owner in board.SIDES,"ACTOR")
        choices = []
        if "MOVE" not in options and "REACT" not in options:
            return ()
        for u in s.segment.units:
            if u.side!=actor:
                continue
            for dest in self._board.tiles:
                if not self._board.adjacent(u.at,dest):
                    continue
                link = self._board.links.get((u.at,dest))
                for way in dict.fromkeys(("",link.way if link else "")):
                    try:
                        if "MOVE" in options:
                            board.move(self._board,s.segment,actor,u.key,dest,self._rules,way=way)
                        else:
                            board.react(self._board,s.segment,actor,u.key,((dest,way),),self._rules)
                    except ValueError:
                        continue
                    choices.append((u.key,dest,way))
        return tuple(choices)

    def submit(self,command_id,version,actor,action,args=None):
        with self._lock:
            require(board.token(command_id) and command_id not in self._seen,"COMMAND_ID")
            require(type(version) is int and version==self.version,"STALE")
            owner,options = self._window(self._state)
            require(type(actor) is str and actor==owner and owner not in ("ENGINE","BLOCKED","LIMIT"),"ACTOR")
            require(type(action) is str and action in options,"ACTION")
            args = {} if args is None else args
            require(type(args) is dict and all(type(k) is str for k in args),"ARGUMENTS")
            safe = self._arguments(action,args)
            new,event = self._step(self._state,self._tip,command_id,actor,action,safe)
            self._seen.add(command_id)
            self._state,self._tip = new,event["hash"]
            return event

    @staticmethod
    def _arguments(action,args):
        if action=="RAIL":
            require(args.keys()=={"units","path"} and all(type(v) is list and 0<len(v)<=128
                    and all(board.token(x) for x in v) for v in args.values()),"RAIL_FIELDS")
            return {k:v[:] for k,v in args.items()}
        if action=="MOVE":
            require({"unit","to"}<=args.keys()<={"unit","to","way","assault"} and
                    all(type(v) is str and len(v)<=40 for v in args.values()),"MOVE_FIELDS")
            return args.copy()
        if action=="REACT":
            require(args.keys()=={"unit","path"} and board.token(args["unit"]) and
                    type(args["path"]) is list and 0<len(args["path"])<=128,"REACTION_FIELDS")
            require(all(type(pair) is list and len(pair)==2 and
                        all(type(v) is str and len(v)<=40 for v in pair) for pair in args["path"]),"PATH")
            return dict(unit=args["unit"],path=[pair[:] for pair in args["path"]])
        require(not args,"NO_ARGUMENTS")
        return {}

    def auto_advance(self):
        """Stage an entire chain atomically, including all rerolls."""
        with self._lock:
            s,tip = self._state,self._tip
            events = []
            while True:
                owner,options = self._window(s)
                if owner!="ENGINE":
                    break
                s,event = self._step(s,tip,f"@{s.cursor.version}",owner,options[0],{})
                tip = event["hash"]
                events.append(event)
                if event["node"]=="VI":
                    # One turn per replay pack. The next call starts the next GT.
                    break
            self._state,self._tip = s,tip
            return events

    def _step(self,s,tip,cmd,actor,action,args):
        c,seg,index = s.cursor,s.segment,s.index
        require(c.version<self._budget,"BUDGET")
        rules = self._rules
        choice,rng,charges = action,None,[]
        detachment = None
        if action=="ROLL":
            preset = rules["initiative_default"] if c.gt<=rules["through"] else ""
            german = any(u.side=="AX" and u.combat and u.german for u in seg.units)
            flags = dict(leader=bool(self._setup.leader_hex),german=german,preset=preset)
            winner,index,rng = initiative.roll(self._setup.seed,index,c.gt,rules,**flags)
            initiative.check_roll(rng,self._setup.seed,s.index,c.gt,rules,**flags)
            require(type(index) is int and (winner,index)==(rng["winner"],rng["end"]),"RNG_RESULT")
            choice = ("PRESET_" if preset else "")+winner
        elif action=="RAIL":
            seg = board.rail(self._board,seg,tuple(args["units"]),tuple(args["path"]),rules)
            choice = ""
        elif action=="MOVE":
            key,way = args["unit"],args.get("way","")
            old = seg.unit(key)
            seg = board.move(self._board,seg,actor,key,args["to"],rules,way=way,assault=args.get("assault",""))
            charges.append(board.charge(old,seg.unit(key),way))
            choice = "CONTACT" if seg.pending else ""
        elif action=="DONE":
            seg = board.finish(self._board,seg,actor,rules)
        elif c.node=="REACT":
            if action=="PASS":
                seg = replace(seg,pending=())
            else:
                child = seg.unit(args["unit"])
                if child.attached:
                    detachment = dict(unit=child.key,parent=child.parent,cp=str(rules["detach"]))
                seg = board.react(self._board,seg,actor,args["unit"],tuple(map(tuple,args["path"])),
                                  rules,charges=charges)
                if seg.pending:
                    choice = ""
        closed = False
        if choice:
            _,options = self._graph.options(c)
            require(choice in options,"GRAPH_CHOICE")
            edge = options[choice]
            nxt = replace(phase.EFFECTS[edge.effect](c),node=edge.target,version=c.version+1)
            if edge.effect=="STAGE":
                seg = board.begin_stage(self._board,seg)
            if edge.effect=="SWAP":
                seg = replace(seg,advance=())
            if edge.effect=="CLOSE":
                seg = board.end_stage(seg,rules)
                closed = True
        else:
            require(action in ("MOVE","REACT","RAIL"),"SUBSTEP")
            nxt = replace(c,version=c.version+1)
        require(bool(seg.pending)==(nxt.node=="REACT"),"REACTION_WINDOW")
        after = State(nxt,seg,index)
        self._window(after)
        event = dict(sample=self._setup.name,command_id=cmd,version=c.version,actor=actor,
                     action=action,args=args,choice=choice,gt=c.gt,os=c.os,cycle=c.cycle,
                     holder=c.holder,first=c.first,active=c.active,node=c.node,target=nxt.node,
                     before=s.digest(),after=after.digest(),previous=tip,closed=closed,
                     before_units=balances(s.segment),after_units=balances(seg),costs=charges,
                     lost=list(seg.surrendered[len(s.segment.surrendered):]),rng=rng,
                     obligations=list(seg.obligations),pending=list(seg.pending),detachment=detachment)
        event["hash"] = digest(event)
        return after,event


def replay(graph,rules,setup,rows):
    require(type(rows) is list and rows and len(rows)<=LIMIT and
            all(type(r) is dict and {"command_id","version","actor","action","args","node"}<=r.keys()
                for r in rows) and rows[-1]["node"]=="VI","INCOMPLETE")
    s = Session(graph,rules,setup)
    pos = 0
    while pos<len(rows):
        events = s.auto_advance()
        if not events:
            row = rows[pos]
            events = [s.submit(row["command_id"],row["version"],row["actor"],row["action"],row["args"])]
        require(digest(events)==digest(rows[pos:pos+len(events)]),"REPLAY")
        pos += len(events)
        require(pos==len(rows) or events[-1]["node"]!="VI","EXTRA_TURN")
    return s.tip
