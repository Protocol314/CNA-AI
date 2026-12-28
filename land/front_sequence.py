"""FF. A second precommitted target, carrying the first losses and actual dice position."""
from copy import deepcopy

from . import front_guards as fe,front_losses as fd,front_outcome as fc
from .kernel import _Dice,canonical,digest,require


name="FF/front-sequence-v1"


def _new(loss,post):
    p=loss["start"]["parent"]["start"]["plan"]
    setup=post["start"]["plan"]
    one=setup["receipt"]["settlement"]
    first=one["attack"]
    next_at,=first["pending"]
    report=p["receipt"]["report"]
    require(set([one["at"],next_at])==set(p["commit"]["targets"]) and one["at"]!=next_at
            and first["after"]>=first["pending"][next_at]==report["fronts"][next_at]["toe"]
            and first["pending"][next_at]+first["assigned"]+first["held"]==first["before"]
            and first["spent"]==fc._debit(p)["spent"] and report["kind"]=="ASSAULT",
            "FF_SHARES")
    phase="NEXT"
    reason=""
    level=first["cohesion"]
    if level<=max(p["book"]["rules"]["surrender_row"],p["limits"]["collapse"]):
        phase,reason="BLOCKED","UNRESOLVED_FF_COHESION"
    return dict(loss=loss,post=post,at=next_at,phase=phase,reason=reason,report=None,
                orders=[],quote=None,settlement=None,transfer=None,handoff=None)


def _verified(loss,post):
    require(type(loss) is type(post) is dict and loss.get("domain")==fd.name
            and post.get("domain")==fe.name and post["seed"]==loss["seed"],"FF_PARENT")
    parent=loss["start"]["parent"]
    prior=fd._inspect(parent,loss,expected=digest(loss))
    received=post["start"]["plan"]
    two=fe._inspect(received,post,expected=digest(post))
    p=parent["start"]["plan"]
    require(canonical(received["receipt"])==canonical(prior)
            and canonical(received["commit"])==canonical(p["commit"])
            and two["prior"]==prior["seal"] and two["phase"] in ("TRANSFERRED","CLEAR")
            and not two["held"],"FF_INTAKE")
    require(len(prior["settlement"]["attack"]["pending"])==1,"FF_SINGLE")
    return _new(deepcopy(loss),deepcopy(post))


def opening(loss,post,*,expected):
    require(digest([loss,post])==expected,"FF_PIN")
    try:
        return _verified(loss,post)
    except (KeyError,TypeError,AttributeError,IndexError) as exc:
        raise ValueError("FF_SCHEMA") from exc


def initial_cursor(s,seed):
    require(seed==s["loss"]["seed"],"FF_SEED")
    return s["loss"]["record"]["cursor"]


def validate_initial(s):
    require(not s["orders"] and canonical(s)==canonical(_verified(s["loss"],s["post"])),"FF_REPLAY")


def choices(s,actor):
    if actor=="CW" and s["phase"]=="NEXT":
        yield "FIGHT",[s["at"]]
    elif actor=="AX":
        if s["phase"]=="LOSSES":
            for row in s["quote"]["orders"]:
                yield "REMOVE",deepcopy(row)
        elif s["phase"]=="TRANSFER":
            for uid in s["transfer"]["donors"]:
                yield "ACCEPT",[uid]


def _claim(s,p,q,initial,rows,roll):
    costs=s["quote"]
    x=roll(p["book"]["rules"]["faces"]) if costs["capture"] else None
    body=fd._post(p,s["report"],costs,rows,x,earlier=initial)
    r=dict(prior=q["receipt"]["seal"],settlement=body,proof=digest([s["report"],rows,x]),
           supply=q["receipt"]["supply"],fuel=q["receipt"]["fuel"],
           activated=False,strict="UNRESOLVED")
    r["seal"]=digest(r)
    options,reason=fe._setup(p["commit"],r,q["route"],q["rules"],previous=initial["loss"])
    phase="BLOCKED" if reason else "TRANSFER" if options else "COMPLETE"
    s.update(phase=phase,reason=reason,settlement=body,
             transfer=dict(commit=p["commit"],rules=q["rules"],receipt=r,donors=options))


