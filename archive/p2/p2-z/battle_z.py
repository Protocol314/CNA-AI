"""Connect §13.28 arrivals to Y's cumulative bills and T's empty defense."""
from copy import deepcopy
from dataclasses import asdict

import battle_s
import battle_t
import battle_y
import clash
from custody import check
import game_x
import outcome
import roster_r


def _empty(p,roster,index,paths=None):
    battle,menu = battle_t._automatic(p,roster,index,paths)
    battle["charges"]["r"] = 0
    return battle,menu


def roll(p,s,q,side,seed):
    target,k = s["plan"][len(s["resolved"])]
    grid,_ = roster_r._board(s,q,p.dp.movement)
    origin = s["units"][k]["at"]
    check(grid.adjacent(origin,target) and s["units"][k]["side"]==side and k not in s["guards"],
          "Z_ATTACKER")
    game_x.charge(s,origin,p.dp.movement,p.dp.rates["attack"])
    check(k in s["paid"][origin],"Z_UNPAID")
    keys = {j for j,u in s["units"].items() if u["at"]==target}
    check(1<=len(keys)<=4 and all(s["units"][j]["side"]!=side for j in keys),
          "UNRESOLVED_DEFENDERS")
    post = battle_y._arrivals(s,keys)
    pre = keys.intersection(s["retired"])
    prior = dict.fromkeys(pre,0)|post
    aliases = dict(zip("bcde",sorted(keys-s["guards"].keys())),r=k)
    aliases.update({f"g{i}":j for i,j in enumerate(sorted(keys&s["guards"].keys()),1)})
    turn = dict(side=side,target=target,attacker=k,aliases=aliases,claims={},route=[],
                arrivals=sorted(prior),withdrawn=sorted(pre),joined=sorted(post))
    roster = battle_y._roster(s,turn,prior,p.dp.rates["defend"])
    if prior.keys()==keys:
        check(not post,"UNRESOLVED_ALL_REJOINED")
        turn["battle"],menu = _empty(p,roster,s["index"])
        s["rounds"].append(turn)
        return menu
    groups = battle_y._roles(turn)
    details = {a:s["guards"][j] for a,j in aliases.items() if j in s["guards"]}
    _,seg = roster_r._board(dict(units=roster,guards=details,engaged=[]),q,p.dp.movement)
    excluded = sorted(a for a,j in aliases.items() if j in prior)
    index = start = s["index"]
    check(type(seed) is type(index) is int and 0<=seed<2**63 and 0<=index<=2**64-6*256,
          "Z_STREAM")
    rolls = []

    def draw(label,n=2):
        nonlocal index
        begin = index
        index,faces,raw = outcome.draw(seed,index,n)
        rolls.append(dict(label=label,index=begin,faces=faces,raw=raw))
        return tuple(faces)

    b,diff = battle_s._price(p,seg,groups,{a:draw("MORALE_"+a) for a in groups},excluded)
    b["charges"]["r"] = 0
    for alias in excluded:
        b["charges"][alias] -= prior[aliases[alias]]
        b["refunds"][alias] = min(b["refunds"][alias],b["charges"][alias])
    result,dice = None,{}
    if diff is not None:
        result = clash.resolve(diff,draw("CLOSE_AX"),draw("CLOSE_CW"),p.table,corrected=True)
        for role,capture in (("AX",result.capt_a),("CW",result.capt_d)):
            if capture:
                dice[role] = draw("CAPTURE_"+role,1)[0]
    b.update(index_start=start,index_end=index,rolls=rolls,result=asdict(result) if result else None,
             dice=dice,retired=excluded,pool=sum(s["units"][j]["toe"] for j in keys))
    turn["battle"],menu = battle_s._losses(p,roster,groups,b)
    s["rounds"].append(turn)
    s["index"] = index
    return menu


def route(p,s,plan):
    """The host has validated this exact whole-counter vector against X routes."""
    turn = s["rounds"][-1]
    battle = deepcopy(turn["battle"])
    check(not turn["route"] and battle["result"]["retreat"]>0,"Z_ROUTE")
    paths = dict(plan)
    battle["paths"] = {a:paths[k] for a,k in turn["aliases"].items() if a!="r"}
    turn["route"] = plan
    roster = game_x.participants(s,turn)
    if battle.get("automatic"):
        turn["battle"],menu = _empty(p,roster,battle["index_start"],battle["paths"])
    else:
        turn["battle"],menu = battle_s._losses(p,roster,battle_y._roles(turn),battle)
    return menu
