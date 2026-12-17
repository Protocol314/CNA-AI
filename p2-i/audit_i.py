"""Check full P2-I traces from the secondary readings and the owner commands.

No live session, movement engine, cost quotation or loss allocator is used.
"""
from collections import Counter
from copy import deepcopy
from fractions import Fraction
from itertools import product
import re

import audit_e
import check_h
import check_lock_i
import check_route_i
from custody import check,digest
from fixtures_i import CASES,STOPS
from source_i import PROFILE


def same(a,b,key):
    check(digest(a)==digest(b),key)


def recalculate(p,raw,state):
    units = {}
    for v in state["segment"]["units"]:
        n = v["defense"]
        units[v["key"]] = dict(side=v["side"],at=v["at"],stack=v["stack"],size=v["size"],
                               maximum=n,toe=n,lost=0,captured=0,spent="0",cohesion=0,
                               engaged=[],assault=1,defense=1)
    shares = {k:n for k,_,role,n in state["assignments"] if role=="CLOSE"}
    weights = Counter()
    for k,n in shares.items():
        if units[k]["side"]=="AX":
            weights[units[k]["at"]] += n
    table = p.second["result"]
    rng = audit_e.Audit(dict(seed=raw["seed"],initial={"index":0}),table)
    rng.rolls = []
    mods = {side:check_h._adjust(p.second,0,rng.draw("MORALE_"+side)) for side in ("AX","CW")}
    diff = audit_e._calc(table,dict(units=units,assignments=state["assignments"]),mods["AX"]-mods["CW"])
    result = audit_e.result(table,diff["column"],rng.draw("CLOSE_AX"),rng.draw("CLOSE_CW"))
    b = dict(shares=shares,origins=sorted(weights),rolls=rng.rolls,
             levels={"AX":0,"CW":0},differential=diff)
    if result is None:
        return units,b,"UNRESOLVED_CRT_GAP"
    dice = {side:rng.draw("CAPTURE_"+side,1)[0] for side,tag in (("AX","a"),("CW","d"))
            if result["capt_"+tag]}
    b.update(result=result,dice=dice,weights=dict(weights))
    lost = -(-sum(weights.values())*result["loss_a"]//100)
    quotas = {at:Fraction(n*lost,sum(weights.values())) for at,n in weights.items()}
    if any(v.denominator!=1 for v in quotas.values()):
        return units,b,"UNRESOLVED_ORIGIN_ROUNDING"
    prices = p.second["combat"]["costs"]
    cost = prices["reduced"] if diff["final"]<=prices["threshold"] else prices["defend"]
    b.update(quotas={k:int(v) for k,v in quotas.items()},
             charges={k:(prices["attack"] if u["side"]=="AX" else cost)
                      for k,u in units.items() if u["at"] in weights or u["at"]=="x"})
    return units,b,""


def routes(p,units,b):
    distance = b["result"]["retreat"]
    plans = check_route_i.plans(units,tuple(b["origins"]),distance,p.dp.movement)
    held = any(u["at"]=="x" and k not in b["shares"] for k,u in units.items())
    allowed = [plan for plan in plans if not held or all(len(r)==distance for _,r in plan)]
    return allowed,len(plans)-len(allowed)


def _totals(table,units,b,plan):
    result = b["result"]
    diff = b["differential"]
    rates = table["rates"]
    # Keep the ordinary fraction unrounded while accumulating refusal
    # increments. Mixed distances in this profile require integral increments.
    base = Fraction(diff["raw_d"]*result["loss_d"],100)
    additional = {k:Fraction(b["shares"].get(k,0)*(result["retreat"]-len(path))*rates["refusal"],100)
                  for k,path in plan}
    total = base+sum(additional.values())
    defense = total.__ceil__() if diff["column"]>=len(table["bands"]) else int(total)
    minimum = {}
    if len({len(r) for _,r in plan})>1:
        check(all(n.denominator==1 for n in additional.values()),"REFUSAL_RATE")
        minimum = {k:int(v) for k,v in additional.items()}
    totals = {"AX":sum(b["quotas"].values()),"CW":defense}
    taken = {side:-(-totals[side]*table["prisoners"][die-1]//100) for side,die in b["dice"].items()}
    dp = {k:rates["dp"] if totals[u["side"]]*100>=rates["dp_pct"]*diff[
        "raw_a" if u["side"]=="AX" else "raw_d"] else 0 for k,u in units.items() if k in b["shares"]}
    return totals,taken,minimum,dp


def _partitions(keys,limits,total,prisoners,quota,units,minimum):
    """Direct Cartesian enumeration over bounded totals, not the engine recursion."""
    valid = set()
    blocked = 0
    domains = [range(minimum.get(k,0),min(total,limits[k])+1) for k in keys]
    for counts in product(*domains):
        if sum(counts)!=total:
            continue
        if quota and any(sum(n for k,n in zip(keys,counts) if units[k]["at"]==h)!=due
                         for h,due in quota.items()):
            continue
        shell = any(Fraction(units[k]["toe"]-n,units[k]["maximum"])<Fraction(1,2)
                    for k,n in zip(keys,counts))
        for captured in product(*(range(min(n,prisoners)+1) for n in counts)):
            if sum(captured)!=prisoners:
                continue
            if shell:
                blocked += 1
            else:
                valid.add(tuple((k,n,c) for k,n,c in zip(keys,counts,captured) if n))
    return valid,blocked


def choices(p,units,b,plan):
    totals,taken,minimum,penalty = _totals(p.second["result"],units,b,plan)
    choices,excluded = {},{}
    for side in ("AX","CW"):
        limits = {k:u["toe"] for k,u in units.items() if u["side"]==side and
                  (k in b["shares"] or u["at"]=="x")}
        choices[side],excluded[side] = _partitions(sorted(limits),limits,totals[side],
            taken.get(side,0),b["quotas"] if side=="AX" else {},units,minimum)
    return choices,excluded,penalty


def _commands(row,tip):
    commands = row["commands"]
    check(type(commands) is list and len(commands)==3,"COMMANDS")
    used = {(r["actor"],r["id"]) for r in row["assignment"]}
    claims = {}
    for i,e in enumerate(commands):
        actor,cmd,args = e["actor"],e["id"],e["args"]
        check(type(cmd) is str and re.fullmatch(r"[a-zA-Z0-9_-]{1,40}",cmd)
              and actor in ("AX","CW") and (actor,cmd) not in used and type(args) is list,"OWNER")
        used.add((actor,cmd))
        if i==0:
            check(actor=="CW" and all(type(x) is list and len(x)==2 and type(x[1]) is list
                  for x in args),"ROUTE_FORMAT")
            plan = tuple((k,tuple(r)) for k,r in args)
        else:
            check(actor not in claims and all(type(x) is list and len(x)==3 and type(x[0]) is str
                  and type(x[1]) is type(x[2]) is int for x in args),"OWNER_FORMAT")
            claims[actor] = tuple(map(tuple,args))
        expected = dict(id=cmd,version=10+i,prev=tip,actor=actor,action="CLAIM" if i else "ROUTES",args=args)
        tip = digest(expected)
        same(e,expected|dict(hash=tip),"COMMAND")
    return plan,claims


def _post(p,state,units,b,plan,claims,penalty):
    rules = p.dp.movement
    moves = check_route_i.steps(plan,rules)
    for k,n in b["charges"].items():
        units[k]["spent"] = str(n)
    for rows in claims.values():
        for k,n,c in rows:
            units[k].update(toe=units[k]["maximum"]-n,lost=n,captured=c)
    for step in moves:
        u = units[step["unit"]]
        u.update(at=step["to"],spent=str(Fraction(u["spent"])+Fraction(step["cp"])))
    vacant = all(u["at"]!="x" for u in units.values())
    attackers = sorted(k for k,u in units.items() if u["side"]=="AX")
    defenders = sorted(k for k,u in units.items() if u["side"]=="CW" and k in b["shares"])
    for k,dp in penalty.items():
        u = units[k]
        u["cohesion"] = -dp
        if vacant and k in attackers:
            u["cohesion"] = min(rules["bonus_limit"],rules["vacate_gain"]-dp)
        if b["result"]["engaged"]:
            u["engaged"] = defenders if k in attackers else attackers
    seg = deepcopy(state["segment"])
    seg["obligations"] = []
    for v in seg["units"]:
        unit = units[v["key"]]
        v.update(at=unit["at"],engaged=unit["engaged"],defense=unit["toe"])
        v["account"].update(cohesion=unit["cohesion"],spent=unit["spent"])
    # In these fixtures every remaining occupant of x after a stand
    # participated, and all traveled paths end outside all attack origins.
    contact = attackers if any(units[k]["at"]=="x" for k in defenders) and not b["result"]["engaged"] else []
    b.update(movement=moves,plan=[[k,list(path)] for k,path in plan],penalty=penalty,
             claims={side:list(map(list,rows)) for side,rows in claims.items()})
    return dict(segment=seg,units=units,vacated=vacant,contacts=contact,
                cursor=state["cursor"]|dict(node="III.H",version=16,engaged=["AX"]))


def _verify(p,row):
    name,rev,raw,events = row["id"],row["reverse"],row["raw"],row["assignment"]
    check(row["profile"]==PROFILE and type(rev) is bool,"PROFILE")
    opening = check_lock_i.verify(p,name,rev,raw,events)
    state = events[-1]["state"]
    units,b,why = recalculate(p,raw,state)
    fields = "id profile reverse raw assignment battle hash".split()
    if why:
        fields += ["reason","node","status"]
        check(STOPS.get(name)==why==row["reason"] and row["status"]=="UNRESOLVED"
              and row["node"]=="III.G.3.f" and not rev,"STOP")
    else:
        check(name in CASES,"SAMPLE")
        fields += ["commands","closing","edges"]
        legal,held = routes(p,units,b)
        b["routes"] = dict(available=len(legal),unresolved=held)
        plan,claims = _commands(row,digest([PROFILE,name,rev,opening,b]))
        check(plan in legal,"ROUTE")
        allowed,excluded,penalty = choices(p,units,b,plan)
        check(all(claims[k] in allowed[k] for k in ("AX","CW")),"CLAIMS")
        b["excluded"] = excluded
        same(row["closing"],_post(p,state,units,b,plan,claims,penalty),"LEDGER")
        edges = [dict(node=n,choice=c,target=t,version=i,actors=["AX"])
                 for i,(n,c,t) in enumerate((("III.G.3.f","ASSAULT","III.G.4"),
                                              ("III.G.4","ACK","REPEAT"),("REPEAT","END","III.H")),14)]
        same(row["edges"],edges,"EDGES")
    same(row["battle"],b,"RESULT")
    same(sorted(row),sorted(fields),"FIELDS")
    check(row["hash"]==digest({k:v for k,v in row.items() if k!="hash"}),"HASH")
    return row["hash"]


def verify(p,row):
    try:
        return _verify(p,row)
    except (KeyError,TypeError,AttributeError,IndexError,RecursionError,ArithmeticError) as exc:
        raise ValueError("SCHEMA") from exc
