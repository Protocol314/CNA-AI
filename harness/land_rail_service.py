"""DJ. Private construction handoff, train loads and negative cohesion."""
from collections import Counter
from itertools import product,permutations
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_terrain import _tables,_read
from land_mixed import _read as reading
from land_axis_pool import _LINKS,_lines,index,raw
from land_siting import archive
from land import rail_service as m
from land.kernel import digest,canonical,require
from tests_land.test_rail_service import start,send,one,rider,release

_CO = "cacc0ec154034be93f8bc276c2ed0c7dee5c16bc27b0cdde46f6db66b1014701"
_PINS = ("f2f7f5ac4d7fc16b1e2f5e8b38d8947d46103b96880bfcd0fdd55f988a6fc0b2",
         "ae71b2fd4301e0db8ffee95071c86010269c414c9169bccffca799a945398f30")
_B = ("14f822041af0f43df57365a3ac155fe0245d8c0f2b27876f9e7858c9e6e3f211",
      "f48ef8a79e02638a2c247112534cf979aba89b0b848bd03a5da7979a3cec1653")
_STEPS = list(permutations(range(5),2))


def inputs():
    a,b = [reading("p2-dj/"+k,p) for k,p in zip(("first","second"),_PINS,strict=True)]
    require(a["reader"]=="first" and b["reader"]=="second"
            and canonical(a["values"])==canonical(b["values"]),"DJ_SOURCES")
    x = a["values"]
    for key,p in zip("AB",_B,strict=True):
        y = _read("rail-"+key,p)
        require([y["rail_limit"],y["cost"],y["directions"]]==[x["sp"],x["cost"],x["directions"]],
                "DJ_MATCH")
    earlier = {k["id"]:k for k in _lines("p2-a/review-001/links-001",_LINKS)}
    links = []
    for uid,section in (("SEP-016-1","8.71"),("SEP-017-1","8.73")):
        link = earlier[uid]
        row = index("register",13)[uid]
        current = index("dispositions",13)[uid]
        prior = index("rulings")[uid]
        require(link["base"]=="land-rules:15" and link["source"]=="errata-1979-09:1"
                and link["index_case"]==section and link["status"]==row["status"]==
                current["status"]=="SUPPORTED" and link["strict"]==row["strict"]=="UNRESOLVED"
                and not row["applied"] and not link["applied_private"] and not link["project_effect"]
                and current["population"]=="UNAPPROVED" and not prior["propagate"]
                and current["sha256"]==prior["register_hash"],"DJ_ADOPTION")
        links.append([link,row,current,prior])
    d,table = raw(),_tables()[0]
    rules = {k:table[k] for k in ("bonus_limit","collapse","idle_gain","vacate_gain","static_cpa")}
    require(not x["cost"] and x["directions"]==2 and not x["recovery"]
            and x["outage"]==x["train"]==1,"DJ_DOMAIN")
    v = one(proof=digest([_CO,*_PINS,*_B,d["proof"],rules,links]),dates=d["dates"],rules=rules,
            cap=x["sp"])
    return x,v,links


def _code(v,items):
    try:
        _,_,reasons = m._book(v,[],items)
    except ValueError as exc:
        require(str(exc) in ("DJ_MOVEMENT","DJ_CLOSED","DJ_LOAD","DJ_TOTAL"),"DJ_DENIAL")
        return "DENY"
    return reasons[0] if reasons else "ALLOW"


def _sections(v):
    """Three closures, a ZOC and a current enemy combat cut have distinct causes."""
    line = v["line"]
    totals = Counter()
    masks = []
    for state in product(range(6),repeat=len(line)):
        def chosen(*opts):
            return [h for h,n in zip(line,state,strict=True) if n in opts]
        patches = {h:{1:"damaged",2:"gap"}.get(i,"intact") for h,i in zip(line,state,strict=True)}
        d = v|dict(track=patches,zones=chosen(3),hostile=chosen(4,5),combat=chosen(5))
        bits = 0
        for i,(a,b) in enumerate(_STEPS):
            lo,hi = sorted((a,b))
            want = not any(state[lo:hi+1]) and 5 not in state[hi+1:]
            actual = _code(d|dict(riders={"u":rider(line[a])}),{"u":line[b]})
            require(actual==("ALLOW" if want else "DENY"),"DJ_CUT")
            bits+=int(want)<<i
            totals[actual]+=1
        masks.append(bits)
    return [dict(totals),digest(masks)]


def _traffic(v):
    cap,line = v["cap"],v["line"]
    tests = Counter()
    results = []
    for (a,b),(c,d),i,j in product(_STEPS,_STEPS,range(1,cap+2),range(1,cap+2)):
        items = {"u":line[b],"v":line[d]}
        people = {"u":rider(line[a],i),"v":rider(line[c],j)}
        code = v|dict(riders=people)
        same = (a<b)==(c<d)
        overlap = max(min(a,b),min(c,d)) < min(max(a,b),max(c,d))
        through = i+j if same else max(i,j)
        peak = i+j if same and overlap else max(i,j)
        for policy in ("TOTAL","PEAK","COMMON"):
            result = _code(code|dict(capacity=policy),items)
            want = ("DENY" if peak>cap or policy=="TOTAL" and through>cap else
                    "UNRESOLVED_DJ_THROUGH" if policy=="COMMON" and through>cap else "ALLOW")
            require(want==result,"DJ_BOUNDS")
            tests[result]+=1
            results.append(result)
    return [dict(tests),digest(results)]


