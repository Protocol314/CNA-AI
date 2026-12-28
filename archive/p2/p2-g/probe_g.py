"""Narrow development ruling for the sealed D probe. Never retry a table gap."""
from copy import deepcopy
from dataclasses import asdict,replace
from fractions import Fraction
from itertools import product
from types import SimpleNamespace

import again_f
import allocation
import audit_again
import audit_e
import chain_f
import clash
import costs
from custody import check,digest
import damage
import gateway
import outcome
import recover_g
import source_g


def eligible(basic,rates):
    check(type(basic) is int and type(rates["threshold"]) is int,"BASIC")
    return basic>=rates["threshold"]


def _start(d,second):
    recover_g._prior(d,"P2-D","probe",second["combat"])
    raw,last = source_g.stopped(d,"probe","UNRESOLVED_PROBE_TIME02")
    old = last["state"]
    check(old["cursor"]["node"]=="III.G.3.f" and old["cursor"]["active"]=="AX"
          and old["probes"]==[["h2","PROBE"]] and old["segment"]["obligations"]==["b"]
          and not any(old[x] for x in ("barrage","waiting","spent","pinned","settled","index")),"SCOPE")
    return raw,last,old


def _declaration(last):
    return dict(action="LOCK",actor="AX",source=last["hash"],target="h2")


class Disclosure:
    """The host owns the commit method. Only observe is exposed to seats."""
    def __init__(self,ctx):
        self._ctx = ctx
        self._log = [dict(action="LOCK",actor="AX",target="h2")]

    def observe(self):
        return deepcopy(self._log)

    def commit(self,record):
        check(len(self._log)==1,"DUPLICATE")
        ctx = self._ctx
        tip = verify(ctx.d,record,ctx.pack.second)
        check(record["parent_tip"]==ctx.pack.lineage["probe"]["tip"]
              and record["closing"]["settled"] and record["closing"]["cursor"]["node"]=="III.H","TIMING")
        self._log.extend([dict(action="RESOLVE",target="h2"),dict(action="REVEAL",mode="PROBE",target="h2")])
        return tip


def run(ctx):
    raw,last,old = _start(ctx.d,ctx.pack.second)
    check(last["hash"]==ctx.pack.lineage["probe"]["tip"],"PARENT_TIP")
    p = ctx.pack
    t,r = p.epack.close,p.dpack.rates
    seg = gateway.segment(old["segment"])
    cards = tuple(allocation.Trait(**v) for v in raw["traits"])
    shares = tuple(tuple(row) for row in old["assignments"] if row[0]=="a")
    check(allocation.probe(cards,shares)==(("h2","PROBE"),),"PROBE_MODE")
    units = {}
    for card in cards:
        u = seg.unit(card.key)
        check(card.kind=="line" and card.assault==card.defense==1 and not u.engaged
              and u.account.cohesion==0 and u.account.cpa-u.account.spent>=r["probe"],"SCOPE")
        units[u.key] = dict(side=u.side,maximum=card.toe,assault=1,defense=1,size=u.size,
                            at=u.at,toe=card.toe,armor=0,lost=0,captured=0,engaged=[])
    s = dict(units=units,assignments=old["assignments"],pending={},steps=0,
             capture_dice={},settled=False,hold="")
    a,x = damage.strength(s,"AX")
    d,y = damage.strength(s,"CW")
    check(eligible(clash.calculate(a,d,x,y,t).basic,r),"ILLEGAL_PROBE")
    index,rolls = 0,[]

    def roll(label):
        nonlocal index
        start = index
        index,faces,values = outcome.draw(raw["seed"],start,2)
        rolls.append(dict(label=label,index=start,faces=faces,raw=values))
        return tuple(faces)

    mods = [again_f.adjust(p.morale,0,roll("MORALE_"+side)) for side in ("AX","CW")]
    diff = clash.calculate(a,d,x,y,t,morale=mods[0]-mods[1])
    printed = clash.resolve(diff,roll("CLOSE_AX"),roll("CLOSE_CW"),t,corrected=True)
    check(not (printed.capt_a or printed.capt_d or printed.retreat),"UNRESOLVED_PROBE_SCOPE")
    s.update(result=asdict(replace(printed,engaged=False)),differential=asdict(diff))
    facts = (costs.Fact("PROBE",seg.unit("a").at,seg.unit("b").at,diff.final),)
    s["quotes"] = {c.unit:c.cp for c in costs.quote(seg,"AX",facts,r)}
    for side,key in (("AX","a"),("CW","b")):
        n,c = damage.owed(s,side,t)
        s["pending"][side] = [[key,n,c]] if n else []
    start = SimpleNamespace(segment=seg,grid=p.dpack.starts[raw["parent"]].grid,
                            raw=dict(initial=dict(units=deepcopy(units)),target="h2"))
    damage.settle(p.epack,start,s)
    tail,c = again_f._end(p.graph,chain_f.cursor(old["cursor"]),("ASSAULT","ACK","END"))
    closing = dict(cursor=c,units=units,obligations=s["obligations"],settled=True,contacts=[],hold="PHASE_END")
    item = dict(id="probe",parent_tip=last["hash"],before=last["after"],rolls=rolls,
                differential=asdict(diff),raw_result=asdict(printed),result=s["result"],quotes=s["quotes"],
                decisions=[_declaration(last),dict(action="RESOLVE",target="h2"),
                           dict(action="REVEAL",mode="PROBE",target="h2")],tail=tail,closing=closing)
    return item|dict(hash=digest(item))


