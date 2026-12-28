"""FE. Recheck eligibility and individual donor balances on both intake profiles."""
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_catalog import index
from land_front_commitment import inputs as entries
from land_front_outcome import _FB
from land_mixed import _read
from land_siting import archive
from land import engine,front_guards as m
from land.kernel import canonical,digest,require


_FD="a28d4b533673d6d9030c962d16877cd420d19c84344fb6aeaea803c118bc9936"
_FIRST="7bba61133e1067c419fa29b5991a08eea2eb2cd72e2abc5ffa78d1bd2324b0be"
_SECOND="de75bb64ddf09ef47cd238869aeab93ca9556e28646f445251dfc5670278a393"


def terms():
    a=_read("p2-fe/first",_FIRST)["values"]
    b=_read("p2-fe/second",_SECOND)["values"]
    reg=index("register",13)["SEP-056-1"]
    require(reg["applied"] and reg["strict"]=="UNRESOLVED" and reg["status"]=="APPLIED_PRIVATE"
            and a["refs"][-1]==reg["id"],"FE_AUTHORITY")
    require([a[k] for k in ("limit","camp")]==b["group"] and a["free"]==b["path"]
            and a["capacity"]==b["moving"] and a["infantry"]==b["person"]
            and a["guard"]==b["guard"] and a["convoy"]==b["convoy"],"FE_READINGS")
    del a["refs"]
    return a|dict(proof=digest([_FIRST,_SECOND,reg]),timing=b["order"],stack_cost=1)


def inputs():
    r=terms()
    cases=iter(archive("FD",_FD))
    for (tags,v,t),(prev,tip,items) in zip(entries(),archive("FB",_FB),strict=True):
        a=v["approach"]
        require(tags==prev and v["contact"]["record"]["tip"]==tip,"FE_VISIT")
        route=None
        for fb,order in items:
            if order["status"]!="BASIC":
                continue
            for at in t["targets"]:
                ref,cp,record=next(cases)
                parent=cp["start"]["parent"]
                p=parent["start"]["plan"]
                require(order["proof"]==digest(fb) and p["receipt"]==order
                        and canonical(p["commit"])==canonical(t) and record["prior"]==ref
                        and record["settlement"]["at"]==at,"FE_ANCHOR")
                got=m.fd._inspect(parent,cp,expected=digest(cp))
                require(canonical(got)==canonical(record),"FE_REPLAY")
                if route is None:
                    route=m._route(a,p)
                yield v,p,cp,record,route,r
    require(next(cases,None) is None,"FE_EXCESS")


def check(arm,members,s,uid,transfer,rules):
    d=s["defense"]
    q=s["claim"]
    remaining=d["units"][uid]["after"]
    donor=transfer["donor"]
    g=transfer["guard"]
    lot=transfer["prisoners"]
    require(g["steps"]==1 and donor["after"]+1==remaining and donor["after"]>0
            and donor["unit"]==g["source"]==uid and g["at"]==s["at"]
            and g["cohesion"]==d["cohesion"][uid] and g["spent"]==d["spent"][uid]
            and g["cpa"]==rules["guard"],"FE_OFFICER")
    require(donor["shell"]==(2*(remaining-1)<arm[uid]["maximum"]) and
            sum(d["units"][k]["after"] for k in members if k!=uid)+donor["after"]+1==d["after"],
            "FE_PEOPLE")
    require(transfer["route"]==[q["at"],q["target"]] and q["at"]!=q["target"]
            and lot["spent"]==0 and lot["source"]==q["unit"] and lot["custodian"]==g["id"]
            and lot["at"]==q["target"] and lot["owner"]==q["owner"] and g["side"]==q["captor"]
            and lot["count"]==q["count"] and transfer["site"]["guards"]==1
            and not transfer["site"]["camp"],"FE_DIRECT")


def run():
    counts=Counter()
    rows=[]
    for i,(v,p,cp,record,route,rules) in enumerate(inputs()):
        t=p["commit"]
        s=record["settlement"]
        q=s["claim"]
        arm=v["approach"]["source"]["source"]["army"]["units"]
        marks=v["approach"]["source"]["source"]["marks"]["units"]
        plan=m._plan(t,record,route,rules)
        h=engine.Engine(m.name,m.opening(plan,expected=plan["seal"]),cp["seed"])
        alt=m._plan(t,record,route,rules|dict(timing="COMMON"))
        require(not h.candidates("CW") and bool(alt["held"])==bool(q),"FE_COMMON")
        if q:
            at=s["at"]
            d=s["defense"]
            members=d["units"]
            eligible=sorted(k for k,x in arm.items() if x["at"]==at and marks[k]["role"]=="INB"
                            and members[k]["after"]>1)
            require(h.candidates("AX")==[["ACCEPT",[k]] for k in eligible] and len(eligible)==6
                    and not s["engaged"] and t["entry"]["size"]<=route["stack"]
                    and route["positions"][at]+rules["stack_cost"]<=route["limit"],"FE_ELIGIBLE")
            for uid in eligible:
                transfer=m._accept(plan,uid)
                check(arm,members,s,uid,transfer,rules)
                counts["eligible"]+=1
                counts["shell_options"]+=int(transfer["donor"]["shell"])
            h.submit("guard",0,"AX","ACCEPT",[eligible[i%len(eligible)]])
            tx=h.state["handoff"]
            check(arm,members,s,eligible[i%len(eligible)],tx,rules)
            counts["assigned"]+=1
            counts["chosen_shell"]+=int(tx["donor"]["shell"])
            counts["paid"]+=int(tx["guard"]["spent"]>0)
            counts["prisoners"]+=q["count"]
            counts["pending"]+=int(bool(s["attack"]["pending"]))
            counts["alternate_held"]+=1
        else:
            require(h.state["phase"]=="CLEAR" and not h.candidates("AX"),"FE_EMPTY")
            counts["clear"]+=1
        end=h.checkpoint()
        receipt=m._inspect(plan,end,expected=digest(end))
        require(not receipt["activated"] and not receipt["held"] and receipt["prior"]==record["seal"]
                and end["record"]["cursor"]==0,"FE_LINK")
        rows.append([record["seal"],end,receipt,alt["held"]])
    require(counts["assigned"]==counts["alternate_held"] and counts["clear"]>0,"FE_UNITS")
    return dict(anchor=digest(rows),cases=len(rows),counts=dict(counts),commands=counts["assigned"],
                convoy_moves=0,strict_grants=0,activated=0),rows
