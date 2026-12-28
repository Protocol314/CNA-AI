"""AC-CHECK. Reconstruct §22 medium-truck orders from the secondary reading.

This reader prices a supplied order against the current board. It neither
imports the repair menu nor accepts any result, cost or roll from a player.
"""
from copy import deepcopy
from hashlib import sha256
import json

import check_recovery_ab
from custody import LOCAL,check,pinned


PIN = "060c5593af86e5226b9d08c1f3313ee403b81260e0a22a87ea6ed3111f38dd6e"
_DOMAIN = b"CNA-AI/repair/sha256-byte/v1"
_OTHER = {"AX":"CW","CW":"AX"}


def initialize(s,stock):
    check("repair" not in s and set(stock)==set(_OTHER),"AC_READ_OPEN")
    for owner,sites in stock.items():
        check(set(sites)==set(s["recovery"]["facilities"][owner]),"AC_READ_SITES")
        for row in sites.values():
            check(row["kind"] in {"TEMP","MAJOR"} and
                  all(type(row[f]) is int and row[f]>=0 for f in ("fuel","stores")),"AC_READ_SUPPLY")
    s["repair"] = {"initial":deepcopy(stock),"stock":deepcopy(stock),"index":0,"finished":[],
                   "orders":[],"attempted":[],"fixed":{},"returns":[]}
    return s


def apply(mode,die,n):
    """B records the inclusive upper face of each range."""
    check(type(mode) is str and mode in ("FIELD","TEMP","MAJOR")
          and type(die) is type(n) is int and 1<=die<=6 and n>0,"AC_READ_REPAIR_CELL")
    table = json.loads(pinned(LOCAL/"p2-ac"/"repair-B.json",PIN))
    value = next(v for end,v in table[mode] if die<=end)
    if mode=="FIELD":
        return min(n,value)
    if [n,value]==table["ignore"]:
        return 0
    whole,remainder = divmod(n*value,100)
    return whole+bool(remainder)


def _draw(seed,start):
    check(type(seed) is type(start) is int and 0<=seed<2**63 and 0<=start<=2**64-256,
          "AC_READ_REPAIR_CURSOR")
    prefix = _DOMAIN+seed.to_bytes(8,"big")
    draws = []
    for index in range(start,start+256):
        byte = sha256(prefix+index.to_bytes(8,"big")).digest()[0]
        draws.append(byte)
        if byte<252:
            return draws,1+byte%6
    raise ValueError("AC_READ_REPAIR_LIMIT")


def _window(s,actor):
    r = s["repair"]
    check(type(actor) is str and actor in _OTHER and actor in s["recovery"]["finished"]
          and actor not in r["finished"],"AC_READ_REPAIR_PHASE")
    return deepcopy(r)


def _balance(s,r):
    """Recompute resource and marker balances from the initial stock."""
    stock = deepcopy(r["initial"])
    attempted,success = [],{}
    keys = set()
    for item in r["orders"]:
        side,at,group = item["side"],item["at"],item["group"]
        check((side,at,group) not in keys,"AC_READ_REPAIR_REPEAT")
        keys.add((side,at,group))
        n = item["quantity"]
        price = 0 if item["mode"]=="FIELD" else n
        check(item["cost"]==price,"AC_READ_REPAIR_BILL")
        if price:
            site = stock[side][at]
            for name in ("fuel","stores"):
                site[name] -= price
                check(site[name]>=0,"AC_READ_REPAIR_OVERDRAW")
        total = done = 0
        for i,used,fixed in item["allocation"]:
            check(i not in attempted and 0<used<=s["recovery"]["markers"][i]["amount"]
                  and 0<=fixed<=used,"AC_READ_REPAIR_ALLOCATION")
            attempted.append(i)
            success[str(i)] = fixed
            total += used
            done += fixed
        check(n==total and item["repaired"]==done,"AC_READ_REPAIR_COUNT")
    check(r["stock"]==stock and r["attempted"]==attempted and r["fixed"]==success,
          "AC_READ_REPAIR_BALANCE")


def _eligible(s,actor,at,group,mode):
    for i,marker in enumerate(s["recovery"]["markers"]):
        if (marker["at"]!=at or marker["owner"]!=actor or marker["unit"] not in s["transport"]
                or i in s["repair"]["attempted"] or marker["spent"]!=0
                or marker["phase"] not in ("DEPOT","FIELD")):
            continue
        if mode!="FIELD" and marker["phase"]!="DEPOT":
            continue
        category = "CW" if actor=="CW" else {"AX":"DE","CW":"CAP"}[marker["side"]]
        if category==group:
            n = marker["amount"]
            check(type(n) is int and n>0,"AC_READ_REPAIR_MARKER")
            yield i,n


def step(s,q,rules,actor,args,seed):
    r = _window(s,actor)
    check(type(args) is list and len(args)==4 and all(type(x) is str for x in args[:3])
          and type(args[3]) is int and args[3]>0,"AC_READ_REPAIR_SCHEMA")
    at,group,mode,n = args
    check(mode in ("FIELD","TEMP","MAJOR") and
          not any((o["side"],o["at"],o["group"])==(actor,at,group) for o in r["orders"]),
          "AC_READ_REPAIR_ORDER")
    graph,_ = check_recovery_ab._world(q)
    enemy,zones = check_recovery_ab._occupied(s["units"],rules,_OTHER[actor])
    check(at in graph and at not in enemy and (mode=="MAJOR" or zones.isdisjoint(graph[at])),
          "AC_READ_REPAIR_CONTROL")
    pieces = list(_eligible(s,actor,at,group,mode))
    available = sum(size for _,size in pieces)
    check(n<=available,"AC_READ_REPAIR_STOCK")
    price = 0
    if mode=="FIELD":
        friendly,_ = check_recovery_ab._occupied(s["units"],rules,actor)
        check(at in friendly and n==available,"AC_READ_REPAIR_FIELD")
    else:
        facility = r["stock"].get(actor,{}).get(at)
        check(facility is not None and facility["kind"]==mode,"AC_READ_REPAIR_SITE")
        price = n
        for kind in ("fuel","stores"):
            check(type(facility[kind]) is int and facility[kind]>=price,"AC_READ_REPAIR_SUPPLIES")
            facility[kind] -= price

    start = r["index"]
    draws,die = _draw(seed,start)
    restored = apply(mode,die,n)
    r["index"] += len(draws)
    # The first n points are attempted and the first restored points succeed.
    # Intersect each marker's interval with those two ordered prefixes.
    offset = 0
    allocation = []
    for i,count in pieces:
        if offset>=n:
            break
        stop = offset+count
        used = min(stop,n)-offset
        fixed = max(0,min(stop,restored)-offset)
        allocation.append([i,used,fixed])
        r["attempted"].append(i)
        r["fixed"][str(i)] = fixed
        offset = stop
    if restored:
        r["returns"].append(dict(side=actor,at=at,group=group,order=len(r["orders"]),
                                 amount=restored,kind="MEDIUM",status="AVAILABLE",
                                 assigned=False,needs_fuel=True,training=False))
    r["orders"].append(dict(side=actor,at=at,group=group,mode=mode,quantity=n,cost=price,
                             start=start,end=r["index"],draws=draws,die=die,
                             repaired=restored,allocation=allocation))
    _balance(s,r)
    s["repair"] = r
    return s


def finish(s,actor):
    r = _window(s,actor)
    _balance(s,r)
    r["finished"].append(actor)
    s["repair"] = r
    return s
