"""DD. Date-bound stationary training cohorts, §§17.3, 20.4 and 27.7-8.

The roster is a set of independent formations, not parent and child copies.
An enrollment is selected from a host-certified list. CP receipts are end
of OS accounts for stationary participants and contain no future movement.
"""
from copy import deepcopy
import re

from . import accounts,instruction,refit,schedule,special,stacking
from .kernel import SIDES,canonical,digest,integer,require,token

name = "DD/academy-v1"
empty_at_start = ("ledger",)
_POLICIES = {"interrupt":("KEEP","RESET"),"activity":("IDLE","PRESENT"),
             "open":("OPEN","TEACH"),"infantry":("TYPE","ANY")}


def _shape(x,names):
    return type(x) is dict and x.keys()==set(names.split())


def _ordinal(at):
    schedule._date(at)
    return 3*(at[0]-1)+at[1]-1


def _at(v,i):
    n = _ordinal(v["first"])+i
    return [1+n//3,1+n%3] if n<333 else None


def _rates(r):
    fields = ("battalion training_period replacement_cost block cost hq_points hq_strength "
              "static_cpa bonus_limit idle_gain vacate_gain company_max route_stack morale_period")
    require(_shape(r,fields+" required home unabsorbed collapse schools periods instructor_ratio")
            and all(integer(r[k],1) for k in fields.split())
            and type(r["unabsorbed"]) is int and type(r["collapse"]) is int and r["collapse"]<0
            and type(r["home"]) is list and len(schedule._ids(r["home"]))==len(r["home"]),
            "DD_RULES")
    instruction.validate({}, {},r)
    require(set(r["home"])<=set(r["schools"]["CW"]),"DD_HOME")


def _contract(v):
    require(_shape(v,"proof side first costs sites arrivals rules units pools plans policy")
            and token(v["proof"]) and re.fullmatch("[0-9a-f]{64}",v["proof"])
            and v["side"] in SIDES and type(v["costs"]) is list and len(v["costs"])>0
            and _at(v,len(v["costs"])-1) is not None and type(v["arrivals"]) is dict
            and type(v["policy"]) is dict and v["policy"].keys()==_POLICIES.keys()
            and all(v["policy"][k] in ("COMMON",*p) for k,p in _POLICIES.items()),"DD_MANIFEST")
    r,u,p = v["rules"],v["units"],v["pools"]
    _rates(r)
    require(type(u) is dict and 0<len(u)<=512 and type(p) is dict and len(p)<=512
            and u.keys().isdisjoint(p) and v["arrivals"].keys()<=(u.keys()|p.keys())
            and type(v["sites"]) is dict and v["sites"],"DD_GROUPS")
    for at,limits in v["sites"].items():
        require(token(at) and type(limits) is list and len(limits)==3 and integer(limits[0],1)
                and integer(limits[1]) and limits[1]<=limits[0] and type(limits[2]) is bool,"DD_SITE")
    first = _ordinal(v["first"])
    start = {k:_ordinal(v["arrivals"][k])-first if k in v["arrivals"] else 0 for k in u|p}
    for k,t in (u|p).items():
        require(token(k) and type(t) is dict and t["side"]==v["side"]
                and t["at"] in v["sites"] and t["spent"]=="0" and start[k]<len(v["costs"])
                and integer(t["progress"]) and t["progress"]<=(
                    max(0,-start[k]) if k in v["arrivals"] else first),"DD_INTAKE")
    for k,t in u.items():
        require(_shape(t,"side at kind level steps maximum base ceiling progress spent cpa "
                          "cohesion training combat has_tanks role stack")
                and integer(t["steps"],1) and integer(t["stack"],1) and integer(t["cpa"],1)
                and type(t["cohesion"]) is int and t["cohesion"]>r["collapse"]
                and t["training"] is False and (t["role"]=="line" or
                t["role"] in ("LAY","SAS") and t["side"]=="CW" and t["kind"]=="infantry"
                and t["level"]=="battalion" and t["combat"]),"DD_FORMATION")
    ordinary = {}
    for k,t in p.items():
        require(_shape(t,"side at kind to count spent progress trained") and t["to"] in u
                and start[t["to"]]<=max(0,start[k]),"DD_DESTINATION")
        if t["kind"]=="commando":
            instruction._record(k,t)
            teacher = t["to"]
            elapsed = max(0,-start[teacher]) if teacher in v["arrivals"] else first
            require(u[t["to"]]["role"] in ("LAY","SAS") and integer(t["count"],1)
                    and t["progress"]<=min(elapsed,r["training_period"])
                    and t["trained"] is (t["progress"]==r["training_period"]),"DD_SPECIAL")
        else:
            require(u[t["to"]]["role"]=="line","DD_WASH")
            ordinary[k]=t
    refit.opening(u,ordinary,r,v["side"],{"off":{}})
    for i,costs in enumerate(v["costs"]):
        require(type(costs) is dict and costs.keys()<=start.keys(),"DD_USAGE")
        for k,cost in costs.items():
            require(token(cost) and re.fullmatch("[0-9]+(/[1-9][0-9]*)?",cost)
                    and start[k]<=i and accounts._cost(cost)>0
                    and (k not in u or accounts._cost(cost)<=u[k]["cpa"]),"DD_COST")
    plans = v["plans"]
    require(type(plans) is dict and len(plans)<=256 and all(token(key) and type(data) is dict
            and data and data.keys()<=start.keys() and all(j=="" or token(j) and j in u
            for j in data.values()) for key,data in plans.items()),"DD_PLAN")
    return start


def opening(v,*,expected):
    v = deepcopy(v)
    require(digest(v)==expected,"DD_SEAL")
    try:
        start = _contract(v)
    except (TypeError,KeyError,IndexError,AttributeError) as exc:
        raise ValueError("DD_SCHEMA") from exc
    return dict(plan=v,pin=expected,start=start,i=0,phase="COURSE",reason="",collapsed={},
                units=deepcopy(v["units"]),pools=deepcopy(v["pools"]),reports=[],ledger=[])


def _active(s):
    return {k for k,n in s["start"].items() if n<=s["i"]}


def _overflow(s):
    v = s["plan"]
    costs = v["costs"][s["i"]]
    return {k:v["rules"]["collapse"] for k,p in s["pools"].items()
            if k in costs and accounts._cost(costs[k])>s["units"][p["to"]]["cpa"]}


def _issue(policy,key,allowed,issues):
    if policy[key]=="COMMON":
        issues.add("UNRESOLVED_DD_"+key.upper())
    else:
        require(policy[key]==allowed,"DD_OPTION")


def _class(s,plan):
    v,u,p = s["plan"],s["units"],s["pools"]
    r,policy,costs = v["rules"],v["policy"],v["costs"][s["i"]]
    groups = u|p
    active = _active(s)
    tutors = {j for j in plan.values() if j}
    require(plan.keys()<=active and tutors<=active and tutors.isdisjoint(plan),"DD_PRESENT")
    issues,interrupted = set(),set()
    for k,j in plan.items():
        a = groups[k]
        at = a["at"]
        require(at in r["schools"][v["side"]],"DD_SCHOOL")
        if k in u:
            require(v["side"]=="CW" and a["base"]<a["ceiling"],"DD_STUDENT")
        else:
            require(not a["trained"],"DD_GRADUATE")
        if not j:
            require(k in p and a["kind"]=="gun","DD_TEACHER")
            _issue(policy,"open","OPEN",issues)
        else:
            b = u[j]
            # The explicit armor requirement takes priority over the
            # permissive infantry sentence. AP checks strength and co-location.
            needs_tank = a["kind"]=="tank" or k in u and a["has_tanks"]
            infantry = k in u and a["kind"]=="infantry" and a["level"] in ("brigade","division")
            if infantry and not needs_tank and b["kind"]!="infantry":
                _issue(policy,"infantry","ANY",issues)
            candidate = a|{"level":"battalion"} if infantry else a
            instruction._teacher(candidate,k in p,b,r)
            if a["kind"]=="commando":
                require(j==a["to"] and (b["role"]!="LAY" or at in r["home"]),"DD_OWNER")
        if k in costs:
            interrupted.add(k)
        elif j in costs:
            if policy["activity"]=="COMMON":
                issues.add("UNRESOLVED_DD_ACTIVITY")
            elif policy["activity"]=="IDLE":
                interrupted.add(k)
    # A CP expenditure also reaches unfinished courses that are off
    # today's roster. Completed courses cannot lose their certificate.
    interrupted.update(k for k in costs if groups[k]["progress"] and not groups[k].get("trained"))
    if policy["interrupt"]=="COMMON" and any(groups[k]["progress"] for k in interrupted):
        issues.add("UNRESOLVED_DD_INTERRUPT")
    return issues,interrupted


def _capacity(s,plan,interrupted):
    v,u,p = s["plan"],s["units"],s["pools"]
    r = v["rules"]
    active = _active(s)
    exempt = {j for k,j in plan.items() if j and k not in interrupted}
    # Independent, already resolved formation costs. Include waiting
    # formations and pool counters even when they are not on this roster.
    pieces = {k:dict(at=t["at"],side=t["side"],size=t["level"],stack=t["stack"],
                     kind="line",parent="",on_route=False,motor=False,combat=t["combat"])
              for k,t in u.items() if k in active and k not in exempt}
    capacity,issues = {},set()
    for at,(limit,used,city) in v["sites"].items():
        amounts = [t["count"] for k,t in p.items() if k in active and t["at"]==at]
        low = used+sum(n//r["battalion"] for n in amounts)
        extra = sum(bool(n%r["battalion"]) for n in amounts)
        stack = stacking.check(pieces,at,limit,r["route_stack"],r["company_max"],city=city)
        low+=stack["stack"]
        require(low<=limit,"DD_FULL")
        if low+extra>limit:
            issues.add("UNRESOLVED_DD_PARTIAL")
        capacity[at]=[low,low+extra]
    return capacity,issues


def _quote(s,plan):
    issues,interrupted = _class(s,plan)
    capacity,extra = _capacity(s,plan,interrupted)
    return sorted(issues|extra),interrupted,capacity


def choices(s,actor):
    v = s["plan"]
    if actor!=v["side"] or s["phase"]!="COURSE":
        return []
    options = []
    if not _overflow(s):
        for key in ["",*sorted(v["plans"])]:
            try:
                _quote(s,v["plans"].get(key,{}))
            except ValueError:
                continue
            options.append(("STUDY",[key]) if key else ("WAIT",[]))
    return options or [("STOP",[])]


def _step(s,actor,op,args):
    require(actor in SIDES and token(op) and type(args) is list and (op,args) in choices(s,actor),
            "DD_ORDER")
    if op=="STOP":
        collapse = _overflow(s)
        why = "COLLAPSE" if collapse else "CAPACITY"
        s.update(phase="UNRESOLVED",reason="UNRESOLVED_DD_"+why,collapsed=collapse)
        return
    v,u,p = s["plan"],s["units"],s["pools"]
    r = v["rules"]
    costs = v["costs"][s["i"]]
    plan = v["plans"][args[0]] if op=="STUDY" else {}
    issues,interrupted,capacity = _quote(s,plan)
    if issues:
        s.update(phase="UNRESOLVED",reason=issues[0])
        return
    involved = set(plan)|set(plan.values())
    log = []
    for k in sorted(plan.keys()|interrupted):
        j = plan.get(k)
        a = p[k] if k in p else u[k]
        if k in interrupted:
            if v["policy"]["interrupt"]=="RESET":
                a["progress"]=0
            status = "INTERRUPTED"
        else:
            a["progress"]+=1
            status = "PROGRESS"
            if k in p:
                n = r["training_period"] if a["kind"]=="commando" else r["periods"][a["kind"]]
                if a["progress"]==n:
                    a["trained"]=True
                    status = "TRAINED"
            elif a["progress"]==r["morale_period"]:
                a["progress"]=0
                a["base"]+=1
                status = "IMPROVED"
        log.append(dict(student=k,instructor=j,progress=a["progress"],status=status,
                        base=a.get("base"),trained=a.get("trained")))
    for k in sorted(_active(s)&u.keys()):
        row = u[k]|{"training":k in involved,"spent":costs.get(k,"0")}
        account = accounts._points["close"](refit._account(row),r)
        u[k]["cohesion"]=account.cohesion
    s["reports"].append(dict(at=_at(v,s["i"]),capacity=capacity,log=log,costs=costs))
    s["i"]+=1
    if s["i"]==len(v["costs"]):
        s["phase"]="DONE"


def apply(s,actor,op,args,roll):
    proposed = deepcopy(s)
    _step(proposed,actor,op,args)
    proposed["ledger"].append([actor,op,deepcopy(args)])
    s.update(proposed)


def validate(s):
    try:
        require(type(s["ledger"]) is list,"DD_RECORDS")
        check = opening(s["plan"],expected=s["pin"])
        for row in s["ledger"]:
            require(type(row) is list and len(row)==3,"DD_EVENT")
            _step(check,*row)
        check["ledger"]=s["ledger"]
        require(canonical(check)==canonical(s),"DD_REPLAY")
    except (TypeError,KeyError,IndexError,AttributeError) as exc:
        raise ValueError("DD_STATE") from exc


def observe(s,actor):
    v = s["plan"]
    out = dict(phase=s["phase"],at=_at(v,min(s["i"],len(v["costs"])-1)))
    if actor==v["side"]:
        active = _active(s)
        pools = {k:t for k,t in s["pools"].items() if k in active}
        out.update(units={k:t for k,t in s["units"].items() if k in active},pools=pools,
                   morale={k:v["rules"]["unabsorbed"] for k in pools},reports=s["reports"])
        if s["phase"]=="COURSE":
            out.update(plans={a[0]:v["plans"][a[0]] for op,a in choices(s,actor) if op=="STUDY"},
                       costs=v["costs"][s["i"]])
    return deepcopy(out)


def release(bundle,*,expected):
    from .engine import restore
    game = restore(bundle,expected=expected)
    s = game.state
    require(bundle["domain"]==name and s["phase"]=="DONE","DD_INCOMPLETE")
    v,u,p = s["plan"],s["units"],s["pools"]
    r = v["rules"]
    nxt = _at(v,s["i"])
    ordinary,specials,assigned = {},{},{}
    for k,t in p.items():
        if t["kind"]!="commando":
            ordinary[k]=t
        elif nxt and t["trained"] and t["at"]==u[t["to"]]["at"]:
            assigned.setdefault(t["to"],[]).append(k)
    # One quotation per recipient, even when many separately trained
    # groups draw against the same losses. No stock is debited here.
    for key,stocks in assigned.items():
        owner = u[key]
        loss = owner["maximum"]-owner["steps"]
        available = sum(p[k]["count"] for k in stocks)
        home = owner["at"] in r["home"]
        n = min(loss,available//r["replacement_cost"])
        if n and (owner["role"]!="LAY" or home):
            due = special.replenish(owner["role"],n,r,lost=loss,available=available,
                                    trained=r["training_period"],home=home)
            specials[key]=dict(stocks=sorted(stocks),points=due,count=n)
    child = None
    if nxt and ordinary:
        child = refit.opening(deepcopy(u),deepcopy(ordinary),deepcopy(r),v["side"],{"off":{}})
    return dict(proof=expected,next=nxt,units=u,pools=p,refit=child,special=specials,
                reports=s["reports"],strict=False,ranked=False)
