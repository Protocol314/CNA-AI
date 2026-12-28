"""Independent reconstruction of the P2-G closed development journals.

Only the trusted source context and secondary table readings are shared.
No call to play_g, the joint writer, the move resolver or the result engine.
"""
from copy import deepcopy
from fractions import Fraction

import audit_again
import audit_e
import audit_tail
import check_reserve_g
from custody import check,digest
import multi_g
import source_g

RESERVE_START = "ef11a1e7781fae865e2dcfb9eac0f458374fdec7d606ff08de5269abe907849e"
DUAL_START = "bac63cf4b15a19887c04805bbd60af6b9663b727be2c185d4f7d55520d7ef1fe"
DUAL_ASSIGN = "48cfebde2a29a2d62eca98f46c36b9f53f744b4fa77796fdbdddd218bc59cff6"


def same(x,y):
    check(digest(x)==digest(y),"JOURNAL_MISMATCH")


def _stationary(opening,item):
    seg = deepcopy(opening["segment"])
    a,b = seg["units"]
    check(a["engaged"]==["b"] and b["engaged"]==["a"] and
          a["repeat"] and not seg["obligations"] and not seg["advance"],"PAIR")
    c = deepcopy(opening["cursor"])
    plan = (("AX","RELEASE","REPEAT","ACK"),("AX","AGAIN","III.G","AGAIN"),
            ("ENGINE","NEXT","III.G.1","NEXT"),("AX","DONE","III.G.2","DONE"),
            ("ENGINE","CHECK","III.G.2",""),("JOINT","ACK","III.G.3","ACK"),
            ("AX","DECLARE","III.G.3",""))
    events = []
    for who,op,dest,edge in plan:
        events.append(dict(actor=who,action=op,node=c["node"],target=dest,choice=edge,
                           args=["h2"] if op=="DECLARE" else [],version=c["version"]+1))
        c.update(node=dest,version=c["version"]+1,cycle=c["cycle"]+int(op=="AGAIN"))
    same(item["prefix"],events)
    same(item["declared"],dict(segment=seg,cursor=c))


def _assignment(ctx,name,seed,x,template):
    opening,declared,raw = x["opening"],x["declared"],x["raw"]
    prices = ctx.pack.second["combat"]
    if name=="dual":
        check(digest(raw)==DUAL_ASSIGN,"DUAL_GENESIS")
        same(raw["prefix"],x["prefix"])
        same(declared,dict(cursor=raw["initial"]["cursor"],segment=raw["initial"]["segment"]))
        check(multi_g.audit(raw,x["assignment"],prices)==x["assignment_tip"],"JOINT")
        return deepcopy(x["assignment"][-1]["state"]["cursor"])
    if name in ("first","late"):
        initial = {k:opening[k] for k in ("segment","cursor")}
        check_reserve_g.verify(name,initial,x["prefix"],declared,template["movement"],prices["costs"])
    else:
        _stationary(opening,x)
    seg = deepcopy(declared["segment"])
    for u in seg["units"]:
        u.update(engaged=[],reserve="")
    a,b = seg["units"]
    check(a["at"]=="h"+str(int(b["at"][1:])-1),"ADJACENT")
    s = dict(cursor=declared["cursor"],segment=seg,toe=opening["toe"],
             orders=[dict(side="AX",kind="ASSAULT",units=["a"],target=b["at"])])
    cards = [dict(key=k,toe=n,kind="line",barrage=0,anti=0,assault=1,defense=1,
                  ammo=True,italian=False) for k,n in opening["toe"].items()]
    source = dict(template,id=name,seed=seed,cards=cards)
    item = dict(assignment=x["assignment"],assignment_hash=digest(raw))
    tip = digest([opening,x["prefix"],declared])
    return audit_tail.assignment(source,s,tip,item,ctx.pack.second)


def _combat(ctx,name,seed,refuse,declared,entry):
    """Reprice and roll each numbered target once against its own pair."""
    second = ctx.pack.second
    b,prices = second["result"],second["combat"]["costs"]
    h = entry["target"]
    suffix = "2" if h=="h9" else ""
    keys = {"a":"a"+suffix,"b":"b"+suffix}
    same(entry["keys"],keys)
    roster = {u["key"]:u for u in declared["segment"]["units"]}
    origins = {k:roster[key] for k,key in keys.items()}
    check(origins["b"]["at"]==h and origins["a"]["side"]=="AX" and origins["b"]["side"]=="CW","PAIR")
    units,shares = {},[]
    for k,u in origins.items():
        acct = u["account"]
        units[k] = dict(toe=u["defense"],spent=acct["spent"],cohesion=acct["cohesion"],
                        lost=0,captured=0,engaged=[],at=u["at"])
        shares.append([k,h,"CLOSE",u["defense"]])
    audit_again._pay(units["a"],origins["a"]["account"],prices["attack"])
    check(Fraction(units["b"]["spent"])+prices["defend"]<=origins["b"]["account"]["cpa"],"DEFENSE_LIMIT")
    log = []
    scenario = "engaged" if name=="series" else name
    draw = audit_again._roller(dict(id="G-"+scenario+"-"+h,seed=seed),declared["cursor"]["cycle"],log)
    mods = [audit_again._morale(second["morale"][str(units[k]["cohesion"])],draw("MORALE_"+side),b)
            for k,side in (("a","AX"),("b","CW"))]
    strength = dict(units={k:u|dict(maximum=12) for k,u in origins.items()},assignments=shares)
    diff = audit_e._calc(b,strength,mods[0]-mods[1])
    printed = audit_e.result(b,diff["column"],draw("CLOSE_AX"),draw("CLOSE_CW"))
    check(printed is not None,"TABLE_GAP")
    cost = prices["reduced" if diff["final"]<=prices["threshold"] else "defend"]
    audit_again._pay(units["b"],origins["b"]["account"],cost)
    n = 0 if refuse else printed["retreat"]
    losses = entry["result"]["losses"]
    audit_again._allocate(losses,units,["b"],printed,diff["column"]>=len(b["bands"]),n,draw,b)
    if printed["engaged"]:
        units["a"]["engaged"],units["b"]["engaged"] = ["b"],["a"]
    if n:
        rules = ctx.pack.movement
        foot = Fraction(rules["terrain"]["clear"][0])
        check(n<=3 and not origins["b"]["motor"],"CORRIDOR")
        for _ in range(n):
            audit_again._pay(units["b"],origins["b"]["account"],foot)
        units["b"]["at"] = "h"+str(int(h[1:])+n)
        units["a"]["cohesion"] = min(rules["bonus_limit"],units["a"]["cohesion"]+rules["vacate_gain"])
    expected = dict(rolls=log,differential=diff,result=printed,steps=n,losses=losses,
                    quotes={"a":prices["attack"],"b":cost},units=units)
    same(entry,dict(target=h,keys=keys,result=expected))
    return expected


