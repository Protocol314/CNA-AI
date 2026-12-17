"""Independent reconstruction of the shared ledger from B readings and seat commands."""
from copy import deepcopy
from fractions import Fraction
import re

import bridge
import check_h
from custody import check,digest
from fixtures_h import CASES,TARGETS
import source_h
import split_h


def same(actual,expected,key):
    check(digest(actual)==digest(expected),key)


def _opening(p,row):
    name,rev,plan = row["id"],row["reverse"],row["plan"]
    seed,left,x,y,screen,early = CASES[name]
    if plan is not None:
        check(name=="shared" and type(plan) is list and len(plan)==3 and
              all(type(i) is int for i in plan),"PLAN")
        left,x,y = plan
    raw,events = row["raw"],row["assignment"]
    check(row["profile"]==source_h.PROFILE and raw["id"]==name and raw["seed"]==seed and
          raw["graph_hash"]==p.dp.graph.hash and type(rev) is bool,"SOURCE")
    same(raw["movement"],p.dp.movement,"MOVEMENT")
    same(raw["readings"],bridge.PINS,"PINS")
    check(raw["anchor"]==bridge.PARENT,"ANCHOR")
    same(sorted(raw),sorted("id profile parent anchor graph_hash readings parent_tip parent_state seed traits orders duties initial movement tiles".split()),"GENESIS")
    initial = raw["initial"]
    same(sorted(initial),sorted("cursor segment waiting stance barrage pinned spent assignments probes quotes settled index hold".split()),"INITIAL")
    seg = initial["segment"]
    same(sorted(seg),sorted("units pending stopped moved current obligations surrendered vacated advance rail_start trains railed".split()),"BOARD")
    roster = list("asgbc"+("t" if screen else ""))
    same([r["key"] for r in seg["units"]],roster,"UNITS")
    same([r["key"] for r in raw["traits"]],roster,"CARDS")
    for unit in seg["units"]:
        k = unit["key"]
        active = k in "asg"
        expected = dict(key=k,side="AX" if active else "CW",at="o" if active else
                        {"b":"x","c":"y","t":"join"}[k],account=dict(cpa=18,spent="0",cohesion=0,training=False),
                        motor=False,kind="line",size="battalion" if active else "brigade",
                        stack=1 if active else 3 if k=="t" else 2,defense=0 if k=="g" else 12,
                        combat=True,attached=False,engaged=[],fighting=False,on_route=False,voluntary="0",
                        breakdown="0",repeat=True,reserve="",building=False,german=False,parent="",
                        assigned=False,remaining_size="")
        same(unit,expected,"COUNTER")
    same([e["id"] for e in events],["auto0","split0","split1","split2","split3","auto5",
                                   "split4","split5","split6","auto9"],"SCRIPT")
    tip = split_h.audit(raw,events,p.second["combat"])
    state = events[-1]["state"]
    check(state["hold"]=="CLOSE_HANDOFF" and not state["pinned"],"UNRESOLVED_SEP_033_1")
    pair = ["CW","AX"] if rev else ["AX","CW"]
    same([e["actor"] for e in events if e["actor"]!="ENGINE"],pair+pair+["CW"]+pair,"PAIR")
    same(state["barrage"],[["g",early,1]] if early else [],"SUPPORT")
    check(1<=left<=11 and min(x,y)>=0 and x+y<=12,"COUNTS")
    matrix = [["a","x","CLOSE",left],["a","y","CLOSE",12-left],["g","","WITHHOLD",1],
              ["b","x","CLOSE",12],["c","y","CLOSE",12]]
    if screen:
        matrix.append(["t","","WITHHOLD",12])
    for h,n in (("x",x),("y",y),("",12-x-y)):
        if n:
            matrix.append(["s",h,"CLOSE" if h else "WITHHOLD",n])
    same(state["assignments"],sorted(matrix),"ASSIGNMENT")
    return state,digest([source_h.PROFILE,name,rev,plan,tip]),early


def _commands(row,tip):
    commands = row["commands"]
    check(type(commands) is list and len(commands)==5,"COUNT")
    used = {(e["actor"],e["id"]) for e in row["assignment"]}
    for i,(actor,action) in enumerate((("AX","ORDER"),("CW","PATH"),("AX","CLAIM"),
                                       ("CW","PATH"),("AX","CLAIM"))):
        event = commands[i]
        cmd = event["id"]
        check(type(cmd) is str and re.fullmatch(r"[a-zA-Z0-9_-]{1,40}",cmd)
              and (actor,cmd) not in used and type(event["args"]) is list,"ID")
        used.add((actor,cmd))
        expected = dict(prev=tip,id=cmd,actor=actor,action=action,version=10+i,args=event["args"])
        tip = digest(expected)
        same(event,expected|dict(hash=tip),"WINDOW")
    order = commands[0]["args"]
    check(order in (["x","y"],["y","x"]),"ORDER")
    return order


