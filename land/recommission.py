"""BC. AC receipt -> AD assignment, issue and move -> AF next-stop check.

Stationary releases, old disabled stock and new casualties remain separate
even when an unassigned fragment shares the destination's model and owner.
"""
from copy import deepcopy
import re

from . import remount, terrain, wear
from .kernel import canonical, digest, integer, require, token

name = "BC/vehicle-return-v1"


def opening(*, row, fuel, mount, allowance, chart, nation, model, legs):
    require(type(row) is dict and token(row.get("parent")) and
            re.fullmatch("[0-9a-f]{64}",row["parent"]) and token(nation) and token(model)
            and type(legs) is list and all(type(v) is list and len(v) == 5 and v[0] == row["at"]
            and v[4] in terrain.WEATHER for v in legs), "BC_RETURN")
    wear._chart(chart)
    c = dict(row=row,fuel=fuel,mount=mount,allowance=allowance,chart=chart,nation=nation,
             model=model,legs=legs)
    r = remount.opening(row,fuel=fuel,mount_cost=mount,truck_cpa=allowance,
                        links=[v[:4] for v in legs])
    return deepcopy({"config":c,"seal":digest(c),"return":r,"at":row["at"],
                     "prior_site":row["at"],"totals":None,"checks":[],"status":"ORG"})


def validate_initial(s):
    require(canonical(s) == canonical(opening(**s["config"])), "BC_RETURN_START")


def validate(s):
    r,c = s["return"],s["config"]
    remount.validate(r)
    require(digest(c) == s["seal"] and s["at"] == r["at"] and s["prior_site"] == r["origin"]
            and c["row"]["parent"] == r["parent"], "BC_RETURN_ID")
    if s["status"] == "CLOSED":
        n = s["totals"]
        require(r["phase"] in ("STOP","III.G.2") and sum(n.values()) == r["initial"]
                and all(integer(v) for v in n.values()) and n["ready"]+n["new"] == r["ready"]
                and n["new"] == sum(x["broken"] for x in s["checks"]), "BC_RETURN_BALANCE")
    else:
        require(s["totals"] is None and s["checks"] == [] and s["status"] ==
                ("CHECK" if r["phase"]=="III.G.2" else "ORG"), "BC_RETURN_PHASE")


def choices(s,actor):
    if s["status"] == "ORG":
        yield from remount.choices(s["return"], actor)
    elif s["status"] == "CHECK" and actor == s["return"]["side"]:
        yield "CHECK",[]


def observe(s,actor):
    out = remount.observe(s["return"],actor)
    return out | dict(status=s["status"],totals=s["totals"] if actor == s["return"]["side"] else None)


def apply(s,actor,op,args,roll):
    r,c = s["return"],s["config"]
    if op != "CHECK":
        remount.apply(r,actor,op,args,roll)
        s["at"] = r["at"]
        if op == "MOVE":
            s["status"] = "CHECK"
        if op != "HOLD":
            return
    else:
        key,chart = r["unit"],c["chart"]
        path, = [row for row in c["legs"] if row[1] == r["at"]]
        stock = dict(kind="truck",unit=key,ready=r["ready"],nation=c["nation"],model=c["model"],
                     bar=chart["bar"]["truck"],bp="0",checked=-1)
        legs = [dict(cp=path[2],bp=path[3],road=False,weather=path[4])]
        after,s["checks"] = wear.stop({key:stock},legs,chart,roll)
        s["bp"] = after[key]["bp"]
    new = sum(item["broken"] for item in s["checks"])
    s.update(status="CLOSED",totals=dict(ready=r["ready"]-new,new=new,free=r["free"],
                                       old=r["broken"],destroyed=r["destroyed"]))
