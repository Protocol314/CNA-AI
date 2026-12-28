"""Authenticate P2-D and derive a bounded, separate combat-result profile."""
from contextlib import redirect_stdout
from dataclasses import asdict, dataclass
from fractions import Fraction
from io import StringIO
import json
import runpy
import sys

import allocation
import board
import bridge
import custody
from custody import check,digest,pinned
import engine
import evidence
import phase
import points
import readings_e
import scenarios

PARENT = "a1d67809363b11dc9db4c239d1522d704211ed2a81126fd36dcf4b416f82ded6"
PROOF = custody.ROOT/"harness/p2/d-2026-12-16/verify.py"
VHASH = "3c478ed23c7ae89755f435a0c06af53de2b193346d900218054d7f64725bdfef"
PROFILE = "DEV-LAND-RESULT"
HANDOFF = ("contact","split","pledge","thin","half","reply","withheld","partial")
# Published fixture ids are separate from previous handoffs. Seed, two
# artificial pools and a flag for the bilateral protected-counter exercise.
SYNTHETIC = {"protected":(0,10,10,True),"engaged":(5,12,12,False),
             "prisoners":(32,12,12,False),"disrupted":(16,6,12,False),
             "missing":(7,12,6,False),"overrun":(0,110,11,False)}
NODE = "III.G.3."


@dataclass(frozen=True,slots=True)
class Start:
    raw: dict
    grid: board.Board
    before: board.Segment
    segment: board.Segment
    traits: tuple


@dataclass(frozen=True,slots=True)
class Pack:
    graph: phase.Graph
    movement: dict
    rates: dict
    anti: dict
    close: dict
    second: dict
    starts: dict
    archive: dict
    comparisons: dict


def segment(data):
    units = []
    for v in data["units"]:
        acct = v["account"]
        account = points.Account(**(acct|dict(spent=Fraction(acct["spent"]))))
        units.append(board.Unit(**(v|dict(account=account,engaged=tuple(v["engaged"]),
                          voluntary=Fraction(v["voluntary"]),breakdown=Fraction(v["breakdown"])))))
    out = board.Segment(**{k:tuple(tuple(x) if isinstance(x,list) else x for x in v)
                         if type(v) is list else v for k,v in data.items() if k!="units"},
                        units=tuple(units))
    check(digest(engine.plain(asdict(out)))==digest(data),"SEGMENT_RECOVERY")
    return out


def _start(name,seed,grid,early,seg,traits,cursor,assignments,maximum,protect,profile,*,prior=None):
    parent,ref = prior if prior else ({},{})
    units = {}
    for t in traits:
        u = seg.unit(t.key)
        units[t.key] = dict(side=u.side,at=u.at,size=u.size,stack=u.stack,
            maximum=maximum.get(t.key,t.toe),toe=t.toe,protection=protect.get(t.key,0),
            anti=t.anti,assault=t.assault,defense=t.defense,spent=str(u.account.spent),
            cpa=u.account.cpa,cohesion=u.account.cohesion,engaged=list(u.engaged),
            lost=0,captured=0,armor=0)
    check(all(0<x["toe"]<=x["maximum"] for x in units.values()),"CURRENT_STRENGTH")
    initial = dict(cursor=cursor,units=units,assignments=sorted(assignments),
                   obligations=list(seg.obligations),pinned=parent.get("pinned",[]),
                   phase="ANTI" if cursor["node"]==NODE+"e" else "CLOSE",
                   anti_dice=[],anti_losses=[],markers=[],damage={},pending={},index=0,
                   differential=None,result=None,capture_dice={},quotes={},steps=0,
                   settled=False,hold="")
    graph,movement,rates = profile
    raw = dict(id=name,profile=PROFILE,anchor=PARENT,graph_hash=graph.hash,
               parent=ref.get("id",""),parent_tip=ref.get("tip",""),
               parent_state=ref.get("last_state",""),seed=seed,target="h2",
               stance=parent.get("stance",[]),barrage=parent.get("barrage",[]),
               spent=parent.get("spent",[]),base_morale={"AX":0,"CW":0},
               movement=movement,costs={k:v for k,v in rates.items() if type(v) is int},
               initial=initial,readings=readings_e.PINS.copy())
    return Start(raw,grid,early,seg,traits)


