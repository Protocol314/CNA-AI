"""CY. Bind the physical fleet, verify the private timeline and replay one raid."""
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from itertools import product
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_garrison import chart_sources
from land_mixed import _read
from land_siting import archive
from land_weather import settings
from land import engine,fleet,naval as m
from land.kernel import canonical,digest,require
from tests_land.test_naval import scene,ship

_A = "c4fb5e1f4ba39f7c32af91d5d8538bcdbd2abf091d3beee2e95b616ce7170269"
_B = "7d4fca16dd7a16bf927537464ad7b8a7daff4f7a22d08f503845eecc8f40c46c"
_BQ = "923ec17dec62d4bb58f538830271c07d7ffb59acabdfd21866d89ba0581f94bc"


def _id(j):
    return f"h{j:02d}"


def inputs():
    import json
    a,b = [_read("p2-cy/"+k,p) for k,p in (("first",_A),("second",_B))]
    require(a["reader"]=="first" and b["reader"]=="second"
            and canonical(a["values"])==canonical(b["values"]),"CY_READING")
    x,y = a["values"],b["values"]
    require(x["rules"]==settings()[2]["fleet"] and x["limit"]==1,"CY_AV")
    dates = json.loads(archive("BQ",_BQ)[0][0]["start"]["source"])["dates"]
    first = next(1+i*3 for i,date in enumerate(dates) if date[:2]==x["first"])
    proof = digest([chart_sources(),_A,_B,_BQ])
    due = [(k,(gt-1)*3+os) for gt,os,ids in x["deploy"] for k in ids]
    require(sorted(k for k,_ in due)==list(range(1,len(x["tokens"])+1)),"CY_BIJECTION")
    roster = {}
    for j,os in due:
        kind,gun,aa = x["tokens"][j-1]
        roster[_id(j)] = ship(os,gun,aa,kind in ("BB","CA"))
    remote = [[n,[_id(i) for i in team]] for n,team in x["remote"]]
    v = scene(333,proof=proof,rules=x["rules"],first=first,roster=roster,remote=remote,
              delay=x["delay"],raid=x["raid"])
    v["sea"]["far"]["distance"] = x["rules"]["range"]+1
    return v,y


def _start(v,seed=0):
    return engine.Engine(m.name,m.opening(v,expected=digest(v)),seed)


def _command(h,op,*args):
    side = "AX" if op in ("WAIT","SEAL","HIT") else "CW"
    h.submit(str(h.version),h.version,side,op,list(args))


def _deploy(v,y):
    # Independent bit mask over the complete first wave, including ineligible hulls.
    first = y["deploy"][0][-1]
    allowed = set()
    for bits in product((0,1),repeat=len(first)):
        chosen = {k for k,bit in zip(first,bits,strict=True) if bit}
        if len(chosen)>y["rules"]["away_limit"]:
            continue
        for n,group in y["remote"]:
            if len(chosen.intersection(group))>n:
                break
            chosen.difference_update(group)
        else:
            if not chosen:
                allowed.add(tuple(sorted(_id(k) for k,b in zip(first,bits,strict=True) if b)))
    actual = _start(v).candidates("CW")
    require(len(allowed)==len(actual) and {tuple(args[0]) for op,args in actual if op=="BASE"}==allowed,
            "CY_BASES")
    cases = []
    for ids in sorted(allowed):
        h = _start(v)
        _command(h,"BASE",list(ids))
        b = h.state["board"]
        cp = h.checkpoint()
        require(sorted(k for k,u in b["ships"].items() if u["at"]=="AWAY")==list(ids)
                and engine.restore(cp,expected=digest(cp)).state==h.state,"CY_BASE_REPLAY")
        cases.append([list(ids),h.record()["tip"]])
    return cases


def _spectrum(v,y):
    from copy import deepcopy
    # Directly enumerate every branch of the second roll on a small synthetic host.
    w = scene(end=1+v["delay"][0],timing="INTERVAL",raid=v["raid"],delay=v["delay"])
    h = _start(w)
    _command(h,"BASE",[])
    for os in range(1,w["end"]+1):
        _command(h,"SEAL" if os==1 else "WAIT")
        if os<w["end"]:
            _command(h,"RECALL")
            _command(h,"END_FLEET")
    distribution = Counter()
    rows = []
    for d,n in enumerate(y["raid"],1):
        for dice in product(range(1,len(y["raid"])+1),repeat=n):
            s = deepcopy(h.state)
            tape = iter((d,*dice))
            m.apply(s,"CW","RECALL",[],lambda _:next(tape))
            require(next(tape,None) is None and s["strike"]["left"]==sum(dice),"CY_COUNT")
            available = sum(ship["gun"] for ship in s["board"]["ships"].values())
            while s["phase"]=="LOSS":
                target, = next(m.choices(s,"AX"))[1]
                m.apply(s,"AX","HIT",[target],None)
            m.validate(s)
            waste = max(0,sum(dice)-available)
            require(s["strike"]["wasted"]==waste and
                    len(s["board"]["losses"])==min(available,sum(dice)),"CY_WASTE")
            distribution[sum(dice)] += Fraction(1,len(y["raid"])**(1+n))
            rows.append([d,list(dice),s["strike"]])
    require(sum(distribution.values())==1,"CY_PROBABILITIES")
    return rows


