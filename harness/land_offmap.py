"""DA. Read sealed opening positions, paired tariffs and the road discrepancy."""
from collections import Counter
from itertools import product
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_catalog import LOCAL,_raw,index
from land_garrison import chart_sources
from land_mixed import _read
from land_siting import archive
from land import atlas,engine,offmap as m
from land.kernel import canonical,digest,require
from tests_land.test_offmap import troop,send

_A = "5deab481fdbcae8d2b29e287b86e74db401a56e03df9725d3cdb9cbc752140e6"
_B = "2404df6e7219cf8ae37234ad2cc0f0af8edd4cab492f665b7afc67cb32add001"
_POS = "ab605af9521e29672187a41ff0476d71b85855ee7dff735151fdeeda0b0c54f9"
_BK = "5ecf86902a8781933ab09b899d50df949041642eca005cf0149da410e89be714"
_LINKS = "19e3e4fc529a4427380864a4a2106e11f4c7c07cfe370e4d773e8d3776d89bb9"


def inputs():
    a,b,pos = [_read("p2-da/"+k,p) for k,p in (("first",_A),("second",_B),("locators",_POS))]
    require([q["reader"] for q in (a,b,pos)]==["first","second","locators"]
            and canonical(a["values"])==canonical(b["values"]),"DA_READING")
    x,y,loc = a["values"],b["values"],pos["values"]
    require(all(x[k] is True for k in ("changed","wait","reverse","ax","max_spend",
                                       "fuel","no_cargo","unlimited"))
            and all(x[k] is False for k in ("breakdown","printed","excess")),"DA_RULES")
    k = "SEP-018-1"
    reg = index("register",13)[k]
    note, = [r for r in map(json.loads,_raw(LOCAL/"p2-a/review-001/links-001.jsonl",_LINKS)
                            .splitlines()) if r["id"]==k]
    require(note["index_case"]=="8.86" and note["base"]=="land-rules:16"
            and note["source"]=="errata-1979-09:1" and reg["strict"]=="UNRESOLVED"
            and note["status"]==reg["status"]=="SUPPORTED" and not note["applied_private"]
            and not reg["applied"] and index("dispositions",13)[k]["population"]=="UNAPPROVED",
            "DA_CORRECTION")
    route = x["map"]["road"]
    require(x["gate"]==route[0] and x["adjacent"]==x["map"]["sea"]
            and x["map"]["town"]==route[1] and not set(route).intersection(x["map"]["sea"])
            and all(atlas.printed_neighbors(i,j) for i,j in zip(route,route[1:])),"DA_MAP")
    left,right = [z["proposed"] for z in archive("BK",_BK)]
    people = {k:v for k,v in left.items() if v["main"].startswith("BOX/")}
    require(people=={k:v for k,v in right.items() if v["main"].startswith("BOX/")}
            and len(people)==len({r["physical"] for r in people.values()})==23,"DA_BK")
    faces,oa = index("faces"),index("oa")
    links = sorted((r["locator"][1:],r["subject"],r) for r in oa.values()
                   if r["subject"] in people and r["role"]=="PRIMARY")
    require(len(links)==23 and [r[0] for r in links]==loc["oa"]
            and {r[1] for r in links}==people.keys(),"DA_OA")
    boxes = ["BOX/"+s for s in x["places"][:-1]]
    roster = {}
    for (_,uid,row),plate,c,stack in zip(links,loc["faces"],x["codes"],x["stack"],strict=True):
        p = people[uid]
        face = faces[p["physical"]]
        require(row["locator"][0]=="charts-axis" and row["at"]==[1,1] and row["printed"]=="D"
                and row["side"]==p["side"]=="AX" and p["main"] in boxes
                and face["primary"] and face["subject"]==face["a"]==face["b"]==uid
                and face["observed"]==[row["key"]]*2 and face["position"]==plate,"DA_FACE")
        roster[uid] = dict(physical=p["physical"],oa=row["id"],at=p["main"],holds=p["holds"],
                           basic=x["rates"][c],printed=stack)
    holds = Counter(h for v in roster.values() for h in v["holds"])
    require(holds=={"TABLE_ONLY":20,"LOCATION_NAME":23}
            and sorted(Counter(r["at"] for r in roster.values()).values())==[1,22],"DA_HOLDS")
    v = dict(proof=digest([chart_sources(),_A,_B,_BK,_POS,_LINKS]),first=1,last=1,
             edition="COMMON",path="COMMON",boxes=boxes,ports=[boxes[i] for i in x["ports"]],
             distances=x["matrix"],limits=[x[k] for k in ("low","middle","fast")],
             road=x["road"],zero=x["zero"],
             tiles=[dict(id=i,open=True,cap=x["road"],fixed=0,zeros=0) for i in route])
    return v,roster,y


def _start(v):
    h = engine.Engine(m.name,m.opening(v,expected=digest(v)),7)
    require(not h.candidates("CW") and h.observe("CW")=={"version":0},"DA_OTHER")
    return h


def _end(h):
    cp = h.checkpoint()
    result = m.release(cp,expected=digest(cp))
    require(not result["strict"] and not result["ranked"] and not h.record()["cursor"]
            and result["units"]==h.state["units"] and not h.candidates("AX"),"DA_REPLAY")
    return cp


def _tariffs(v,y):
    points = v["boxes"]+[y["gate"]]
    pairs = [(b,a) for i,b in enumerate(points) for a in points[:i]]
    directed = {}
    for (a,b),row in zip(pairs,y["matrix"],strict=True):
        directed[a,b] = directed[b,a] = row
    return directed


