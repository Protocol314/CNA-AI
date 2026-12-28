"""DW. Check the unmodified layouts and re-enumerate local capacity alternatives."""
from collections import Counter
from itertools import combinations,product
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_mixed import _read
from land_siting import archive,sources
from land_opening_grades import inputs as prior
from land_opening_links import _where
from land_site_limits import inputs as locations
from land import opening_stacks as m,stacking
from land.kernel import canonical,digest,require

_DU="e36bde74e0f6200509af50357583ef28dd6ed9e11c835c1e9b5e636e8e0b7514"
_DV="24738aacf75e590b96e71b227f6fd1577700f31b247fd2c9582cc4fcbe8538e3"
_PIN="9ce9ed4ba7da04d56fa2b8a6384f9b8aed08d63f80cfd649ed2765110c21260e"


def _services(data,base,dq,dp,load):
    reading=_read("p2-dw/service",_PIN)
    require(reading["reader"]=="service","DW_READER")
    facts=reading["values"]
    roster=load["loadout"]["roster"]
    book=roster["catalog"]["index"]
    source=roster["report"]["units"]
    rows={}
    require(facts["base"]==base["site"],"DW_HQ")
    used=set()
    anti={}
    for k,r in data["units"].items():
        if k==base["base"]:
            require(r["physical"]==base["physical"],"DW_FACE")
            rows[k]=dict(physical=r["physical"],post=facts["base"],pure=False,
                         marked=True,zero_plus=False,motor=None)
            continue
        d=dq["units"][k]
        item=dp["units"][k]
        ref=_where(source[k]["source"]["locator"])
        pure=d["role"] in ("AAB","AAC","LAB","HAB")
        require(d["face"]==r["physical"],"DW_PAIR")
        if pure:
            anti[ref]=d["position"]
        post=None
        if d["garrison"]:
            group=ref if ref in facts["posts"] else ref.rsplit(".",1)[0]
            post=facts["posts"][group]
            used.add(group)
        char=book[item["nation"]].get(item["code"],{})
        zero=char.get("cpa")==0 and "+" in char["mark"]
        rows[k]=dict(physical=d["face"],post=post,pure=pure,marked=d["garrison"],
                     zero_plus=zero,motor=None)
    require(used==facts["posts"].keys() and anti==facts["pure"]
            and sum(x["marked"] for x in rows.values())==facts["marked"]+1
            and not any(x["zero_plus"] for x in rows.values()),"DW_BOOK")
    return rows,facts


def inputs():
    ground,cells,bk,chart=locations()
    require(canonical([cells,ground])==canonical(archive("DV",_DV)[:2]),"DW_GEO")
    grades,data,plans,base,dq,dp,load,*_=prior()
    require(canonical([grades,data])==canonical(archive("DU",_DU)[:2]),"DW_PRIOR")
    services,facts=_services(data["0A"],base,dq,dp,load)
    require({x["post"] for x in services.values() if x["marked"]
             and not cells["sites"][x["post"]]["garrison"]}=={facts["except"]},"DW_INDEX")
    proof=digest([_PIN,_DU,_DV,sources()])
    assessed,inputs={},{}
    for name,army in data.items():
        require(all(s["post"] is None or s["post"]==army["units"][k]["at"]
                    for k,s in services.items()),"DW_PLACE")
        ship,=plans[name]["excluded"]
        face=dq["units"][ship]
        require(face["mark"]=="N-" and face["level"] is None and face["role"] is None
                and not dp["units"][ship]["lots"] and face["face"]==bk[int(name[0])][
                    "proposed"][ship]["physical"],"DW_NAVAL")
        nonland={ship:dict(physical=face["face"],kind="SHIP",evidence=face["seal"])}
        v=dict(nonland=nonland,army=army,ground=ground,services=services,proof=proof,
               special={base["base"]:base["site"]},omitted=plans[name]["excluded"],
               company_max=chart["company_max"])
        inputs[name]=v
        assessed[name]=m.review(v,expected=digest(v))
    return assessed,inputs,grades,cells,plans,bk