def _months(v):
    dates = v["dates"]
    out = Counter()
    for g,row in enumerate(dates,1):
        for i in (1,2,3):
            for n in range(max(1,g-4),min(g+5,112)):
                for j in (1,2,3):
                    d = v|dict(date=[g,i],outage=[n,j])
                    try:
                        m._calendar(d)
                        status = _code(d,d["offers"]["x"])
                    except ValueError as exc:
                        require(str(exc)=="DJ_MONTH","DJ_MONTH_TEST")
                        status = "DIFFERENT_MONTH"
                    want = ("DIFFERENT_MONTH" if row[:2]!=dates[n-1][:2] else
                            "DENY" if (g,i)==(n,j) else "ALLOW")
                    require(status==want,"DJ_CALENDAR")
                    out[status]+=1
    return dict(out)


def _receipt(v):
    h = start(v)
    send(h,"RUN","x")
    if h.state["phase"]=="CHECK":
        send(h,"CLOSE")
    cp = h.checkpoint()
    s = h.state
    require(h.observe("AX")=={"version":h.version} and not h.candidates("AX")
            and not h.candidates("CW") and cp["record"]["cursor"]==0,"DJ_PRIVATE")
    if s["reasons"]:
        from land import engine
        require(engine.restore(cp,expected=digest(cp)).record()==h.record(),"DJ_REPLAY")
        return cp,s["reasons"]
    r = release(h)
    require(r["proof"]==digest(cp) and not r["strict"] and not r["ranked"],"DJ_EXPORT")
    return cp,r


def _closing(v):
    checks,runs = [],[]
    conf = v["rules"]
    for n,mode,after in product(range(conf["collapse"],conf["bonus_limit"]+1),
                                ("BODY","SEP","COMMON"),("0","1/3",None)):
        d = v|dict(riders={"u":rider(cohesion=n)},recovery=mode,after={"u":after})
        can = _code(d,d["offers"]["x"])=="ALLOW"
        require(can==(n>conf["collapse"]),"DJ_LEVEL")
        if not can:
            continue
        ordinary = min(n+conf["idle_gain"],0) if n<0 else n
        outcome = ("UNRESOLVED_DJ_LATER" if after!="0" else
                   "UNRESOLVED_DJ_RECOVERY" if n<0 and mode=="COMMON" else "RELEASED")
        cp,r = _receipt(d)
        if outcome=="RELEASED":
            require(r["cohesion"]=={"u":ordinary if mode=="BODY" else n},"DJ_DELTA")
        else:
            require(r==[outcome],"DJ_UNAVAILABLE")
        checks.append([n,mode,after,outcome])
        runs.append(cp)
    return checks,runs


def _project(v,case,cp):
    src = cp["start"]["source"]
    tick = (src["setup"]["date"][0]-1)*3+src["setup"]["date"][1]-1
    tick+=sum(e["action"]=="OPEN" for e in cp["record"]["events"])
    gt,os = tick//3+1,tick%3+1
    line = list("bac") if case[0]=="rail_repair" else list("dbac")
    done = set(src["targets"]["go"])
    track = {k:"intact" if k in done else src["setup"]["sites"][k]["rail"] for k in line}
    limits = {k:[0,v["cap"]] for k in line}
    board = v|dict(line=line,limits=limits,track=track,works=cp,
                   date=[gt,os],outage=[gt,1+os%3],origin="COMMON")
    return board


def _connect(v):
    audits,runs,rejected = [],[],0
    for case,status,cp in archive("CO",_CO):
        if not case[0].startswith("rail"):
            continue
        if status!="BUILT":
            audits.append([digest(cp),"NOT_OPENED"])
            continue
        board = _project(v,case,cp)
        if case[0]=="rail_repair":
            ends = [("a","b" if case[1]<3 else "c","REPAIRED" if case[1]>1 else "CUT")]
        else:
            ends = [("c","a","NEW_END"),("a","c","NEW_START")]
        for a,b,expected in ends:
            uid = "a" if a=="a" else "u"
            d = board|dict(riders={uid:rider(a)},offers={"x":{uid:b}},after={uid:"0"})
            if uid=="a":
                try:
                    start(d|dict(riders={uid:rider(b)}))
                except ValueError as exc:
                    require(str(exc)=="DJ_CREW","DJ_SOURCE_CHECK")
                    rejected+=1
                else:
                    raise ValueError("DJ_MOVED_WORKER")
            if expected=="CUT":
                h = start(d)
                require(h.candidates("CW")==[["PASS",[]]],"DJ_NO_REPAIR")
                send(h,"PASS")
                require(release(h)["positions"]=={uid:a},"DJ_STILL")
                child = h.checkpoint()
            else:
                child,r = _receipt(d)
                if expected=="NEW_START":
                    require(r==["UNRESOLVED_DJ_HEAD"],"DJ_HEAD")
                else:
                    require(r["positions"]=={uid:b} and r["date"]==board["date"]
                            and r["works"]==digest(cp),"DJ_CHAIN")
            runs.append(child)
            audits.append([digest(cp),expected])
    return audits,runs,rejected


def run():
    _,v,links = inputs()
    sections = _sections(v)
    paired = _traffic(v)
    dates = _months(v)
    levels,closing = _closing(v)
    checks,projects,rejected = _connect(v)
    cases = closing+projects
    records = [links,sections,paired,dates,levels,checks,*cases]
    return dict(anchor=digest(records),sections=sections[0],traffic=paired[0],months=dates,
                recovery=dict(Counter(t[-1] for t in levels)),
                works=dict(Counter(t[-1] for t in checks)),prior=len({t[0] for t in checks}),
                bad_worker=rejected,runs=len(cases),commands=sum(len(cp["record"]["events"]) for cp in cases),
                real_trips=0,strict_grants=0),records
