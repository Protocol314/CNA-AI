"""Independent P2-L journal verifier for the authenticated J/K continuations.

Command versions count accepted submissions. Phase versions count graph
edges. The two clocks meet at the first CW duty window and then diverge.
Only the independent readers and the preceding authenticated state drive
the reconstruction. Logged after-states are evidence to compare.
"""
from dataclasses import asdict,replace
from fractions import Fraction
import re

import check_battle_l
import check_post_l
from custody import check,digest
import flow_l
import phase
from source_l import CASES,PROFILE
import window_k
from window_k import _same


def _hash(row):
    return digest({k:v for k,v in row.items() if k!="hash"})


def _accounts(closing):
    """Tie the compact starting balances to the archived board accounts."""
    seg,units,removed = closing["segment"],closing["units"],closing["removed"]
    check(not any(seg[k] for k in ("pending","obligations","current","moved","stopped"))
          and len(seg["units"])==len(units)
          and {v["key"] for v in seg["units"]}==units.keys()
          and units.keys().isdisjoint(removed),"RETURN_BOARD")
    for u in removed.values():
        check(all(type(u[k]) is int for k in ("toe","lost","maximum","captured"))
              and u["toe"]==0 and u["lost"]==u["maximum"]>0
              and 0<=u["captured"]<=u["lost"] and u["engaged"]==[],"RETURN_REMOVED")
    for v in seg["units"]:
        u = units[v["key"]]
        account = dict(cpa=18,training=False,cohesion=u["cohesion"],spent=u["spent"])
        check(_same(v["account"],account) and _same(v["defense"],u["toe"])
              and all(_same(v[k],u[k]) for k in ("side","at","size","stack","engaged")),
              "RETURN_ACCOUNT")


def _origin(p,row):
    name = row["id"]
    check(type(name) is str and name in CASES and _same(row["profile"],PROFILE),"RETURN_PROFILE")
    old = p.sources[name]
    check(old["id"]==name and old["hash"]==_hash(old) and _same(row["source"],old["hash"])
          and digest(old["raw"]["movement"])==digest(p.dp.movement),"RETURN_ORIGIN")
    if name=="duty":
        check(old["node"]=="III.G.2" and old["reason"]=="UNRESOLVED_CW_DUTY"
              and _same(row["prefix"],old["prefix"]),"RETURN_DUTY")
    else:
        check(any(r["id"]==name and r["source"]==old["hash"] and r["status"]!="QUIET_ELIGIBLE"
                  for r in p.parent["screened"]),"RETURN_INHERITED")
    start = replace(window_k._START,version=16)
    closing = old["closing"]
    check(_same(closing["cursor"],asdict(start)|dict(engaged=["AX"])),"RETURN_START")
    _accounts(closing)
    at = flow_l.audit(p.dp.graph,start,"prefix",row["prefix"])
    # Rejected RNG bytes consume indices too. The J/K streams start at zero.
    index = 0
    for roll in old["battle"]["rolls"]:
        check(roll["index"]==index and roll["raw"],"RETURN_STREAM")
        index += len(roll["raw"])
    return at,old["raw"]["seed"],index,closing["units"],closing["removed"]


class _Commands:
    """Rebuild a bounded sequence of single-owner and two-owner windows."""
    def __init__(self,row,start):
        self.events = row["commands"]
        n = len(row["rounds"])
        check(type(self.events) is list and len(self.events)==(6*n if n else 1)+2,"RETURN_COUNT")
        self.i,self.start,self.used = 0,start,set()
        self.tip = digest([PROFILE,row["id"],row["source"],row["prefix"]])

    def accept(self,action,node,graph_version,**pending):
        while pending:
            item = self.events[self.i]
            ident,actor = item["id"],item["actor"]
            check(type(actor) is str and actor in pending,"RETURN_OWNER")
            check(type(ident) is str and re.fullmatch("[a-zA-Z0-9_-]{1,40}",ident)
                  and (actor,ident) not in self.used,"RETURN_ID")
            cmd = dict(id=ident,actor=actor,version=self.start+self.i,action=action,
                       args=pending.pop(actor),prev=self.tip,node=node,graph_version=graph_version)
            self.tip = digest(cmd)
            check(_same(item,cmd|dict(hash=self.tip)),"RETURN_COMMAND")
            self.used.add((actor,ident))
            self.i += 1


