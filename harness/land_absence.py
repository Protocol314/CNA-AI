"""BR. Rebuild scheduled absences, then vary the voluntary timing independently."""
from collections import Counter
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_catalog import ROOT, _raw, index
from land_siting import archive
from land_victory import settings
from land import absence, service
from land.kernel import digest, require


_P0 = "704e4a892b972edf73b0efa666162eae585a983470a908f34ebe448db7503195"
_BB = "dd08903b79932fc4f616c30d70aca33922decfb64a1c8f785992e0c96e27697c"
_BM = "2b6675ddb87794355dd025b561abcd2db2a434e03ac914bbcffd69820a07efe0"
_BQ = "923ec17dec62d4bb58f538830271c07d7ffb59acabdfd21866d89ba0581f94bc"


def decisions(keys):
    f = ROOT/"harness/p0/decisions-2026-12-14/adjudications.json"
    review = index("decisions",13)
    records = {x["id"]:x for x in json.loads(_raw(f,_P0))["decisions"]}
    for key in keys:
        raw = json.dumps(records[key],ensure_ascii=False,sort_keys=True,separators=(",",":"))
        require(sha256(raw.encode()).hexdigest() == review[key]["sha256"]
                and not review[key]["approved"] and records[key]["strict"] == "BLOCKED","BR_ADR")
    return {k:review[k]["sha256"] for k in keys}


def inputs():
    rules = decisions(["D15","D16","D17","D18"])
    require(not index("findings",13)["H04"]["released"],"BR_GATE")
    c = archive("BB",_BB)[0]
    require(c == settings(),"BR_SETUP")
    clock = archive("BQ",_BQ)[0][0]["start"]
    data = json.loads(clock["source"])
    require(digest(data) == clock["manifest"],"BR_CALENDAR")
    dates = [[12*y+m,w] for y,m,w in data["dates"]]
    out = []
    for cp,log,remaining in archive("BM",_BM):
        people,scheduled = absence.scheduled(cp,expected=digest(cp))
        require(cp["domain"] == service.name and len(scheduled) ==
                sum(len(q["departed"])+len(q["lost"]) for q in log)
                and sum(q["back"] is not None for q in scheduled) == sum(len(q["returned"]) for q in log)
                and {q["id"]:q["event"] for q in scheduled if q["back"] is None and not q["lost"]}
                == remaining,"BR_MANDATORY")
        nominated, = [e["add"] for e in cp["start"]["source"]["events"] if e["add"]]
        v = dict(proof=digest([rules,_BB,_BM,_BQ,digest(cp)]),roster=people,mandatory=scheduled,
                 calendar=dates,config=c,orders=[],units={},complete=True,
                 production={k:[k,"gun",0,0] for k in ("AX","CW")})
        out.append((v,nominated))
    return out


def _trial(v,orders):
    roster = v | {"orders":orders}
    return absence.project(roster,expected=digest(roster),policy="COMMON")


def _grade(c):
    ratios = list(map(lambda r:Fraction(*r),c["rules"]["ratios"]))
    records = Counter()
    for a in range(-10,102):
        for b in range(-10,102):
            r = absence.grade(c,{"AX":a,"CW":b})
            low,high = min(a,b),max(a,b)
            if high <= 0 or a == b:
                expected = "DRAW"
            elif low <= 0:
                expected = "SMASHING"
            else:
                ratio = Fraction(high,low)
                expected = ("MARGINAL","DECISIVE","SMASHING")[sum(ratio > x for x in ratios)]
            require(r["level"] == expected and r["winner"] ==
                    (None if expected == "DRAW" else "AX" if a > b else "CW")
                    and r["basis"] == ("D16" if low > 0 else "D17"),"BR_GRADE")
            records[r["basis"]] += 1
    return dict(records)


def run():
    cases = inputs()
    v,keys = cases[0]
    c = v["config"]
    price,cap,fee = c["rules"]["half"]
    grade = _grade(c)
    for trial,_ in cases:
        r = _trial(trial,[])
        require(r["returns"] == 0 and r["earned"] == {} and not r["common"]
                and r["whole"]["withdrawal_half"] == 0,"BR_EXCLUSIONS")
    # Certified hypothetical starting positions and full strength only.
    k = keys[0]
    require(v["roster"][k]["first"] == [1,1],"BR_FIRST")
    template = dict(id=k,side="CW",kind="infantry",size="battalion",combat=True,
                    strength=4,maximum=4,site=c["goals"][0][0])
    records,conflicts = [],0
    ticks = [[gt,os] for gt in range(1,112) for os in (1,2,3)]
    active = v | {"production":{"x":["AX","armor",50,1],"c":["CW","gun",50,1]}}
    for start in range(6):
        for end in range(start+1,start+27):
            row = template | dict(start=ticks[start],back=ticks[end])
            r = _trial(active,[row])
            absent = set(range(start,end))
            full = sum(all(3*gt+os in absent for os in range(3)) for gt in range(111))
            whole = min(cap,price*full)-fee
            elapsed = min(cap,price*int(Fraction(len(absent),3)))-fee
            require(whole == r["whole"]["withdrawal_half"] and elapsed == r["elapsed"]["withdrawal_half"]
                    and (r["common"] is None) == (elapsed != whole),"BR_WEEK")
            conflicts += int(whole != elapsed)
            records.append([start,end,whole,elapsed,digest(r)])
    base = template | dict(start=ticks[0],back=ticks[21])
    follow = template | dict(start=ticks[21+c["rules"]["months"]*12],back=ticks[120])
    repeat = _trial(active,[base,follow])
    require(repeat["returns"] == 2 and repeat["common"]["withdrawal_half"] == cap-2*fee,
            "BR_REPEAT")
    for change,reason in ((dict(start=ticks[20+c["rules"]["months"]*12]),"BB_COOLDOWN"),
                           (dict(start=ticks[-3],back=None),"BR_OVERLAP")):
        try:
            _trial(active,[base,follow | change])
        except ValueError as exc:
            require(str(exc) == reason,"BR_REJECTION")
        else:
            raise ValueError("BR_ORDER")
    batch = [[trial for trial,_ in cases],records,repeat,grade]
    return dict(anchor=digest(batch),mandatory=[len(q["mandatory"]) for q,_ in cases],
                trials=len(records),disagreements=conflicts,ratios=grade,approved=0),batch
