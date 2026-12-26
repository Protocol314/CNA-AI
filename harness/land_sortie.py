"""BX. Independently account for patrol results and first/second handoffs."""
from collections import Counter
from itertools import product
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_disengage import limits, Stream
from land_fallback import _BC
from land_siting import archive
from land_mixed import _read
from land_patrol import _raw
from land import engine, orders, sortie
from land.kernel import SIDES, digest, require
from tests_land.test_sortie import mission


_BW = "bf4a151e50e4a49789853d0aae0570c26c6d2f0bc75949e62d453f2d120f76bf"


def readings():
    a = json.loads(_raw("p2-an/reader-a.json",
                   "75cf616c552f08cb41d0abab1260eb52f56f4efa37314be0d38452acba0ebc7e"))
    b = json.loads(_raw("p2-an/reader-b.json",
                   "047537de605c576fed52d9a41195dd2f9f0419d3c5d4dcb90cded659eb303445"))
    require(a == b | {"recon":list(map(list,zip(*b["recon"],strict=True)))},"BX_GRID")
    first = _read("p2-bx/limits-a","557ba201d538fad07bbd37c5a1f073baec0249688ae451ac358a6b16163ab4ac")
    check = _read("p2-bx/limits-b","4c80d23bf20bda8fa4ea3d96d272ab75eb9e1fff7d48ff46e2f2a922b6e4f851")
    require(first["read"] == "a" and first == check | {"read":"a"} and check["read"] == "b"
            and first["profile"] == "base" and first["values"]["target_limit"] == len(b["recon"]),
            "BX_RULES")
    return first["values"],a | dict(faces=len(a["objective"])),b


def _audit(h,before,side,k,d,n,pos,review):
    s = h.state
    rules = s["scouts"]["rules"]
    origin = s["positions"][k]["at"]
    expected = {site:v.copy() for site,v in before["stores"].items()}
    for i,key in enumerate(("ammo","fuel")):
        expected[origin][i] -= n*rules[key]
    require(s["stores"] == expected and s["positions"] == before["positions"],"BX_SUPPLY")
    draws = [r for e in h.record()["events"][pos:] for r in e["draws"] if r["accepted"]]
    faces = len(review["objective"])
    require(all(r["faces"] == faces for r in draws),"BX_ROLL")
    dice = [r["raw"]%faces for r in draws]
    loss = review["survival"][dice[0]+1-rules["recon_adjust"]]
    alive = n-sum(loss)
    if alive < 0:
        require(s["reason"] == "UNRESOLVED_AN_OVERLOSS" and len(dice) == 1 and
                s["stats"] == before["stats"],"BX_OVERLOSS")
        return
    require(len(dice) == 2+int(bool(alive)),"BX_DICE")
    reports = int(alive and review["recon"][alive-1][dice[1]] != 0)
    objective = review["objective"][dice[-1]]
    lost = {k:sum(loss),d:sum(objective)}
    prisoners = Counter({orders._other(side):loss[1],side:objective[1] if alive else 0})
    require(Counter(p["captor"] for p in s["custody"][len(before["custody"]):]) == prisoners
            and len(s["intel"][side]) == reports and all(
                s["stats"][unit]["toe"]+count == before["stats"][unit]["toe"]
                for unit,count in lost.items()),"BX_OUTCOME")


def _dispatch(run,who,k,d,n,review):
    h = run.game
    before = h.state
    pos = h.version
    target = before["positions"][d]["at"]
    s = run.send(who,"PATROL",target,{k:n})
    for _ in range(20):
        if s["status"] == "BLOCKED" or s["patrolling"]["phase"] == "L":
            break
        owner = who if s["patrolling"]["phase"] == "PATROL_LOSS" else orders._other(who)
        op,args = h.candidates(owner)[0]
        require(op in ("LOSE","REPORT"),"BX_RESOLUTION")
        s = run.send(owner,op,*args)
    else:
        raise ValueError("BX_LIMIT")
    _audit(h,before,who,k,d,n,pos,review)


def _pair(side,seed,rules,tables,review,combat):
    c = mission(side)
    c.update(limits())
    c["config"]["spec"]["combat"] = combat
    c["scouts"].update(rules=rules,tables=tables)
    run = Stream(sortie.name,sortie.opening(**c),seed)
    run.send("AX","FIRST",side)
    run.send("AX","DETERMINE")
    other = orders._other(side)
    for who,k,d in ((side,"l","r"),(other,"r","l")):
        run.send(who,"START")
        run.send(who,"FINISH_MOVES")
        run.send(orders._other(who),"STAY")
        run.send(who,"DECLINE")
        run.send(who,"END")
        n = 1+(seed+int(other == who))%rules["source_limit"]
        _dispatch(run,who,k,d,n,review)
        if run.game.state["status"] == "BLOCKED":
            break
        require(run.send(who,"CLOSE_PATROL")["via"] == ["PATROL"],"BX_GRAPH")
        run.send(who,"HANDOFF")
    s = run.game.state
    require(s["status"] in ("OS_COMPLETE","BLOCKED"),"BX_INCOMPLETE")
    return run.finish("patrol") | dict(captures=len(s["custody"]),losses=sum(s["losses"].values()))


def _control(item,rules,tables):
    cp = item["bundle"]
    base = cp["start"]
    prior = engine.restore(cp,expected=digest(cp)).state
    spec = base["config"]["spec"]
    config = base["config"] | dict(spec=spec | dict(idle=[k for k in spec["idle"] if k != "PATROL"]))
    scouts = mission()["scouts"] | dict(rules=rules,tables=tables)
    s = sortie.opening(config=config,sinks=base["sinks"],weapons=base["weapons"],
                       scouts=scouts,**base["retreat_rules"])
    run = Stream(sortie.name,s,cp["seed"])
    for event in cp["record"]["events"]:
        who = event["actor"]
        state = run.send(who,event["action"],*event["args"])
        require(run.game.record()["events"][-1]["draws"] == event["draws"],"BX_REROLL")
        if state["node"] == "III.L":
            require(run.send(who,"CLOSE_PATROL")["via"] == ["PASS"],"BX_PASS")
    row = run.finish("control")
    current = run.game.state
    require(row["trace"] == item["trace"] and all(current[key] == prior[key] for key in
            ("stats","turn","date","losses","positions","exchanges","participated")),"BX_CONTROL")
    return row


def run():
    rules,tables,review = readings()
    combat = archive("BC",_BC)[2]["bundle"]["start"]["config"]["spec"]["combat"]
    records = [_pair(side,seed,rules,tables,review,combat) for side,seed in product(SIDES,range(12))]
    previous = archive("BW",_BW)[1:]
    require(len(previous) == 32,"BX_PRIOR")
    records.extend(_control(item,rules,tables) for item in previous[::4])
    exits = Counter(e["choice"] for r in records for e in r["trace"] if e["node"] == "III.L")
    require(set(exits) == {"PASS","SKIP","PATROL"},"BX_EXITS")
    attempts = Counter(e["action"] for r in records for e in r["bundle"]["record"]["events"])
    return dict(commands=sum(attempts.values()),dispatches=attempts["PATROL"],reports=attempts["REPORT"],
                controls=sum(r["label"] == "control" for r in records),exits=dict(exits),
                losses=sum(r.get("losses",0) for r in records),
                captures=sum(r.get("captures",0) for r in records),
                finished=sum(r["status"] == "OS_COMPLETE" for r in records),
                blocked=dict(Counter(r["reason"] for r in records if r["reason"])),
                strict_grants=0,anchor=digest(records)),records


if __name__ == "__main__":
    print(json.dumps(run()[0],sort_keys=True))
