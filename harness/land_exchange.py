"""BW. Replay both assignments against the secondary anti-armour reader."""
from collections import Counter
from itertools import product
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_disengage import limits, Stream
from land_fallback import _BC
from land_siting import archive
from land_mixed import _read, tables
from land import exchange, orders
from land.kernel import SIDES, digest, require
from tests_land.test_exchange import case


_BV = "5401006a18ce949fe3cc330f0a3070d3f6ed206fc82606ea3406d48be077dd5c"


def campaign_case(side,combat):
    c = case(first=side)
    c.update(limits())
    c["config"]["spec"]["combat"] = combat
    for w in c["weapons"].values():
        w.update(anti=combat["tables"]["anti"]["divisor"],armor=12)
    return c


def _compare(h,first,powers,secondary):
    t = h.state["config"]["spec"]["combat"]["tables"]["anti"]
    b = h.state["allocation"]
    faces = t["faces"]
    draws = [r for e in h.record()["events"] if e["action"] == "ASSIGN" for r in e["draws"]]
    require(all(r["faces"] == faces for r in draws),"BW_FACES")
    dice = [r["raw"]%faces for r in draws if r["accepted"]]
    cursor = 0
    for side,n in powers:
        expected = 0
        if n:
            x,y = dice[cursor:cursor+2]
            cursor += 2
            expected = secondary[n][max(0,(faces*x+y)//2-int(side == first))]
        require(b["damage"][orders._other(side)] == expected,"BW_ANTI_READER")
    require(cursor == len(dice),"BW_DRAWS")
    return cursor


def begin(side,combat,seed,attack,defend,back=False):
    c = campaign_case(side,combat)
    run = Stream(exchange.name,exchange.opening(**c),seed)
    other = orders._other(side)
    run.send("AX","FIRST",side)
    run.send("AX","DETERMINE")
    run.send(side,"START")
    run.send(side,"FINISH_MOVES")
    run.send(other,"STAY")
    run.send(side,"COMMIT","l","d")
    rows = [(side,"l",attack),(other,"r",defend)]
    for who,k,n in rows[::-1] if back else rows:
        run.send(who,"ASSIGN",k,n,10-n)
    return run


def absorb(run,back=False):
    for who in SIDES[::-1] if back else SIDES:
        choices = [a[0] for op,a in run.game.candidates(who) if op == "ABSORB"]
        claim = max(choices,key=lambda x:sum(n for k,n in x.items() if k.startswith("0")))
        run.send(who,"ABSORB",claim)

def _trial(first,attack,defend,seed,back,combat,secondary):
    run = begin(first,combat,seed,attack,defend,back)
    h = run.game
    other = orders._other(first)
    draws = _compare(h,first,[(first,attack),(other,defend)],secondary)
    absorb(run,back)
    tag = ("BOTH" if attack and defend else "ACTIVE" if attack else "OTHER" if defend else "NONE")
    s = h.state
    require(s["via"] == [tag] and s["status"] == "RUNNING","BW_BRANCH")
    taken = s["exchanges"][-1]
    require(all(taken["losses"][k] == s["losses"][k] and
                s["stats"][k]["toe"] == 10-s["losses"][k] for k in ("l","r")),"BW_DAMAGE")
    require(taken["close"] == {k:10-n-taken["claims"][who].get("1"+k,0)
            for who,k,n in ((first,"l",attack),(other,"r",defend))},"BW_CLOSE")
    run.send(first,"ASSAULT","l","d")
    if h.state["status"] == "RUNNING":
        q = h.state["contest"]
        require(q["differential"]["raw_a"] == taken["close"]["l"]
                and q["differential"]["raw_d"] == taken["close"]["r"],"BW_CONTRIBUTORS")
        if q["phase"] == "ROUTES":
            run.send(other,"ROUTES",{"r":list("efg"[:q["result"]["retreat"]])})
        choice, = [args[0] for op,args in h.candidates(other) if op == "CASUALTIES"]
        run.send(other,"CASUALTIES",choice)
        if h.state["status"] == "RUNNING":
            require(all(h.state["stats"][k]["ready"][2] == 4-int(bool(n)) for k,n
                        in (("l",attack),("r",defend))),"BW_EXPENDITURE")
            run.send(first,"LOCK")
            run.send(first,"END")
            run.send(first,"HANDOFF")
            run.send(other,"START")
            run.send(other,"FINISH_MOVES")
            if not q["result"]["retreat"]:
                run.send(first,"RETIRE","l",["b"])
            run.send(first,"STAY")
            run.send(other,"DECLINE")
            run.send(other,"END")
            run.send(other,"HANDOFF")
    require(h.state["status"] in ("OS_COMPLETE","BLOCKED"),"BW_HANDOFF")
    return run.finish(tag) | dict(draws=draws,back=back,exit=digest(h.state))


def run():
    previous = archive("BV",_BV)
    require(len(previous) == 23,"BW_ORIGIN")
    combat = archive("BC",_BC)[2]["bundle"]["start"]["config"]["spec"]["combat"]
    require(combat["tables"]["anti"] == tables()["anti"],"BW_CHART")
    secondary = _read("p2-e/reading-B",
        "10c5975009f9b0b55d8157164807d6f424fd0f78fa2b20405dbb3d418f11abf3")["anti_by_power"]
    events = []
    for first,attack,defend,seed in product(SIDES,(0,2),(0,2),(0,1)):
        pair = [_trial(first,attack,defend,seed,back,combat,secondary) for back in (False,True)]
        require(pair[0]["exit"] == pair[1]["exit"] and pair[0]["trace"] == pair[1]["trace"],
                "BW_SEAL_ORDER")
        events.extend(pair)
    records = [[_BC,_BV,digest(secondary)],*events]
    return dict(exchanges=dict(Counter(r["label"] for r in events)),
                blocked=dict(Counter(r["reason"] for r in events if r["reason"])),
                finished=sum(r["status"]=="OS_COMPLETE" for r in events),
                draws=sum(r["draws"] for r in events),paired=len(events)//2,
                commands=sum(len(r["bundle"]["record"]["events"]) for r in events),
                strict_grants=0,anchor=digest(records)),records


if __name__ == "__main__":
    print(json.dumps(run()[0],sort_keys=True))
