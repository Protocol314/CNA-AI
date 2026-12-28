"""FC. The opening roll at one selected front of an authenticated assignment."""
from copy import deepcopy
from dataclasses import asdict

from . import accounts,corrected,encounter,front_commitment as fb,initial,morale
from . import opening_grades as grades,opening_march,opening_ready
from .kernel import canonical,digest,integer,require,token


name="FC/front-outcome-v1"
_PRICES=("attack","probe","defend","defend_probe","threshold","reduced","refund","probe_worse_than")
_LIMITS=("bonus_limit","collapse","idle_gain","vacate_gain","static_cpa")
_INVERSE={"down":"up","up":"down","":""}


def _grade(group,head,active):
    """Drop nonparticipants, keeping the HQ links used by the active battalions."""
    require(active and active<=group.keys() and head in group,"FC_ACTIVE")
    used=set()
    for uid in active:
        k=uid
        route=set()
        while k!=head:
            require(k in group and k not in route,"FC_ANCESTRY")
            route.add(k)
            k=group[k]["attached"]
        used.update(route)
    used.add(head)
    results={}
    for level in ("battalion","brigade","division"):
        for k in sorted(used):
            u=group[k]
            if u["level"]!=level:
                continue
            if level=="battalion":
                require(k in active and u["kind"]=="line","FC_TROOP")
                shell=grades._individual(u)
            else:
                children=sorted(x for x in used if group[x]["attached"]==k)
                require(children and u["kind"]=="hq" and k not in active
                        and all(x in results for x in children),"FC_HEAD")
                shell,_,_=grades._hq(u,children,group,results)
            require(shell is False,"UNRESOLVED_FC_SHELL")
            results[k]=dict(active=True,shell=False)
    require(results.keys()==used and group[head]["attached"] is None,"FC_ROOT")
    return group[head]["level"]


def _rating(q,k):
    a=q["arrival"]["units"][k]["morale"]
    require(type(a) is list and len(a)==2 and type(a[0]) is type(a[1]) is int
            and a[0]==a[1],"UNRESOLVED_FC_TRAINING")
    return a[0]


def _site(q,p,at,book):
    rows=q["base"]["units"]
    units={k:u for k,u in q["army"]["units"].items() if u["at"]==at}
    heads={rows[k]["controller"] for k in units}
    require(len(heads)==1,"UNRESOLVED_FC_HEADS")
    head,=heads
    active={k for k,u in p["units"].items() if u["origin"]==at}
    grade=_grade(units,head,active)
    formation={}
    for k,u in sorted(units.items()):
        pace=q["loads"]["units"][k]["pace"]
        require(integer(pace,1) and u["side"]=="AX" and not u["holds"]
                and k not in q["base"]["special"],"UNRESOLVED_FC_SPECIAL")
        _rating(q,k)
        formation[k]=pace
    obstacle,_=p["entry"]["support"][at]["border"]
    edge=_INVERSE[obstacle]
    return dict(head=head,grade=grade,base=_rating(q,head),pace=formation,
                edge=edge,terrain=book["shifts"][edge])


