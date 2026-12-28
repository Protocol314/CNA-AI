"""Reconstruct a P2-M continuation from a pinned P2-L REPEAT window.

Orders, target order and owner choices are inputs. All geometry, invoices,
rolls, links, losses, command receipts and graph states are checked against
independent readers. Logged snapshots never seed a later calculation.
"""
from dataclasses import asdict
import re

import audit_l
import check_battle_m
import check_post_m
from custody import check,digest
import phase
from source_m import PROFILE
from window_k import _same
import window_m


class _Journal(audit_l._Commands):
    """Reuse the L command verifier with a new fork and a variable length."""
    def __init__(self,row,start):
        self.events = row["commands"]
        # Three terminal commands. Each round adds three CW decisions and
        # at most one joint assignment and two joint claims on this board.
        n = len(row["rounds"])
        check(type(self.events) is list and 3+3*n<=len(self.events)<=3+9*n,"FORK_COUNT")
        self.i,self.start,self.used = 0,start,set()
        self.tip = digest([PROFILE,row["id"],row["name"],row["depth"],row["source"]])

    def cw_order(self):
        # Inspect only the proposed target for each CW counter. accept()
        # checks both owners' complete payloads and order in this window.
        first,second = self.events[self.i:self.i+2]
        return (first if first["actor"]=="CW" else second)["args"]


def _pairs(infos,live):
    return tuple((a,d) for info in infos for a in info["attackers"] for d in info["defenders"]
                 if a in live and d in live)


def _fork(p,row):
    name,depth = row["name"],row["depth"]
    check(_same(row["profile"],PROFILE) and type(row["id"]) is str
          and re.fullmatch("[a-zA-Z0-9_-]{1,40}",row["id"])
          and type(name) is str and name in p.sources
          and type(depth) is int and 1<=depth<=3,"FORK_PROFILE")
    episode,seed = p.sources[name]
    check(episode["id"]==name and episode["hash"]==audit_l._hash(episode)
          and _same(row["source"],episode["hash"]),"FORK_SOURCE")
    previous = episode["rounds"][depth-1]
    # Before the chosen L repeat decision, including its stage engagement.
    at = phase.Cursor(1,"REPEAT",35+13*(depth-1),1,"AX","AX","CW",depth,7,phase.BOTH)
    check(_same(previous["edges"][9]["after"],asdict(at)|dict(engaged=list(phase.BOTH))),
          "FORK_CURSOR")
    live,dead = previous["units"],previous["removed"]
    return at,seed,(live,dead,previous["battle"]["index_end"],_pairs([previous["info"]],live))


def _move(units,rules,orders,pairs):
    # The reader supports longer paths. The seat is offered at most one
    # counter and one or two distinct steps with no return to its start.
    check(type(orders) is list and len(orders)<=1,"FORK_PATH")
    for order in orders:
        check(type(order) is list and len(order)==2,"FORK_MOVER")
        k,path = order
        check(type(k) is str and k in units and type(path) is list and 1<=len(path)<=2
              and all(type(h) is str for h in path) and len(set(path))==len(path)
              and units[k]["at"] not in path,"FORK_STEPS")
    return check_post_m.travel(units,rules,orders,pairs)


def _declare(report,targets):
    check(type(targets) is list and len(targets)<=len(report["origins"])
          and all(type(t) is str for t in targets) and len(set(targets))==len(targets)
          and set(report["mandatory"])<=set(targets)<=report["origins"].keys(),"FORK_TARGETS")


def _lock(units,report,targets,journal,version):
    """Recover all simultaneous allocations before pricing the first target."""
    if not targets:
        return {}
    occupied = {h for t in targets for h in report["origins"][t]}
    cw = sorted(k for k,u in units.items() if u["side"]=="CW" and u["at"] in occupied)
    ax = sorted(k for k,u in units.items() if u["side"]=="AX" and u["at"] in targets)
    proposed = journal.cw_order()
    check(type(proposed) is list and len(proposed)==len(cw),"FORK_MEMBERS")
    assigned = {t:[] for t in targets}
    orders = []
    for k,r in zip(cw,proposed):
        check(type(r) is list and len(r)==4 and type(r[1]) is str and r[1] in assigned
              and units[k]["at"] in report["origins"][r[1]],"FORK_ASSIGNMENT")
        assigned[r[1]].append(k)
        orders.append([k,r[1],"CLOSE",units[k]["toe"]])
    defenders = [[k,units[k]["at"],"CLOSE",units[k]["toe"]] for k in ax]
    journal.accept("ASSIGN","III.G.3.d",version+9,CW=orders,AX=defenders)
    locks = {}
    for t,keys in assigned.items():
        origins = {units[k]["at"] for k in keys}
        group = [k for k in ax if units[k]["at"]==t]
        check(len(origins)==1 and group,"FORK_ORIGIN")
        locks[t] = dict(origin=origins.pop(),target=t,attackers=keys,defenders=group)
    return locks


