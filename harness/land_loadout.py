"""DP. Original arrival evidence and independent weapon capacity checks."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_mixed import _read
from land_siting import archive
from land_characteristics import readings as national
from land_weapon_profiles import inputs as earlier,readings as systems
from land import loadout as m
from land.kernel import digest,canonical,require

_DO="129352f8be4fe321ce5f72246d6e2a56b89ade76f80185490d48d593cbbb87e8"
_PINS={
    "first":"58a0b8115208516153e7f5af2f49dc70a8188ddfa9db93c897db8da5d6dcacce",
    "second":"6492a421e6c3807860bcf5905285a60883214b6ae9091329f5c0b3bf27f23fe1",
}


def _facts():
    data=[]
    for key,pin in _PINS.items():
        row=_read("p2-dp/"+key,pin)
        require(row["reader"]==key,"DP_READER")
        data.append(row["values"])
    a,b=data
    # The second transcription counted unit lines without section headings.
    tail=[[n+2,*rest] for n,*rest in b["details"]]
    notes=[[12,2,n,"LINKED" if guns else "LIGHT"] for n,guns,*_ in tail]
    notes.extend([p,t,n+int(t==1),"COAST"] for p,t,n in b["other"])
    require(notes==a["notes"] and tail==a["details"] and a["ship"]==[12,2,b["ship"][2]+2]
            and all(b[k]==a[k] for k in ("special","excluded","combat","add","us","allow")),
            "DP_CROSS")
    return a


def _slot_index(oa):
    rows={tuple(r["source"]["locator"][1:]):k for k,r in oa.items()
          if r["source"]["locator"][0]=="charts-axis"}
    require(len(rows)==sum(r["source"]["locator"][0]=="charts-axis" for r in oa.values()),
            "DP_UNIQUE")
    return rows


def inputs():
    t,v,prior,x=earlier()
    do=archive("DO",_DO)
    require(canonical(t)==canonical(do[0]),"DP_PROFILE")
    facts=_facts()
    u=v["report"]["units"]
    rows=_slot_index(u)
    notes={rows[p,q,n]:[["charts-axis",p,q,n],note] for p,q,n,note in facts["notes"]}
    require(len(notes)==9 and x["us"]==facts["us"] and len(prior["units"])==285,"DP_COUNTS")
    data=dict(notes=notes,roster=v,weapons=t,heavy=facts["allow"],national=national()[0],
              systems=systems(),
              us=x["us"],combat=facts["combat"],add=facts["add"])
    result=m.review(data,expected=digest(data))
    return data,result,facts,do[4]


def _coast(data,result,facts):
    roster=data["roster"]["report"]["units"]
    lookup=_slot_index(roster)
    units=result["units"]
    invalid,excluded,ship=[units[lookup[tuple(facts[k][:3])]] for k in ("special","excluded","ship")]
    require(invalid["off_type"]==facts["special"][4] and invalid["audit"]=="HELD"
            and invalid["toe"]==sum(facts["special"][3:]) and "OFF_TYPE" in invalid["issues"]
            and excluded["note"] is None and excluded["lots"][0]["transport"]=="TRUCK"
            and not ship["lots"] and "BLANK" in ship["issues"],"DP_OTHER")
    totals=[]
    for n,count,cap,light,heavy in facts["details"]:
        u=units[lookup[12,2,n]]
        g=[l for l in u["lots"] if l["fields"]["role"]=="AR"]
        aa=[l for l in u["lots"] if l not in g]
        amount=lambda role:sum(l["qty"] for l in aa if l["fields"]["role"]==role)
        require(len(g)==int(count>0) and (not g or (g[0]["sea"]==count and g[0]["land"]==cap
                and not g[0]["assault"] and g[0]["fields"]["ratings"]["vulnerability"] is None))
                and [amount("LA"),amount("HA")]==[light,heavy] and
                all(l["transport"]==("AFTER_GUNS" if g else "TRUCK") for l in aa),
                "DP_INITIAL")
        totals.append([n,count,cap,light,heavy])
    for k,(_,kind) in data["notes"].items():
        u=units[k]
        require(u["combat"]==data["combat"] and u["pace"]==0 and u["add"]==data["add"]
                and u["note"]==kind and u["audit"]=="CHECKED","DP_NOTE")
        if kind=="COAST":
            require(all(l["sea"]==l["land"]==l["qty"] and l["transport"]=="NEVER"
                    and not l["assault"] for l in u["lots"]),"DP_COAST")
    return totals


def run():
    data,result,facts,refs=inputs()
    entries=result["units"]
    current=data["roster"]["catalog"]["index"]
    totals=_coast(data,result,facts)
    lots=[]
    issues=Counter()
    counts=Counter()
    pace=[]
    for k,u in entries.items():
        counts[u["audit"]]+=1
        issues.update(u["issues"])
        n,code=u["nation"],u["code"]
        for lot in u["lots"]:
            name=lot["model"]
            w=data["weapons"]["index"][n][name]
            lots.append([k,n,name,lot["qty"],lot["restriction"],w["seal"],w["issue"]])
            require(lot["fields"]["cpa"]==int(w["printed"]["cw"][0].strip("+")),"DP_CPA")
        if u["audit"]=="HELD":
            require(u["pace"] is None and u["combat"] is None,"DP_BLOCK")
            continue
        p=current[n][code]
        speeds=[p["cpa"]]+[l["fields"]["cpa"] for l in u["lots"]]
        value=speeds[0] if p["printed"][2].endswith("*") else sorted(speeds)[0]
        require(value==u["pace"] and (not u["lots"] or
                sum(l["qty"] for l in u["lots"])==u["toe"]),"DP_CHECK")
        pace.append([k,speeds,value])
    require(canonical(lots)==canonical(refs),"DP_ALL_LOTS")
    trace=[result,totals,pace,lots]
    return dict(anchor=digest(trace),statuses=dict(counts),issues=dict(issues),
                pace=len(pace),slower=sum(s[0]>a for _,s,a in pace),lots=len(lots),
                hq_tanks=sum(u["hq_tanks"] for u in entries.values()),coastal=len(data["notes"]),
                activated=0,strict_grants=0),trace