def _grid(t,rules,chart):
    fields={"faces","low_row","high_row","surrender_row","forced_row","min_morale",
            "max_morale","fallback","ratio"}
    require(rules.keys()==fields and all(type(n) is int for n in rules.values())
            and rules["low_row"]<=rules["forced_row"]<=rules["surrender_row"]<0<=rules["high_row"]
            and rules["min_morale"]<=0<rules["max_morale"] and rules["ratio"]>0
            and rules["fallback"]<0 and 2<=rules["faces"]<=9,"FC_MORALE_RULES")
    faces=rules["faces"]
    for k in chart:
        require(str(int(k))==k and rules["low_row"]<=int(k)<=rules["high_row"],"FC_LEVEL")
        morale.raw(chart,int(k),[1,1],faces)
    require(integer(t["ratio"],2) and integer(t["shift"],1) and integer(t["divisor"],2)
            and type(t["sizes"]) is list and all(integer(x) and x<=100 for x in t["loss"])
            and all(integer(x) and x<=100 for x in t["prisoners"]),"FC_SCALE")
    seen=set()
    rank=("company","battalion","brigade","brigade2","brigade3","division")
    for big,small,n in t["sizes"]:
        require(big in rank and small in rank and rank.index(big)>rank.index(small)
                and integer(n,1) and (big,small) not in seen,"FC_SIZES")
        seen.add((big,small))
    cols=t["columns"]
    encounter.clash["_bands"](cols)
    for row in cols:
        for role in ("attack","defend"):
            encounter.clash["_caps"](row[role],t)
        moves=row["retreat"]
        require(type(moves) is list and len(moves)==3,"FC_DISTANCE")
        for events in [row["engage"],row["capt_a"],row["capt_d"],*moves]:
            require(type(events) is list and all(integer(x,2) and x<=faces*2 for x in events)
                    and len(set(events))==len(events),"FC_SUM")
        require(len(set().union(*moves))==sum(map(len,moves)),"FC_RETREAT")
    for col,role,lo,hi in t["gaps"]:
        require((col is None or type(col) is int) and col in {r["lo"] for r in cols}
                and role in ("attack","defend") and all(integer(x) and 1<=x//10<=faces
                and 1<=x%10<=faces for x in (lo,hi)) and lo<=hi,"FC_GAP")


def _check_book(book):
    require(book.keys()=={"close","certificate","chart","rules","cost","shifts","proof"}
            and initial._hash(book["proof"]),"FC_BOOK")
    t=book["close"]
    cert=book["certificate"]
    _grid(t,book["rules"],book["chart"])
    corrected.verify(t,cert,expected=digest(cert))
    require(t["columns"][-1]["hi"] is None and len(t["prisoners"])==book["rules"]["faces"]
            and type(book["chart"]) is dict and book["shifts"].keys()==set(_INVERSE)
            and all(type(i) is int for i in book["shifts"].values())
            and book["shifts"][""]==0,"FC_TABLE")
    c=book["cost"]
    require(set(c)==set(_PRICES) and all(type(x) is int for x in c.values())
            and c["attack"]>=c["probe"]>0 and c["defend"]>c["reduced"]>0
            and c["threshold"]<0 and c["threshold"]+1==c["probe_worse_than"]
            and c["defend"]-c["reduced"]==c["refund"]==c["defend_probe"],"FC_COST")


def _context(v,plan,proof):
    book=v["book"]
    _check_book(book)
    a=v["commitment"]["approach"]
    q=a["source"]["source"]
    e=plan["entry"]
    k=e["member"]
    require(book["cost"]["threshold"]==plan["threshold"]
            and book["close"]["divisor"]==plan["scale"]
            and q["army"]["units"][k]["attached"] is None
            and q["army"]["units"][k]["assigned"] is None
            and not set(q["base"]["special"].values())&set(plan["targets"]),"FC_SOURCE")
    limits={i:a["rules"][i] for i in _LIMITS}
    sites={at:_site(q,plan,at,book) for at in plan["targets"]}
    return dict(proof=proof,commit=plan,book=deepcopy(book),limits=limits,sites=sites,
                base=_rating(q,k),strict="UNRESOLVED",activated=False)


def _validate(p):
    require(opening_ready._sealed(p) and p["strict"]=="UNRESOLVED" and p["activated"] is False
            and initial._hash(p["proof"]),"FC_PLAN")
    t=p["commit"]
    fb.opening(t,expected=t["seal"])
    r=p["receipt"]
    require(opening_ready._sealed(r) and r["plan"]==t["seal"] and r["prior"]==t["prior"]
            and r["status"]=="BASIC" and not r["report"]["failed"]
            and canonical(r["report"])==canonical(fb._judge(t,r["parts"]))
            and r["activated"] is False and r["strict"]=="UNRESOLVED"
            and r["supply"]==t["supply"] and r["fuel"]==t["fuel"]
            and p["sites"].keys()==set(t["targets"]),"FC_RECEIPT")
    _check_book(p["book"])
    _lineup(p)
    _debit(p)


