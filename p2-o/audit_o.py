"""Independent reconstruction of the rejected prefix, both rulings and the resulting state."""
from types import SimpleNamespace

import audit_l
import audit_n
from audit_n import _move,_lock,_declare,_pairs
import check_battle_o
import check_post_m
import check_post_n
from custody import check,digest
import phase
from source_o import PROFILE
from window_k import _same
import window_m


def _source(p,row):
    number,mode = row["number"],row["mode"]
    check(type(number) is int and 1<=number<=len(p.halted) and mode in ("LOW","HIGH"),"SOURCE")
    old = p.halted[number-1]
    base = dict(id=f"retry_{number:03}_{mode}",name=old["name"],depth=old["depth"],profile=PROFILE,
                number=number,mode=mode,source=old["source"],interruption=digest(old))
    check(_same(base,{k:row[k] for k in base}),"RETRY_FORK")
    prefix = old["commands"]
    received = row["commands"]
    check(len(received)>len(prefix),"RETRY_TRUNCATED")
    for i,e in enumerate(prefix):
        check(_same({k:received[i][k] for k in e if k not in ("hash","prev")},
                    {k:e[k] for k in e if k not in ("hash","prev")}),"RETRY_HISTORY")
    retry = received[len(prefix)]
    check(retry["actor"]==old["actor"] and retry["id"]=="o"+str(retry["version"]) and
          _same({k:retry[k] for k in ("action","args")},old["rejected"]),"RETRY_COMMAND")
    combat = row["rounds"][0]["combats"][int(retry["action"]=="CLAIM")]["battle"]
    tag = {"UNRESOLVED_ORIGIN_ROUNDING":"ORIGIN","UNRESOLVED_COHESION_ROUNDING":"COHESION_CW",
           "UNRESOLVED_SPLIT_SURRENDER":"SURRENDER"}[old["reason"]]
    check(combat["index_start"]==old["index"] and combat["rulings"][0]==tag,"RETRY_TRIGGER")
    return base


def _claims(units,info,battle,actual):
    choices = {}
    for side in phase.BOTH:
        for plan in check_battle_o.choices(units,info,battle,side):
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
        original = locks[target]
        active = [k for k in original["attackers"] if k in live]
        check(active,"UNRESOLVED_VACANCY")
        origins = sorted({live[k]["at"] for k in active})
        prepaid = sorted(k for k,u in live.items() if u["at"] in paid.intersection(origins))
        shares = {k:min(live[k]["toe"],n) for k,n in original["shares"].items() if k in live}
        info = original|dict(attackers=active,origins=origins,prepaid=prepaid,shares=shares)
        battle = check_battle_o.read(p,seed,index,live,info)
        check(target==targets[-1] or battle["surrender"]!=["AX"],"UNRESOLVED_VACANCY_RP")
        claims = _claims(live,info,battle,c["claims"])
        journal.accept("CLAIM","III.G.3.f",version+11,**claims)
        live,dead = check_battle_o.post(live,dead,info,battle,claims,rules)
        check(_same(c,dict(info=info,battle=battle,claims=claims,units=live,removed=dead)),
              "FORK_COMBAT")
        index = battle["index_end"]
        paid.update(origins)
    at = window_m.audit(p.dp.graph,at,"combat" if targets else "quiet",r["edges"])
    check(_same(r,dict(orders=orders,moves=moves,report=report,targets=targets,
                       combats=combats,edges=r["edges"])),"FORK_ROUND")
    return at,(live,dead,index,_pairs(locks.values(),live))


def _read(p,row):
    check(type(row) is dict and row.keys()=={"id","profile","name","depth","source","rounds",
          "tail","finish","before","closing","commands","hash","prisoners","interruption","mode","number"},"FORK_SCHEMA")
    rounds = row["rounds"]
    check(type(rounds) is list and len(rounds)==1,"FORK_LIMIT")
    base = _source(p,row)
    pack = SimpleNamespace(**(vars(p)|dict(mode=row["mode"])))
    at,seed,state = audit_n._fork(pack,row|dict(profile=audit_n.PROFILE))
    opening = state[:2]
    journal = audit_n._Journal(row,at.version)
    journal.tip = digest(base)
    at,state = _round(pack,seed,journal,at,state,rounds[0])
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
    # Claims have been independently checked against the live counter. N's
    # ledger ceiling is the assigned share except for whole-unit surrender.
    posted = []
    for c in rounds[0]["combats"]:
        shares = c["info"]["shares"].copy()
        if len(c["battle"]["surrender"])==1:
            side, = c["battle"]["surrender"]
            shares.update({k:n for k,n,_ in c["claims"][side]})
        posted.append(c|dict(info=c["info"]|dict(shares=shares)))
    ledger = check_post_n.ledger(*opening,[dict(combats=posted)],closing,dead)
    check(_same(row["prisoners"],ledger),"PRISONER_LEDGER")
    check(_same(row["hash"],audit_l._hash(row)),"FORK_HASH")
    return row["hash"]


def verify(p,row):
    """Verify one JSON journal against source_o.load(), returning the final hash."""
    try:
        return _read(p,row)
    except (KeyError,TypeError,AttributeError,IndexError,ArithmeticError,RecursionError) as exc:
        raise ValueError("FORK_SCHEMA") from exc
