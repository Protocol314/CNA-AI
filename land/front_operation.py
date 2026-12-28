"""FG. One opening contact, with movement and all combat orders on one engine clock."""
from copy import deepcopy

from . import front_approach as fa,front_commitment as fb,front_outcome as fc
from . import front_losses as fd,front_guards as fe,front_sequence as ff
from . import initial,opening_ready
from .kernel import _Dice,canonical,digest,integer,require


name="FG/front-operation-v1"
_MARCH=("LEAD","MARCH","REACTION","HALTED")
_ASSIGN=("POSTURE","FIRE","RETREAT","SEAL")
_END=("SHORTFALL","BLOCKED","COMPLETE")


def _forecast(p,at,way):
    """Compute the deterministic entry only. No event history or dice from another run."""
    line=p["lines"][at]
    s=dict(status="DUTY",at=at,way=way,duties=sorted(line["support"]),**line["quotes"][way])
    return fa._receipt(p,s,digest([p["seal"],at,way]))


def _compile(v,expected):
    require(v.keys()=={"base","book","escort"} and v["base"].keys()==
            {"approach","reading","systems","threshold","fuel"},"FG_SOURCE")
    base=v["base"]
    a=base["approach"]
    walk=fa.bind(a,expected=digest(a))
    book=v["book"]
    legs={}
    for at,line in sorted(walk["lines"].items()):
        legs[at]={}
        for way in sorted(line["quotes"]):
            r=_forecast(walk,at,way)
            proof=digest([expected,r["seal"]])
            t=fb._formation(base,r,proof)
            ctx=fc._context(dict(commitment=base,book=book),t,proof)
            del ctx["book"]
            ctx["route"]=fe._route(a,ctx)
            legs[at][way]=ctx
    p=deepcopy(dict(proof=expected,walk=walk,legs=legs,book=book,escort=v["escort"],
                    strict="UNRESOLVED",activated=False))
    p["seal"]=digest(p)
    _check(p)
    return p


def bind(v,*,expected):
    require(digest(v)==expected,"FG_PIN")
    try:
        return _compile(v,expected)
    except (KeyError,TypeError,AttributeError,IndexError) as exc:
        raise ValueError("FG_SOURCE") from exc


def _check(p):
    require(opening_ready._sealed(p) and p["activated"] is False and p["strict"]=="UNRESOLVED"
            and initial._hash(p["proof"]),"FG_PLAN")
    walk=p["walk"]
    fa.opening(walk,expected=walk["seal"])
    fc._check_book(p["book"])
    table=p["book"]["close"]
    require(integer(table.get("dp"),1) and integer(table.get("dp_percent"),1)
            and table["dp_percent"]<=100 and all(integer(n,1) for n in table["prisoners"]),
            "FG_CASUALTIES")
    require(p["legs"].keys()==walk["lines"].keys(),"FG_DESTINATION")
    for at,ways in p["legs"].items():
        require(ways.keys()==walk["lines"][at]["quotes"].keys(),"FG_WAYS")
        for way,leg in ways.items():
            t=leg["commit"]
            r=_forecast(walk,at,way)
            require(canonical(t["entry"])==canonical(r) and leg["strict"]==p["strict"]
                    and leg["activated"] is False and t["proof"]==leg["proof"]==
                    digest([p["proof"],r["seal"]]),"FG_APPROACH")
            fb._check(t)
            fe._verify_route(t,leg["route"],p["escort"])
            require(leg["sites"].keys()==set(t["targets"]),"FG_COST")
            fc._lineup(leg|dict(book=p["book"]))


def _start(plan,seed):
    return dict(plan=plan,seed=seed,phase="LEAD",reason="",history=[],parts=None,
                walk=dict(at=plan["walk"]["origin"],status="LEAD",way=None,spent="0",
                          cohesion=0,duties=[]),remaining=[],combats=[],quote=None,
                transfer=None,ledger=None)