def verify(d,row,second):
    """Secondary lower bounds, independent byte stream, role balances and clock."""
    raw,last,old = _start(d,second)
    b,r = second["result"],second["combat"]["costs"]
    assignments = old["assignments"]
    units = {}
    for u in old["segment"]["units"]:
        k = u["key"]
        count = next(card["toe"] for card in raw["traits"] if card["key"]==k)
        units[k] = dict(side=u["side"],size=u["size"],maximum=count,assault=1,defense=1,
                        at=u["at"],toe=count,armor=0,lost=0,captured=0,engaged=[],
                        spent=u["account"]["spent"],cohesion=u["account"]["cohesion"])
    n = {k:v for k,h,role,v in assignments if role=="CLOSE" and h=="h2"}
    check(0<2*n["a"]<units["a"]["toe"] and n["b"]==units["b"]["toe"],"COMMITMENT")
    rng = audit_e.Audit(dict(raw,initial={"index":0}),b)
    rng.rolls = []
    mods = [audit_again._morale(second["morale"]["0"],rng.draw("MORALE_"+side),b)
            for side in ("AX","CW")]
    diff = audit_e._calc(b,dict(units=units,assignments=assignments),mods[0]-mods[1])
    check(diff["basic"]>=r["threshold"],"DUTY")
    printed = audit_e.result(b,diff["column"],rng.draw("CLOSE_AX"),rng.draw("CLOSE_CW"))
    check(printed and not any(printed[k] for k in ("retreat","capt_a","capt_d")),"SCOPE")
    prices = {"a":r["probe"],"b":0 if diff["final"]<r["probe_worse_than"] else r["defend_probe"]}
    for k,u in units.items():
        paid = Fraction(u["spent"])+prices[k]
        lost = (n[k]*printed["loss_a" if k=="a" else "loss_d"]+(99 if k=="a" else 0))//100
        u.update(spent=str(paid),lost=lost,toe=u["toe"]-lost)
        if 100*lost>=b["rates"]["dp_pct"]*n[k]:
            u["cohesion"] -= b["rates"]["dp"]
    c = deepcopy(old["cursor"])
    tail = []
    for op,dest in (("ASSAULT","III.G.4"),("ACK","REPEAT"),("END","III.H")):
        c["version"] += 1
        tail.append(dict(choice=op,target=dest,node=c["node"],actors=["AX"],version=c["version"]))
        c.update(node=dest,engaged=["AX"])
    expected = dict(id="probe",parent_tip=last["hash"],before=digest(old),rolls=rng.rolls,
                    differential=diff,raw_result=printed,result=printed|dict(engaged=False),quotes=prices,
                    decisions=[dict(action="LOCK",actor="AX",source=last["hash"],target="h2"),
                               dict(action="RESOLVE",target="h2"),dict(action="REVEAL",mode="PROBE",target="h2")],
                    tail=tail,closing=dict(cursor=c,units=units,obligations=[],settled=True,contacts=[],hold="PHASE_END"))
    check(digest(row)==digest(expected|dict(hash=digest(expected))),"PROBE_AUDIT")
    return row["hash"]


def gaps(ctx):
    _,last = source_g.stopped(ctx.e,"missing","UNRESOLVED_TABLE_GAP")
    p = ctx.pack
    result = p.second["result"]
    col = last["state"]["differential"]["column"]
    target = last["rolls"][-1]
    check(target["label"]=="CLOSE_CW" and not last["state"]["result"],"MISSING")
    holes = [pair for pair in product(range(1,7),repeat=2)
             if audit_e.value(result,col,True,pair) is None]
    check(len(holes)==3 and tuple(target["faces"]) in holes,"CRT_GAP")
    for pair in holes:
        try:
            clash._loss(p.epack.close["columns"][col],"defend",pair,p.epack.close,True)
        except ValueError as exc:
            check(str(exc)=="UNRESOLVED_CRT_GAP","CRT_REASON")
        else:
            raise ValueError("CRT_IMPUTED")
    check(chain_f.compare(p.morale,p.second["morale"])==(359,1),"MORALE_GAP")
    return [dict(id="missing",case="15.79",status="UNRESOLVED",blocked=len(holes),tip=last["hash"]),
            dict(id="morale",case="17.4",status="UNRESOLVED",blocked=1,tip=digest(p.morale))]