def _losses(units,shares,owed,h,claims):
    n,taken = owed["CW"]
    entries = dict(AX=claims,CW=[[TARGETS[h],n,taken]] if n else [])
    for side,rows in entries.items():
        prior = ""
        total = prisoners = 0
        for r in rows:
            check(type(r) is list and len(r)==3,"ENTRY")
            k,l,c = r
            check(k>prior and k in shares and units[k]["side"]==side and
                  type(l) is type(c) is int and 0<l<=shares[k] and 0<=c<=l,"CLAIM")
            prior = k
            total += l
            prisoners += c
            u = units[k]
            u["lost"] += l
            u["captured"] += c
            u["toe"] -= l
            check(0<u["toe"]==u["maximum"]-u["lost"] and u["captured"]<=u["lost"]
                  and (u["size"]!="brigade" or 2*u["toe"]>=u["maximum"]),"BALANCE")
        same([total,prisoners],owed[side],"AMOUNT")
    return entries


def _post(p,units,h,shares,path,computed):
    for k,n in computed["charges"].items():
        units[k]["spent"] = str(Fraction(units[k]["spent"])+n)
    for k,n in computed["penalty"].items():
        u = units[k]
        u["cohesion"] -= n
        if computed["result"]["engaged"]:
            others = {j for j in shares if units[j]["side"]!=u["side"]}
            u["engaged"] = sorted(set(u["engaged"])|others)
        if path and u["side"]=="AX":
            u["cohesion"] = min(p.dp.movement["bonus_limit"],u["cohesion"]+p.dp.movement["vacate_gain"])
    steps = []
    k = TARGETS[h]
    unit = units[k]
    price = p.dp.movement["terrain"]["clear"][0]
    for tile in path:
        steps.append(dict(unit=k,origin=unit["at"],to=tile,cp=str(price),way="",bp="0"))
        unit.update(at=tile,spent=str(Fraction(unit["spent"])+price))
    check(all(Fraction(u["spent"])<=18 for u in units.values()),"OVERAGE")
    return steps


def _verify(p,row):
    origin,tip,early = _opening(p,row)
    order = _commands(row,tip)
    segment = deepcopy(origin["segment"])
    units = {}
    for unit in segment["units"]:
        k = unit["key"]
        maximum = 1 if k=="g" else 12
        units[k] = dict(side=unit["side"],at=unit["at"],maximum=maximum,toe=maximum,
                        lost=0,captured=0,spent="0",cohesion=0,engaged=[],
                        stack=unit["stack"],size=unit["size"],assault=1,defense=1)
    paid,vacated,results = {},[],[]
    for i,h in enumerate(order):
        shares = {k:n for k,at,role,n in origin["assignments"] if at==h and role=="CLOSE"}
        path,claim = [e["args"] for e in row["commands"][1+2*i:3+2*i]]
        computed = check_h.calculate(p.second,row["raw"]["seed"],h,units,shares,path,early,paid)
        claims = _losses(units,shares,computed["owed"],h,claim)
        movement = _post(p,units,h,shares,path,computed)
        results.append(dict(**computed,target=h,shares=shares,claims=claims,movement=movement,
                            path=path,balance=digest(units)))
        paid.update(computed["charges"])
        if path:
            vacated.append(h)
    same(row["results"],results,"RESULTS")
    for unit in segment["units"]:
        u = units[unit["key"]]
        unit.update(at=u["at"],engaged=u["engaged"],defense=0 if unit["key"]=="g" else u["toe"])
        unit["account"].update(spent=u["spent"],cohesion=u["cohesion"])
    segment["obligations"] = []
    cursor = origin["cursor"]|dict(node="III.H",version=18,engaged=["AX"])
    closing = dict(segment=segment,cursor=cursor,units=units,paid=paid,vacated=vacated)
    same(row["closing"],closing,"CLOSING")
    edges = [dict(node=n,choice=c,target=t,version=i,actors=["AX"])
             for i,(n,c,t) in enumerate((("III.G.3.f","ASSAULT","III.G.4"),
                                          ("III.G.4","ACK","REPEAT"),("REPEAT","END","III.H")),16)]
    same(row["edges"],edges,"EDGES")
    fields = "id profile reverse plan raw assignment commands results edges closing".split()
    same(sorted(row),sorted(fields+["hash"]),"SCHEMA")
    check(digest({k:row[k] for k in fields})==row["hash"],"HASH")
    return row["hash"]


def verify(p,row):
    try:
        return _verify(p,row)
    except (KeyError,TypeError,IndexError,AttributeError,RecursionError,ArithmeticError) as exc:
        raise ValueError("MALFORMED") from exc
