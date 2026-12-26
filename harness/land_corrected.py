"""CG. Link the one BP correction to CF and verify the unchanged dice tape."""
from collections import Counter
from dataclasses import asdict
from itertools import product
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_catalog import index
from land_fronts import _approval,_independent
from land_mixed import _read,tables
from land_siting import archive
from land_strength import source
from land import corrected as cg, editions, encounter, engine, transition_audit
from land.kernel import SIDES,canonical,digest,require

_BP = "5844c81336dfcef0a558fb874fb25957289d2772da637e147fe51cd0fbe20f7a"
_CF = "082c5d09fdd7ace00f99dbb2f0a2e3eea6db40dbc106bc6780d0e9a9a95c2937"


def certificate():
    _approval()
    _,evidence = source()
    reg = index("register",13)[cg._ID]
    scope,_,links,initial,after = archive("BP",_BP)
    require(reg["applied"] and reg["strict"] == "UNRESOLVED" and
            links[cg._ID][-1] == reg["status"] == "APPLIED_PRIVATE" and
            scope["registry"][cg._ID] and initial["fix"]["id"] == cg._ID and
            after == editions.compare(initial,expected=digest(initial)),"CG_BINDING")
    row = initial["fix"]["row"]
    part = initial | dict(rows={row:initial["rows"][row]},
                          proof=digest([_BP,evidence,reg,initial["proof"]]))
    t = tables()["close"]
    cert = dict(edition=part,table=digest(t),status=reg["status"],strict=False)
    comparison = cg.verify(t,cert,expected=digest(cert))
    require(comparison["changed"] == after["changed"] and
            all(after[k]["cells"][row] == comparison[k]["cells"][row] for k in ("printed","local")),
            "CG_DOMAIN")
    return cert,after["local"]["missing"]


def _surface(cert):
    t = tables()["close"]
    r = _read("p2-e/reading-B","10c5975009f9b0b55d8157164807d6f424fd0f78fa2b20405dbb3d418f11abf3")
    over = _read("p2-e/overrun-B","7d905c562134bd0487efb584ef1a8b6de865f84d38e41b249a64df21cb8ec7c1")
    result = cg.verify(t,cert,expected=digest(cert))
    totals = Counter()
    pairs = list(product(range(1,1+len(t["prisoners"])),repeat=2))
    receipt = []
    for i,col in enumerate(t["columns"]):
        rows = []
        label = "defend/"+str(col["lo"])
        for x,y in product(pairs,repeat=2):
            key = [label,10*y[0]+y[1]]
            expected = _independent(r,over,i,x,y)
            try:
                prior = asdict(encounter.clash["read"](i,x,y,t))
            except ValueError as exc:
                prior = str(exc)
                require(prior in (cg._OVERLAP,"UNRESOLVED_CRT_GAP"),"CG_PRINTED")
            try:
                actual = asdict(encounter.clash["read"](i,x,y,t,corrected=True))
            except ValueError as exc:
                require(str(exc) == "UNRESOLVED_CRT_GAP","CG_NEW_ERROR")
                actual = None
            require(actual == expected,"CG_INDEPENDENT")
            if key in result["changed"]:
                require(prior == cg._OVERLAP and actual["loss_d"] ==
                        editions.lookup(result["local"],label,list(y)),"CG_TARGET")
                totals["corrected"] += 1
            elif expected is None:
                require(prior == "UNRESOLVED_CRT_GAP","CG_GAP")
                totals["gap"] += 1
            else:
                require(actual == prior,"CG_SIDE_EFFECT")
                totals["same"] += 1
            rows.append([list(x),list(y),prior,actual])
        receipt.append([i,digest(rows)])
    return dict(totals),receipt


def _repeat(record,cert):
    cp = record["bundle"]
    prior = engine.restore(cp,expected=digest(cp))
    start = cg.opening(cp["start"],cert=cert,expected=digest(cert),profile="LOCAL")
    h = engine.Engine(cg.name,start,cp["seed"])
    for e in cp["record"]["events"]:
        h.submit(*(e[k] for k in ("id","version","actor","action","args")))
    s = h.state
    replay = h.checkpoint()
    old,now = cp["record"],replay["record"]
    require(prior.state == s["prior"] and engine.restore(replay,expected=digest(replay)).state == s
            and not h.disposition().strict and not any(h.candidates(k) for k in SIDES),"CG_REPLAY")
    require(all(canonical(x[k]) == canonical(y[k]) for x,y in zip(old["events"],now["events"],strict=True)
                for k in ("id","version","actor","action","args","draws"))
            and old["cursor"] == now["cursor"] == transition_audit._random(cp["seed"],now["events"])[0],
            "CG_RNG")
    if record["reason"] == cg._OVERLAP:
        require(s["application"]["dice"] == s["prior"]["extra"][-4:] and s["phase"] == "DONE"
                and not s["reason"] and s["report"]["case"] == "ASSAULT","CG_REPAIRED")
    else:
        require(not s["application"] and s["report"] == prior.state["report"]
                and s["phase"] == record["phase"] and s["reason"] == record["reason"],"CG_UNCHANGED")
    return dict(bundle=replay,application=s["application"],phase=s["phase"],reason=s["reason"])


def run():
    cert,missing = certificate()
    grid,columns = _surface(cert)
    original = archive("CF",_CF)
    cases = [_repeat(r,cert) for r in original]
    affected = [r for r in cases if r["application"]]
    require(affected and grid["gap"] and len(original)==len(cases),"CG_SET")
    traces = [dict(columns=columns,missing=missing,counts=grid,proof=digest(cert)),*cases]
    return dict(surface=grid,checks=sum(grid.values()),replays=len(cases),affected=len(affected),
                affected_seeds=len({r["bundle"]["seed"] for r in affected}),missing=len(missing),
                retained=len(cases)-len(affected),extra_draws=0,commands=sum(
                    len(r["bundle"]["record"]["events"]) for r in cases),
                outcomes=dict(Counter(r["reason"] or r["phase"] for r in cases)),
                strict_grants=0,anchor=digest(traces)),traces