def _claims(units,info,battle,actual):
    expected = {}
    for side in phase.BOTH:
        valid = check_battle_l.choices(units,info,battle,side)
        for plan in valid:
            choice = list(map(list,plan))
            if _same(actual[side],choice):
                expected[side] = choice
                break
    check(len(expected)==2 and _same(actual,expected),"RETURN_CLAIMS")
    return expected


def _assign(p,units,info):
    # Reserve eligibility at the ordinary cost before the differential is
    # known. A later reduced defense charge cannot authorize a repeat.
    prices = p.second["combat"]["costs"]
    args = {}
    for side,keys,cost in (("CW",info["attackers"],prices["attack"]),
                           ("AX",info["defenders"],prices["defend"])):
        check(all(0<=Fraction(units[k]["spent"])<=18-cost for k in keys),
              "UNRESOLVED_CP_OVERAGE")
        args[side] = [[k,"w","CLOSE",units[k]["toe"]] for k in keys]
    return args


def _finish(graph,at):
    window_k._entry(graph,at,window_k._OPEN)
    window_k._check_edge(graph,at,phase.BOTH,"ACK","III.C","KEEP")
    after = asdict(at)|dict(node="III.C",version=at.version+1,engaged=[])
    return dict(node=at.node,choice="ACK",target="III.C",actors=list(phase.BOTH),
                version=after["version"],after=after)


def _read(p,row):
    check(type(row) is dict and row.keys()=={"id","profile","source","prefix","rounds",
          "tail","before","closing","finish","commands","hash"},"RETURN_SCHEMA")
    rounds = row["rounds"]
    check(type(rounds) is list and len(rounds)<=3,"RETURN_CYCLES")
    graph,rules = p.dp.graph,p.dp.movement
    at,seed,index,units,removed = _origin(p,row)
    journal = _Commands(row,at.version)
    if not rounds:
        info = check_post_l.assess(units,rules)
        check(not info["mandatory"],"RETURN_MANDATORY")
        _assign(p,units,info)
        journal.accept("PASS","III.G.3",at.version+1,CW=[])
    for i,r in enumerate(rounds):
        info = check_post_l.assess(units,rules)
        journal.accept("DECLARE","III.G.3",at.version+1,CW=["w"])
        journal.accept("ASSIGN","III.G.3.d",at.version+6,**_assign(p,units,info))
        battle = check_battle_l.read(p,seed,index,units,info)
        index = battle["index_end"]
        claims = _claims(units,info,battle,r["claims"])
        journal.accept("CLAIM","III.G.3.f",at.version+8,**claims)
        units,removed = check_post_l.post(units,removed,info,battle,claims,rules)
        kind = "again" if i+1<len(rounds) else "end"
        journal.accept(kind.upper(),"REPEAT",at.version+10,CW=[])
        at = flow_l.audit(graph,at,kind,r["edges"])
        check(_same(r,dict(info=info,battle=battle,claims=claims,units=units,
                           removed=removed,edges=r["edges"])),"RETURN_ROUND")

    check(_same(row["before"],dict(units=units,removed=removed)),"RETURN_BEFORE")
    at = flow_l.audit(graph,at,"tail" if rounds else "quiet",row["tail"])
    opening = check_post_l.close(units,rules)
    journal.accept("ORGANIZE","III.C.1",at.version,AX=[],CW=[])
    finish = _finish(graph,at)
    check(_same(row["finish"],finish),"RETURN_FINISH")
    check(_same(row["closing"],dict(units=opening,removed=removed,cursor=finish["after"],
                                     index=index)),"RETURN_CLOSING")
    check(_same(row["hash"],_hash(row)),"RETURN_HASH")
    return row["hash"]


def verify(p,row):
    """Verify one complete JSON journal against source_l.load() and return its hash."""
    try:
        return _read(p,row)
    except (KeyError,TypeError,AttributeError,IndexError,ArithmeticError,RecursionError) as exc:
        raise ValueError("RETURN_SCHEMA") from exc
