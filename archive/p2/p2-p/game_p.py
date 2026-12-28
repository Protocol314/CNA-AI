"""Resolve each locked target against the post-surrender board, in declaration order."""
from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace

import battle_o
import board
from custody import check,digest
import game_m
import game_n
import game_o
import points
from source_p import PARENT,PROFILE
from window_k import _same


def vacancy(segment,units,info,battle,rules,policy):
    if battle["surrender"]!=["AX"]:
        return segment,None
    at = info["target"]
    check(not any(u.at==at for u in segment.units),"PARTIAL_VACANCY")
    credits,updated = {},[]
    for u in segment.units:
        if u.key in info["attackers"]:
            paid = u.account
            after = points.recover(paid,rules,vacated=True) if policy=="GAIN" else paid
            credits[u.key] = [paid.cohesion,after.cohesion]
            units[u.key]["cohesion"] = after.cohesion
            u = replace(u,account=after)
        updated.append(u)
    check(sorted(credits)==sorted(info["attackers"]) and credits,"VACANCY_ACTOR")
    receipt = dict(at=at,points=battle["captured"]["AX"],counted=sorted(credits),credits=credits)
    return replace(segment,units=tuple(updated)),receipt


class Session(game_n.Session):
    """Only the host selects a frozen development profile before any seat command."""
    def __init__(self,p,ident,name,depth,weak,rp="GAIN",mode="LOW"):
        check(type(weak) is list and all(type(h) is str and h in ("w","s") for h in weak)
              and weak==sorted(set(weak)) and type(rp) is str and rp in ("GAIN","HOLD")
              and type(mode) is str and mode in ("LOW","HIGH"),"HANDOFF_PROFILE")
        super().__init__(SimpleNamespace(**(vars(p)|dict(mode=mode))),ident,name,depth)
        self._units = deepcopy(self._units)
        for u in self._units.values():
            if u["side"]=="AX" and u["at"] in weak:
                u["cohesion"] = -17
        self._seg = game_m.restore(self._grid,self._units,p.dp.movement)
        self._opening = self._units,self._removed
        self._base.update(profile=PROFILE,parent=PARENT,rp=rp,mode=mode,weak=weak.copy())
        self._tip = digest(self._base)

    def _offers(self,actor):
        if self._stage=="REPEAT":
            # N vetoed every repeat after AX surrender. Once posted we need
            # only the normal end conditions, plus the local round bound.
            options = game_m.Session._offers(self,actor)
            if len(self._rounds)>=3 or len({u.side for u in self._seg.units})<2:
                return [(a,v) for a,v in options if a=="END"]
            return options
        return super()._offers(actor)

    def _moves(self):
        if self._rounds and any(c["vacancy"] for c in self._rounds[-1]["combats"]):
            return [[]]
        return super()._moves()

    _resolve = game_o.Session._resolve

    def _process(self,e):
        if e["action"]!="CLAIM":
            return super()._process(e)
        self._locks = self._locks|{e["actor"]:e["args"]}
        if len(self._locks)<2:
            return
        old = self._seg
        seg,units,dead = battle_o.post(self._p,self._grid,old,self._units,self._removed,
                                       self._info,self._battle,self._locks)
        seg,notice = vacancy(seg,units,self._info,self._battle,self._p.dp.movement,self._base["rp"])
        remaining = tuple(k for k in old.obligations if k not in self._info["defenders"])
        self._seg = replace(seg,obligations=remaining)
        self._units,self._removed = units,dead
        detail = dict(info=self._info,battle=self._battle,claims=self._locks,
                      vacancy=notice,units=units,removed=dead)
        self._combats = self._combats+[detail]
        if len(self._combats)<len(self._targets):
            self._resolve()
        else:
            self._settled()


def stand(targets,allocation=0):
    return ("","",targets,allocation)


CASES = {
    "first":("links",1,["w"],"GAIN","LOW",[stand("ws")]),
    "withheld":("links",1,["w"],"HOLD","LOW",[stand("ws")]),
    "south":("links",1,["s"],"GAIN","LOW",[stand("sw")]),
    "last":("links",1,["w"],"GAIN","LOW",[stand("sw")]),
    "double":("links",1,["s","w"],"GAIN","LOW",[stand("ws")]),
    "again":("links",1,["w"],"GAIN","LOW",[stand("ws"),stand("s")]),
    "split":("links",2,["w"],"GAIN","HIGH",[stand("ws",3)]),
    "several":("capture",1,["s","w"],"GAIN","LOW",[stand("ws")]),
    "separate":("links",1,["w"],"GAIN","LOW",[stand("ws",107)]),
    "merge":("links",1,["s","w"],"GAIN","LOW",[("c","n1 u","ws",0)]),
    "triple":("penalty",1,["s","w"],"GAIN","LOW",[("c","n1 u","ws",0)]),
    "reverse":("links",1,["s","w"],"GAIN","LOW",[stand("sw")]),
    "duty":("duty",1,["s"],"GAIN","LOW",[stand("sw"),stand("w")]),
    "quiet":("links",1,["w"],"GAIN","LOW",[stand("ws"),stand("")]),
    "third":("links",1,["w"],"GAIN","LOW",[stand("ws"),stand("s"),stand("s")]),
    "sensitive":("links",2,["w"],"GAIN","LOW",[stand("ws",2)]),
    "control":("links",2,["w"],"HOLD","LOW",[stand("ws",2)]),
    "normal":("links",1,[],"GAIN","LOW",[stand("ws")]),
}


def sample(p,key):
    check(type(key) is str and key in CASES,"SAMPLE")
    return Session(p,key,*CASES[key][:-1])


def run(p,key,**options):
    return game_m.play(sample(p,key),CASES[key][-1],**options)


def replay(p,row):
    try:
        host = Session(p,*(row[k] for k in ("id","name","depth","weak","rp","mode")))
        for e in row["commands"]:
            host.submit(e["id"],e["version"],e["actor"],e["action"],e["args"])
        check(_same(row,host.result()),"HANDOFF_REPLAY")
        return row["hash"]
    except (AttributeError,TypeError,IndexError,KeyError,RecursionError) as exc:
        raise ValueError("HANDOFF_SCHEMA") from exc
