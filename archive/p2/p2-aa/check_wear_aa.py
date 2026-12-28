"""Independent P2-AA wear reader, using P2-C's inclusive interval endpoints."""
from bisect import bisect_left
from collections import Counter
from copy import deepcopy
from fractions import Fraction
from functools import lru_cache
from hashlib import sha256
import json

from check_pool_p import _token
from custody import check,pinned
import inputs
import ledger


@lru_cache(maxsize=1)
def _second():
    return json.loads(pinned(inputs.LOCAL/"wear-B.json",inputs.PINS["wear-B"]))


def initialize(s):
    check("wear" not in s and not s["reaction_bp"] and type(s["motorized"]) is list,
          "AA_CHECK_OPEN")
    pools = {}
    for k in s["motorized"]:
        check(_token(k) and k in s["units"] and k not in pools,"AA_CHECK_ROSTER")
        pools[k] = dict(ready=8,initial=8,bar=0,checked=-1,bp="0",unavailable=0)
    s["wear"] = dict(index=0,stocks=pools,markers=[],checks=[],stops=[],trip=None,closing=None)
    return s


def available(s,key):
    if key in s["motorized"] and not s["wear"]["stocks"][key]["ready"]:
        return False
    return key in s["units"]


def _draft(s):
    w = s["wear"]
    check(w["closing"] is None and not w["stocks"].keys()^set(s["motorized"]),"AA_CHECK_CLOSED")
    separated = Counter()
    for marker in w["markers"]:
        check(type(marker["amount"]) is int and marker["amount"]>0
              and marker["unit"] in w["stocks"],"AA_CHECK_MARKER")
        separated[marker["unit"]] += marker["amount"]
    for k,x in w["stocks"].items():
        check(all(type(x[n]) is int for n in ("ready","initial","unavailable","checked","bar"))
              and x["initial"]==8 and x["bar"]==0 and 0<=x["ready"]<=8 and 0<=x["unavailable"]<=8
              and x["ready"]+x["unavailable"]==8-separated[k],"AA_CHECK_CONSERVE")
    return deepcopy(w)


def travel(s,before,rules,op,orders):
    w = _draft(s)
    check(op in ("MOVE","REACT","RETREAT","ROUTE") and type(orders) is list
          and (op=="ROUTE" or len(orders)==1),"AA_CHECK_EVENT")
    if op=="ROUTE":
        for k in w["stocks"].keys()-s["units"].keys():
            x = w["stocks"][k]
            x["unavailable"] += x["ready"]
            x["ready"] = 0
    price = Fraction(rules["terrain"]["clear"][2])
    check(price>=0,"AA_CHECK_RATE")
    keys = set()
    for pair in orders:
        check(type(pair) is list and len(pair)==2 and _token(pair[0])
              and pair[0] not in keys and pair[0] in before["units"]
              and type(pair[1]) is list and all(_token(h) for h in pair[1]),"AA_CHECK_ORDER")
        k,steps = pair
        keys.add(k)
        active = w["trip"]
        if op=="MOVE" and active and active["unit"]!=k:
            w["stops"].append(active)
            w["trip"] = active = None
        if op=="ROUTE" and (not steps or k not in s["units"]):
            continue
        check(steps and k in s["units"] and steps[-1]==s["units"][k]["at"]
              and (op!="MOVE" or len(steps)==1),"AA_CHECK_STOP")
        if k not in w["stocks"]:
            continue
        x = w["stocks"][k]
        check(x["ready"]>0 and x["unavailable"]==0,"UNRESOLVED_WEAR_UNAVAILABLE")
        start = before["units"][k]["at"]
        amount = Fraction(x["bp"])
        seen = {start}
        for h in steps:
            check(h not in seen,"AA_CHECK_LOOP")
            seen.add(h)
            amount += price
        x["bp"] = str(amount)
        if active and op=="MOVE":
            check(active["at"]==start,"AA_CHECK_TRIP")
            start = active["origin"]
        event = dict(op=op,unit=k,origin=start,at=steps[-1],bp=str(amount))
        if op=="MOVE":
            w["trip"] = None
            if k not in s["stopped"]:
                w["trip"] = event
                continue
        w["stops"].append(event)
    s["wear"] = w
    return s


def _pair(seed,start,faces):
    prefix = ledger.STREAM.encode()+bytes(1)+seed.to_bytes(8,"big")
    cursor,values,samples = start,[],[]
    for _ in range(2):
        for _ in range(64):
            check(cursor<2**64-1,"AA_CHECK_CURSOR")
            byte = int(sha256(prefix+cursor.to_bytes(8,"big")).hexdigest()[:2],16)
            bucket,face = divmod(byte,faces)
            valid = bucket<256//faces
            samples.append(dict(index=cursor,raw=byte,accepted=valid))
            cursor += 1
            if valid:
                values.append(face+1)
                break
        else:
            raise ValueError("AA_CHECK_DRAW")
    return cursor,values,samples


def settle(s,seed,phase):
    w = _draft(s)
    check(type(seed) is int and 0<=seed<2**63 and type(w["index"]) is int
          and 0<=w["index"]<2**64 and phase in ("III.G.2","RETREAT","ROUTE"),"AA_CHECK_PHASE")
    stops = w["stops"]+([w["trip"]] if w["trip"] else [])
    for event in stops:
        k = event["unit"]
        expected = "III.G.2" if event["op"] in ("MOVE","REACT") else event["op"]
        check(expected==phase and k in s["units"],"AA_CHECK_WINDOW")
        x = w["stocks"][k]
        table = _second()
        prior = x["ready"]
        amount = Fraction(event["bp"])
        raw = bisect_left(table["ceilings"][:-1],amount)
        check(prior>0 and raw>=x["checked"],"AA_CHECK_REPEATED")
        column = 0
        if amount>table["threshold"]:
            column = min(len(table["ceilings"])-1,max(0,raw+x["bar"]))
        start = w["index"]
        rate,broken,faces,samples = 0,0,[],[]
        if column and raw>x["checked"]:
            w["index"],faces,samples = _pair(seed,start,table["faces"])
            tier = bisect_left(table["last_pair"][column],faces[0]*10+faces[1])
            rate = table["percent"][tier]
            if prior!=1 or rate!=table["single_ignore"]:
                broken = (prior*rate+99)//100
                if rate==table["alternate"]["percent"]:
                    exact = prior*Fraction(table["alternate"]["ratio"])
                    check(broken==-(-exact.numerator//exact.denominator),"UNRESOLVED_WEAR_ROUNDING")
        x.update(ready=prior-broken,checked=raw or -1)
        if broken:
            w["markers"].append(dict(check=len(w["checks"]),unit=k,at=event["at"],amount=broken))
        w["checks"].append(event|dict(before=prior,after=x["ready"],raw=raw,column=column,
                                      percent=rate,broken=broken,phase=phase,stream=ledger.STREAM,
                                      start=start,end=w["index"],dice=faces,draws=samples))
    w.update(trip=None,stops=[])
    s["wear"] = w
    return s


def close(s):
    w = _draft(s)
    check(w["trip"] is None and not w["stops"],"AA_CHECK_PENDING")
    check(all(k in s["units"] or not x["ready"] for k,x in w["stocks"].items()),"AA_CHECK_LOST")
    w["closing"] = dict(stocks=w["stocks"],reaction_bp=s["reaction_bp"].copy())
    w["stocks"] = {k:x|dict(bp="0",checked=-1) for k,x in w["stocks"].items()}
    s.update(wear=w,reaction_bp={})
    return s