def recover(setup,sample,event,profile):
    state = event["state"]
    check(sample["id"] in HANDOFF and state["hold"]==sample["stop"] and
          event["hash"]==sample["tip"] and digest(state)==sample["last_state"] and
          state["cursor"]["version"]==sample["version"] and not state["settled"] and
          state["probes"]==[["h2","ASSAULT"]] and not state["waiting"] and
          state["cursor"]["active"]=="AX" and state["cursor"]["node"] in (NODE+"e",NODE+"f"),
          "NOT_BATTLE")
    original = scenarios.data(setup["parent"]).setup
    grid = board.Board(original.tiles,original.links)
    cards = tuple(allocation.Trait(**row) for row in setup["traits"])
    return _start(sample["id"],setup["seed"],grid,segment(setup["initial"]["segment"]),
                  segment(state["segment"]),cards,state["cursor"],state["assignments"],
                  {u.key:u.defense for u in original.units if u.key=="a"},{},profile,
                  prior=(state,sample))


def synthetic(name,profile):
    seed,x,y,protected = SYNTHETIC[name]
    grid = board.Board(tuple(board.Tile(f"h{i}",i,0) for i in range(7)),())
    seg = board.Segment((board.Unit("a","AX","h1",points.Account(20),defense=x),
                         board.Unit("b","CW","h2",points.Account(20),defense=y)),obligations=("b",))
    traits = tuple(allocation.Trait(k,n,anti=8 if protected else 1) for k,n in (("a",x),("b",y)))
    roles = [[t.key,"h2","CLOSE",5 if protected else t.toe] for t in traits]
    if protected:
        roles.extend([[k,"h2","ANTI",5] for k in ("a","b")])
    for side in board.SIDES:
        chosen = tuple(tuple(r) for r in roles if seg.unit(r[0]).side==side)
        allocation.assign(grid,seg,traits,side,"AX",(),chosen)
        if side=="AX":
            check(allocation.probe(traits,chosen)==(("h2","ASSAULT"),),"SYNTHETIC_PROBE")
    cursor = phase.Cursor(1,node=NODE+("e" if protected else "f"),os=1,holder="AX",
                          first="AX",active="AX",cycle=1,organized=7)
    return _start(name,seed,grid,seg,seg,traits,engine.plain(asdict(cursor)),roles,{},
                  {"a":3,"b":3} if protected else {},profile)


def parent():
    pinned(PROOF,VHASH)
    prev = sys.path.copy()
    try:
        with redirect_stdout(StringIO()):
            v = runpy.run_path(str(PROOF))
            check(v["ANCHOR"]==PARENT,"D_ANCHOR")
            doc,meta = v["assemble"]()
            v["verify_traces"](doc)
            v["reports"](doc,meta)
            archive,movement = evidence.source()
    finally:
        sys.path[:] = prev
    return doc,archive,movement


def load():
    doc,archive,movement = parent()
    readings_e.check_links(archive)
    a,c,b = readings_e.read()
    counts = readings_e.compare(a,c,b)
    check(readings_e.check_shifts(a,b)==counts["anti_pairs"],"PAIR_COUNT")
    graph = phase.Graph(archive["nodes"],archive["edges"])
    rates = bridge.readings()[0]
    profile = graph,movement,rates
    check(doc["summary"]["graph_hash"]==graph.hash and doc["holds"]==archive["holds"]
          and len(doc["issues"])==12,"PARENT_SCOPE")
    starts = {}
    i = 0
    for setup,s in zip(doc["setups"],doc["samples"],strict=True):
        i += s["events"]
        if s["stop"].endswith("_HANDOFF"):
            starts[s["id"]] = recover(setup,s,doc["events"][i-1],profile)
    check(set(starts)==set(HANDOFF) and i==len(doc["events"]),"POPULATION")
    for name in SYNTHETIC:
        starts[name] = synthetic(name,profile)
    return Pack(*profile,a,c,b,starts,archive,counts)
