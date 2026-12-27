"""DS. Host-only binding to the two opening assignments and dated formation charts."""
from collections import Counter
from itertools import product
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_mixed import _read
from land_opening_links import inputs as earlier,_where
from land_siting import archive,sources
from land import formation_chart as m
from land.kernel import canonical,digest,require

_DR="d5fe763ce7c90d7cb7dc1bc6d97ced2b9cbd31145f178b4954e0774591c16f3f"
_PINS={
    "first":"e4248c19eb2e423bb0d8ba7a1572ff870d9f7f5c04141fa90cf6d64708f8dad9",
    "second":"0e19405d8f6a5b413620c21a2bef4c851b695cea46823472620e2f034c6b96f4",
}


def tables():
    data=[]
    for k,pin in _PINS.items():
        reader=_read("p2-ds/"+k,pin)
        require(reader["reader"]==k,"DS_ID")
        data.append(reader["values"])
    a,b=data
    require(a["normal"].keys()==b["normal"].keys() and a["replacements"]==b["replacements"]
            and a["extra"]==b["extra"],"DS_NOTES")
    held=[]
    for group,values in a["normal"].items():
        for n,(total,scan) in enumerate(zip(values,b["normal"][group],strict=True),1):
            if total is None:
                held.append([group,n])
            else:
                require(total==(scan[0] or scan[1]),"DS_PERIOD")
    require(len(held)==1,"DS_NOT_FLAT")
    for group,limits in a["limits"].items():
        for (x,y),(u,w) in zip(limits,b["limits"][group],strict=True):
            require([x,y]==(["C",""] if w=="C" and u==1 else [str(u),w]),"DS_CAP")
    return a,b,held


def _slot(raw):
    line={}
    for token in raw.split("/"):
        key={"R":"brigade","B":"battalion","C":"company"}[token[0]]
        line.setdefault(key,[]).append(token[1:])
    return line


def _table(a):
    rules={}
    for code,(role,stop,*parts) in a["forms"].items():
        side="AX" if code.startswith("I") else "CW"
        level="division" if role in ("Q","T") else "brigade"
        choices=[[_slot(x) for x in " ".join(piece).split()]
                 for piece in product(*(s.split("|") for s in parts))]
        rules[code]=dict(side=side,level=level,choices=choices,windows=[[1,stop]])
    return rules


def _types(a,dm,dq,dp,base):
    given={}
    record=_read("p2-ds/binding","30cdaceb0a8e591feee470a1a19c6d333e0f2a57cde1b1b16a4c302336586e1f")
    require(record["reader"]=="binding" and not record["values"].keys()&a["heads"].keys(),"DS_BIND")
    assignments=a["heads"]|record["values"]
    for rule,labels in assignments.items():
        for name in labels.split():
            require(name not in given,"DS_DOUBLE_HQ")
            given[name]=rule
    rules=_table(a)
    kinds,profiles={},{}
    seen=set()
    for k,d in dq["units"].items():
        item=dm[k]
        tag=_where(item["source"]["locator"])
        nation=dp["units"][k]["nation"]
        if d["hq"]:
            code=given[tag]
            if tag in given:
                seen.add(tag)
            require(rules[code]["level"]==d["level"] and rules[code]["side"]==item["source"]["side"],
                    "DS_OWNER")
            kinds[k]=a["forms"][code][0]
            profiles[k]=[code]
        else:
            profiles[k]=[]
            kinds[k]=None if tag in a["wild"] else a["mapped"].get(nation,{}).get(
                d["role"],{}).get(dp["units"][k]["code"])
    require(seen==given.keys() and len(profiles)==285,"DS_ORDER")
    profiles[base["base"]]=[]
    kinds[base["base"]]="special"
    return kinds,profiles,rules