def _lineup(p,*,chosen=None):
    t=p["commit"]
    c=p["book"]["cost"]
    require(c["threshold"]==t["threshold"] and p["book"]["close"]["divisor"]==t["scale"]
            and type(p["base"]) is int,"FC_RULE")
    seen={t["member"]}
    for at,site in p["sites"].items():
        must={k for k,u in t["units"].items() if u["origin"]==at}|set(t["rear"][at])
        pace=site["pace"]
        feature=t["entry"]["support"][at]["border"][0]
        require(site["edge"]==_INVERSE[feature] and type(site["terrain"]) is int
                and site["terrain"]==p["book"]["shifts"][site["edge"]]
                and site["grade"] in ("battalion","brigade","division")
                and type(site["base"]) is int and must<=pace.keys() and site["head"] in pace
                and set(pace).isdisjoint(seen) and all(token(k) for k in pace)
                and all(integer(n,c["defend"]) for n in pace.values()),"UNRESOLVED_FC_SITE")
        level=p["book"]["rules"]
        require(all(level["min_morale"]<=i<=level["max_morale"] for i in (p["base"],site["base"])),
                "FC_RATING")
        if "receipt" in p and (chosen is None or chosen==at):
            toe=p["receipt"]["report"]["fronts"][at]["toe"]
            full=t["units"][t["member"]]["steps"]
            small=grades._individual(dict(kind="line",current=toe,maximum=full))
            unit="company" if small else "battalion"
            encounter.clash["_size"](unit,site["grade"],p["book"]["close"])
        seen.update(pace)


def _plan(context,cp):
    receipt=fb._inspect(context["commit"],cp,expected=digest(cp))
    require(receipt["status"]=="BASIC" and cp["record"]["cursor"]==0,"FC_MISSING")
    p=deepcopy(context)|dict(receipt=receipt)
    p["seal"]=digest(p)
    _validate(p)
    return p


def bind(v,cp,*,expected):
    require(type(v) is dict and v.keys()=={"commitment","book"}
            and digest([v,cp])==expected,"FC_INPUT")
    try:
        t=v["commitment"]
        return _plan(_context(v,fb.bind(t,expected=digest(t)),digest(v)),cp)
    except (KeyError,AttributeError,IndexError,TypeError) as exc:
        raise ValueError("FC_SCHEMA") from exc


def _debit(p):
    e=p["commit"]["entry"]
    probe=p["receipt"]["report"]["kind"]=="PROBE"
    price=p["book"]["cost"]["probe" if probe else "attack"]
    k=e["member"]
    party=opening_march._account(e|dict(side="CW"),e["spent"],e["cohesion"])
    unit=accounts.charge(party,k,p["limits"],"ATTACK",str(price))[k]
    require(unit["cohesion"]>p["book"]["rules"]["surrender_row"],"UNRESOLVED_FC_MORALE")
    return dict(probe=probe,price=price,spent=unit["spent"],cohesion=unit["cohesion"])


def _bill(c,probe,final):
    if probe:
        reduced=final<c["probe_worse_than"]
        quote=c["defend_probe"]
    else:
        reduced=final<=c["threshold"]
        quote=c["defend"]
    refund=c["refund"] if reduced else 0
    return dict(quote=quote,refund=refund,net=quote-refund)


def _resolve(p,at,roll):
    pending=[x for x in p["commit"]["targets"] if x!=at]
    return _fight(p,at,roll,_debit(p),pending)