def _claims(units,info,battle,actual):
    choices = {}
    for side in phase.BOTH:
        for plan in check_battle_m.choices(units,info,battle,side):
            rows = list(map(list,plan))
            if _same(actual[side],rows):
                choices[side] = rows
                break
    check(len(choices)==2 and _same(actual,choices),"FORK_CLAIMS")
    return choices


def _round(p,seed,journal,at,state,r):
    live,dead,index,pairs = state
    rules,version = p.dp.movement,at.version
    journal.accept("AGAIN","REPEAT",version,CW=[])
    orders,targets = r["orders"],r["targets"]
    live,moves,report = _move(live,rules,orders,pairs)
    journal.accept("MOVE","III.G.1",version+2,CW=orders)
    _declare(report,targets)
    journal.accept("DECLARE","III.G.3",version+4,CW=targets)
    locks = _lock(live,report,targets,journal,version)
    combats = r["combats"]
    check(type(combats) is list and len(combats)==len(targets),"FORK_COMBATS")
    paid = set()
    for target,c in zip(targets,combats):
        h = locks[target]["origin"]
        prepaid = sorted(k for k,u in live.items() if u["at"]==h and u["side"]=="CW") if h in paid else []
        info = locks[target]|dict(prepaid=prepaid)
        battle = check_battle_m.read(p,seed,index,live,info)
        claims = _claims(live,info,battle,c["claims"])
        journal.accept("CLAIM","III.G.3.f",version+11,**claims)
        live,dead = check_post_m.post(live,dead,info,battle,claims,rules)
        check(_same(c,dict(info=info,battle=battle,claims=claims,units=live,removed=dead)),
              "FORK_COMBAT")
        index = battle["index_end"]
        paid.add(h)
    at = window_m.audit(p.dp.graph,at,"combat" if targets else "quiet",r["edges"])
    check(_same(r,dict(orders=orders,moves=moves,report=report,targets=targets,
                       combats=combats,edges=r["edges"])),"FORK_ROUND")
    return at,(live,dead,index,_pairs(locks.values(),live))


def _read(p,row):
    check(type(row) is dict and row.keys()=={"id","profile","name","depth","source","rounds",
          "tail","finish","before","closing","commands","hash"},"FORK_SCHEMA")
    rounds = row["rounds"]
    check(type(rounds) is list and len(rounds)<=32,"FORK_LIMIT")
    at,seed,state = _fork(p,row)
    journal = _Journal(row,at.version)
    for i,r in enumerate(rounds):
        at,state = _round(p,seed,journal,at,state,r)
        check(r["targets"] or i+1==len(rounds),"FORK_AFTER_QUIET")
    live,dead,index,_ = state
    check(_same(row["before"],dict(units=live,removed=dead)),"FORK_BEFORE")
    journal.accept("END","REPEAT",at.version,CW=[])
    at = window_m.audit(p.dp.graph,at,"end",row["tail"])
    closing = check_post_m.close(live,p.dp.movement)
    journal.accept("ORGANIZE","III.C.1",at.version,AX=[],CW=[])
    check(journal.i==len(journal.events),"FORK_EXTRA")
    finish = audit_l._finish(p.dp.graph,at)
    check(_same(row["finish"],finish),"FORK_FINISH")
    check(_same(row["closing"],dict(units=closing,removed=dead,index=index,
                                     cursor=finish["after"])),"FORK_CLOSING")
    check(_same(row["hash"],audit_l._hash(row)),"FORK_HASH")
    return row["hash"]


def verify(p,row):
    """Verify one JSON journal against source_m.load(), returning the final hash."""
    try:
        return _read(p,row)
    except (KeyError,TypeError,AttributeError,IndexError,ArithmeticError,RecursionError) as exc:
        raise ValueError("FORK_SCHEMA") from exc
