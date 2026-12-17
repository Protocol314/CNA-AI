"""Whole-line assaults using the P2-O price and loss menus in role coordinates."""
from copy import deepcopy
from fractions import Fraction

import battle_o
from custody import check
import fixtures_v
import points
import roster_r


def prepare(p,s,q,actor,target,seed):
    grid,_ = roster_r._board(s,q,p.dp.movement)
    units = s["units"]
    guarded = {units[k]["at"] for k in s["guards"]}
    a = sorted(k for k,u in units.items() if u["side"]==actor and u["at"] not in guarded
               and grid.adjacent(u["at"],target))
    d = sorted(k for k,u in units.items() if u["at"]==target and u["side"]!=actor)
    origins = sorted({units[k]["at"] for k in a})
    check(a and d and len(origins)<=2 and target not in guarded,"UNRESOLVED_FRONT")
    for pair in s["engaged"]:
        if set(a).intersection(pair):
            check(set(d).intersection(pair),"UNRESOLVED_LOCK")
    # CW/AX in O mean attacker/defender. Never relabel real owners in the journal.
    roles = {side:"CW" if side==actor else "AX" for side in ("AX","CW")}
    pooled = {k:units[k]|dict(side=roles[units[k]["side"]]) for k in a+d}
    info = dict(attackers=a,defenders=d,origins=origins,target=target,
                shares={k:units[k]["toe"] for k in a+d},prepaid=[])
    _,seg = roster_r._board(dict(units=pooled,guards={},engaged=[]),q,p.dp.movement)
    b,menu = battle_o.roll(p,seed,s["index"],seg,pooled,info)
    offers = {side:[[list(r) for r in rows] for rows in menu[role]] for side,role in roles.items()}
    return dict(roles=roles,info=info,battle=b,claims={}),offers


def settle(s,rules,policy):
    s = deepcopy(s)
    row = s["rounds"][-1]
    b,info = row["battle"],row["info"]
    units = s["units"]
    losses = {k:(n,c) for plan in row["claims"].values() for k,n,c in plan}
    for k,price in b["charges"].items():
        u = units[k]
        n,c = losses.get(k,(0,0))
        s["ledger"][k][1] += n
        s["ledger"][k][2] += c
        u["toe"] -= n
        if not u["toe"]:
            del units[k]
            continue
        u.update(spent=str(int(u["spent"])+price-b["refunds"][k]),
                 cohesion=b["paid_levels"][k]-b["penalty"][row["roles"][u["side"]]])
        roster_r._rank(u)
        check(u["cohesion"]>rules["collapse"],"UNRESOLVED_COLLAPSE")
    fixtures_v.check_balance(s)
    a = sorted(units.keys()&set(info["attackers"]))
    d = sorted(units.keys()&set(info["defenders"]))
    pairs = {tuple((i,j) if row["side"]=="AX" else (j,i)) for i in a for j in d}
    tied = {tuple(e) for e in s["engaged"] if set(e)<=units.keys()}
    if len(b["surrender"])==2 or (b["result"] and b["result"]["engaged"]):
        tied.update(pairs)
    touch = {tuple(e) for e in s["contact"] if set(e)<=units.keys()}|pairs
    s["engaged"] = [list(e) for e in sorted(tied)]
    s["contact"] = [list(e) for e in sorted(touch-tied)]
    s["eligible"] = sorted(units.keys()&set(s["eligible"]))
    # A vacancy and a cohesion gain are distinct. HOLD suppresses only
    # the disputed §6.24 bonus, never the §10.24 destination.
    if not d:
        s["opened"] = [row["target"]]
        if not b["surrender"] or policy=="GAIN":
            for k in a:
                u = units[k]
                before = points.Account(u["cpa"],u["cohesion"],Fraction(u["spent"]))
                u["cohesion"] = points.recover(before,rules,vacated=True).cohesion
                s["awards"].append([row["cycle"],row["target"],k,before.cohesion,u["cohesion"]])
    return s