def _journey(v,unit,source,goal,k,days,back=False):
    # Wait one operation on a long outward journey. A reversal goes back
    # from the last transit box. No read of the engine's time quote.
    turns = [goal]*days
    if back:
        turns = [goal]*(days-1)+[source]*(days-1)
    if days>1:
        turns.insert(1,None)
    h = _start(v|dict(units={k:unit},last=v["first"]+len(turns)-1))
    cost = steps = 0
    for i,where in enumerate(turns):
        if where:
            send(h,k,where)
            steps += 1
            cost += unit["charge"]
        u = h.state["units"][k]
        require(h.state["os"]==i+v["first"] and u["fuel"]==unit["fuel"]-cost
                and u["spent"]==(unit["basic"] if where else 0),"DA_COST")
        if i<len(turns)-1:
            require(u["at"] is None and u["leg"]["progress"]==(min(steps,2*(days-1)-steps)
                    if back else steps) and u["leg"]["span"]==days,"DA_TRANSIT")
        else:
            require(u["leg"] is None and u["at"]==(source if back else goal),"DA_DESTINATION")
        send(h)
    return _end(h)


def _columns(v,y):
    lo,hi,fast = y["low"],y["middle"],y["fast"]
    direct = _tariffs(v,y)
    boundaries,holds = 0,0
    runs = []
    for (src,dest),times in direct.items():
        for pace in range(1,fast+2):
            ref = times[2] if pace<lo else times[1] if pace<=hi else times[0] if pace>=fast else None
            require(m.span(v,pace,src,dest)==ref,"DA_BAND")
            boundaries+=1
            if ref is None:
                unit = troop(start=src,at=src,basic=pace)
                s = v|dict(units={"u":unit})
                require(m.assess(m.opening(s,expected=digest(s)),"u",dest)["status"]=="UNRESOLVED",
                        "DA_GAP")
                holds+=1
        for basic,days in zip([fast,lo,lo-1],times,strict=True):
            unit = troop(start=src,at=src,basic=basic,motor=True,fuel=2*days*3,charge=3)
            runs.append(_journey(v,unit,src,dest,"u",days))
            if days>1:
                runs.append(_journey(v,unit,src,dest,"u",days,True))
    return runs,boundaries,holds


def _opening_units(v,roster,y):
    direct = _tariffs(v,y)
    dest = y["gate"]
    records,held = [],0
    for uid,row in roster.items():
        at,printed,pace = row["at"],row["printed"],row["basic"]
        col = 0 if pace>=y["fast"] else 2 if pace<y["low"] else 1
        require(col!=1 or pace<=y["middle"],"DA_INTERVAL")
        days = direct[at,dest][col]
        unit = troop(at=at,start=at,stack=printed if printed>=0 else None,basic=pace)
        if printed<0:
            h = _start(v|dict(units={uid:unit}))
            require(m.assess(h.state,uid,dest)["status"]=="UNRESOLVED"
                    and h.candidates("AX")==[["NEXT",[]]],"DA_PARENT")
            send(h)
            records.append(_end(h))
            held += 1
            # Distinct counterfactuals. No claims about actual attachment.
            for weight in (0,-printed):
                records.append(_journey(v,unit|dict(stack=weight),at,dest,uid,days))
        else:
            records.append(_journey(v,unit,at,dest,uid,days))
    return records,held


def _editions(v,y):
    marks = Counter()
    for i,role,variant,used in product(range(4),("REINFORCEMENT","REPLACEMENT","DEPLOYED"),
                                       ("BODY","ERRATA","COMMON"),(False,True)):
        at = v["boxes"][i]
        u = troop(start=at,at=at,arrival=role,basic=y["low"],handled=used,truck=True,
                  motor=True,fuel=1,charge=1)
        s = v|dict(edition=variant,units={"one":u})
        own = i in y["ports"] and role!="DEPLOYED"
        expect = ("ILLEGAL" if used or own and variant=="BODY" else "UNRESOLVED"
                  if own and variant=="COMMON" else "OFFER")
        actual = m.assess(m.opening(s,expected=digest(s)),"one",y["gate"])["status"]
        require(actual==expect,"DA_POLICY")
        marks[actual]+=1
    return dict(marks)


def _spill(v,y):
    west = v["boxes"][-1]
    limit = y["road"]
    entries = [limit,limit,limit-2]
    road = y["map"]["road"]
    require(limit>2 and y["matrix"][-1][0]==1,"DA_SAMPLE")
    units = {str(i):troop(start=west,at=west,basic=y["fast"],stack=n) for i,n in enumerate(entries)}
    samples = []
    for path in ("COMMON","MAP"):
        h = _start(v|dict(path=path,units=units))
        send(h,"0",road[0])
        if path=="COMMON":
            require(m.assess(h.state,"1",road[0])["status"]=="UNRESOLVED","DA_WATER")
        else:
            send(h,"1",road[0])
            send(h,"2",road[0])
            require([h.state["units"][str(i)]["at"] for i in range(3)]==road,"DA_ROAD")
        send(h)
        samples.append(_end(h))
    return samples


def run():
    v,roster,y = inputs()
    trips,bounds,gaps = _columns(v,y)
    opening,held = _opening_units(v,roster,y)
    samples = _spill(v,y)
    marks = _editions(v,y)
    checks = trips+opening+samples
    records = [roster,marks]+checks
    return dict(faces=len(roster),conditional_hq=held,bands=bounds,missing=gaps,
                trips=len(trips),opening=len(opening),spill=len(samples),editions=marks,
                commands=sum(len(c["record"]["events"]) for c in checks),
                strict_grants=0,anchor=digest(records)),records
