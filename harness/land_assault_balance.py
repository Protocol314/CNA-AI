"""CE. Replay both owners' exact CC choices, preserving the attack roll prefix."""
from collections import Counter
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
import runpy
import sys
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_strength import source
from land_catalog import index
from land_mixed import _read,tables
from land_siting import archive
from land import engine,assault_balance as ce,transition_audit
from land.kernel import SIDES,canonical,digest,require

_CC = "0216b22957ab075884e7d8831ca9d9b11ec4fffd3ff9d3e1b622f8f45d522037"
_AB = "ce07cfb8a625569f23519be5c65bb10d477d18f9af0a7a9fca9bf7328b91e893"
_A = "ae7dca203e9a31fac0a0ea72aa48f7b3a5182b44c1494eb4b1606533de114dae"
_B = "89cc7179e1b1132aaff7389c18f538771848a8cedfedfcec87ba1a5bcd7d961a"


def rates():
    a,b = [_read("p2-ce/"+k,p) for k,p in zip(("first","second"),(_A,_B),strict=True)]
    require(a["reader"] == "first" and b["reader"] == "second"
            and canonical(a["values"]) == canonical(b["values"]),"CE_READERS")
    x = a["values"]
    p = _read("p2-d/cost-A","66a54674c1708610a478f6ffed5e29979d79b31cecca35eaaeedf2dd63607fed")
    t = tables()["close"]
    require(x == dict(attack=p["attack"],defend=p["defend"],pin=t["shift"],
                      retreat=t["no_defense_retreat"],penalty=t["no_defense_dp"]),"CE_CROSS")
    link = index("register",13)["SEP-033-1"]
    require(not link["applied"] and link["status"] == "SPLIT" and link["strict"] == "UNRESOLVED",
            "CE_AUTHORITY")
    return x


def _columns(rules):
    root = Path(__file__).resolve().parents[1]
    ab = root/"archive/p2/p2-ab/battle_ab.py"
    require(sha256(ab.read_bytes()).hexdigest() == _AB,"CE_AB")
    before = sys.path.copy()
    try:
        paths = [str(root/"archive/p2"/("p2-"+k)) for k in ("ab","aa",*"zyxwvutsrqponmlkjihgfedcba")]
        sys.path[:0] = paths+[str(root/"archive/p1/p1-r10")]
        old = runpy.run_path(str(ab))["_zero"]
    finally:
        sys.path[:] = before
    t = tables()
    checks = []
    for raw in range(1,12*t["close"]["divisor"]+1):
        diff = asdict(old(SimpleNamespace(raw_a=raw,size=0,morale=0),t["close"]))
        audit = {}
        b = dict(active="AX",policy="CONTEXT",points=dict(AX=raw,CW=0),tables=t)
        ce._pinned(b,audit,rules,lambda faces:1)
        require(diff == audit["diff"],"CE_AB_ZERO")
        checks.append([raw,diff])
    return checks


def _review(row,mode,rules):
    v = row["bundle"]
    baseline = engine.restore(v,expected=digest(v))
    start,after = v["start"],baseline.state
    params = {k:start[k] for k in ce._FIELDS}
    trial = engine.Engine(ce.name,ce.opening(params,rules=rules,proof=digest(rules),mode=mode),
                          v["seed"])
    prior = v["record"]["events"]
    for e in prior:
        trial.submit(*(e[k] for k in ("id","version","actor","action","args")))
    s = trial.state
    cp = trial.checkpoint()
    events = cp["record"]["events"]
    require(canonical(s["battle"]) == canonical(after) and len(events) == len(prior)
            and engine.restore(cp,expected=digest(cp)).state == s and
            not any(trial.candidates(k) for k in SIDES) and not trial.disposition().strict,
            "CE_ORIGINAL")
    for i,(old,current) in enumerate(zip(prior,events,strict=True)):
        prefix = old["draws"]
        draws = current["draws"]
        require(all(old[k] == current[k] for k in ("version","actor","action","args","id"))
                and prefix == draws[:len(prefix)] and (i == len(prior)-1 or draws == prefix),
                "CE_PREFIX")
    n,_ = transition_audit._random(v["seed"],events)
    require(n == cp["record"]["cursor"] and
            len(s["extra"]) == sum(d["accepted"] for e in events for d in e["draws"])-
            sum(d["accepted"] for e in prior for d in e["draws"]),"CE_DRAWS")
    r = s["report"]
    if after["phase"] == "DONE":
        require(r["case"] == "ASSAULT" and r["result"] == after["result"]
                and r["diff"] == after["differential"] and not s["extra"],"CE_NO_CHANGE")
    elif after["reason"] == "UNRESOLVED_AK_EMPTY_CLOSE":
        a = after["active"]
        d, = set(SIDES)-{a}
        for team in SIDES:
            tags = {k for k,u in after["units"].items() if u["side"] == team and u["role"]!="rear"}
            killed = after["losses"][team]
            expected = {k:after["units"][k]["steps"]-killed.get(k,0) for k in tags}
            require(r["survivors"][team] == {k:n for k,n in expected.items() if n} and
                    all(r["charges"][k] == rules["attack" if team == a else "defend"]
                        for k in tags),"CE_SURVIVORS")
            for k,n in killed.items():
                require(r["wrecks"][k]["at"] == after["units"][k]["origin"] and
                        n == sum(r["wrecks"][k][key] for key in ("anti","close")),"CE_MARKER")
        if not after["points"][a]:
            require(s["phase"] == "RECHECK" and not s["extra"] and not r["due"],"CE_RECHECK")
        elif mode == "AGREED":
            require(s["phase"] == "BLOCKED" and not r["due"] and not s["extra"],"CE_HOLD")
        elif set(r["survivors"][d]) <= set(after["pinned"]):
            require(r["case"] == "ALL_PINNED" and len(s["extra"]) == 4
                    and r["diff"]["actual_d"] == 0,"CE_PIN")
        else:
            require(s["phase"] == "RETREAT_DUE" and not s["extra"] and
                    set(r["due"]["units"]) == set(r["survivors"][d]).union(r["rear"]),"CE_DUE")
    else:
        require(not r and s["reason"] == after["reason"] and not s["extra"],"CE_PRESERVE")
    return dict(mode=mode,bundle=cp,prior=after["reason"],phase=s["phase"],
                reason=s["reason"],report=r,extra=s["extra"])


def run():
    _,proof = source()
    rules = rates()
    grid = _columns(rules)
    original = archive("CC",_CC)[1:]
    cases = [_review(row,"AGREED",rules) for row in original]
    prior = [row for row in original if row["reason"] == "UNRESOLVED_AK_EMPTY_CLOSE"]
    review = [_review(row,"SURVIVORS",rules) for row in prior]
    traces = cases+review
    records = [dict(grid=grid,proof=digest([_AB,_CC,_A,_B,proof])),*traces]
    return dict(archive=len(original),ab_checks=len(grid),assessed=len(prior),replays=len(traces),
                commands=sum(len(r["bundle"]["record"]["events"]) for r in traces),
                original=dict(Counter(r["reason"] or r["phase"] for r in cases)),
                comparison=dict(Counter(r["phase"] for r in review)),
                cases=dict(Counter(r["report"]["case"] for r in review)),
                extra=sum(len(x["extra"]) for x in traces),strict_grants=0,
                anchor=digest(records)),records
