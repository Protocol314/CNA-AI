"""Recover the C-D-E cohort with authenticated command replay, once per distinct prefix."""
from contextlib import redirect_stdout
from dataclasses import asdict, dataclass, replace
from fractions import Fraction
from io import StringIO
import json
from itertools import product
import runpy
import sys

import board
import bridge
import combat
import crossing
import custody
from custody import check,digest,pinned
import engine
import evidence
import gateway
import inputs
import outcome
import phase
import pursuit
import readings_e
import renew
import scenarios

PROFILE = "DEV-LAND-FOLLOW"
LOCAL = custody.LOCAL/"p2-f"
PARENT = "8881ac091ffc491cf6ad28968d41c41432f4fa60b5dc8fa3e1af0c5294ad7f99"
PROOF = custody.ROOT/"harness/p2/e-2026-12-16/verify.py"
VHASH = "6264fb4d7b8eb857c5c9b5a3d4657daa7751076524fcf03fd076b7b248cfd872"
PINS = {"morale-A":"3009e771f1c680bb9aeb3a4535912b6bbcd3b99c396e742bfb4d773a4775246b",
        "morale-B":"a47c9c042ad2f462c7661b74c1d5b5807a103409eac6fff4651223a6b5c06c26"}


def compare(a,b):
    check(a.keys()==b.keys() and len(a)==10,"ROWS")
    known = gaps = 0
    for level,row in a.items():
        for x,y in product(range(1,7),repeat=2):
            code = 10*x+y
            upper = next(v for n,v in row if code<=n)
            lower = next(v for n,v in reversed(b[level]) if code>=n)
            check(type(upper) is type(lower) and upper==lower,"MORALE_DISAGREEMENT")
            if upper is None:
                gaps += 1
            else:
                known += 1
    return known,gaps


def morale():
    a,b = [json.loads(pinned(LOCAL/(key+".json"),h)) for key,h in PINS.items()]
    check(compare(a,b)==(359,1),"MORALE_COVERAGE")
    return a,b


@dataclass(frozen=True,slots=True)
class Start:
    grid: board.Board
    raw: dict


@dataclass(frozen=True,slots=True)
class Pack:
    graph: phase.Graph
    archive: dict
    movement: dict
    wear: dict
    second: dict
    starts: dict
    lineage: dict
    prefix: list
    dpack: bridge.Pack
    epack: gateway.Pack
    morale: dict


def plain(obj):
    return engine.plain(asdict(obj))


def cursor(data):
    return phase.Cursor(**(data|dict(engaged=tuple(data["engaged"]))))


def archives():
    """E's verifier recursively authenticates the earlier builds and observations."""
    prev = sys.path.copy()
    try:
        with redirect_stdout(StringIO()):
            pinned(PROOF,VHASH)
            v = runpy.run_path(str(PROOF))
            check(v["ANCHOR"]==PARENT,"E_ANCHOR")
            e,meta = v["assemble"]()
            v["verify_traces"](e)
            v["reports"](e,meta)
            d,_ = runpy.run_path(str(gateway.PROOF))["assemble"]()
            c,_ = runpy.run_path(str(bridge.PROOF))["assemble"]()
            archive,rules = evidence.source()
    finally:
        sys.path[:] = prev
    check(e["parent"]==gateway.PARENT and d["parent"]==bridge.PARENT and
          e["holds"]==archive["holds"] and len(e["issues"])==11,"PARENT_SCOPE")
    return c,d,e,archive,rules


def slices(doc):
    pos = 0
    for raw,s in zip(doc["setups"],doc["samples"],strict=True):
        end = pos+s["events"]
        trace = doc["events"][pos:end]
        check(trace and trace[-1]["hash"]==s["tip"]==s["audit_tip"]==s["replay_tip"],"TRACE_TIP")
        yield raw,s,trace
        pos = end
    check(pos==len(doc["events"]),"LENGTH")