def _compare(v,by,grades,cells,plan):
    units,s=v["army"]["units"],v["services"]
    trials=[]
    for at,row in by.items():
        site=cells["sites"][at]
        keys=sorted(k for k in plan["groups"] if units[k]["at"]==at)
        require(row["pieces"]==keys,"DW_MEMBERS")
        if site["box"]:
            require(row["status"]=="BOX" and not row["outcomes"],"DW_BOX")
            continue
        posted={k for k in keys if s[k]["post"]==at}
        regular={k for k in posted if all(s[t]["post"]==at for t in plan["groups"][k])}
        variants={frozenset(regular),frozenset(posted)}
        if not site["garrison"]:
            variants.add(frozenset())
        cases=set()
        for free in sorted(variants,key=sorted):
            for values in product(*(grades["pieces"][k] for k in keys)):
                weights=dict(zip(keys,values,strict=True))
                companies={k for k in keys if not weights[k] and not units[k]["assigned"]
                           and units[k]["kind"] not in ("hq","single")}
                available=[k for k in keys if k not in free and s[k]["pure"]
                           and (weights[k] or k in companies)]
                count=len(available) if site["city"] else min(len(available),site["air_slots"])
                for exempt in combinations(available,count):
                    remaining=set(keys)-free-set(exempt)
                    pair=sum(weights[k] for k in remaining),len(companies&remaining)
                    cases.add(pair)
                    # Collapse real trees first. Only the residual charged counters
                    # reach this independent stop-limit checker.
                    visible={k:dict(size="company" if k in companies else "other",
                             at=at,side=units[k]["side"],parent="",stack=weights[k],
                             kind="other",on_route=False,combat=True,motor=False)
                             for k in remaining}
                    try:
                        actual=stacking.check(visible,at,site["limits"][0],0,v["company_max"],
                                              city=site["city"])
                    except ValueError as e:
                        require(str(e)==("ILLEGAL_STACK_CAPACITY" if pair[0]>site["limits"][0]
                                else "ILLEGAL_COMPANY_CAPACITY"
                                if not site["city"] and pair[1]>v["company_max"] else ""),
                                "DW_REJECT")
                        ok=False
                    else:
                        require((actual["stack"],actual["companies"])==pair,"DW_VISIBLE")
                        ok=True
                    trials.append([at,sorted(remaining),list(pair),ok])
        require(row["outcomes"]==list(map(list,sorted(cases))),"DW_COMBINATIONS")
        decisions={x[-1] for x in trials if x[0]==at}
        expected="FIT" if decisions=={True} else "OVER" if decisions=={False} else "DEPENDENT"
        require(row["status"]==expected,"DW_RESULT")
    return trials


def run():
    assessed,data,grades,cells,plans,bk=inputs()
    layouts,checks={},{}
    for name,r in assessed.items():
        require(r["seal"]==digest({k:x for k,x in r.items() if k!="seal"})
                and r["grades"]==grades[name]["seal"] and r["ground"]==cells["seal"],"DW_SEALS")
        by=r["sites"]
        checks[name]=_compare(data[name],by,grades[name],cells,plans[name])
        layouts[name]=dict(status=dict(Counter(x["status"] for x in by.values())),
                           pieces=sum(len(x["pieces"]) for x in by.values()),
                           varied=sum(len(x["outcomes"])>1 for x in by.values()),
                           pending=sum(len(x["pending"]) for x in by.values()))
    records=[assessed,data,checks]
    s=data["0A"]["services"]
    return dict(anchor=digest(records),layouts=layouts,visits=sum(len(x["sites"])
                for x in assessed.values()),tests=sum(map(len,checks.values())),
                posted=sum(x["marked"] for x in s.values()),pure=sum(x["pure"] for x in s.values()),
                zero=sum(x["zero_plus"] for x in s.values()),strict_grants=0,activated=0),records
