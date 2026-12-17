"""Secondary reading, independent roster and complete equal-distance path product.

The checking process needs no J session, organization engine, allocator,
retreat transition, or primary combat result reader.
"""
from collections import Counter
from copy import deepcopy
from fractions import Fraction
from itertools import product
import re

import audit_i
from audit_i import same
import check_lock_j
import check_route_i
from custody import check,digest
from prepare_j import CASES
from source_j import PROFILE


def _plans(units,n,rules):
    live = sorted(k for k,u in units.items() if u["at"]=="x")
    paths = (("e1","e2","E")[:n],("n1","n2","N")[:n]) if n else ((),)
    plans = []
    for routes in product(paths,repeat=len(live)):
        load,companies = Counter(),Counter()
        for k,u in units.items():
            if u["at"]!="x":
                load[u["at"]] += u["stack"]
        for k,route in zip(live,routes):
            for h in route:
                load[h] += units[k]["stack"]
                companies[h] += units[k]["size"]=="company"
        if max(load.values())<=rules["terrain"]["clear"][3] and all(
                c<=rules["company_max"] for c in companies.values()):
            plans.append(tuple(zip(live,routes)))
    return tuple(sorted(plans))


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
        if i==2:
            check(actor=="CW" and all(type(x) is list and len(x)==2 and type(x[1]) is list
                  for x in args),"ROUTE_FORMAT")
            plan = tuple((k,tuple(r)) for k,r in args)
        else:
            check(actor not in claims and all(type(x) is list and len(x)==3 and type(x[0]) is str
                  and type(x[1]) is type(x[2]) is int for x in args),"OWNER_FORMAT")
            claims[actor] = tuple(map(tuple,args))
        expected = dict(id=cmd,version=10+i,prev=tip,actor=actor,action="ROUTES" if i==2 else "CLAIM",args=args)
        tip = digest(expected)
        same(e,expected|dict(hash=tip),"COMMAND")
    return plan,claims


def _post(p,state,units,b,plan,claims):
    rules = p.dp.movement
    initial = _plans(units,b["distance"],rules)
    # Retain the original, committed denominator even for counters lost in full.
    full = [(k,range(b["distance"])) for k in units if units[k]["at"]=="x"]
    due,taken,_,penalty = audit_i._totals(p.second["result"],units,b,full)
    removed = {}
    for k,cp in b["charges"].items():
        units[k].update(spent=str(cp),cohesion=-penalty[k])
    for side,rows in claims.items():
        check(sum(n for _,n,_ in rows)==due[side] and
              sum(c for _,_,c in rows)==taken.get(side,0),"TOTAL")
        by_origin = Counter()
        prev = ""
        for k,n,c in rows:
            u = units[k]
            check(k>prev and k in b["shares"] and u["side"]==side
                  and 0<=c<=n and 0<n<=b["shares"][k],"LOSS")
            prev = k
            by_origin[u["at"]] += n
            u.update(toe=u["maximum"]-n,lost=n,captured=c)
            if n==u["maximum"]:
                removed[k] = units.pop(k)
            elif Fraction(n,u["maximum"])>Fraction(1,2):
                u.update(size="company",stack=0)
        if side=="AX":
            check(by_origin==Counter(b["quotas"]),"ORIGIN")
    plans = _plans(units,b["distance"],rules)
    check(plan in plans,"CAPACITY")
    moves = check_route_i.steps(plan,rules)
    for step in moves:
        u = units[step["unit"]]
        u.update(at=step["to"],spent=str(Fraction(u["spent"])+Fraction(step["cp"])))
    vacant = all(u["at"]!="x" for u in units.values())
    attackers = sorted(k for k,u in units.items() if u["side"]=="AX")
    defenders = sorted(k for k,u in units.items() if u["side"]=="CW" and k in b["shares"])
    for k in attackers+defenders:
        if vacant and k in attackers:
            units[k]["cohesion"] = min(rules["bonus_limit"],rules["vacate_gain"]-penalty[k])
        if b["result"]["engaged"]:
            units[k]["engaged"] = defenders if k in attackers else attackers
    seg = deepcopy(state["segment"])
    seg["obligations"] = []
    seg["units"] = [v for v in seg["units"] if v["key"] not in removed]
    for v in seg["units"]:
        u = units[v["key"]]
        v.update(at=u["at"],engaged=u["engaged"],defense=u["toe"],size=u["size"],stack=u["stack"])
        v["account"].update(cohesion=u["cohesion"],spent=u["spent"])
    contact = attackers if not vacant and not b["result"]["engaged"] else []
    b.update(movement=moves,plan=[[k,list(path)] for k,path in plan],penalty=penalty,
             capacity=dict(before=len(initial),after=len(plans),prior=digest(initial),current=digest(plans)),
             claims={side:list(map(list,rows)) for side,rows in claims.items()})
    return dict(segment=seg,units=units,removed=removed,vacated=vacant,contacts=contact,
                cursor=state["cursor"]|dict(node="III.H",version=16,engaged=["AX"]))


def verify(p,row):
    try:
        name,rev,raw,events = row["id"],row["reverse"],row["raw"],row["assignment"]
        check(row["profile"]==PROFILE and type(rev) is bool,"PROFILE")
        opening = check_lock_j.verify(p,name,rev,raw,events)
        state = events[-1]["state"]
        units,b,why = audit_i.recalculate(p,raw,state)
        check(not why,why)
        b["distance"] = 0 if CASES[name].stand else b["result"]["retreat"]
        plan,claims = _commands(row,digest([PROFILE,name,rev,opening,b]))
        same(row["closing"],_post(p,state,units,b,plan,claims),"LEDGER")
        edges = [dict(node=n,choice=c,target=t,version=i,actors=["AX"])
                 for i,(n,c,t) in enumerate((("III.G.3.f","ASSAULT","III.G.4"),
                                              ("III.G.4","ACK","REPEAT"),("REPEAT","END","III.H")),14)]
        same(row["edges"],edges,"EDGES")
        same(row["battle"],b,"RESULT")
        fields = "id profile reverse raw assignment battle hash commands closing edges".split()
        same(sorted(row),sorted(fields),"FIELDS")
        check(row["hash"]==digest({k:v for k,v in row.items() if k!="hash"}),"HASH")
        return row["hash"]
    except (KeyError,TypeError,AttributeError,IndexError,RecursionError,ArithmeticError) as exc:
        raise ValueError("SCHEMA") from exc
