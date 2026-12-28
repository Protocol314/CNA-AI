"""Isolated pre-repeat surrender or immediate transfer from an N capture.

No escort, stores, prior camp occupancy or later movement is simulated.
The captor alone chooses the free path. Acceptance itself is mandatory.
"""
from copy import deepcopy

from custody import check,digest
import prison_n
from source_n import PROFILE

EXAMPLES = {
    "offer_cw":("links",1,"CW","x","p",["w"]),
    "offer_ax":("links",3,"AX","w","b",["x","e1","e2"]),
    "offer_wait":("duty",3,"CW","x","a",[]),
}
CAPTURES = {"forced":("held6",["w"]),"ordinary":("together",["w"])}


def _entry(key,source,commands,state,lot):
    row = dict(id=key,profile=PROFILE,source=source,commands=commands,transfer=state,
               placement=lot,status="GUARD_PENDING")
    return row|dict(hash=digest(row))


def offer(p,key,name,depth,owner,at,recipient,captor,path):
    check(type(depth) is int and 1<=depth<=3 and type(name) is str and name in p.sources,"FORK")
    episode = p.sources[name][0]
    prior = episode["rounds"][depth-1]
    edge = prior["edges"][9]["after"]
    check(edge["node"]=="REPEAT" and edge["cycle"]==depth,"VOLUNTARY_WINDOW")
    rules = p.dp.movement
    posted = prison_n.voluntary(prior["units"],prior["removed"],rules,owner,at,recipient)
    check(posted["lots"][0]["captor"]==captor,"CUSTODY_ACTOR")
    placement = prison_n.relocate(posted["units"],rules,posted["lots"],path)
    commands = [dict(actor=owner,action="SURRENDER",args=[at,recipient]),
                dict(actor=captor,action="PLACE",args=deepcopy(path))]
    source = dict(name=name,depth=depth,version=edge["version"],parent=episode["hash"])
    return _entry(key,source,commands,posted,placement)


def examples(p,episodes):
    rows = [offer(p,key,name,depth,owner,at,k,"AX" if owner=="CW" else "CW",path)
            for key,(name,depth,owner,at,k,path) in EXAMPLES.items()]
    for key,(name,path) in CAPTURES.items():
        r = next(e for e in episodes if e["id"]==name)
        first = r["rounds"][0]["combats"][0]
        lots = [z for z in r["prisoners"]["lots"] if z["round"]==1 and
                z["target"]==first["info"]["target"]]
        placement = prison_n.relocate(first["units"],p.dp.movement,lots,path)
        cmds = [dict(actor=lots[0]["captor"],action="PLACE",args=path.copy())]
        rows.append(_entry(key,dict(name=name,parent=r["hash"]),cmds,dict(lots=lots),placement))
    return rows
