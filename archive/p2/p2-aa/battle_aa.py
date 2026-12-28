"""Immediate barrage invoices, origin caps and exposed non-contributors."""
from dataclasses import asdict
from fractions import Fraction

import battle_s
import battle_y
import battle_z
import clash
from custody import check
import game_x
import outcome
import points
import roster_r


def barrage_cost(s,p,side):
    """Bill each affected member once, even under simultaneous return fire."""
    fire = s["barrages"][-1]
    origins = {s["support"][src]["at"] for src,_,_ in fire["orders"][side]}
    for k in fire["affected"]:
        u = s["units"][k]
        attack = u["side"]==side and u["at"] in origins
        amount = p.dp.rates["attack" if attack else
                            "under_barrage" if u["side"]==side else "defend"]
        acct = points.Account(u["cpa"],u["cohesion"],Fraction(u["spent"]))
        paid = points.spend(acct,Fraction(amount),p.dp.movement,movement=False)
        check(not points.incapacitated(paid,p.dp.movement),"UNRESOLVED_BARRAGE_COLLAPSE")
        u.update(spent=str(paid.spent),cohesion=paid.cohesion)
        s["fire_cost"][k] = amount
    fire["cost"] = s["fire_cost"].copy()


def roll(p,s,q,side,seed):
    target,k = s["plan"][len(s["resolved"])]
    grid,_ = roster_r._board(s,q,p.dp.movement)
    origin = s["units"][k]["at"]
    check(grid.adjacent(origin,target) and s["units"][k]["side"]==side and k not in s["guards"],
          "AA_ATTACKER")
    if origin not in s["paid"]:
        members = sorted(j for j,u in s["units"].items() if u["at"]==origin)
        credits = {s["fire_cost"].get(j,0) for j in members}
        check(len(credits)==1,"UNRESOLVED_ORIGIN_CHANGE")
        due = p.dp.rates["attack"]-credits.pop()
        if due:
            game_x.charge(s,origin,p.dp.movement,due)
        else:
            s["paid"][origin] = members
    check(k in s["paid"][origin],"AA_UNPAID")
    keys = {j for j,u in s["units"].items() if u["at"]==target}
    check(1<=len(keys)<=4 and all(s["units"][j]["side"]!=side for j in keys),
          "UNRESOLVED_DEFENDERS")
    post = battle_y._arrivals(s,keys)
    pre = keys.intersection(s["retired"])
    pins = keys.intersection(s["pinned"])
    excluded_ids = pre|post.keys()|pins
    prior = {j:max(post.get(j,0),s["fire_cost"].get(j,0)) for j in sorted(keys)}
    aliases = dict(zip("bcde",sorted(keys-s["guards"].keys())),r=k)
    aliases.update({f"g{i}":j for i,j in enumerate(sorted(keys&s["guards"].keys()),1)})
    turn = dict(side=side,target=target,attacker=k,aliases=aliases,claims={},route=[],
                pinned=sorted(pins),arrivals=sorted(pre|post.keys()),withdrawn=sorted(pre),joined=sorted(post))
    roster = battle_y._roster(s,turn,{j:v for j,v in prior.items() if v},p.dp.rates["defend"])
    if excluded_ids==keys:
        check(not pins and not any(prior.values()),"UNRESOLVED_SEP_033_1")
        check(not post,"UNRESOLVED_ALL_REJOINED")
        turn["battle"],menu = battle_z._empty(p,roster,s["index"])
        s["rounds"].append(turn)
        return menu
    groups = battle_y._roles(turn)
    details = {a:s["guards"][j] for a,j in aliases.items() if j in s["guards"]}
    _,seg = roster_r._board(dict(units=roster,guards=details,engaged=[]),q,p.dp.movement)
    excluded = sorted(a for a,j in aliases.items() if j in excluded_ids)
    index = start = s["index"]
    check(type(seed) is type(index) is int and 0<=seed<2**63 and 0<=index<=2**64-6*256,
          "AA_STREAM")
    rolls = []

    def draw(label,n=2):
        nonlocal index
        begin = index
        index,faces,raw = outcome.draw(seed,index,n)
        rolls.append(dict(label=label,index=begin,faces=faces,raw=raw))
        return tuple(faces)

    b,diff = battle_s._price(p,seg,groups,{a:draw("MORALE_"+a) for a in groups},excluded)
    b["charges"]["r"] = 0
    for alias in groups["CW"]:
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
