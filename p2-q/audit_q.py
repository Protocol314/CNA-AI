"""P2-Q independent replay for a paid CW movement after an AX vacancy.

The source pack authenticates the P episode and L fork. Reconstruct the
first round and every later movement allowance from that fork. A recorded
advance is evidence only. No production movement or game host is called.
"""
from copy import deepcopy
from fractions import Fraction
from types import SimpleNamespace

import audit_l
import audit_n
import audit_p
import check_battle_o
import check_post_m as movement
import check_post_n
from custody import check,digest
from window_k import _same
import window_m


_PROFILE = "DEV-LAND-PURSUIT"
_PARENT = "ed1eec8ff849a2c0725d9cabc60f2100e7e6a3d6f01e2031d4bf33a9fd0edf7e"
_INHERITED = ("name","depth","source","mode","rp","weak")


def _opening(p,row):
    check(type(row) is dict and row.keys()==audit_p._FIELDS|{"origin","receipt"}
          and type(row["origin"]) is str and type(row["rounds"]) is list
          and 1<=len(row["rounds"])<=3,"PURSUIT_SCHEMA")
    source, = [e for e in p.parent["episodes"] if e["id"]==row["origin"]]
    check(source["hash"]==audit_l._hash(source) and source["rounds"]
          and source["profile"]==audit_p._PROFILE and source["parent"]==audit_p._PARENT,
          "PURSUIT_SOURCE")
    header = dict(id=row["id"],profile=_PROFILE,parent=_PARENT,origin=source["id"],
                  receipt=source["hash"])|{k:source[k] for k in _INHERITED}
    check(_same({k:row[k] for k in header},header),"PURSUIT_HEADER")
    # Reuse P's exact weak-site validation and immutable fork. The Q commands
    # have new receipts from the very first submission.
    prior = {k:row[k] for k in audit_p._FIELDS}
    prior.update(profile=source["profile"],parent=source["parent"])
    journal,at,seed,state = audit_p._open(p,prior)
    journal.tip = digest(header)
    return source,journal,at,seed,state


def _prefix(source,journal,rebuilt):
    check(_same(rebuilt,source["rounds"][0]),"PURSUIT_ROUND")
    for i in range(journal.i):
        original = source["commands"][i]
        actual = journal.events[i]
        check(_same({k:v for k,v in actual.items() if k not in ("prev","hash")},
                    {k:v for k,v in original.items() if k not in ("prev","hash")}),
              "PURSUIT_COMMAND")


def _near(units,rules):
    enemy = {u["at"] for u in units.values() if u["side"]=="AX"}
    return {k for k,u in units.items() if u["side"]=="CW"
            and any(movement._distance(u["at"],h)<=rules["repeat_radius"] for h in enemy)}


def _travel(units,rules,orders,pairs,eligible,available):
    """§§8.23, 10.24 and 15.81 on P's fixed, clear line-counter map."""
    movement._validate(units,rules)
    check(type(orders) is list and len(orders)<=1,"PURSUIT_ORDERS")
    check(all(k in units and units[k]["side"]=="CW" for k in eligible)
          and available.isdisjoint(u["at"] for u in units.values()),"PURSUIT_OPEN")
    enemy,projectors = movement._pressure(units,rules)
    zones = {h for h in movement._HEX if any(movement._distance(h,t)==1 for t in projectors)}
    contacts = {k for k,j in pairs if movement._distance(units[k]["at"],units[j]["at"])==1}
    live,moves,used = deepcopy(units),[],[]
    for order in orders:
        check(type(order) is list and len(order)==2,"PURSUIT_MOVER")
        k,path = order
        check(type(k) is str and k in eligible and type(path) is list and 1<=len(path)<=2
              and all(type(h) is str and h in movement._HEX for h in path)
              and len(set(path))==len(path) and live[k]["at"] not in path,"PURSUIT_PATH")
        unit = live[k]
        for i,to in enumerate(path):
            start = unit["at"]
            check(to not in enemy and movement._distance(start,to)==1,"PURSUIT_STEP")
            # An existing friendly counter covers entry only. A vacancy
            # waives the prohibited crossing, never the stop or CP costs.
            stop = to in zones and all(u["at"]!=to for u in live.values())
            if stop and start in zones:
                check(to in available,"ZOC_TO_ZOC")
                used.append([k,start,to])
            check(not stop or i==len(path)-1,"MOVE_STOP")
            links = unit["engaged"]
            cost = Fraction(rules["terrain"]["clear"][0])
            if i==0:
                if links:
                    cost += rules["disengage"]
                elif start in zones or k in contacts:
                    cost += rules["break_contact"]
            for other in links:
                live[other]["engaged"].remove(k)
            unit.update(at=to,engaged=[])
            movement._charge(unit,cost,rules)
            moves.append(dict(key=k,origin=start,target=to,cost=str(cost),spent=unit["spent"],
                              cohesion=unit["cohesion"],broken=links))
    movement._validate(live,rules)
    return live,moves,movement._report(live,enemy,projectors),used


