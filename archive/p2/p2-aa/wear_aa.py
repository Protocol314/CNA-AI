"""P2-AA. Homogeneous, independent support counters in a single OS.

Support points are not line TOE. Movement validation and roster changes
belong to the host. We batch ordinary journeys and reactions at III.G.2.
Post-batch voluntary and compelled retreats each have a stop of their own.
"""
from copy import deepcopy
from fractions import Fraction
from functools import lru_cache

import board
import crossing
from custody import check
import inputs
import wear


@lru_cache(maxsize=1)
def _table():
    # The two existing P2-C readings are independently pinned and reconciled.
    return inputs.readings()[0]


def initialize(s):
    keys = s["motorized"]
    check("wear" not in s and type(keys) is list and all(board.token(k) for k in keys)
          and set(keys)<=s["units"].keys() and len(keys)==len(set(keys))
          and not s["reaction_bp"],"AA_WEAR_INPUT")
    stocks = {k:dict(initial=8,ready=8,bar=0,checked=-1,unavailable=0,bp="0") for k in keys}
    s["wear"] = dict(stocks=stocks,index=0,checks=[],markers=[],stops=[],trip=None,closing=None)
    return s


def available(s,key):
    """Whether the live line still has an assigned movement pool, if required."""
    if key not in s["units"]:
        return False
    return key not in s["motorized"] or s["wear"]["stocks"][key]["ready"]>0


def _balance(w):
    marked = dict.fromkeys(w["stocks"],0)
    for marker in w["markers"]:
        n = marker["amount"]
        check(type(n) is int and n>0 and marker["unit"] in marked,"AA_WEAR_MARKER")
        marked[marker["unit"]] += n
    for key,x in w["stocks"].items():
        check(all(type(x[k]) is int for k in ("ready","initial","unavailable","checked","bar"))
              and x["initial"]==8 and x["bar"]==0 and min(x["ready"],x["unavailable"])>=0
              and x["ready"]+x["unavailable"]+marked[key]==x["initial"],"AA_WEAR_BALANCE")


def _finish(w):
    if w["trip"] is not None:
        w["stops"].append(w["trip"])
        w["trip"] = None


def travel(s,before,rules,op,orders):
    """Accept validated itineraries. Dead counters never reach their planned stops."""
    check(type(op) is str and op in ("MOVE","REACT","RETREAT","ROUTE")
          and type(orders) is list and (op=="ROUTE" or len(orders)==1),"AA_WEAR_ORDER")
    w = deepcopy(s["wear"])
    check(w["closing"] is None and set(w["stocks"])==set(s["motorized"]),"AA_WEAR_WINDOW")
    _balance(w)
    price = Fraction(rules["terrain"]["clear"][2])
    check(price>=0,"AA_WEAR_COST")
    if op=="ROUTE":
        for key,x in w["stocks"].items():
            if key not in s["units"] and x["ready"]:
                x.update(unavailable=x["ready"],ready=0)
    seen = set()
    for row in orders:
        check(type(row) is list and len(row)==2 and board.token(row[0]) and row[0] not in seen
              and row[0] in before["units"] and type(row[1]) is list
              and all(board.token(h) for h in row[1]),"AA_WEAR_PATH")
        key,path = row
        seen.add(key)
        if op=="MOVE" and w["trip"] and w["trip"]["unit"]!=key:
            _finish(w)
        if op=="ROUTE" and (not path or key not in s["units"]):
            continue
        check(path and key in s["units"] and path[-1]==s["units"][key]["at"]
              and (op!="MOVE" or len(path)==1),"AA_WEAR_ARRIVAL")
        if key not in w["stocks"]:
            continue
        x = w["stocks"][key]
        check(x["ready"]>0 and not x["unavailable"],"UNRESOLVED_WEAR_UNAVAILABLE")
        x["bp"] = str(Fraction(x["bp"])+price*len(path))
        origin = before["units"][key]["at"]
        check(origin not in path and len(set(path))==len(path),"AA_WEAR_JOURNEY")
        if op=="MOVE" and w["trip"]:
            check(w["trip"]["at"]==origin,"AA_WEAR_OVERLAP")
            origin = w["trip"]["origin"]
        stop = dict(unit=key,op=op,origin=origin,at=path[-1],bp=x["bp"])
        if op=="MOVE":
            w["trip"] = stop
            if key in s["stopped"]:
                _finish(w)
        else:
            w["stops"].append(stop)
    _balance(w)
    s["wear"] = w
    return s


def settle(s,seed,phase):
    """Post one complete batch on a private draft. No combat draws are consumed."""
    check(type(seed) is int and 0<=seed<2**63 and phase in ("III.G.2","RETREAT","ROUTE"),
          "AA_WEAR_PHASE")
    w = deepcopy(s["wear"])
    check(w["closing"] is None and type(w["index"]) is int and 0<=w["index"]<2**64,
          "AA_WEAR_WINDOW")
    _balance(w)
    _finish(w)
    allowed = ("MOVE","REACT") if phase=="III.G.2" else (phase,)
    for stop in w["stops"]:
        key = stop["unit"]
        check(stop["op"] in allowed and key in s["units"],"AA_WEAR_TIMING")
        x = w["stocks"][key]
        group = wear.Stock(key,"rated",x["bar"],x["ready"],x["checked"])
        check(group.ready>0,"UNRESOLVED_WEAR_UNAVAILABLE")
        rules = _table()
        plan = wear.plan(group,Fraction(stop["bp"]),rules)
        start = w["index"]
        end,dice,draws = crossing.draw(seed,start,plan.dice_count)
        result = wear.resolve(plan,dice,rules)
        if result.broken:
            w["markers"].append(dict(unit=key,at=stop["at"],amount=result.broken,
                                     check=len(w["checks"])))
        w["checks"].append(stop|dict(phase=phase,raw=plan.raw,column=plan.column,
                                     before=group.ready,after=result.stock.ready,
                                     percent=result.percent,broken=result.broken,
                                     stream=crossing.STREAM,start=start,end=end,
                                     draws=draws,dice=list(dice)))
        x.update(ready=result.stock.ready,checked=result.stock.checked)
        w["index"] = end
    w["stops"] = []
    _balance(w)
    s["wear"] = w
    return s


def close(s):
    """Both sides have now finished. Preserve support balances and close OS history."""
    w = deepcopy(s["wear"])
    check(w["closing"] is None and w["trip"] is None and not w["stops"],"AA_WEAR_CLOSE")
    _balance(w)
    w["closing"] = dict(stocks=deepcopy(w["stocks"]),reaction_bp=s["reaction_bp"].copy())
    for k,x in w["stocks"].items():
        check(k in s["units"] or not x["ready"],"AA_WEAR_LOST")
        x.update(bp="0",checked=-1)
    s.update(wear=w,reaction_bp={})
    return s
