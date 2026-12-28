"""FA. Restore printed opening choices and independently verify each hostile location."""
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_mixed import _read
from land_opening_contacts import inputs as neighbors,_EW
from land_opening_march import inputs as routes
from land_sheet_distance import _cube,_count
from land_siting import archive
from land import engine,front_approach as m,terrain
from land.kernel import canonical,digest,require


_PINS={
    "first": "10a53aeb114d6ffb9a0531ac94d4305feb5e5a037701cb6176d7abdd798867fb",
    "second": "a8cd4229e31369f2dc3bec724371336237da83a2dd5832d67bf809a1ab2d8338"
}
_EZ="5ae38a5e3684ccbf8516b4337d971c5aaaa2fd2f430bc9515b45d6b0e8691336"


def _map(rules):
    a,b=[_read("p2-fa/"+k,h) for k,h in _PINS.items()]
    require([a["reader"],b["reader"]]==list(_PINS),"FA_READS")
    a,b=a["values"],b["values"]
    stamp=archive("EW",_EW)[0][-1]["periods"][0]
    require(stamp["date"]==a["when"]==b["date"]==[1,1] and stamp["first"]==a["first"]==b["lead"]=="AX"
            and stamp["sky"]["local"]=="normal" and a["axis"]=="PASS" and a["reaction"]=="DECLINE"
            and b["decline"] and not b["move"] and a["ground"]==b["terrain"]=="clear","FA_TIME")
    prefix=b["where"]
    other={}
    expected={}
    for x,y,edge,link,foot,motor in b["edges"]:
        row=other.setdefault(prefix+y,dict(opposed={}))
        if prefix+x==a["from"]:
            row["move"]=[edge,link]
            expected[prefix+y,"track" if link else ""]=str(foot)
            if link:
                expected[prefix+y,""]=str(rules["terrain"]["clear"][0])
        else:
            row["opposed"][prefix+x]=[edge,link]
        way="track" if link=="unfinished" else link
        for vehicle,price in ((False,foot),(True,motor)):
            side="CW" if prefix+x==a["from"] else "AX"
            try:
                cp,_=terrain.quote(rules,side,"line",vehicle,"clear","clear",edge,way,way,"normal")
                require(str(cp)==str(price),"FA_TARIFF")
            except ValueError as exc:
                require(str(exc)=="ILLEGAL_ESCARPMENT" and price is None,"FA_BLOCK")
    require(canonical(a["paths"])==canonical(other) and
            a["rates"]==[[str(x),str(y) if y is not None else "-"]
                         for *_,x,y in sorted(b["edges"],key=lambda z:(z[1],z[0]!=a["from"][1:],z[0]))],
            "FA_JUNCTION")
    return a["from"],a["paths"],other,expected


def inputs():
    pairs,_,rules=neighbors()
    at,first,second,prices=_map(rules)
    static=archive("EZ",_EZ)[0]
    for tags,mode,t in routes():
        if mode!="WALK":
            continue
        eq=t["source"]["source"]
        p,=[snapshot for token,snapshot in static if tags==token]
        require(eq["base"]["seal"]==p["manifest"] and p["opening"]["pairs"]==pairs
                and not p["opening"]["pending"] and canonical(rules)==canonical(t["area"]["rules"]),
                "FA_PREVIOUS")
        k,=[u for u,x in eq["army"]["units"].items() if x["at"]==at
            and eq["marks"]["units"][u]["role"]=="INB" and not
            eq["catalog"]["index"]["CW"][eq["loads"]["units"][u]["code"]]["motor"]]
        packet={k:v for k,v in t.items() if k!="area"}
        packet.update(member=k,first=first,second=second,proof=list(_PINS.values()),
                      rules=rules,supply="ASSUMED")
        yield tags,packet,prices


def _individual(v,at,proof):
    q=v["source"]["source"]
    army=q["army"]["units"]
    marks=q["marks"]["units"]
    here=[k for k,t in army.items() if t["at"]==at]
    head,=[k for k in here if not army[k]["attached"]]
    require(army[head]["level"]=="division" and proof["points"]==marks[head]["stack"]
            and proof["points"]>v["rules"]["zoc_stack"],"FA_HEAD")
    bare={}
    for k in here:
        if marks[k]["role"]=="INB":
            x=q["loads"]["units"][k]
            chart=q["catalog"]["index"][x["nation"]][x["code"]]
            strength=chart["printed"][-3].split("/")[-1]
            require(army[k]["current"]==int(chart["printed"][-2]) and not x["lots"]
                    and not chart["motor"] and not army[k]["holds"],"FA_RATING")
            bare[k]=int(strength)*int(chart["printed"][-2])
    require(len(bare)==6 and proof["witnesses"]==bare and proof["lower"]==sum(bare.values())
            and proof["lower"]>=v["rules"]["zoc_strength"],"FA_FLOOR")


def _review(v,x):
    pitch=v["grid"]["pitch"]
    spot=_cube(x["at"],pitch)
    units=v["source"]["source"]["army"]["units"]
    require(_count(_cube(x["origin"],pitch),spot)==1 and all(
            u["at"].startswith("BOX/") or _cube(u["at"],pitch)!=spot for u in units.values()),
            "FA_STEP")
    at=sorted({u["at"] for u in units.values() if u["side"]=="AX" and not u["at"].startswith("BOX/")
               and _count(_cube(u["at"],pitch),spot)==1})
    require(x["duties"]==at==sorted(x["support"]) and x["cohesion"]==0,"FA_CONTACT")
    for site in at:
        _individual(v,site,x["support"][site])


def run():
    rows=[]
    layouts=set()
    counts=Counter()
    for tags,v,prices in inputs():
        p=m.bind(v,expected=digest(v))
        layouts.add(p["manifest"])
        for (at,way),spent in sorted(prices.items()):
            h=engine.Engine(m.name,m.opening(p,expected=p["seal"]),11)
            h.submit("lead",0,"AX","PASS",[])
            require(sorted(h.candidates("CW"))==sorted([["STEP",list(z)] for z in prices]),"FA_MENU")
            h.submit("enter",1,"CW","STEP",[at,way])
            require(not h.candidates("CW") and h.candidates("AX")==[["DECLINE",[]]]
                    and "duties" not in h.observe("CW"),"FA_STOP")
            h.submit("stay",2,"AX","DECLINE",[])
            h.submit("done",3,"CW","CLOSE",[])
            cp=h.checkpoint()
            x=m.release(v,cp,expected=digest(cp))
            require(x["spent"]==spent and cp["record"]["cursor"]==0
                    and x["duties"]==h.observe("CW")["controlled_by"],"FA_DEBIT")
            _review(v,x)
            counts[str(len(x["duties"]))]+=1
            rows.append([tags,cp,x])
    require(len(layouts)==8 and len(rows)==24 and set(counts)=={"1","2"},"FA_COVER")
    return dict(anchor=digest(rows),openings=len(layouts),walks=len(rows),targets=dict(counts),
                obligations=sum(len(r["duties"]) for _,_,r in rows),commands=4*len(rows),
                resolved=0,assumed_supply=sum(r["supply"]=="ASSUMED" for _,_,r in rows),
                strict_grants=0,activated=0),rows