def opening(plan,seed,*,expected):
    require(integer(seed) and seed<2**63 and type(plan) is dict and plan.get("seal")==expected,
            "FG_PIN")
    try:
        _check(plan)
        return _start(deepcopy(plan),seed)
    except (KeyError,TypeError,AttributeError,IndexError) as exc:
        raise ValueError("FG_PLAN") from exc


def initial_cursor(s,seed):
    require(s["seed"]==seed,"FG_SEED")
    return 0


def validate_initial(s):
    require(not s["history"],"FG_START")
    _check(s["plan"])


def _leg(s):
    w=s["walk"]
    return s["plan"]["legs"][w["at"]][w["way"]]


def _view(s):
    if s["phase"] in _MARCH:
        return s["walk"]|dict(plan=s["plan"]["walk"])
    return s["parts"]|dict(plan=_leg(s)["commit"])


def choices(s,actor):
    phase=s["phase"]
    if phase in _MARCH:
        yield from fa.choices(_view(s),actor)
    elif phase in _ASSIGN:
        yield from fb.choices(_view(s),actor)
    elif phase in ("FIRST","NEXT") and actor=="CW":
        for at in s["remaining"]:
            yield "FIGHT",[at]
    elif phase=="LOSSES" and actor=="AX":
        for row in s["quote"]["orders"]:
            yield "REMOVE",deepcopy(row)
    elif phase=="TRANSFER" and actor=="AX":
        for uid in s["transfer"]["donors"]:
            yield "ACCEPT",[uid]


def _move(s,actor,op,args):
    w=_view(s)
    fa.apply(w,actor,op,args,None)
    plan=w.pop("plan")
    s.update(phase=w["status"],walk=w)
    if w["status"]=="DUTY":
        t=_leg(s)["commit"]
        r=fa._receipt(plan,w,t["entry"]["proof"])
        require(canonical(r)==canonical(t["entry"]),"FG_CONTACT")
        s.update(phase="POSTURE",parts=dict(status="POSTURE",defend=False,parts=None,report=None))


def _assign(s,actor,op,args):
    q=_view(s)
    fb.apply(q,actor,op,args,None)
    t=q.pop("plan")
    s.update(parts=q,phase=q["status"])
    if q["status"]=="BASIC":
        s.update(phase="FIRST",remaining=t["targets"].copy())


def _combat(s):
    return _leg(s)|dict(book=s["plan"]["book"],receipt=s["parts"])


def _fight(s,at,roll):
    p=_combat(s)
    fc._lineup(p,chosen=at)
    if s["combats"]:
        last=s["combats"][-1]["settlement"]["attack"]
        bill=dict(probe=s["parts"]["report"]["kind"]=="PROBE",price=0,
                  spent=last["spent"],cohesion=last["cohesion"])
    else:
        bill=fc._debit(p)
    s["remaining"].remove(at)
    r=fc._fight(p,at,roll,bill,s["remaining"].copy())
    s["combats"].append(dict(report=r,settlement=None,handoff=None))
    if r["blocked"]:
        s.update(phase="BLOCKED",reason=r["blocked"])
        return
    s.update(phase="LOSSES",quote=fd._quote(p,r))


def _advance(s):
    if not s["remaining"]:
        pairs=[(f["settlement"],f["handoff"]) for f in s["combats"]]
        ledger=ff._balance(pairs)
        require(ledger["sites"].keys()==set(s["walk"]["duties"]),"FG_TARGETS")
        s.update(phase="COMPLETE",ledger=ledger)
        return
    p=_combat(s)
    a=s["combats"][0]["settlement"]["attack"]
    require(a["cohesion"]>max(p["book"]["rules"]["surrender_row"],p["limits"]["collapse"]),
            "UNRESOLVED_FG_COHESION")
    s["phase"]="NEXT"


