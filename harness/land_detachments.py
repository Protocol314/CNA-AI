"""DE. Source intervals, capacity sweeps and certified organization receipts."""
from collections import Counter
from itertools import product
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_catalog import LOCAL,_raw,index
from land_garrison import chart_sources
from land_mixed import _read
from land_terrain import _tables
from land_training import _read as earlier
from land import detachments as m,engine
from land.kernel import canonical,digest,require
from tests_land.test_detachments import base,axis,allied,piece,hq,play,send,supply,rules

_PINS = {
    "first":"7fcbb853e13ff3019a226df4c613596a0ca6020d29723b3077db7dc9baba74ea",
    "recheck":"fa72383a86a4942159a76766f2c660403d43696fcfc42272e18e2052a9b7d961",
    "second":"59aa6c9990cf605b2d6428d16f1980b90acae1b2f07bf98985c6450225f5d50a",
    "confirm":"e5d019ced0bffdc428b5c1ce68280cd3cbb352585f175dcacd08f404715ef5cc",
    "extra":"dcc2af7929432a79c4f19a3a0e71fb1e9091db17f9eec7ed7e5d033192def57d",
}
_LINKS = "19e3e4fc529a4427380864a4a2106e11f4c7c07cfe370e4d773e8d3776d89bb9"
_AP = ("7f459fbc82591e292f827f605934b3a4267035c8a00ffbf0b1335dadef9c0395",
       "f29e0c924f0bdbcae94cbd7a66a2a10dd870b13843c1acd6af94c6b4fe5be241")


def _staff(x):
    people,faces,oa,events = map(index,("subjects","faces","oa","events"))
    heads = []
    for slot in range(1,4):
        doc, = (r for r in oa.values() if r["locator"]==["charts-axis",22,1,slot])
        who = people[doc["subject"]]
        f = faces[who["entry"]["face"]]
        e = events[who["entry"]["start"]]
        require(doc["role"]=="PRIMARY" and not doc["uncertain"] and doc["at"]==e["at"]==who["entry"]["at"]
                and doc["subject"]==f["a"]==f["b"]==f["subject"]==e["subject"]
                and e["kind"]=="arrive" and not e["applied"] and who["entry"]["basis"]=="CORROBORATED"
                and f["status"]=="AGREE" and f["primary"] and e["side"]==doc["side"]=="AX","DE_STAFF")
        heads.append([doc,who,f,e])
    require(len({w[0]["subject"] for w in heads})==3
            and x["artillery_at"]==[w[0]["at"] for w in heads[:2]],"DE_INTERVALS")
    return heads


def inputs():
    readings = {k:_read("p2-de/"+k,pin) for k,pin in _PINS.items()}
    require(all(v["reader"]==k for k,v in readings.items()),"DE_PINS")
    a,b,c,d,e = [readings[k]["values"] for k in ("first","second","recheck","confirm","extra")]
    require(c["note"]=="4.46a/22-23/2" and canonical(c["rows"])==canonical(d["rows"])
            and d==e|{"rows":c["rows"]} and e["conversion"]==1,"DE_EXTRA")
    rows = dict(c["rows"])
    require(len(rows)==len(c["rows"])==9 and list(rows)==b["cw_codes"]
            and b["cw_conflict"]==[k for k,v in rows.items() if v[3]!=b["cw_defense"]]
            and len(b["cw_conflict"])==2 and a["cw_conflict"]==b["cw_conflict"][-1]
            and a["cw_codes"]==[k for k in rows if k!=b["cw_conflict"][0]]
            and canonical(a|{k:b[k] for k in ("cw_conflict","cw_codes")})==canonical(b),"DE_OMISSION")
    require(b["chart"][:2]==[b["de"][0],b["it"][0]] and b["chart"][3]==3
            and b["more_de"] and b["boxes"] and b["return"] and not any(b[k] for k in (
                "dissolve_lost","assigned","captured","shell","stack"))
            and b["artillery_exceptions"]==len(b["artillery_at"])==2,"DE_NOTES")
    link, = (w for w in map(json.loads,_raw(
        LOCAL/"p2-a/review-001/links-001.jsonl",_LINKS).splitlines()) if w["id"]=="SEP-040-1")
    key = link["id"]
    ref = index("register",13)[key]
    require(link["index_case"]=="19.5" and link["source"]=="errata-1979-09:2"
            and link["status"]==ref["status"]=="SPLIT" and link["decision"]=="D07"
            and not ref["applied"] and not link["applied_private"] and ref["strict"]=="UNRESOLVED"
            and index("dispositions",13)[key]["population"]=="UNAPPROVED","DE_REVIEW")
    heads = _staff(b)
    ap,check = [earlier(k,p) for k,p in zip("ab",_AP,strict=True)]
    require(ap==check,"DE_COST")
    grid = _tables()[0]
    values = grid|ap|b|dict(command_max=e["special"],command_at=heads[-1][0]["at"],free=b["chart"][2])
    proof = digest([chart_sources(),heads,grid,_PINS,_LINKS,list(_AP)])
    return dict(rules={k:values[k] for k in rules()},proof=proof),b,rows,heads