def _fight(p,at,roll,entry,pending):
    t=p["commit"]
    e=p["sites"][at]
    book=p["book"]
    ctl=book["rules"]
    report=p["receipt"]["report"]
    share=report["fronts"][at]
    shell=grades._individual(dict(kind="line",current=share["toe"],maximum=t["units"][t["member"]]["steps"]))
    size="company" if shell else "battalion"
    dice=[]
    def pair():
        item=[roll(ctl["faces"]),roll(ctl["faces"])]
        dice.append(item)
        return item
    r=dict(at=at,pending=pending,attack=entry,dice=dice,
           size=[size,e["grade"]],terrain=e["terrain"],morale=[],defense=None,
           differential=None,result=None,blocked="")
    try:
        for base,level in ((p["base"],entry["cohesion"]),(e["base"],0)):
            player=morale.adjudicate(book["chart"],base=base,cohesion=level,dice=pair(),rules=ctl)
            r["morale"].append(player)
        v=morale.resolve(*r["morale"])
        require(v["assault"],"FC_SURRENDER")
        close=book["close"]
        delta=encounter.clash["calculate"](*share["raw"],*r["size"],close,
                                         morale=v["shift"]+e["terrain"])
        require(share["basic"]==delta.basic,"FC_BASIC")
        r["differential"]=asdict(delta)
        r["differential"]["morale"]=v["shift"]
        bill=_bill(book["cost"],entry["probe"],delta.final)
        r["defense"]=bill|dict(posted={k:bill["net"] for k in e["pace"]})
        cell=encounter.clash["resolve"](delta,tuple(pair()),tuple(pair()),close,corrected=True)
        engaged=cell.engaged and not entry["probe"]
        r["result"]=asdict(cell)|dict(engaged=engaged,printed_engagement=cell.engaged,
                                      provisional_contact=not (entry["probe"] or engaged or cell.retreat))
    except ValueError as exc:
        if str(exc) not in ("UNRESOLVED_MORALE_GAP","UNRESOLVED_MORALE_ROW","UNRESOLVED_CRT_GAP"):
            raise
        r["blocked"]=str(exc)
    return r


def opening(p,*,expected):
    try:
        require(p["seal"]==expected,"FC_PIN")
        _validate(p)
    except (KeyError,IndexError,AttributeError,TypeError) as exc:
        raise ValueError("FC_PLAN") from exc
    return dict(plan=deepcopy(p),phase="FIRST",report=None)


def choices(s,actor):
    if s["phase"]=="FIRST" and actor=="CW":
        for at in s["plan"]["commit"]["targets"]:
            yield "FIGHT",[at]


def apply(s,actor,op,args,roll):
    require(type(args) is list and (op,args) in choices(s,actor),"FC_ORDER")
    r=_resolve(s["plan"],args[0],roll)
    s.update(report=r,phase="BLOCKED" if r["blocked"] else "ROLLED")


def validate(s):
    try:
        p=s["plan"]
        fresh=opening(p,expected=p["seal"])
        if s["report"] is not None:
            r=s["report"]
            tape=iter(x for pair in r["dice"] for x in pair)
            apply(fresh,"CW","FIGHT",[r["at"]],lambda faces:next(tape))
        require(canonical(fresh)==canonical(s),"FC_STATE")
    except (KeyError,IndexError,StopIteration,AttributeError,TypeError) as exc:
        raise ValueError("FC_STATE") from exc


def validate_initial(s):
    require(s["phase"]=="FIRST","FC_REPLAY")


def observe(s,actor):
    out=dict(phase="FIRST" if s["phase"]=="FIRST" else "CLOSED")
    if actor=="CW" and s["phase"]=="FIRST":
        out["targets"]=s["plan"]["commit"]["targets"].copy()
    if s["report"]:
        out["at"]=s["report"]["at"]
    return out


def _inspect(p,cp,*,expected):
    from . import engine
    require(type(cp) is dict and cp.get("domain")==name and
            canonical(cp.get("start"))==canonical(opening(p,expected=p["seal"])),"FC_REBIND")
    s=engine.restore(cp,expected=expected).state
    require(s["phase"]!="FIRST","FC_INCOMPLETE")
    r=dict(phase=s["phase"],report=s["report"],proof=expected,plan=p["seal"],
           prior=p["receipt"]["seal"],strict="UNRESOLVED",activated=False,
           supply=p["commit"]["supply"],fuel=p["commit"]["fuel"])
    return r|dict(seal=digest(r))


def release(v,assignment,cp,*,expected):
    p=bind(v,assignment,expected=digest([v,assignment]))
    return _inspect(p,cp,expected=expected)