def _remove(s,rows,roll):
    p=_combat(s)
    q=s["quote"]
    f=s["combats"][-1]
    die=roll(p["book"]["rules"]["faces"]) if q["capture"] else None
    last=s["combats"][0]["settlement"]["attack"] if len(s["combats"])==2 else None
    body=fd._post(p,f["report"],q,rows,die,earlier=last)
    f["settlement"]=body
    s["quote"]=None
    proof=digest([s["plan"]["seal"],s["seed"],s["history"],rows,die])
    r=dict(proof=proof,settlement=body,supply="ASSUMED",fuel="ASSUMED",
           strict="UNRESOLVED",activated=False)
    r["seal"]=digest(r)
    options,reason=fe._setup(p["commit"],r,p["route"],s["plan"]["escort"],
                             previous=last["loss"] if last else 0)
    if reason:
        s.update(phase="BLOCKED",reason=reason)
    elif options:
        s.update(phase="TRANSFER",transfer=dict(receipt=r,donors=options))
    else:
        _advance(s)


def apply(s,actor,op,args,roll):
    require(any(canonical([op,args])==canonical([action,row])
                for action,row in choices(s,actor)),"FG_ORDER")
    if s["phase"] in _MARCH:
        _move(s,actor,op,args)
    elif s["phase"] in _ASSIGN:
        _assign(s,actor,op,args)
    else:
        try:
            if op=="FIGHT":
                _fight(s,args[0],roll)
            elif op=="REMOVE":
                _remove(s,args,roll)
            else:
                t=s["transfer"]|dict(commit=_leg(s)["commit"],rules=s["plan"]["escort"])
                s["combats"][-1]["handoff"]=fe._accept(t,args[0])
                s["transfer"]=None
                _advance(s)
        except ValueError as exc:
            if str(exc)!="UNRESOLVED_SIZE_EQUIVALENCE" and not str(exc).startswith(
                    ("UNRESOLVED_FC_","UNRESOLVED_FD_","UNRESOLVED_FG_")):
                raise
            s.update(phase="BLOCKED",reason=str(exc))
    s["history"].append([actor,op,deepcopy(args)])


def validate(s):
    try:
        require(integer(s["seed"]) and s["seed"]<2**63 and type(s["history"]) is list
                and len(s["history"])<=15 and opening_ready._sealed(s["plan"])
                and s["plan"]["activated"] is False and s["plan"]["strict"]=="UNRESOLVED",
                "FG_SCHEMA")
        fresh=_start(s["plan"],s["seed"])
        dice=_Dice(s["seed"],0)
        for command in s["history"]:
            apply(fresh,*command,dice)
        require(canonical(s|dict(plan=None))==canonical(fresh|dict(plan=None)),"FG_STATE")
    except (KeyError,TypeError,AttributeError,IndexError) as exc:
        raise ValueError("FG_STATE") from exc


def observe(s,actor):
    phase=s["phase"]
    if phase in _MARCH:
        return fa.observe(_view(s),actor)
    if phase in _ASSIGN:
        return fb.observe(_view(s),actor)
    visible=phase in (("FIRST","NEXT") if actor=="CW" else ("LOSSES","TRANSFER"))
    return dict(status=phase if visible else "CLOSED",at=s["walk"]["at"])


def _inspect(plan,cp,*,expected):
    from . import engine
    require(type(cp) is dict and cp.get("domain")==name and type(cp.get("start")) is dict
            and canonical(cp["start"].get("plan"))==canonical(plan),"FG_REBIND")
    s=engine.restore(cp,expected=expected).state
    require(s["phase"] in _END,"FG_INCOMPLETE")
    r={k:s[k] for k in ("phase","reason","walk","parts","remaining","combats","ledger")}
    r.update(prior=plan["seal"],proof=expected,strict="UNRESOLVED",activated=False,
             supply="ASSUMED",fuel="ASSUMED")
    return r|dict(seal=digest(r))


def release(v,cp,*,expected):
    p=bind(v,expected=digest(v))
    return _inspect(p,cp,expected=expected)