def _audit(v):
    h = play(v)
    menu = h.candidates(v["side"])
    if v["offers"][0] not in menu:
        before = h.record()
        op,args = v["offers"][0]
        try:
            send(h,op,*args)
        except ValueError as exc:
            require(str(exc)=="ILLEGAL_ORDER" and before==h.record(),"DE_REJECT")
            return "DENY"
        raise ValueError("DE_ALLOWED")
    op,args = v["offers"][0]
    send(h,op,*args)
    return h.state["reason"] or "ALLOW"


def _approved(profile,text,chart):
    if profile=="COMMON" and text!=chart:
        return "UNRESOLVED_DE_AUTHORITY"
    return "ALLOW" if (text if profile=="TEXT" else chart) else "DENY"


def _strength(src,b):
    trials = []
    for loc,maximum in product(("MAP","BOX"),range(1,31)):
        for n in range(maximum+1):
            census = {"one":[loc,None,n,maximum],"other":["MAP",None,20,20]}
            v = axis(**src,clock=[b["de_gt"],1],registry=census,offers=[["ARM",["p",4]]],
                     targets={"g":[b["code"],True]})
            result = _audit(v)
            cutoff = -(-maximum*b["threshold"]//100)
            require(result==("ALLOW" if n>=cutoff else "DENY"),"DE_MINIMUM")
            trials.append([loc,maximum,n,result])
    return trials


def _times(src,b):
    trials = []
    for nation,gt,policy in product(("DE","IT"),range(1,112),("COMMON","CHART","TEXT")):
        v = axis(**src,clock=[gt,1],policy=policy,offers=[["ARM",["p",4]]],
                 targets={"g":[b["code"],True]})
        if nation=="IT":
            v["units"]["g"]=hq("IT")
            v["units"]["u"]["attached"]=None
            v["groups"]={}
        result = _audit(v)
        threshold = b["de_gt"] if nation=="DE" else b["it_gt"]
        require(result==_approved(policy,True,gt>=threshold),"DE_START")
        trials.append([nation,gt,policy,result])
    return trials


def _infantry(src,b,rows):
    trials = []
    for key,gt,policy,full in product(rows,(b["cw_gt"]-1,b["cw_gt"],111),
                                        ("COMMON","TEXT","CHART"),(True,False)):
        cpa,historic,off,defense,_ = rows[key]
        for n in range(1,max(b["cw_max"])+2):
            v = allied(**src,clock=[gt,1],policy=policy,rounding="EXACT",
                       targets={"u":[key,cpa,off,defense,historic]},
                       offers=[["ARM",["p",n]]],registry={"reg":["MAP","parent",8 if full else 7,8]})
            v["units"]["u"].update(shell=True,cpa=cpa)
            result = _audit(v)
            if gt<b["cw_gt"] or not full or n>b["cw_max"][int(historic)]:
                wanted = "DENY"
            else:
                wanted = _approved(policy,key not in b["cw_conflict"],True)
            require(result==wanted,"DE_QUALITIES")
            trials.append([key,gt,policy,full,n,result])
    return trials


def _receipts(src,b,heads):
    cases = []
    for k,(doc,_,_,_) in enumerate(heads):
        staff = doc["subject"]
        count = b["artillery_max"] if k<2 else src["rules"]["command_max"]
        gt,os = doc["at"]
        role = ("A1","A2","COMMAND")[k]
        members = {f"g{i}":piece(kind="gun") for i in range(count+1)}
        v = base(**src,groups={staff:role},units={staff:hq(cpa=b["hq_cpa"]),**members},
                 offers=[["JOIN",[key,staff]] for key in members])
        try:
            play(v|{"clock":[gt,os-1]})
        except ValueError as exc:
            require(str(exc) in ("DE_ARTILLERY","DE_COMMAND"),"DE_BEFORE")
        else:
            raise ValueError("DE_EARLY")
        h = play(v|{"clock":[gt,os]})
        for i,key in enumerate(members):
            if i<count:
                send(h,"JOIN",key,staff)
            else:
                require(h.candidates("AX")==[["END",[]]],"DE_ONE_MORE")
        send(h)
        cp = h.checkpoint()
        q = m.release(cp,expected=digest(cp))
        require(q["active"]==[staff] and len(q["history"])==count
                and int(q["units"][staff]["spent"])==count*src["rules"]["attach"][1],"DE_BOUND")
        cases.append(cp)
    for by_loss,policy,n in product((True,False),("COMMON","EXACT","DOWN","UP"),
                                    range(b["minimum"],b["maximum"]+1)):
        v = axis(**src,clock=[b["de_gt"],1],rounding=policy,casualties=["u"] if by_loss else [],
                 targets={"g":[b["code"],True]},
                 offers=[["ARM",["p",n]],["JOIN",["l","g"]],["LEAVE",["u"]]])
        v["units"]["g"]["cpa"]=b["hq_cpa"]
        h = play(v)
        send(h,"ARM","p",n)
        if n%src["rules"]["block"] and policy=="COMMON":
            cp = h.checkpoint()
            require(h.state["reason"]=="UNRESOLVED_DE_PRICE" and not h.state["equipped"]
                    and engine.restore(cp,expected=digest(cp)).state==h.state,"DE_ODD")
        else:
            send(h,"JOIN","l","g")
            if not by_loss:
                send(h,"LEAVE","u")
            send(h)
            cp = h.checkpoint()
            q = m.release(cp,expected=digest(cp))
            require(not q["strict"] and q["retained"]==(["g"] if by_loss else [])
                    and q["units"]["l"]["attached"]==("g" if by_loss else None)
                    and sum(lot["count"] for lot in q["stock"].values())==v["stock"]["p"]["count"]-n
                    and (q["equipped"]["g"][1] if by_loss else q["returned"][0]["count"])==n,
                    "DE_END")
        cases.append(cp)
    return cases


def _groups(src,b):
    trials = []
    for nation in ("DE","IT"):
        limit,tanks,foot,small = b[nation.lower()]
        for bn,co,policy in product(range(1,limit+2),range(4),("COMMON","TEXT","CHART")):
            count = bn+co
            pieces = {str(i):piece(nation,kind="other",attached="g" if i else None,
                      level="battalion" if i<bn else "company") for i in range(count)}
            v = base(**src,groups={"g":nation},units={"g":hq(nation),**pieces},
                     offers=[["JOIN",["0","g"]]],policy=policy)
            # Each trial starts with one local battalion, then the tested
            # attachment. Independently classify illegal starting complements.
            start_text = co<=small
            start_chart = co<=b["chart"][2]+limit-(bn-1)
            if bn==1 and co:
                continue
            if not (start_text and start_chart):
                continue
            result = _audit(v)
            text = co<=small and bn<=limit
            chart = bn<=limit and count-min(co,b["chart"][2])<=limit
            wanted = _approved(policy,text,chart).replace("AUTHORITY","COMPANIES")
            require(result==wanted,"DE_GROUP_LIMIT")
            trials.append([nation,bn,co,policy,result])
        for kind,cap in (("armor",tanks),("infantry",foot)):
            for n in range(1,cap+2):
                pieces = {str(i):piece(nation,kind,attached="g" if i else None) for i in range(n)}
                v = base(**src,groups={"g":nation},units={"g":hq(nation),**pieces},
                         offers=[["JOIN",["0","g"]]])
                result = _audit(v)
                require(result==("ALLOW" if n<=cap else "DENY"),"DE_KIND")
                trials.append([nation,kind,n,result])
    return trials


def _extra(src,b):
    trials = []
    cfg = src["rules"]
    for kind,limit,free in (("DE",b["de"][0],b["de"][3]),("IT",b["it"][0],b["it"][3])):
        for n,damaged,policy in product(range(1,free+2),(True,False),("COMMON","TEXT","CHART")):
            v = base(**src,policy=policy,units={"g":hq(kind)},groups={"g":kind},
                     offers=[["JOIN",["new","g"]]])
            for i in range(limit):
                v["units"][str(i)]=piece(kind,"other",attached="g")
            for j in range(n):
                key = "new" if j==n-1 else "c"+str(j)
                v["units"][key]=piece(kind,"other",level="company",shell=damaged and key=="new",
                                     attached=None if key=="new" else "g",stack=0)
            result = _audit(v)
            expect = _approved(policy,n<=free,not damaged and n<=b["chart"][2])
            require(result==expect.replace("AUTHORITY","COMPANIES"),"DE_SHELL")
            trials.append([kind,n,damaged,policy,result])
    for country,limit in (("DE",b["listed_de"]+1),("IT",b["active_it"])):
        v = base(**src,units={},groups={},sites={},offers=[])
        for i in range(limit+1):
            room,head,key = "s"+str(i),"h"+str(i),"k"+str(i)
            v["groups"][head]=country
            v["sites"][room]=[6,0,False]
            v["units"][head]=hq(country,at=room)
            v["units"][key]=piece(country,at=room)
            v["offers"].append(["JOIN",[key,head]])
        v["offers"].reverse()
        h = play(v)
        for i in range(limit):
            send(h,"JOIN","k"+str(i),"h"+str(i))
        allowed = len(h.candidates("AX"))>1
        require(allowed==(country=="DE"),"DE_NATIONAL_COUNT")
        send(h)
        cp = h.checkpoint()
        require(len(m.release(cp,expected=digest(cp))["active"])==limit,"DE_COUNT")
        trials.append([country,limit,digest(cp),"ALLOW" if allowed else "DENY"])
    for lost in range(1,cfg["maximum"]+1):
        v = axis(**src,clock=[cfg["de_gt"],1],equipped={"g":["light",cfg["maximum"]]},
                 depleted={"g":lost},targets={"g":[b["code"],True]},
                 stock={"p":supply(weapon="other")},offers=[["ARM",["p",4]]])
        result = _audit(v)
        require(result==("ALLOW" if lost==cfg["maximum"] else "DENY"),"DE_TYPE")
        trials.append(["exchange",lost,result])
    return trials


def run():
    src,b,rows,heads = inputs()
    limits = _groups(src,b)+_extra(src,b)
    strength = _strength(src,b)
    dates = _times(src,b)
    formations = _infantry(src,b,rows)
    runs = _receipts(src,b,heads)
    history = [limits,strength,dates,formations]+runs
    def tally(items):
        return dict(Counter(x[-1] for x in items))
    return dict(identified=len(heads),code_rows=len(rows),disagreements=len(b["cw_conflict"]),
                limits=tally(limits),threshold=tally(strength),calendar=tally(dates),codes=tally(formations),
                runs=len(runs),commands=sum(len(c["record"]["events"]) for c in runs),
                strict_grants=0,anchor=digest(history)),history