def inputs():
    plans,base,dq,dp,load,earlier_book=earlier()
    frozen=archive("DR",_DR)
    require(canonical([plans,earlier_book])==canonical(frozen[:2]),"DS_PRIOR")
    a,b,held=tables()
    dm=load["loadout"]["roster"]["report"]["units"]
    kinds,profiles,rules=_types(a,dm,dq,dp,base)
    proof=digest([sources(),_PINS,_DR,kinds,profiles])
    prepared,reports={},{}
    fields=("side","level","physical","hq","assigned","attached","at")
    for name,r in plans.items():
        units={k:dict({t:u[t] for t in fields},kind=kinds[k],profiles=profiles[k])
               for k,u in r["units"].items()}
        v=dict(units=units,rules=rules,at=[1,1],proof=proof)
        prepared[name]=v
        reports[name]=m.inspect(v,expected=digest(v))
    return reports,prepared,plans,base,dq,dp,load,a,b,held


def _feasible(slots,units,children,omit=None):
    # Hall's condition on every subset, independent of the augmenting paths.
    for mask in range(1,1<<len(children)):
        possible=set()
        for i,k in enumerate(children):
            if mask>>i&1:
                u=units[k]
                for j,slot in enumerate(slots):
                    if u["level"] in slot and (u["kind"] is None or u["kind"] in slot[u["level"]]):
                        possible.add(j)
        if len(possible-{omit})<mask.bit_count():
            return False
    return True


def run():
    reports,prepared,plans,base,dq,dp,load,a,b,held=inputs()
    totals=Counter()
    checks=0
    for name,report in reports.items():
        heads=report["heads"]
        require(len(heads)==52 and report["seal"]==reports["0"+name[1]]["seal"],"DS_SITE")
        v=prepared[name]
        units=v["units"]
        require(sum(len(r["members"]) for r in heads.values())==plans[name]["counts"]["assigned"]
                and sum(len(r["away"]) for r in heads.values())==plans[name]["counts"]["remote"],
                "DS_NOMINAL")
        for k,r in heads.items():
            totals[r["status"]]+=1
            require((r["status"]=="EXCEPTION")==(k==base["base"]),"DS_SPECIAL")
            for case in r["cases"]:
                rule=case["rule"]
                plan=v["rules"][rule]["choices"][case["option"]]
                use=case["use"]
                members=r["members"]
                require(_feasible(plan,units,members)==(use is not None),"DS_MATCH")
                spare=[i for i in range(len(plan)) if _feasible(plan,units,members,i)]
                require(spare==case["can_spare"],"DS_SPARE")
                checks+=1+len(plan)
                if use is None:
                    continue
                require(len(set(use.values()))==len(members) and sorted(use)==members,"DS_WITNESS")
                for child,n in use.items():
                    u=units[child]
                    cell=plan[n][u["level"]]
                    require(u["kind"] is None or u["kind"] in cell,"DS_CLASS")
                paper=a["normal"]["IT" if rule[0]=="I" else "CW"][int(rule[1:].rstrip("x"))-1]
                if rule.endswith("x"):
                    paper=a["replacements"][0][0]
                require(paper==case["maximum"] or case["maximum"]==paper+2
                        and units[k]["level"]=="brigade" and len(v["rules"][rule]["choices"])>1,
                        "DS_DENOMINATOR")
    # Even a unique match to a substitute configuration may not settle
    # whether its expanded allocation replaces the printed shell divisor.
    denominators={k:sorted({c["maximum"] for c in x["cases"]})
                  for k,x in reports["0A"]["heads"].items()}
    records=[reports,prepared,held,denominators]
    return dict(anchor=digest(records),checks=checks,totals=dict(totals),charts=sum(
                len(x) for x in b["normal"].values()),nested=len(held),heads=52,layouts=len(reports),
                alternatives=sum(len(v)>1 for v in denominators.values()),
                profiles=len(prepared["0A"]["rules"]),varying=sum(len(x["maxima"])>1 for x in
                reports["0A"]["heads"].values()),activated=0,strict_grants=0),records