def _tape(seed,table):
    tape,dice = [],[]
    faces = len(table)
    while not dice or len(dice)<=table[dice[0]-1]:
        i = len(tape)
        raw = sha256(f"land/v1/{seed}/{i}".encode()).digest()[0]
        ok = raw//faces<256//faces
        if ok:
            dice.append(raw%faces+1)
        tape.append(dict(index=i,raw=raw,accepted=ok,faces=faces))
    return tape,dice


def _timeline(v,y,seed,stats):
    h = _start(v,seed)
    _command(h,"BASE",[])
    delay = y["delay"][int(v["timing"]=="FOLLOWING")]
    due = v["first"]+delay
    disputed = v["timing"]=="COMMON"
    mark = _id(y["alternate"][0])
    berth = v["roster"][mark]["due"]
    tape,dice = _tape(seed,y["raid"])
    expected = {}
    shots = []
    for os in range(1,v["end"]+1):
        arrived = [_id(k) for gt,part,keys in y["deploy"] if 3*gt+part-3==os for k in keys]
        expected.update({k:v["roster"][k]["gun"] for k in arrived})
        b = h.state["board"]
        require(b["stage"]==os and set(b["ships"])==expected.keys() and all(
                b["ships"][k]["at"]=="HOME" and b["ships"][k]["gun"]==expected[k]
                for k in arrived),"CY_ROSTER_CLOCK")
        _command(h,"SEAL" if os==v["first"] else "WAIT")
        if os==berth:
            _command(h,"ASSIGN",mark,"bay")
        _command(h,"RECALL")
        if os==berth:
            menu = h.candidates("CW")
            shots = [args[-1] for op,args in menu if op=="BARRAGE" and args[0]==mark]
            require(("hill" in shots)==v["roster"][mark]["heavy"],"CY_FAR")
            _command(h,"BARRAGE",mark,"bay")
        if os==due:
            if disputed:
                require(h.state["held"]=="UNRESOLVED_CY_DELAY" and h.record()["cursor"]==0,
                        "CY_DISPUTE")
                break
            event = h.record()["events"][-1]
            require(event["draws"]==tape and h.state["strike"]["dice"]==dice,"CY_RNG")
            left = sum(dice[1:])
            for k in [mark]+sorted(expected.keys()-{mark}):
                for _ in range(min(expected[k],left)):
                    _command(h,"HIT",k)
                    left -= 1
                    expected[k] -= 1
            require(h.state["phase"]=="BARRAGE" and h.state["strike"]["wasted"]==left,"CY_ALLOCATE")
        if os>=due:
            elapsed = (os-due)//y["rules"]["repair_period"]
            for k,gun in expected.items():
                u = h.state["board"]["ships"][k]
                strength = min(v["roster"][k]["gun"],gun+elapsed) if gun else 0
                require(u["gun"]==strength and fleet.aa(u)==Fraction(strength*u["aa"],u["maximum"]),
                        "CY_REFIT")
        _command(h,"END_FLEET")
    cp = h.checkpoint()
    require(engine.restore(cp,expected=digest(cp)).state==h.state
            and h.state["phase"]==("UNRESOLVED" if disputed else "DONE")
            and not h.disposition().strict,"CY_END")
    stats.update(orders=h.version,draws=h.record()["cursor"],traces=1,held=int(disputed))
    return [shots,cp]


def run():
    v,y = inputs()
    bases = _deploy(v,y)
    outcomes = _spectrum(v,y)
    k,gun,aa = y["alternate"]
    token = v["roster"][_id(k)]
    require(token["gun"]<gun and not token["heavy"] and y["spelling"]!=k,"CY_EXAMPLE")
    # Fixed witness of the exact disputed sinking threshold, selected independently.
    seed = next(i for i in range(512) if sum(_tape(i,y["raid"])[1][1:])==token["gun"])
    variants = []
    stats = Counter()
    for timing in ("INTERVAL","FOLLOWING","COMMON"):
        variants.append(_timeline(v|dict(timing=timing),y,seed,stats))
    revised = v["roster"]|{_id(k):ship(token["due"],gun,aa,True)}
    variants.append(_timeline(v|dict(roster=revised),y,seed,stats))
    require(variants[0][0]==variants[1][0]!=variants[-1][0] and len(variants[-1][0])==2,
            "CY_SENSITIVITY")
    records = [bases,outcomes,*variants]
    return dict(anchor=digest(records),bases=len(bases),dice_paths=len(outcomes),
                arrivals=len(v["roster"]),rating_conflicts=1,strict_grants=0,**stats),records