def empty_target(graph,old):
    """§6.14 example. Never erase the prior hold or extend to any incoming barrage."""
    check(old["hold"]=="UNRESOLVED_VACATED" and not old["settled"] and
          not any(old[k] for k in ("barrage","quotes","pinned","probes","waiting")) and
          old["spent"]==["b"] and old["segment"]["obligations"]==["b"] and
          all(r[2]=="WITHHOLD" for r in old["assignments"]) and
          all(u["at"]!="h2" for u in old["segment"]["units"]),"VACANCY_SCOPE")
    c = cursor(old["cursor"])
    records = []
    for node in ("III.G.3.e","III.G.3.f"):
        check(c.node==node,"VACANCY_NODE")
        _,options = graph.options(c)
        edge = options["NONE"]
        check(edge.effect=="KEEP","VACANCY_EFFECT")
        c = replace(c,node=edge.target,version=c.version+1)
        records.append(dict(node=node,target=c.node,choice="NONE",version=c.version))
    return plain(c),records


def restore(name,route,record,origin,final,config,source):
    graph,rules = config.graph,config.movement
    ds,es = origin
    state = final["state"]
    grid = (es or ds).grid
    before = (ds or es).segment
    guns = [card.key for card in (ds or es).traits if card.kind=="gun"]
    cur,extra = state["cursor"],[]
    pairs = ()
    if es:
        seg = es.segment
        toe = {}
        for key,v in state["units"].items():
            u = seg.unit(key)
            toe[key] = v["toe"]
            check(v["toe"]>0 and not u.engaged and v["side"]==u.side,"SURVIVOR")
            account = replace(u.account,spent=Fraction(v["spent"]),cohesion=v["cohesion"])
            seg = seg.update(replace(u,at=v["at"],engaged=tuple(v["engaged"]),account=account,
                                     defense=u.defense if key in guns else v["toe"]*v["defense"]))
        maximum = {k:u["maximum"] for k,u in es.raw["initial"]["units"].items()}
        rows = [(seg.unit(k).side,k) for k,_,role,_ in state["assignments"] if role=="CLOSE"]
        pairs = tuple((a,b) for side,a in rows if side=="AX" for other,b in rows if other=="CW")
    else:
        seg = gateway.segment(state["segment"])
        toe = {t.key:t.toe for t in ds.traits}
        maximum = toe.copy()
        if name=="vacated":
            cur,extra = empty_target(graph,state)
    check((state["settled"] and state["hold"]=="SEGMENT_COMPLETE" or extra) and
          cur["node"]=="III.G.4" and cur["active"]=="AX" and cur["cycle"]==1 and
          not any(u.reserve for u in seg.units),"POST_COMBAT")
    seg = pursuit.prepare(grid,before,replace(seg,obligations=()),"AX",rules,prior=before.advance)
    contacts = renew.contacts(grid,seg,"AX",rules,pairs)
    stocks,markers,index = [],[],0
    if source:
        index = source[-1]["wear_index"]
        markers = [m for e in source for m in e["additions"]]
        for row in source[-1]["stock"]:
            k = row["key"]
            check(0<toe[k]<=row["ready"] and seg.unit(k).defense==toe[k],"STOCK_TRANSFER")
            maximum[k] = row["ready"]+sum(m["amount"] for m in markers if m["unit"]==k)
            stocks.append(row|dict(ready=toe[k]))
    check({u.key for u in seg.units if u.motor}=={row["key"] for row in stocks},"MOTOR_ROSTER")
    losses = {k:{f:state["units"][k][f] if es else 0 for f in ("lost","captured","armor")}
              for k in toe}
    initial = dict(cursor=cur,segment=plain(seg),toe=toe,casualties=losses,
                   armor_markers=state["markers"] if es else [],
                   contacts=list(contacts),stocks=stocks,
                   wear_index=index,markers=markers,checked=False,pending_marker=[],
                   orders=[],hold="",trip="",steps=0)
    raw = dict(id=name,profile=PROFILE,anchor=PARENT,parent_tip=record["tip"],
               assignment_base=dict(profile=combat.PROFILE,anchor=bridge.PARENT,readings=bridge.PINS.copy()),
               parent_state=record["last_state"],route=route,graph_hash=graph.hash,bridge=extra,
               seed=es.raw["seed"] if es else ds.seed,tiles=[plain(t) for t in grid.tiles.values()],
               eligible=["a"],guns=guns,maximum=maximum,participants=engine.plain(pairs),
               cards=[plain(t) for t in (es or ds).traits],
               movement=rules,initial=initial)
    return Start(grid,raw)