def _after(ctx,name,seed,refuse,x,cursor):
    y = deepcopy(x["opening"])
    y["segment"] = seg = deepcopy(x["declared"]["segment"])
    roster = {u["key"]:u for u in seg["units"]}
    targets = ["h2","h9"] if name=="dual" else [roster["b"]["at"]]
    same(sorted(r["target"] for r in x["results"]),targets)
    seg.update(advance=[],obligations=[])
    y["contacts"] = []
    for entry in x["results"]:
        q = _combat(ctx,name,seed,refuse,x["declared"],entry)
        keys = entry["keys"]
        if q["steps"]:
            seg["advance"].append(entry["target"])
        for alias,k in keys.items():
            u,t = roster[k],q["units"][alias]
            if q["steps"] or not u["engaged"]:
                u["engaged"] = [keys[j] for j in t["engaged"]]
            u.update(defense=t["toe"],at=t["at"])
            u["account"].update(spent=t["spent"],cohesion=t["cohesion"])
            y["toe"][k] = t["toe"]
            loss = y["casualties"][k]
            loss["lost"] += t["lost"]
            loss["captured"] += t["captured"]
            check(t["toe"]+loss["lost"]+loss["armor"]==12 and loss["captured"]<=loss["lost"],"TOE")
        if not q["steps"] and not roster[keys["a"]]["engaged"]:
            y["contacts"].append(keys["a"])
    seg["advance"].sort()
    y["contacts"].sort()
    if name in ("first","late"):
        y["attacks"].append("ASSAULT")
    check(cursor["node"]=="III.G.3.f","CLOSE")
    y["cursor"] = cursor|dict(engaged=["AX"],version=cursor["version"]+1,node="III.G.4")
    same(x["after"],y)
    return y


def _verify(ctx,record):
    name,seed,refuse = record["id"],record["seed"],record["refuse"]
    template = source_g.get(ctx.f,"setups","engaged")
    check(name in ("first","late","dual","series","engaged") and type(refuse) is bool,"PROFILE")
    xs = record["cycles"]
    check(type(xs) is list and 1<=len(xs)<=(3 if name=="series" else 1),"COUNT")
    if name in ("series","engaged"):
        origin = digest(template)
        y = {k:v for k,v in template["initial"].items() if k not in
             ("checked","pending_marker","orders","trip","steps")}
        y["attacks"] = []
        same(seed,template["seed"])
    else:
        origin = DUAL_START if name=="dual" else RESERVE_START
        y = xs[0]["opening"]
        check(digest(y)==origin,"ORIGIN")
        same(seed,{"first":21,"late":22,"dual":17}[name])
    head = digest([source_g.PARENT,name,seed,origin,y])
    for x in xs:
        same(x["opening"],y)
        check(set(x)=={"previous","opening","prefix","declared","raw","assignment","assignment_tip",
                       "results","after","hash"} and x["previous"]==head and
              x["assignment"][-1]["hash"]==x["assignment_tip"],"CHAIN")
        c = _assignment(ctx,name,seed,x,template)
        y = _after(ctx,name,seed,refuse,x,c)
        head = digest({k:v for k,v in x.items() if k!="hash"})
        check(head==x["hash"],"HASH")
    c = y["cursor"]
    tail = []
    for op,dest in (("ACK","REPEAT"),("END","III.H")):
        c["version"] += 1
        tail.append(dict(node=c["node"],choice=op,target=dest,version=c["version"],actors=["AX"]))
        c["node"] = dest
    y["hold"] = "PHASE_END"
    y["segment"]["advance"] = []
    expected = dict(id=name,origin=origin,seed=seed,refuse=refuse,cycles=xs,tail=tail,closing=y)
    same(record,expected|dict(hash=digest(expected)))
    return record["hash"]


def verify(ctx,record):
    try:
        return _verify(ctx,record)
    except (TypeError,IndexError,KeyError,AttributeError,ArithmeticError,StopIteration) as exc:
        raise ValueError("AUDIT_SCHEMA") from exc
