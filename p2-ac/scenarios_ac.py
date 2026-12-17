"""AC overlays are anchored to the AB opening, never to its closing balances."""
from copy import deepcopy
from custody import check,digest
import scenarios_ab as prior
import scenarios_y
import source_ac


def case(parent,*,facility="",supply=4,partial=0,fix="",limit=0,**updates):
    return prior.CASES[parent]|dict(parent_ab=parent,facility=facility,supply=supply,
                                   partial=partial,fix=fix,limit=limit)|updates


CASES = {k:case(k) for k in prior.CASES}
CASES.update({
    "footLimit":case("wearLift",repeat=3),
    "footAcross":case("wearLift",repeat=4),
    "pinnedPledge":case("pinActive",moves=prior.TAG),
    "pinnedAgain":case("pinActive",moves=prior.TAG,repeat=2),
    "pinnedPartner":case("pinActive",moves=prior.TAG),
    "pinnedCW":case("allPinnedCW",fire=prior.HIT),
    "field":case("wearLift",seed=89,fix="FIELD"),
    "fieldCW":case("wearLift",seed=102,fix="FIELD"),
    "fieldMiss":case("wearLift",fix="FIELD"),
    "partial":case("wearLift",seed=89,partial=1,fix="FIELD",facility="TOW"),
    "partialMiss":case("wearLift",partial=2,fix="FIELD",facility="TOW"),
    "fullTow":case("wearLift",seed=89,tow=True,facility="TOW"),
    "temporary":case("wearLift",seed=89,facility="TEMP",fix="TEMP"),
    "major":case("wearLift",seed=89,facility="MAJOR",fix="MAJOR"),
    "majorCW":case("wearLift",seed=59,facility="MAJOR",fix="MAJOR"),
    "limited":case("wearLift",seed=59,facility="MAJOR",fix="MAJOR",supply=2),
    "depotMiss":case("wearLift",facility="TEMP",fix="TEMP",limit=1),
    "emptyStores":case("wearLift",facility="TEMP",supply=0),
})


def opening(p,key,wear,recovery,duty,repair):
    check(type(key) is str and key in CASES,"AC_CASE")
    spec = CASES[key]
    origin = spec["parent_ab"]
    row = scenarios_y._parent(p.ab_review,origin)
    parent,s,q,actor = prior.opening(p,origin,wear,recovery)
    check(all(parent[n]==row[n] for n in ("active","initial","receipt","seed")),"AC_PARENT")
    if key in ("fieldCW","majorCW"):
        # Mirror only the two ordinary, unguarded lines of this overlay.
        check(set(s["units"])=={"a","b"} and not s["guards"] and not s["support"],"AC_MIRROR")
        for u in s["units"].values():
            u["side"] = {"AX":"CW","CW":"AX"}[u["side"]]
        actor = "CW"
    if key=="pinnedPartner":
        s["units"]["f"] = deepcopy(s["units"]["a"])|dict(at="n1")
        s["initial_toe"]["f"] = s["units"]["f"]["toe"]
        s["ledger"]["f"] = [s["initial_toe"]["f"],0,0]
        s["eligible"] = sorted(s["eligible"]+["f"])
    if key=="pinnedCW":
        s["transport"]["a"] = dict(issued=7,required=7,mode="MOTOR")
        del s["wear"]
        wear.initialize(s)
    site = spec["facility"]
    if site:
        s["recovery"]["facilities"][actor] = ["w" if site=="TOW" else "s"]
    stock = {side:{h:dict(kind=site if site in ("TEMP","MAJOR") else "TEMP",
                          stores=spec["supply"],fuel=spec["supply"]) for h in sites}
             for side,sites in s["recovery"]["facilities"].items()}
    duty.initialize(s)
    repair.initialize(s,stock)
    seed = parent["seed"] if spec["seed"] is None else spec["seed"]
    base = dict(id=key,origin=origin,seed=seed,active=actor,graph=p.dp.graph.hash,
                profile=source_ac.PROFILE,parent=source_ac.PARENT,receipt=row["hash"],initial=digest(s))
    return base,s,q,actor
