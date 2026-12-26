"""CF. Replay the same assignments with and without hostile armor present."""
from collections import Counter
from copy import deepcopy
from fractions import Fraction
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_assault_balance import rates,_CC
from land_strength import source
from land_siting import archive
from land_mixed import _read
from land import assault_balance as ce, engine, redirect, transition_audit
from land.kernel import SIDES,canonical,digest,require
from tests_land.test_assault_balance import run as allocate
from tests_land.test_encounter import send


def _ratio():
    a,b = [_read("p2-cf/"+k,p) for k,p in zip(("first","second"),
            ("622f0382ff435e1596e1e849d1657169ff8fb9eac88d8d8818a6232567f70a33",
             "5fefa2b72c7f3100f98e0e9c7720fd39f7887d8845c021db78629406c506d671"),strict=True)]
    require(a["reader"] == "first" and b["reader"] == "second"
            and canonical(a["values"]) == canonical(b["values"]),"CF_READINGS")
    return a["values"]


def _start(original,rules,mode,ratio,raw=None):
    src = original["bundle"]
    v = {k:deepcopy(src["start"][k]) for k in ce._FIELDS}
    if raw is not None:
        for u in v["units"].values():
            if u["side"] == v["active"] and u["anti"]:
                u["anti"] = raw
            elif u["side"] != v["active"] and u["armor"]:
                u.update(armor=0,role="line")
    initial = redirect.opening(v,rules=rules,mode=mode,ratio=ratio,proof=digest([rules,ratio]))
    return engine.Engine(redirect.name,initial,src["seed"])


def _end(h):
    cp = h.checkpoint()
    require(engine.restore(cp,expected=digest(cp)).state == h.state and
            not any(h.candidates(k) for k in SIDES) and not h.disposition().strict,"CF_REPLAY")
    n,_ = transition_audit._random(cp["seed"],cp["record"]["events"])
    require(n == cp["record"]["cursor"],"CF_CURSOR")
    return dict(bundle=cp,phase=h.state["phase"],reason=h.state["reason"])


def _retain(original,rules,ratio):
    h = _start(original,rules,"ACTUAL",ratio)
    cp = original["bundle"]
    for event in cp["record"]["events"]:
        h.submit(*(event[k] for k in ("id","version","actor","action","args")))
    prior = cp["record"]["events"]
    require(not h.state["offer"] and not h.state["extra"] and
            all(x["draws"] == y["draws"] for x,y in
                zip(prior,h.record()["events"],strict=True)) and
            digest(h.state["front"]["battle"]) == cp["record"]["state"],"CF_ARCHIVE")
    return _end(h)


def _play(origin,rules,ratio,raw,mode,prefer):
    h = _start(origin,rules,mode,ratio,raw)
    allocate(h)
    v = h.state
    b = v["front"]["battle"]
    actor = b["active"]
    defender, = set(SIDES)-{actor}
    factor = b["reading"]["factor"]
    require(not h.record()["cursor"] and not h.candidates(defender),"CF_SEALED")
    if mode == "AGREED":
        require(v["reason"] == "UNRESOLVED_CF_SCALE","CF_AMBIGUOUS")
        return _end(h)
    basis = raw if mode == "RAW" else int(Fraction(raw,factor)+Fraction(1,2))
    cap = int(Fraction(*ratio)*basis)
    require(h.candidates(actor) == [["TRANSFER",[n]] for n in range(cap+1)],"CF_MENU")
    send(h,actor,"TRANSFER",cap)
    require(len(h.state["extra"]) == 2 and h.state["phase"] == "RETURN_LOSS","CF_REPLY")
    menu = h.candidates(actor)
    _,args = max(menu,key=lambda x:x[1][0].get(prefer+actor+"t",0))
    send(h,actor,"ABSORB",*args)
    s = h.state
    bonus = cap*(factor if mode=="ACTUAL" else 1)
    claim, = args
    toe = b["units"][actor+"t"]
    left = 2-claim.get("1"+actor+"t",0)
    total = left*toe["close"] + 2*b["units"][actor+"i"]["close"]
    require(s["raw_bonus"] == bonus and not s["losses"][defender] and
            sum(s["losses"][actor].values()) == sum(claim.values()),"CF_OWNER")
    if bonus and claim.get("0"+actor+"t",0):
        require(s["reason"] == "UNRESOLVED_CF_TRANSFER_LOSS" and len(s["extra"])==2,"CF_LOST")
    else:
        require(len(s["extra"]) == 6,"CF_DRAWS")
        if s["phase"] == "DONE":
            r = s["report"]
            require(r["diff"]["raw_a"] == total+bonus and r["remaining"][actor] == left+2
                    and r["remaining"][defender] == 4,"CF_NO_NEW_TOE")
        else:
            require(s["reason"] in ("UNRESOLVED_CRT_GAP","UNRESOLVED_CRT_OVERLAP"),"CF_OUTCOME")
    return _end(h) | dict(bonus=bonus,raw=raw,cap=cap)


def run():
    cfg,_ = source()
    rules,ratio = rates(),_ratio()
    prior = [r for r in archive("CC",_CC)[1:] if r["bundle"]["start"]["policy"] == "CONTEXT"]
    control = [_retain(row,rules,ratio) for row in prior]
    d = cfg["factor"]
    grid = [1,d//2-1,d//2,d,3*d//2-1,3*d//2,2*d-1,2*d,2*d+1,5*d//2,3*d,4*d]
    trials = []
    distinct = 0
    for i,value in enumerate(grid):
        for j in range(2):
            row = prior[2*i+j]
            a,b,c = [_play(row,rules,ratio,value,mode,str(i%2))
                     for mode in ("AGREED","RAW","ACTUAL")]
            distinct += b["bonus"] != c["bonus"]
            trials.extend([a,b,c])
    records = control+trials
    require(distinct and len(control) == len(prior),"CF_SAMPLE")
    return dict(replays=len(records),controls=len(control),comparisons=2*len(grid),distinct=distinct,
                outcomes=dict(Counter(t["reason"] or t["phase"] for t in trials)),
                commands=sum(len(t["bundle"]["record"]["events"]) for t in records),
                anchor=digest(records),strict_grants=0),records
