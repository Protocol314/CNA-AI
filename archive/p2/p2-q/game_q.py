"""Resume a sealed P2-P combat with one ordinary paid movement window per repeat."""
from dataclasses import replace

import assign_n
import board
from custody import check,digest
import game_m
import game_p
import move_m
import points
import pursuit
import renew
from source_q import PARENT,PROFILE
from stage_k import cursor
from window_k import _same


class Session(game_p.Session):
    def __init__(self,p,ident,origin):
        check(type(origin) is str,"ORIGIN")
        src, = [e for e in p.parent["episodes"] if e["id"]==origin]
        super().__init__(p,ident,*(src[k] for k in ("name","depth","weak","rp","mode")))
        check(src["hash"]==digest({k:v for k,v in src.items() if k!="hash"})
              and src["source"]==self._base["source"],"ORIGIN_HASH")
        self._base.update(profile=PROFILE,parent=PARENT,origin=origin,receipt=src["hash"])
        self._tip = digest(self._base)
        for e in src["commands"][:9]:
            self.submit(e["id"],e["version"],e["actor"],e["action"],e["args"])
        check(len(self._rounds)==1 and self._stage=="REPEAT"
              and _same({k:v for k,v in self._rounds[0].items() if k!="advance"},
                        src["rounds"][0]),"ORIGIN_ROUND")

    def _eligible(self):
        return sorted(u.key for u in self._seg.units if u.side=="CW" and u.repeat and u.account.cpa)

    def _offers(self,actor):
        if self._stage!="REPEAT":
            return super()._offers(actor)
        options = game_m.Session._offers(self,actor)
        sides = {u.side for u in self._seg.units}
        if (len(self._rounds)>=3 or "CW" not in sides
                or "AX" not in sides and not (self._seg.advance and self._eligible())):
            return [(k,v) for k,v in options if k=="END"]
        return options

    def _travel(self,orders):
        grid,seg,rules = self._grid,self._seg,self._p.dp.movement
        eligible = self._eligible()
        contacts = renew.contacts(grid,seg,"CW",rules,self._participants)
        steps,used = [],[]
        for key,path in orders:
            check(key in eligible,"NOT_MOBILE")
            for target in path:
                old = seg.unit(key)
                if (board.zone(grid,seg,"CW",old.at,rules)
                        and board.zone(grid,seg,"CW",target,rules,friendly_cover=True)):
                    used.append([key,old.at,target])
                seg,cost = pursuit.move(grid,seg,"CW",key,target,rules,contact=contacts)
                after = seg.unit(key).account
                check(not (seg.pending or seg.surrendered),"UNRESOLVED_MOVEMENT_EVENT")
                check(not points.incapacitated(after,rules),"UNRESOLVED_COLLAPSE")
                steps.append(dict(key=key,origin=old.at,target=target,cost=cost["cp"],
                                  spent=str(after.spent),cohesion=after.cohesion,broken=sorted(old.engaged)))
        done = pursuit.finish(grid,seg,"CW",rules)
        # M's report verifies current geometry. It must not restore a forfeited repeat flag.
        enemy = {u.key:u for u in done.units if u.side=="AX"}
        view = replace(done,units=tuple(replace(u,repeat=move_m._near(grid,u,enemy,rules))
                                        if u.side=="CW" else u for u in done.units))
        report = move_m.assess(grid,view,rules)
        return done,steps,report,dict(available=list(self._seg.advance),eligible=eligible,used=used)

    def _moves(self):
        result = [[]]
        for key in self._eligible():
            origin = self._seg.unit(key).at
            for first in sorted(self._grid.tiles):
                if not self._grid.adjacent(origin,first):
                    continue
                paths = [[first]]+[[first,h] for h in sorted(self._grid.tiles)
                                    if h!=origin and self._grid.adjacent(first,h)]
                for path in paths:
                    order = [[key,path]]
                    try:
                        seg,_,report,_ = self._travel(order)
                        if assign_n.declarations(game_m._sync(self._units,seg),report):
                            result.append(order)
                    except ValueError as exc:
                        if str(exc) not in ("ENEMY_OCCUPIED","ZOC_TO_ZOC","NOT_MOBILE",
                                             "STACK_CAPACITY","COMPANY_CAPACITY",
                                             "INCAPACITATED","UNRESOLVED_COLLAPSE"):
                            raise
        return result

    def _process(self,e):
        if e["action"]=="MOVE":
            self._orders = e["args"]
            self._seg,self._steps,self._report,self._advance = self._travel(self._orders)
            self._prior = self._seg
            self._info = self._report
            self._units = game_m._sync(self._units,self._seg)
            self._window("DECLARE",cursor(self._edges[3]["after"]))
        else:
            if e["action"]=="END":
                self._seg = replace(self._seg,advance=())
            super()._process(e)

    def _settled(self):
        super()._settled()
        self._seg = pursuit.prepare(self._grid,self._prior,self._seg,"CW",self._p.dp.movement)
        opened = list(self._seg.advance)
        check(opened==sorted(c["vacancy"]["at"] for c in self._combats if c["vacancy"]),
              "VACANCY_SOURCE")
        self._rounds[-1]["advance"] = self._advance|dict(opened=opened)


CASES = {
    "breach":("duty",[("b","s","w",0)]),
    "wait":("duty",[game_m.W,game_m.W]),
    "flank":("duty",[("b","n1 u","w",0)]),
    "after":("duty",[("b","s","w",0),game_m.W]),
    "idle":("duty",[]),
    "ordinary":("first",[("b","w","s",0)]),
    "decline":("withheld",[("c","w","",0)]),
    "reverse":("south",[("c","s","w",0)]),
    "road":("merge",[("c","w s","",0)]),
    "second":("several",[("c","w","",0)]),
    "cross":("triple",[("b","s w","",0)]),
    "unchanged":("normal",[("c","u","ws",0)]),
    "over":("split",[("b","w","s",0)]),
    "deep":("sensitive",[("c","w","s",0),("","", "s",0)]),
    "hold":("control",[("c","w","s",0)]),
    "quiet":("again",[("c","n1 n2","",0)]),
    "last":("double",[("b","s","",0)]),
}


def run(p,key,**kwargs):
    origin,script = CASES[key]
    return game_m.play(Session(p,key,origin),script,**kwargs)


def replay(p,row):
    try:
        host = Session(p,row["id"],row["origin"])
        for e in row["commands"][host.version-host._initial:]:
            host.submit(e["id"],e["version"],e["actor"],e["action"],e["args"])
        check(_same(row,host.result()),"PURSUIT_REPLAY")
        return row["hash"]
    except (AttributeError,TypeError,IndexError,KeyError,RecursionError) as exc:
        raise ValueError("PURSUIT_SCHEMA") from exc