def _combats(reader,rules,seed,index,live,dead,locks,records,journal,version):
    check(type(records) is list and len(records)==len(locks),"PURSUIT_COUNT")
    paid,combats = set(),[]
    for lock,record in zip(locks.values(),records):
        info = audit_p._project(live,lock,paid)
        battle = check_battle_o.read(reader,seed,index,live,info)
        claims = audit_p._claims(live,info,battle,record["claims"])
        journal.accept("CLAIM","III.G.3.f",version+11,**claims)
        prior = live
        live,dead = check_battle_o.post(prior,dead,info,battle,claims,rules)
        vacancy = audit_p._credit(rules,reader.rp,prior,live,info,battle)
        detail = dict(info=info,battle=battle,claims=claims,vacancy=vacancy,
                      units=live,removed=dead)
        check(_same(record,detail),"PURSUIT_COMBAT")
        combats.append(detail)
        paid.update(info["origins"])
        index = battle["index_end"]
    return live,dead,index,combats


def _read(p,row):
    source,journal,at,seed,state = _opening(p,row)
    live,dead,index,pairs = state
    rules,graph = p.dp.movement,p.dp.graph
    reader = SimpleNamespace(second=p.second,mode=row["mode"],rp=row["rp"])
    opening = live,dead
    eligible,available = _near(live,rules),set()
    posted = []
    for i,r in enumerate(row["rounds"]):
        version = at.version
        orders,targets = r["orders"],r["targets"]
        journal.accept("AGAIN","REPEAT",version,CW=[])
        live,moves,report,used = _travel(live,rules,orders,pairs,eligible,available)
        journal.accept("MOVE","III.G.1",version+2,CW=orders)
        # Preserve the movement-close radius check across defender removal.
        continuing = eligible & _near(live,rules)
        occupied = {u["at"] for u in live.values() if u["side"]=="AX"}
        audit_p._menu(live,report,targets)
        journal.accept("DECLARE","III.G.3",version+4,CW=targets)
        locks = audit_n._lock(live,report,targets,journal,version)
        live,dead,index,combats = _combats(reader,rules,seed,index,live,dead,locks,
                                           r["combats"],journal,version)
        at = window_m.audit(graph,at,"combat" if targets else "quiet",r["edges"])
        rebuilt = dict(orders=orders,moves=moves,report=report,targets=targets,
                       combats=combats,edges=r["edges"])
        if i==0:
            _prefix(source,journal,rebuilt)
        opened = occupied-{u["at"] for u in live.values()}
        check(opened=={c["vacancy"]["at"] for c in combats if c["vacancy"]},"PURSUIT_VACANCY")
        advance = dict(available=sorted(available),eligible=sorted(eligible),
                       used=used,opened=sorted(opened))
        check(_same(r,rebuilt|dict(advance=advance)),"PURSUIT_ADVANCE")
        # A vacancy can be used only during the ensuing movement window.
        eligible,available = continuing & live.keys(),opened
        pairs = audit_n._pairs((c["info"] for c in combats),live)
        if i+1<len(row["rounds"]):
            sides = {u["side"] for u in live.values()}
            check(targets and "CW" in sides and ("AX" in sides or opened and eligible),
                  "PURSUIT_AFTER_END")
        posted.append(audit_p._for_ledger(combats))

    check(_same(row["before"],dict(units=live,removed=dead)),"PURSUIT_BEFORE")
    journal.accept("END","REPEAT",at.version,CW=[])
    at = window_m.audit(graph,at,"end",row["tail"])
    closing = movement.close(live,rules)
    journal.accept("ORGANIZE","III.C.1",at.version,AX=[],CW=[])
    check(journal.i==len(journal.events),"PURSUIT_EXTRA")
    finish = audit_l._finish(graph,at)
    check(_same(row["finish"],finish),"PURSUIT_FINISH")
    check(_same(row["closing"],dict(units=closing,removed=dead,index=index,
                                     cursor=finish["after"])),"PURSUIT_CLOSING")
    ledger = check_post_n.ledger(*opening,posted,closing,dead)
    check(_same(row["prisoners"],ledger),"PURSUIT_LEDGER")
    check(_same(row["hash"],audit_l._hash(row)),"PURSUIT_HASH")
    return row["hash"]


def verify(p,row):
    """Return the audited Q receipt hash or raise ValueError."""
    try:
        return _read(p,row)
    except (KeyError,TypeError,IndexError,AttributeError,ArithmeticError,RecursionError) as exc:
        raise ValueError("PURSUIT_SCHEMA") from exc
