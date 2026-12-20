"""BE. Private source windows on reduced fronts and continuous DEV trials.

The paired readings, routes, source tables and full command logs stay local.
No claim of historical unit strength, full deployment or ranked outcomes.
"""
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_campaign import Walk
from land_catalog import index
from land_mixed import _read
from land_operations import group, objectives, spec_for
from land_scenarios import _sources, _windows, _verify_sites, _fragment
from land_terrain import _tables
from land import atlas, campaign, deployment, engine, scenarios, short_game, short_victory
from land.kernel import SIDES, digest, require
from tests_land.test_operations import send
from tests_land.test_campaign import held_game, setup
from tests_land.test_short_victory import config, unit


def _pair(name, pin):
    a,b = [_read("p2-be/"+name+"-"+k,pin) for k in "ar"]
    require(a == b,"BE_READING")
    return a,b


def _front(w, left, right, candidate, rates, seams):
    def reading(row):
        _,a,b,d,_,_,ground,edge,_,_ = row
        require(len({a,b,d}) == 3 and not ({a,b,d} & seams)
                and atlas.printed_neighbors(a,b) and edge == ["",""],"BE_ROUTE")
        cells = {}
        for site,kind in zip([a,b,d],ground,strict=True):
            r,col = int(site[1:3]),int(site[3:])
            cells[site] = dict(sheet=site[0],number=site[1:],land=kind,
                               limit=rates["terrain"][kind][3],q=col-(r+1)//2,r=r)
        return dict(cells=cells,edges=[[a,b,*edge],[b,a,*edge]])

    board = atlas.build(reading(left),reading(right),isolated=True)
    n,a,_,d,x,y,_,_,first,last = left
    require(w["case"].startswith(str(n)+".") and
            all((t is None) == (n == 61) for t in (first,last)),"BE_LOTS")
    catalog,entries,pieces,plans,stock = {},[],{},{},{}
    for side,label,site,lot in (("AX",x,a,first),("CW",y,d,last)):
        p = candidate(side,label)
        uid = p["id"]
        require(scenarios.check_ids(w,[p])[uid] == "CANDIDATE","BE_HOLD")
        catalog[uid] = dict(side=side,level="battalion",assigned=None,limit=0)
        entries.append(dict(id=uid,sites=[site]))
        pieces[uid] = dict(physical=p["physical"],stack=1,kind="line",
                           on_route=False,motor=False,combat=True)
        plan = dict(at={uid:site},loads={})
        stock[side] = {}
        if lot is not None:
            counts = {k:v for k,v in zip(("light","medium","heavy"),lot,strict=True) if v}
            stock[side][site] = counts
            plan["loads"][uid] = counts
        plans[side] = {"default":plan}
    return deployment.opening(w,board,catalog,entries,pieces,plans,
                dict(route=rates["route_stack"],companies=rates["company_max"]),stock,approved=True)


def _short(start, w, seed):
    h = engine.Engine(deployment.name,start,seed)
    for side in SIDES:
        send(h,side,"PLACE","default")
    spec = spec_for(start,w["start"][0],w["stop"][0])
    spec["outcome"] = None
    spec["transport"]["park"] = sorted(k for k,u in h.state["placed"].items() if u["trucks"])
    opening = short_game.opening(setup=start,seed=seed,receipt=h.record(),spec=spec)
    trial = Walk(short_game,opening,seed)
    preset = "ROLL" if w["roll"] else w["holder"].rstrip("?")
    dates = [[gt,os] for gt in range(1,112) for os in (1,2,3)
             if w["start"] <= [gt,os] <= w["stop"]]
    policy = [preset if d <= w["through"] else w["later"] for d in dates]
    for i,d in enumerate(dates):
        require(trial.s["date"] == d and trial.s["status"] == "RUNNING","BE_SKIPPED")
        trial.stage(SIDES[(seed+i)%2],move=True)
    s = trial.s
    require(s["status"] == "SHORT_COMPLETE" and s["date"] == w["stop"] and s["terminal"] is None
            and s["assessment"]["reason"] == "UNRESOLVED_BE_INVENTORY"
            and not any(trial.game.candidates(k) for k in SIDES),"BE_SHORT")
    result = trial.verify(start=w["start"],stop=w["stop"],policy=policy)
    return result | dict(window=w["seal"],assessment=s["assessment"])


def _windows_run():
    _sources()
    examples,sites,dates,_ = _windows()
    report,candidate = _verify_sites(examples,sites)
    a,b = _pair("sites","aa504bad6c3e77c84ade7cd736ae96deabba2839a9084325d6a7c88a346c793a")
    seams = {h for r in index("seams").values() for h in r["slots"]}
    rates = _tables()[0]
    windows = [w for w,_ in dates if w["mode"] == "COMBINED"]
    require(len(windows) == 11 and {w["case"] for w in windows} == set(scenarios.CASES),
            "BE_WINDOWS")
    for seed,w in enumerate(windows):
        n = int(w["case"].split(".")[0])
        start = (_fragment(w,report,candidate,rates) if n == 60 else
                 _front(w,a[n-61],b[n-61],candidate,rates,seams))
        require(start["config"]["window"] == w, "BE_WINDOW_SEAL")
        yield _short(start,w,seed)


def _campaign(c, count, expected, at, *, move=False):
    trial = Walk(campaign,campaign.opening(**c),c["seed"])
    for i in range(count):
        require(trial.s["status"] == "RUNNING","BE_PREFIX")
        trial.stage(SIDES[i%2],move=move)
    s = trial.s
    require(s["status"] == "TERMINAL" and s["date"] == at and
            s["terminal"]["reason"] == ("NORMAL" if move else "AUTOMATIC") and
            s["terminal"]["winner"] == expected and not s["terminal"]["strict"] and
            not any(trial.game.candidates(side) for side in SIDES),"BE_TERMINAL")
    return trial.verify() | dict(ending=s["terminal"],event=s["terminal_event"])


def _early():
    # The map and strength are fabricated. Only the relevant timing or
    # distance threshold is replaced by the agreed reading.
    r = objectives()["rules"]
    c = held_game()
    cfg = c["spec"]["outcome"]["config"]
    cfg["rules"]["ax"] = r["ax"]
    cfg["network"]["truck"][0][2] = r["ax"]*cfg["scale"]
    yield _campaign(c,3,"AX",[1,3])
    c = setup(ax="f",cw="a")
    c["spec"]["outcome"]["config"]["rules"]["first"] = r["first"]
    yield _campaign(c,3*(r["first"]-1),"CW",[r["first"],1])

def _points():
    # Rate every two-way allocation on invented sites with fully supplied
    # synthetic pieces. This never assigns points to a sampled deployment.
    rows,_ = _pair("rates","8e6e90169daa4facf5b535272c988f4ef2516f5feee3a2908515fd150b604f46")
    results = []
    for case in ("60.23","62.2","63.92"):
        table = rows[case]
        keys = [f"area-{i}" for i in range(len(table))]
        areas = {k:[k] for k in keys}
        if case == "62.2":
            areas[keys[3]].append("joint")
        c = config(case)
        c.update(sites=sum(areas.values(),[]),areas=areas,points=dict(zip(keys,table,strict=True)))
        if case in rows["tiers"]:
            lower,*cuts = rows["tiers"][case]
            require(lower == 1, "BE_TIER")
            c["cutoffs"] = cuts
        for mask in range(1 << len(table)):
            units = {}
            ax = cw = 0
            for i,k in enumerate(keys):
                first = mask & (1 << i)
                for site in areas[k]:
                    units[site] = unit(site,"AX" if first else "CW")
                if first:
                    ax += table[i] if case == "63.92" else table[i][0]
                elif case != "63.92":
                    cw += table[i][1]
            try:
                verdict = short_victory.evaluate(case,c,units)
            except ValueError as exc:
                require(case == "60.23" and ax == cw and mask != 0 and
                        str(exc) == "UNRESOLVED_BE_TIE","BE_UNEXPECTED_HOLD")
                results.append([case,mask,"UNRESOLVED"])
                continue
            winner = "AX" if ax > cw else "CW" if cw > ax or case == "63.92" else None
            require(verdict["winner"] == winner and verdict["points"] == dict(AX=ax,CW=cw)
                    and verdict["strict"] is False,"BE_SUM")
            if case == "60.23":
                rank = "STRATEGIC" if not mask else "VICTORY"
            elif ax == cw:
                rank = "VICTORY" if case == "63.92" else "DRAW"
            else:
                levels = (["MARGINAL","SUBSTANTIVE","STRATEGIC"] if case == "63.92"
                          else ["TACTICAL","DECISIVE","STRATEGIC"])
                rank = max((v for v in zip(rows["tiers"][case],levels)
                            if v[0] <= abs(ax-cw)))[1]
            require(verdict["level"] == rank,"BE_RANK")
            results.append([case,mask,verdict])
    return results


def run():
    scores = _points()
    short = list(_windows_run())
    early = list(_early())
    whole = _campaign(group(last=111,seed=7),333,None,[111,3],move=True)
    require(whole["ending"]["level"] == "DRAW" and len(whole["turns"]) == 111
            and whole["moves"] == 333,"BE_LONG")
    trials = short + early + [whole]
    records = trials + [dict(points=scores)]
    require(len({r["package"]["record"]["tip"] for r in trials}) == len(trials),"BE_REUSE")
    return dict(short=len(short),variants=len(scenarios.CASES),early=len(early),
                short_stages=sum(r["book"]["stages"] for r in short),
                early_stages=sum(r["book"]["stages"] for r in early),
                unresolved_scores=sum(r["assessment"]["status"]=="UNRESOLVED" for r in short),
                long_stages=whole["book"]["stages"],long_turns=len(whole["turns"]),
                long_commands=len(whole["package"]["record"]["events"]),
                motions=sum(r["moves"] for r in trials),
                commands=sum(len(r["package"]["record"]["events"]) for r in trials),
                allocations=len(scores),ties_held=sum(r[2] == "UNRESOLVED" for r in scores),
                anchor=digest(records)),records


if __name__ == "__main__":
    print(json.dumps(run()[0],sort_keys=True))