def load():
    c,d,e,archive,rules = archives()
    readings_e.check_links(archive)
    links = custody.unique(archive["links"])
    for k,ref,used in (("SEP-013-1","8.17",True),("SEP-014-1","8.23",True),
                       ("SEP-022-1","10.3",False),("SEP-035-1","15.88",False)):
        check(links[k]["index_case"]==ref and links[k]["applied_private"]==used and
              not links[k]["project_effect"],"SCOPE")
    graph = phase.Graph(archive["nodes"],archive["edges"])
    a,b = inputs.readings()
    cfg = inputs.Config(graph,rules,a,json.loads(pinned(inputs.LOCAL/"endpoints.json",inputs.PINS["endpoints"])))
    rates,table,second = bridge.readings()
    anti,close,other = readings_e.read()
    counts = readings_e.compare(anti,close,other)
    check(readings_e.check_shifts(anti,other)==counts["anti_pairs"],"ANTI")
    dpack = bridge.Pack(graph,rules,rates,table,second["retreat_limit"],{})
    epack = gateway.Pack(graph,rules,rates,anti,close,other,{},archive,counts)
    profile = graph,rules,rates
    prefix,ct,dt,et = [],{},{},{}

    def certificate(stage,s,trace,tip):
        check(tip==s["tip"],"COMMAND_REPLAY")
        prefix.append(dict(stage=stage,id=s["id"],events=len(trace),draws=s["draws"],
                           replay_tip=tip,audit_tip=s["audit_tip"],trace_hash=digest(trace)))

    for _,s,trace in slices(c):
        if s["stop"]=="COMBAT_HANDOFF":
            k = s["id"]
            certificate("C",s,trace,crossing.replay(cfg,scenarios.data(k),trace))
            dpack.starts[k] = bridge.restore(cfg,s,trace)
            ct[k] = trace
    for raw,s,trace in slices(d):
        k = s["id"]
        certificate("D",s,trace,combat.replay(dpack,raw,trace))
        dt[k] = (s,trace[-1])
        if s["stop"].endswith("_HANDOFF"):
            epack.starts[k] = gateway.recover(raw,s,trace[-1],profile)
    for k in gateway.SYNTHETIC:
        epack.starts[k] = gateway.synthetic(k,profile)
    for raw,s,trace in slices(e):
        certificate("E",s,trace,outcome.replay(epack,raw,trace))
        et[s["id"]] = (s,trace[-1])
    check(len(ct)==5 and len(dt)==15 and len(et)==14 and set(epack.starts)==set(et),"COVERAGE")
    starts,lineage = {},{}
    for k in (*dt,*gateway.SYNTHETIC):
        parent = dt[k][0]["parent"] if k in dt else ""
        s,last = et[k] if k in et else dt[k]
        path = ([["C",parent,ct[parent][-1]["hash"]],["D",k,dt[k][0]["tip"]]] if parent else [])
        if k in et:
            path.append(["E",k,s["tip"]])
        admitted = s["settled"] or k=="vacated"
        lineage[k] = dict(id=k,route=path,tip=s["tip"],source_stop=s["stop"],admitted=admitted)
        if admitted:
            origin = dpack.starts.get(parent),epack.starts.get(k)
            starts[k] = restore(k,path,s,origin,last,cfg,ct.get(parent))
    check(set(lineage)-set(starts)=={"incoming","probe","partial","missing"},"POPULATION")
    first,last = morale()
    return Pack(graph,archive,rules,a,dict(wear=b,combat=second,result=other,morale=last),starts,
                lineage,prefix,dpack,epack,first)