def apply(s,actor,op,args,roll):
    require(any(canonical([op,args])==canonical([label,row]) for label,row in choices(s,actor)),
            "FF_ORDER")
    p=s["loss"]["start"]["parent"]["start"]["plan"]
    q=s["post"]["start"]["plan"]
    first=q["receipt"]["settlement"]["attack"]
    if op=="FIGHT":
        bill=dict(probe=False,price=0,spent=first["spent"],cohesion=first["cohesion"])
        r=fc._fight(p,s["at"],roll,bill,[])
        s["report"]=r
        if r["blocked"]:
            s.update(phase="BLOCKED",reason=r["blocked"])
        else:
            try:
                s["quote"]=fd._quote(p,r)
                s["phase"]="LOSSES"
            except ValueError as exc:
                if not str(exc).startswith("UNRESOLVED_FD_"):
                    raise
                s.update(phase="BLOCKED",reason=str(exc))
    elif op=="REMOVE":
        _claim(s,p,q,first,args,roll)
    else:
        s.update(phase="COMPLETE",handoff=fe._accept(s["transfer"],args[0]))
    s["orders"].append([actor,op,deepcopy(args)])


def validate(s):
    try:
        loss=s["loss"]
        fresh=_new(loss,s["post"])
        dice=_Dice(loss["seed"],initial_cursor(s,loss["seed"]))
        for command in s["orders"]:
            apply(fresh,*command,dice)
        require(canonical(s)==canonical(fresh),"FF_STATE")
    except (KeyError,TypeError,IndexError,AttributeError) as exc:
        raise ValueError("FF_STATE") from exc


def observe(s,actor):
    visible=s["phase"] in ("LOSSES","TRANSFER") and actor=="AX"
    phase=s["phase"] if visible or s["phase"]=="NEXT" else "CLOSED"
    return dict(at=s["at"],phase=phase)


def _ledger(s):
    initial=s["post"]["start"]["plan"]["receipt"]["settlement"]
    final=s["settlement"]
    return _balance([(initial,_handoff(s["post"])),(final,s["handoff"])])


def _balance(pairs):
    """Conserve a single battalion across one or two completed assignments."""
    require(len(pairs) in (1,2),"FF_COUNT")
    a,b=pairs[0][0]["attack"],pairs[-1][0]["attack"]
    require(not b["pending"] and (len(pairs)==1 or a["after"]==b["before"])
            and a["spent"]==b["spent"] and a["member"]==b["member"]
            and a["before"]==sum(x["attack"]["loss"] for x,_ in pairs)+b["after"],"FF_BALANCE")
    totals=dict(member=a["member"],before=a["before"],after=b["after"],captives=0,other=0,
                spent=b["spent"],cohesion=b["cohesion"],shell=b["shell"],held=a["held"])
    sites={}
    for r,guard in pairs:
        c=r["attack"]
        totals["captives"]+=c["captives"]
        totals["other"]+=c["other"]
        require(bool(guard)==bool(c["captives"]),"FF_HANDOFF")
        at=r["at"]
        d=r["defense"]
        left={k:x["after"] for k,x in d["units"].items()}
        if guard:
            require(guard["prisoners"]["count"]==c["captives"] and guard["guard"]["at"]==at,
                    "FF_CLAIM")
            donor=guard["donor"]
            left[donor["unit"]]=donor["after"]
        require(sum(left.values())+int(bool(guard))==d["after"],"FF_DONOR")
        sites[at]=dict(assigned=c["assigned"],remaining=c["assigned"]-c["loss"],
                       defense=d,field=left,guard=guard,contact=bool(b["after"] and r["contact"]),
                       engaged=bool(b["after"] and r["engaged"]))
    require(len(sites)==len(pairs)
            and sum(row["remaining"] for row in sites.values())+a["held"]==b["after"]
            and totals["captives"]+totals["other"]+totals["after"]==a["before"],"FF_SUM")
    return dict(attack=totals,sites=sites)


def _handoff(post):
    if post["record"]["events"]:
        uid,=post["record"]["events"][0]["args"]
        return fe._accept(post["start"]["plan"],uid)
    return None


def _inspect(loss,post,cp,*,expected):
    from . import engine
    require(type(cp) is dict and cp.get("domain")==name and type(cp.get("start")) is dict
            and canonical(loss)==canonical(cp["start"].get("loss"))
            and canonical(post)==canonical(cp["start"].get("post")),"FF_REBIND")
    s=engine.restore(cp,expected=expected).state
    require(s["phase"] in ("BLOCKED","COMPLETE"),"FF_INCOMPLETE")
    ledger=_ledger(s) if s["phase"]=="COMPLETE" else None
    r=dict(phase=s["phase"],reason=s["reason"],ledger=ledger,report=s["report"],
           settlement=s["settlement"],prior=[digest(loss),digest(post)],proof=expected,
           strict="UNRESOLVED",activated=False,supply="ASSUMED",fuel="ASSUMED")
    return r|dict(seal=digest(r))


def release(v,orders,first,loss,rules,post,cp,*,expected):
    fe.release(v,orders,first,loss,rules,post,expected=digest(post))
    return _inspect(loss,post,cp,expected=expected)
