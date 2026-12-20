"""BS. First automatic claim at a complete host change log (§64.71-72).

The topology is directed. A null price means that an eligible edge exists
but its contribution to a combined cost has no certified upper bound.
The BB truck-only reading and both combined-cost bounds remain distinct.
"""
from heapq import heapify, heappop, heappush
from re import fullmatch

from . import victory
from .kernel import digest, integer, require, token


def _paths(graph, seeds):
    best = seeds.copy()
    queue = [(v,k) for k,v in best.items()]
    heapify(queue)
    while queue:
        cost,site = heappop(queue)
        if cost != best[site]:
            continue
        for dest,add in graph[site]:
            if dest not in best or best[dest] > cost+add:
                best[dest] = cost+add
                heappush(queue,(cost+add,dest))
    return dict(sorted(best.items()))


def costs(snapshot):
    victory._keys(snapshot,"config tariffs")
    c,lines = snapshot["config"],snapshot["tariffs"]
    sites,truck = victory._settings(c)
    n = c["network"]
    require(type(lines) is list and len(lines) == len(n["supply"]), "BS_TARIFFS")
    pending = {tuple(row) for row in n["supply"]}
    forward = {mode:{s:[] for s in sites} for mode in ("lower","known")}
    for line in lines:
        require(type(line) is list and len(line) == 3, "BS_FORMAT")
        a,b,price = line
        require(token(a) and token(b) and (a,b) in pending and
                (price is None or integer(price)), "BS_SUPPLY")
        pending.remove((a,b))
        forward["lower"][a].append((b,0 if price is None else price))
        if price is not None:
            forward["known"][a].append((b,price))
    reverse = {k:[] for k in sites}
    for a,b,price in n["truck"]:
        reverse[b].append((a,price))
    result = {"truck":truck}
    for mode,graph in forward.items():
        via = _paths(graph,dict.fromkeys(n["bases"],0))
        result[mode] = _paths(reverse,{s:via[s] for s in n["dumps"] if s in via})
    return result


def _claim(c,prices,units,gt,held_end):
    goals = {s for area in c["goals"] for s in area}
    troops = [u for u in units.values()
              if u["side"] == "AX" and u["kind"] in ("combat","support")]
    r = c["rules"]

    def near(site,side):
        return site in prices and prices[site] <= r[side]*c["scale"]

    ax = held_end and all(near(u["site"],"ax") for u in troops if u["site"] in goals)
    cw = gt >= r["first"] and not any(u["kind"] == "combat" and near(u["site"],"cw")
                                     for u in troops)
    if ax and cw:
        return "SIMULTANEOUS"
    return "AX" if ax else "CW" if cw else "CONTINUE"


def review(v,*,expected):
    """Check one whole GT, including the start of each OS and its last change."""
    require(digest(v) == expected, "BS_INPUT")
    victory._keys(v,"gt proof complete nets stages close")
    gt,nets,stages = v["gt"],v["nets"],v["stages"]
    require(integer(gt,1) and gt <= 111 and v["complete"] is True and
            type(v["proof"]) is str and fullmatch("[0-9a-f]{64}",v["proof"]) and
            type(nets) is dict and nets and type(stages) is list and len(stages) == 3,
            "BS_COVERAGE")
    quotes,contract = {},None
    for key,snapshot in nets.items():
        require(token(key),"BS_NET")
        quotes[key] = costs(snapshot)
        fixed = {k:t for k,t in snapshot["config"].items() if k != "network"}
        fixed["sites"] = sorted(snapshot["config"]["network"]["sites"])
        if contract is None:
            contract = fixed
        require(fixed == contract,"BS_CONTRACT")
    first,held,sides = None,True,{}
    for os,changes in enumerate(stages,1):
        require(type(changes) is list and changes,"BS_GAP")
        # Closing the GT is a separate atomic sample. Even a single OS3
        # opening can establish an immediate CW claim before that boundary.
        observations = changes + [v["close"]] if os == 3 else changes
        for i,change in enumerate(observations):
            victory._keys(change,"network units")
            key,units = change["network"],change["units"]
            require(token(key) and key in quotes,"BS_UNKNOWN_NET")
            c = nets[key]["config"]
            occupied = victory.occupies(c,units)
            for uid,u in units.items():
                require(sides.setdefault(uid,u["side"]) == u["side"],"BS_ALLEGIANCE")
            if first is not None:
                continue  # Later evidence must still be well formed.
            held = held and occupied
            end = os == 3 and i == len(changes)
            views = {k:_claim(c,p,units,gt,end and held) for k,p in quotes[key].items()}
            outcomes = set(views.values())
            reason = ("SIMULTANEOUS" if "SIMULTANEOUS" in outcomes else
                      "COST_SCOPE" if len(outcomes) > 1 else "")
            if reason or end or outcomes != {"CONTINUE"}:
                first = dict(at=[gt,os,i],held=held,views=views,approved=False,
                             status="UNRESOLVED" if reason else views["truck"],reason=reason)
    return first
