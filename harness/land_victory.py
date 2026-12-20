"""BB. Private map and scoring checks using synthetic forces and routes."""
from copy import deepcopy
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from land_mixed import _read
from land_scenarios import _sources
from land import victory
from land.kernel import SIDES, canonical, digest, require
from tests_land.test_victory import history, stock, unit


def _read_pair(label, pin):
    a,b = (_read("p2-bb/"+label+"-"+i,pin) for i in "ar")
    require(canonical(a) == canonical(b), "BB_DOUBLE")
    return a


def settings():
    _sources()
    r = _read_pair("reader","5d60eef634a4342a4bf870f0f636e3cf9a99d2fd1f16cf6d2119027aaf89eb3e")
    loc = _read_pair("sites","cff59183135e0f7025caa1a4aa4c2e008c83bdb5d25445895f8e92317b01ca4f")
    require(not loc["hold"] and len(loc["points"]) == len(r["sites"]), "BB_MAP")
    targets = [k for area in loc["goals"]+loc["points"] for k in area]
    # Abstract nodes here are test controls, not read from a map or the source.
    network = dict(sites=targets+["base","dump","probe"], complete=True,
                   bases=["base"], dumps=["dump"], supply=[["base","dump"]],
                   truck=[[k,"dump",1] for k in [*targets,"probe"]])
    return dict(goals=loc["goals"],points=loc["points"],rules=r,scale=1,network=network)


def run():
    c = settings()
    r = c["rules"]
    goals = [s for area in c["goals"] for s in area]
    force = {k:unit(k) for k in goals}
    cases = []
    graph = c["network"]
    initial = deepcopy(c)

    def probe(p, time, *, held=False, end=False, log=None):
        try:
            result = victory.check(c,p,time,held=held,turn_end=end,ledger=log)
        except ValueError as exc:
            if not str(exc).startswith("UNRESOLVED_BB_"):
                raise
            result = str(exc)
        cases.append([deepcopy(c["network"]),p,time,held,end,log,result])
        return result

    for i,site in enumerate(goals):
        require(not victory.occupies(c,{k:u for k,u in force.items() if k != site}), "BB_MISSING")
        for delta in (-1,0,1):
            graph["truck"][i][2] = r["ax"]+delta
            outcome = probe(force,[1,3],held=True,end=True)
            require(outcome is None if delta > 0 else outcome["winner"] == "AX", "BB_EXACT")
        graph["truck"][i][2] = 1
    date = [r["first"],1]
    anchor = {"marker":unit("probe")}
    for offset in (-1,0,1):
        graph["truck"][-1][2] = r["cw"]+offset
        require(probe(anchor,[date[0]-1,3],end=True) is None, "BB_EARLY")
        outcome = probe(anchor,date)
        require(outcome is None if offset <= 0 else outcome["winner"] == "CW", "BB_LIMIT")
    graph["truck"][-1][2] = 1
    graph["supply"] = []
    require(probe(anchor,date)["winner"] == "CW", "BB_DISCONNECT")
    graph["supply"] = [["base","dump"]]
    require(c == initial, "BB_RESET")

    def grade(p,log):
        return probe(anchor | p,[111,3],end=True,log=log)

    strength,weeks,fires,cp = r["need"]
    for i,sites in enumerate(c["points"]):
        for site in sites:
            for j,side in enumerate(SIDES):
                for gap in range(-1,4):
                    ready = [weeks,weeks,fires,cp]
                    if gap >= 0:
                        ready[gap] -= 1
                    piece = unit(site,side,toe=strength,ready=ready)
                    result = grade({"test":piece},stock())
                    require(result["tally"]["location"][side] ==
                            (r["sites"][i][j] if gap < 0 else 0), "BB_OCCUPATION")

    price,cap,penalty = r["half"]
    for more in (0,1):
        for leave in (1,2,cap//price,cap//price+1):
            absent = history(site=goals[0],maximum=100,strength=r["percent"]+more,
                             back=[1+leave,1])
            result = grade({},stock(penalty+1,penalty+1) | {"withdrawals":[absent]})
            require(result["tally"]["withdrawal_half"] == min(price*leave,cap)-penalty,
                    "BB_WITHDRAWAL")
    bad = history(site=goals[0],maximum=100,strength=r["percent"]-1)
    try:
        grade({},stock() | {"withdrawals":[bad]})
    except ValueError as exc:
        require(str(exc) == "BB_ELIGIBILITY", "BB_ERROR")
    else:
        raise AssertionError("BB_ALLOWED")
    for i,(n,d) in enumerate(r["ratios"]):
        for greater in (0,1):
            for side in SIDES:
                totals = [n*10+greater,d*10]
                result = grade({},stock(*(totals if side == "AX" else totals[::-1])))
                require(result["winner"] == side and result["level"] ==
                        ["MARGINAL","DECISIVE","SMASHING"][i+greater], "BB_TIER")
    require(grade({},stock())["level"] == "DRAW" and
            grade({},stock(0,1)) == "UNRESOLVED_BB_RATIO","BB_PARITY")
    records = [initial]+cases
    return dict(cases=len(cases),cities=len(goals),locations=len(c["points"]),
                readings=2,playable=False,anchor=digest(records)),records


if __name__ == "__main__":
    print(json.dumps(run()[0],sort_keys=True))
