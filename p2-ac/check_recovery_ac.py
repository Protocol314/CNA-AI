"""AC-TOW secondary replay. Price the unsplit row, then reconstruct the split."""
from copy import deepcopy

import check_recovery_ab as prior
from check_recovery_ab import initialize,settle,finish
from custody import check


def _remaining(s):
    parts = s["recovery"]["markers"]
    repair = s.get("repair",{})
    fixed = repair.get("fixed",{})
    seen = repair.get("attempted",[])
    check(type(seen) is list and type(fixed) is dict,"AC_READ_REPAIR")
    counts = {}
    for i in seen:
        check(type(i) is int and i in range(len(parts)) and i not in counts
              and parts[i]["spent"]==0,"AC_READ_ATTEMPT")
        repaired = fixed.get(str(i),0)
        check(type(repaired) is int and repaired in range(parts[i]["amount"]+1),"AC_READ_FIXED")
        counts[i] = parts[i]["amount"]-repaired
    check(all(k in set(map(str,counts)) for k in fixed),"AC_READ_FIXED_INDEX")
    return counts


def travel(s,before,q,rules,op,orders):
    # Reconcile contacts against repaired totals after AB computes the
    # full timeline. Retain the prior identity of exhausted field rows.
    remaining = _remaining(s)
    old = s["recovery"]
    draft = prior.travel(s.copy(),before,q,rules,op,orders)["recovery"]
    events = draft["captures"]
    draft["captures"] = events[:len(old["captures"])]
    for row in events[len(old["captures"]):]:
        k = row["marker"]
        count = remaining.get(k,old["markers"][k]["amount"])
        if count:
            draft["captures"].append(dict(row,amount=count))
        else:
            draft["markers"][k] = deepcopy(old["markers"][k])
    return prior._commit(s,draft)


def step(s,q,rules,actor,args):
    log = s["recovery"]
    check(type(args) is list and len(args)==3 and type(args[0]) is int
          and 0<=args[0]<len(log["markers"]),"AC_READ_MARKER")
    i,n,path = args
    original = log["markers"][i]
    check(i not in _remaining(s) and type(n) is int and 1<=n<=original["amount"],
          "AC_READ_QUANTITY")
    moved = prior.step(s.copy(),q,rules,actor,[i,path])["recovery"]
    receipt = moved["tows"][-1]
    receipt.update(amount=n,source=i,origin=original["at"])
    balance = original["amount"]-n
    if balance:
        pieces = moved["markers"]
        receipt["marker"] = len(pieces)
        pieces.append(dict(pieces[i],amount=n))
        pieces[i] = dict(original,amount=balance)
    return prior._commit(s,moved)
