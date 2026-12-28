"""Independent result reader and reconstruction of the entire K menu."""
from copy import deepcopy
import re

import audit_i
import check_lock_k
import check_loss_k
import check_stage_k
from custody import check,digest
import phase
from prepare_k import ALL,STOPS
from source_k import PROFILE
import window_k


def read(p,row):
    name,rev = row["id"],row["reverse"]
    check(type(rev) is bool and row["profile"]==PROFILE and type(name) is str and name in ALL,"PROFILE")
    opening = check_lock_k.verify(p,name,rev,row["raw"],row["assignment"])
    units,b,why = audit_i.recalculate(p,row["raw"],row["assignment"][-1]["state"])
    check(not why,why)
    menu,excluded = check_loss_k.catalog(p,name,units,b)
    check(digest(excluded)==digest(row["excluded"]),"EXCLUSIONS")
    basic = {k:row[k] for k in ("id","profile","reverse","raw","assignment","excluded")}
    return basic,units,b,menu,digest([PROFILE,name,rev,opening,b,excluded])


def _action(cmd,version,side,verb,args,prev):
    check(type(cmd) is str and re.fullmatch("[a-zA-Z0-9_-]{1,40}",cmd),"ID")
    e = dict(id=cmd,version=version,actor=side,action=verb,args=args,prev=prev)
    return e|dict(hash=digest(e))


def _done(row):
    return row|dict(hash=digest(row))


def rebuild(p,info,index,route,organize,ids=("k0","k1","k2","k3"),flip=False,events=None):
    raw,units,b,menu,tip = info
    name = raw["id"]
    if name in STOPS:
        check(not raw["reverse"] and not flip,"STOP_ORDER")
        raw = raw|dict(reason=STOPS[name],status="UNRESOLVED")
        if name!="duty":
            check(not menu and STOPS[name] in {r["reason"] for r in raw["excluded"]},"STOP")
            return _done(raw|dict(battle=b,node="III.G.3.f"))
    order,claims,fields,plans = menu[index]
    plan = plans[route]
    state = raw["assignment"][-1]["state"]
    payload = [("AX",list(map(list,claims["AX"]))),("CW",order)]
    if flip:
        payload.reverse()
    payload.append(("CW",[[k,list(r)] for k,r in plan]))
    commands = []
    used = {(e["actor"],e["id"]) for e in raw["assignment"]}
    for i,(side,args) in enumerate(payload):
        check((side,ids[i]) not in used,"DUPLICATE")
        used.add((side,ids[i]))
        e = _action(ids[i],10+i,side,"CLAIM" if i<2 else "ROUTES",args,tip)
        tip = e["hash"]
        commands.append(e)
    battle = b|fields
    end = check_loss_k.post(p,state,deepcopy(units),battle,plan,claims)
    edges = [dict(node=n,choice=c,target=t,version=i,actors=["AX"])
             for i,(n,c,t) in enumerate((("III.G.3.f","ASSAULT","III.G.4"),
                                          ("III.G.4","ACK","REPEAT"),("REPEAT","END","III.H")),14)]
    result = dict(battle=battle,edges=edges,closing=end)
    cursor = phase.Cursor(**(end["cursor"]|dict(engaged=("AX",))))
    if events is None:
        events = window_k.trace(p.dp.graph,cursor)
    entry = window_k.audit(p.dp.graph,cursor,events)
    lot = ALL[name].lot
    if name=="duty":
        try:
            check_stage_k.build(p,end,lot,[])
        except ValueError as exc:
            check(str(exc)==STOPS["duty"],"DUTY")
        else:
            raise ValueError("MISSING_DUTY")
        check(events[8]["target"]=="III.G.2","WINDOW")
        return _done(raw|result|dict(commands=commands,node="III.G.2",prefix=events[:9]))
    snaps = check_stage_k.build(p,end,lot,[])
    lot_input = dict(owner="CW",at=lot,amount=2,recipient="b",trained=True,
                     assignment="PREPAID_FIXTURE") if lot else None
    draft = dict(source=digest(end),lot=lot,opening_stock=lot_input,events=events,snapshots=snaps)
    tip = digest([tip,result,draft])
    check(("CW",ids[3]) not in used,"DUPLICATE")
    commands.append(_action(ids[3],entry.version,"CW","ORGANIZE",organize,tip))
    if organize:
        draft["snapshots"] = check_stage_k.build(p,end,lot,organize)
    after = events[-1]["after"]|dict(node="III.C",version=entry.version+2)
    finish = dict(node="III.C.1",target="III.C",choice="ACK",actors=["AX","CW"],
                  version=entry.version+2,after=after)
    return _done(raw|result|dict(commands=commands,follow=draft|dict(finish=finish)))


def verify(p,row):
    try:
        info = read(p,row)
        if row["id"] in STOPS:
            expected = rebuild(p,info,0,-1,[])
        else:
            commands = row["commands"]
            check(type(commands) is list and len(commands)==4,"COMMANDS")
            flip = commands[0]["actor"]=="CW"
            cw = commands[0 if flip else 1]["args"]
            menu = info[3]
            choice = next(i for i,r in enumerate(menu) if digest(cw)==digest(r[0]))
            idx = next(i for i,plan in enumerate(menu[choice][-1])
                       if digest(plan)==digest(commands[2]["args"]))
            action = commands[3]["args"]
            check(type(action) is list and digest(action) in (digest([]),digest(["b",2])),"REBUILD")
            expected = rebuild(p,info,choice,idx,action,tuple(e["id"] for e in commands),flip,
                               row["follow"]["events"])
        check(digest(row)==digest(expected),"TRACE")
        return expected["hash"]
    except (KeyError,TypeError,AttributeError,IndexError,StopIteration,RecursionError,ArithmeticError) as exc:
        raise ValueError("SCHEMA") from exc


def prior_windows(p):
    outcomes = []
    for row in p.parent["episodes"]:
        entry = dict(id=row["id"],source=row["hash"])
        try:
            stage = check_stage_k.build(p,row["closing"],"",[])
        except ValueError as exc:
            check(str(exc) in ("UNRESOLVED_OPEN_DUTY","UNRESOLVED_CW_DUTY"),"INHERITANCE")
            entry.update(status=str(exc))
        else:
            entry.update(status="QUIET_ELIGIBLE",node="III.C.1",opening=digest(stage["opening"]))
        outcomes.append(entry)
    return outcomes
