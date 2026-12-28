"""Authenticated X initial states plus small, named experiments on the same map."""
from copy import deepcopy

from custody import check,digest
import scenarios_x


# origin, first side script, second side script, optional escort
# A script has one string per segment. The host owns every decision window.
CASES = {
    "repeat": ("refuse",("stand","stand"),("stand",),""),
    "repeatCW": ("splitCW",("stand","stand"),("stand",),""),
    "again": ("refuse",("stand","stand"),("stand","stand"),""),
    "split": ("split",("split",),("stand",),""),
    "reinforce": ("join",("guardIn","stand"),("stand",),""),
    "fresh": ("join",("lineIn","force"),("stand",),""),
    "optional": ("refuse",("stand","force"),("stand",),""),
    "paid": ("stout",("stand","stand"),("stand",),""),
    "paidCW": ("stoutCW",("stand","stand"),("stand",),""),
    "stretch": ("stout",("stand",)*4,("stand",)*4,""),
    "mirror": ("stoutCW",("stand",)*3,("stand",)*2,""),
    "freeLine": ("escape",("lineIn",),("stand",),""),
    "exitLoss": ("escape",("lastIn",),("stand",),""),
    "alt": ("crossed",("back","back"),("stand",),""),
    "halt": ("join",("guardIn","take"),("stand",),""),
    "rest": ("pass",("stand",)*4,("stand",),""),
    "share": ("surrender",("stand",),("stand",),""),
    "back": ("surrenderCW",("stand",),("stand",),""),
    "survive": ("doubleCW",("stand",),("stand",),""),
    "relief": ("shared",("stand","stand"),("stand",),""),
    "vacancy": ("double",("stand","advance"),("stand",),""),
    "escort": ("escort",("stand",),("stand",),"first"),
    "pressure": ("cost",("stand",),("stand",),""),
    "abstain": ("pass",("stand",),("stand",),""),
    "contact": ("contact",("stand",),("stand",),""),
    "joined": ("join",("guardIn",),("stand",),""),
    "joinedLine": ("join",("lineIn",),("stand",),""),
    "joinedCW": ("joinCW",("guardIn",),("stand",),""),
    "lineLoss": ("join",("lineLoss",),("stand",),""),
    "last": ("join",("lastIn",),("stand",),""),
    "cross": ("crossed",("stand",),("stand",),""),
    "chain": ("crossed",("stand","stand"),("stand","stand"),""),
    "chainCW": ("crossCW",("stand","stand"),("stand","stand"),""),
    "flow": ("escape",("guardIn","force"),("stand","stand"),""),
    "flowCW": ("escapeCW",("allIn","force"),("stand","stand"),""),
    "entry": ("escape",("guardIn",),("stand",),""),
    "entryCW": ("escapeCW",("guardIn",),("stand",),""),
    "group": ("escape",("allIn",),("stand",),""),
    "carried": ("inherit",("walk",),("stand",),""),
}


def _parent(doc,key):
    row, = [r for r in doc["episodes"] if r["id"]==key]
    check(row["hash"]==digest({k:v for k,v in row.items() if k!="hash"}),"Y_PREFIX")
    return row


def _prior_group(p,s,q,actor):
    # Only the size and debit of the opening lot are drawn from W. No
    # statement about its history or current position in that run is implied.
    w = _parent(p.w_review,"inherit")["state"]
    i, = [i for i,l in enumerate(w["lots"]) if l["phase"]=="FREE" and l["active"]==5]
    x,lot = w["escapes"][i],w["lots"][i]
    check(not lot["contacts"] and lot["layout"]==q["state"]["layout"],"Y_LOT")
    del s["sites"]["u"]
    s["guards"]["g3"].update(group="",assigned=False)
    s["groups"]["p"] = dict(at="n1",initial=5,held=0,phase="EMPTY",guards={},spent=x["spent"])
    s["owners"]["p"] = "AX" if actor=="CW" else "CW"
    s["escapes"].append(dict(id="p",count=5,at="n1",spent=x["spent"]))
    s["lots"].append(deepcopy(lot)|dict(at="n1"))


def synthetic(p,q,origin,actor):
    if origin in ("join","joinCW"):
        s = scenarios_x.formation("fan",actor)
        s["units"]["z"]["at"] = "e1"
        for key in ("j","k","g3"):
            s["units"][key]["at"] = "n1"
        s["groups"]["p"]["at"] = "n1"
        s["sites"]["n1"] = s["sites"].pop("u")
    elif origin in ("crossed","crossCW","stout","stoutCW"):
        s = scenarios_x.formation("wings",actor)
        for key,h in (("ax","s"),("zz","w")):
            s["units"][key] = scenarios_x.counter(actor,h,10,10)
            s["initial_toe"][key] = 10
            s["ledger"][key] = [10,0,0]
        s["eligible"] = sorted(["a","z","ax","zz"])
        if origin.startswith("stout"):
            for key in "bcjk":
                s["units"][key]["toe"] = 9
                s["initial_toe"][key] += 3
                s["ledger"][key][0] += 3
    else:
        check(origin in ("escape","escapeCW"),"Y_ORIGIN")
        s = scenarios_x.formation("fan",actor)
        _prior_group(p,s,q,actor)
    s.update(report={},plan=[],resolved=[],paid={},fallen={},offset=0)
    return s


def opening(p,key):
    check(type(key) is str and key in CASES,"Y_SAMPLE")
    origin = CASES[key][0]
    q = {"state":{"layout":deepcopy(p.parent["camps"][0]["state"]["layout"])}}
    if origin in scenarios_x.CASES:
        row = _parent(p.x_review,origin)
        head,s,q,actor = scenarios_x.opening(p,origin)
        check(head["initial"]==row["initial"] and head["receipt"]==row["receipt"]
              and head["seed"]==row["seed"] and head["active"]==row["active"],"Y_X_INPUT")
        seed,receipt = row["seed"],row["hash"]
    elif origin=="inherit":
        row = _parent(p.w_review,origin)
        s,seed,actor,receipt = deepcopy(row["state"]),row["seed"],"AX",row["hash"]
        s.update(report={},plan=[],resolved=[],paid={},fallen={},offset=len(s["rounds"]),
                 eligible=sorted(k for k,u in s["units"].items() if u["side"]==actor and k not in s["guards"]),
                 guard_moves=[])
    else:
        actor = "CW" if origin.endswith("CW") else "AX"
        s = synthetic(p,q,origin,actor)
        seed = 1
        receipt = digest([origin,actor,s,q])
    check(not s["pending"],"Y_PENDING")
    s.update(segments=[])
    base = dict(id=key,origin=origin,seed=seed,active=actor,graph=p.dp.graph.hash,
                profile="DEV-LAND-REPEATED-FRONTS",parent="f9973ae2fe3337284400df136652afa2624587bde1bbe9c92811ec80066ba41f",
                receipt=receipt,initial=digest(s))
    return base,s,q,actor
