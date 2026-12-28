"""P2-N continuations. Replay authentic submitted inputs at the same fork and RNG index."""
from dataclasses import replace
import assign_n
import battle_n
import board
from custody import check,digest
import game_m
from game_m import _sync
import move_m
from source_n import PROFILE
from stage_k import cursor
import window_k


class Session(game_m.Session):
    def __init__(self,p,ident,name,depth):
        super().__init__(p,ident,name,depth)
        self._base["profile"] = PROFILE
        self._tip = digest([PROFILE,ident,name,depth,self._base["source"]])
        self._opening = self._units,self._removed

    def _moves(self):
        # Bounded local manoeuvres. Actual stop, cost and geometry use the live board.
        result = [[]]
        for k in move_m.may_move(self._grid,self._seg,self._p.dp.movement):
            origin = self._units[k]["at"]
            for first in sorted(self._grid.tiles):
                if not self._grid.adjacent(origin,first):
                    continue
                paths = [[first]]+[[first,end] for end in sorted(self._grid.tiles)
                                    if end!=origin and self._grid.adjacent(first,end)]
                for path in paths:
                    order = [[k,path]]
                    try:
                        seg,_ = self._travel(order)
                        report = move_m.assess(self._grid,seg,self._p.dp.movement)
                        if assign_n.declarations(_sync(self._units,seg),report):
                            result.append(order)
                    except ValueError as exc:
                        if str(exc) not in ("ENEMY_OCCUPIED","ZOC_TO_ZOC","NOT_MOBILE",
                                             "STACK_CAPACITY","COMPANY_CAPACITY","UNRESOLVED_COLLAPSE"):
                            raise
        return result

    def _offers(self,actor):
        check(type(actor) is str and actor in board.SIDES,"ACTOR")
        if self._final or actor in self._locks:
            return []
        if self._stage in ("REPEAT","MOVE","DECLARE") and actor!="CW":
            return []
        if self._stage=="DECLARE":
            return [("DECLARE",plan) for plan in assign_n.declarations(self._units,self._report)]
        if self._stage=="ASSIGN":
            menu = assign_n.assignments(self._units,self._report,self._targets)
            return [("ASSIGN",plan) for plan in menu[actor]]
        if self._stage=="REPEAT" and (len({u.side for u in self._seg.units})<2 or
                any(c["battle"]["surrender"]==["AX"] for r in self._rounds for c in r["combats"])):
            # A defending vacancy needs a separate §6.24/§28.12 ruling.
            return [("END",[])]
        return super()._offers(actor)

    def _resolve(self):
        self._info = assign_n.info(self._units,self._targets,self._assignment,len(self._combats),
                                   removed=self._removed)
        self._battle,self._menu = battle_n.roll(self._p,self._seed,self._index,self._seg,
                                               self._units,self._info)
        self._index = self._battle["index_end"]
        self._window("CLAIM",cursor(self._edges[10]["after"]))

    def _process(self,e):
        if e["action"]!="CLAIM":
            super()._process(e)
            if self._final:
                self._final.pop("hash")
                self._final["prisoners"] = battle_n.prisoners(
                    *self._opening,self._rounds,self._units,self._removed)
                self._tip = self._final["hash"] = digest(self._final)
            return
        self._locks = self._locks|{e["actor"]:e["args"]}
        if len(self._locks)<2:
            return
        old = self._seg
        self._seg,self._units,self._removed = battle_n.post(
            self._p,self._grid,old,self._units,self._removed,self._info,self._battle,self._locks)
        remaining = tuple(k for k in old.obligations if k not in self._info["defenders"])
        self._seg = replace(self._seg,obligations=remaining)
        detail = dict(info=self._info,battle=self._battle,claims=self._locks,
                      units=self._units,removed=self._removed)
        self._combats = self._combats+[detail]
        if len(self._combats)<len(self._targets):
            check(self._battle["surrender"]!=["AX"],"UNRESOLVED_VACANCY_RP")
            self._resolve()
        else:
            self._settled()


RETRIES = ("price","surrender")+tuple("held"+str(i+1) for i in range(8))
SCRIPTS = {
    "share":("stand",1,[("","","ws",0)]),
    "converge":("links",2,[("c","n1 u","ws",3)]),
    "together":("penalty",1,[("b","n1 u","sw",0)]),
    "credit":("capture",3,[game_m.W]*3),
}
CASES = (*RETRIES,*SCRIPTS)


def interrupt(p,key):
    if key in ("price","surrender"):
        stop = next(s for s in p.parent["stops"] if s["id"]==key)
        sample = next(e for e in p.parent["episodes"] if e["id"]==stop["parent"])
        check(sample["hash"]==stop["source"],"PARENT_HASH")
        return stop,sample["commands"][:-3]+stop["commands"],"CW"
    ix = RETRIES.index(key)-2
    old = p.halted[ix]
    return old,old["commands"],old["actor"]


def session(p,name):
    check(type(name) is str and name in CASES,"SCRIPT_NAME")
    if name in SCRIPTS:
        return Session(p,name,*SCRIPTS[name][:2])
    old,_,_ = interrupt(p,name)
    if name in ("price","surrender"):
        old = next(e for e in p.parent["episodes"] if e["id"]==old["parent"])
    return Session(p,name,old["name"],old["depth"])


def _retry(p,key):
    s = session(p,key)
    old,commands,actor = interrupt(p,key)
    # New receipts use the N profile, never import any mutable M snapshots.
    for e in commands:
        check((e["graph_version"],e["node"])==(s._cursor.version,s._cursor.node),"STOP_WINDOW")
        s.submit(e["id"],e["version"],e["actor"],e["action"],e["args"])
    check(s._index==old["index"],"STOP_STREAM")
    s.submit("n"+str(s.version),s.version,actor,**old["rejected"])
    owners = ("AX","CW")
    for _ in range(2):
        if s._stage!="CLAIM":
            break
        for side in owners:
            s.submit("n"+str(s.version),s.version,side,**s.candidates(side)[0])
    check(s._stage=="REPEAT","STOP_UNSETTLED")
    return game_m.play(s,[])


def run(p,name,*,reverse=False):
    if name in RETRIES:
        row = _retry(p,name)
        if not reverse:
            return row
        host = session(p,name)
        events = iter(row["commands"])
        for event in events:
            group = (next(events),event) if event["action"] in ("ASSIGN","CLAIM","ORGANIZE") else (event,)
            for e in group:
                host.submit("r"+str(host.version),host.version,e["actor"],e["action"],e["args"])
        return host.result()
    return game_m.play(session(p,name),SCRIPTS[name][2],reverse=reverse)


def replay(p,row):
    try:
        host = Session(p,row["id"],row["name"],row["depth"])
        for e in row["commands"]:
            host.submit(e["id"],e["version"],e["actor"],e["action"],e["args"])
        result = host.result()
        check(window_k._same(row,result),"REPLAY")
        return result["hash"]
    except (KeyError,IndexError,TypeError,AttributeError,RecursionError) as exc:
        raise ValueError("SCHEMA") from exc
