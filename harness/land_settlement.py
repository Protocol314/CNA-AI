"""DI. Private cross-check. Count from commands independently of score reports."""
from collections import Counter
from fractions import Fraction
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_end_roster import _inputs,_CK,_BR,_baseline,_order,_piece,archive,settings
from land.kernel import digest,require
from land import settlement

_CN = "113e874d9fdc7224b6df2af45cbe9235078343f4cb5ae9f9614072659aedcfbd"
_DG = "f5ee6f4a01032e5ace3758ca1393fe2c2a20da2cbda7b7679c9fac259f3dd60a"
_DH = "b9e7da9b94bbee577e5cc459c1176b9537a084f5dffdab69736474a44847e686"
_POLICIES = ("SENT","LANDED")
_SIDES = ("AX","CW")


def _count_axis(cp):
    plan = cp["start"]["plan"]
    inventory = plan["pools"]
    left = sum(row[1] for row in inventory.values() if row[0] not in ("truck","air"))
    credit = dict.fromkeys(_POLICIES,left)
    weeks = sorted(map(int,plan["plans"]))
    orders = [e for e in cp["record"]["events"] if e["action"] in ("BOOK","PASS")]
    for week,event in zip(weeks,orders,strict=True):
        menu = plan["plans"][str(week)]
        if event["action"]=="PASS":
            require(not menu,"DI_SCOPE")
            continue
        tag, = event["args"]
        for lot,model,n,when in menu[tag]:
            category,_,_,bands = inventory[model]
            if category in ("truck","air"):
                continue
            local = bands[0][3]=="L"
            arrived,lost = [n,0] if local else plan["arrivals"][lot]
            require(arrived+lost==n,"DI_DEBIT")
            credit["SENT"]-=n
            credit["LANDED"]-=arrived
    return credit


def _count_cw(cp):
    plan = cp["start"]["plan"]
    rolls = [e["args"] for e in cp["record"]["events"] if e["action"]=="ORDER"]
    balance = {k:r[0] for k,r in plan["fixed"].items()}
    for week,args in zip(range(1,112-plan["lag"]),rolls,strict=True):
        if args:
            tag, = args
            for k,n in plan["plans"][str(week)][tag].items():
                balance[k]-=n
    require(min(balance.values())>=0,"DI_NEGATIVE")
    return sum(balance.values())


def _terminal():
    trials,direct,context = _inputs()
    ck,br,cn = archive("CK",_CK),archive("BR",_BR),archive("CN",_CN)
    require(ck[0]==dict(direct=direct,context=context) and len(trials)==len(ck)-1
            and br[0][0]["config"]==settings(),"DI_BASE")
    cases,terms = {},{}
    chosen = None
    for i,(cp,claim) in enumerate(zip(trials,ck[1:],strict=True),1):
        v,r = _baseline(cp,direct,br[0][0],claim)
        require(cn[i]["input"]==digest(v) and cn[i]["output"]==r,"DI_PRIOR")
        del v["production"]
        k = "base%d"%i
        cases[k]=v
        terms[k]=dict(held=bool(r["excluded"]))
        if chosen is None and r["common"] is not None:
            chosen = v,r["present"]
    v,present = chosen
    c = v["config"]
    uid = next(k for k in present if v["book"]["units"][k]["first"]==[1,1])
    for i,area in enumerate(c["points"]):
        for j,side in enumerate(_SIDES):
            changed = "axis-probe" if side=="AX" else uid
            key = "city%d"%i+side
            people = v["units"]|{changed:_piece(c,side,area[0])}
            cases[key]=v|dict(units=people)
            terms[key]=dict(city=side,points=c["rules"]["sites"][i][j])
    for k,begin,last in (("weeks",309,312),("fraction",310,313)):
        cases[k]=v|dict(orders=[_order(c,uid,begin,last)])
        terms[k]=dict(period=k)
    cases["autoCW"]=v|dict(units={k:u for k,u in v["units"].items() if u["side"]=="CW"})
    away = {k:_piece(c,"CW","probe") for k in present}
    sites = [s for area in c["goals"] for s in area]
    away.update({"force%d"%i:_piece(c,"AX",site) for i,site in enumerate(sites)})
    cases["autoAX"]=v|dict(units=away,held=True)
    for side in _SIDES:
        terms["auto"+side]=dict(auto=side)
    return cases,terms


def _reference(c,r,points,term,whole):
    location = dict.fromkeys(_SIDES,0)
    if "city" in term:
        location[term["city"]]=term["points"]
    price,cap,fee = c["rules"]["half"]
    withdrawal = 0
    if "period" in term:
        withdrawal = (0 if whole and term["period"]=="fraction" else min(cap,price))-fee
    total = {k:2*(points[k]+location[k]) for k in _SIDES}
    total["CW"]+=withdrawal
    low,high = sorted(total.values())
    require(low>0,"DI_REFERENCE")
    lower,upper = [Fraction(a,b) for a,b in c["rules"]["ratios"]]
    ratio = Fraction(high,low)
    grade = ("DRAW" if ratio==1 else "MARGINAL" if ratio<=lower else
             "DECISIVE" if ratio<=upper else "SMASHING")
    winner = None if low==high else max(total,key=total.get)
    require(r["location"]==location and r["production"]==points and r["total_half"]==total
            and r["withdrawal_half"]==withdrawal and r["level"]==grade and r["winner"]==winner
            and r["basis"]=="D16","DI_TALLY")
    return grade


def _check(case,expected,reason,claim,ax,cw,grades):
    records = claim["reports"]
    if "auto" in expected:
        value = claim["common"]
        require(claim["status"]=="AUTOMATIC" and not claim["reasons"]
                and value["winner"]==expected["auto"] and value["tally"] is None and
                value["at"]==[111,3] and set(records)=={"AUTO"},"DI_REPORTED")
        return
    holds = set()
    if expected.get("held"):
        holds.add("UNRESOLVED_DI_ROSTER")
    if expected.get("period")=="fraction":
        holds.add("UNRESOLVED_DI_WEEKS")
    if reason:
        holds.add(reason)
        require(not records,"DI_UNFINISHED")
    else:
        if ax["SENT"]!=ax["LANDED"]:
            holds.add("UNRESOLVED_DG_USAGE")
        for loss in _POLICIES:
            for calendar in ("SCHEDULE","NOTE"):
                for length in ("whole","elapsed"):
                    p = {"CW":cw,"AX":ax[loss]}
                    r = records[loss][calendar][length]
                    grades[_reference(case["config"],r,p,expected,length=="whole")]+=1
    value = records["SENT"]["NOTE"]["elapsed"] if not holds else None
    require(set(claim["reasons"])==holds and value==claim["common"]
            and claim["status"]==("UNRESOLVED" if holds else "CONDITIONAL"),"DI_AGREEMENT")


def run():
    cases,terms = _terminal()
    shipping = archive("DG",_DG)[-7:]
    supply = archive("DH",_DH)[-1][0]
    axis = {"a%d"%i:p[0] for i,p in enumerate(shipping)}
    data = dict(cases=cases,axis=axis,cw=supply)
    pin = digest(data)
    result = settlement.audit(data,expected=pin)
    require(result["proof"]==pin and not result["strict"] and not result["ranked"],"DI_FULL")
    records = [dict(prior=[_CK,_BR,_CN,_DG,_DH],inputs=pin,terminals=terms)]
    cw = _count_cw(supply)
    grades,totals,reasons = Counter(),Counter(),Counter()
    for i,(cp,_,old) in enumerate(shipping):
        key = "a%d"%i
        reason = old if type(old) is str else ""
        ax = {} if reason else _count_axis(cp)
        for label,case in sorted(cases.items()):
            claim = result["results"][key][label]
            _check(case,terms[label],reason,claim,ax,cw,grades)
            totals[claim["status"]]+=1
            reasons.update(claim["reasons"])
            records.append([key,label,digest(case),claim["reasons"],claim["status"],
                            claim["common"],digest(claim)])
    partial = dict(cw=None,axis=axis,cases={"fraction":cases["fraction"]})
    checks = settlement.audit(partial,expected=digest(partial))["results"]
    for i,(_,_,old) in enumerate(shipping):
        expected = {"UNRESOLVED_DI_CW_MISSING","UNRESOLVED_DI_WEEKS"}
        if type(old) is str:
            expected.add(old)
        elif old["reason"]:
            expected.add(old["reason"])
        r = checks["a%d"%i]["fraction"]
        require(set(r["reasons"])==expected and not r["reports"] and r["common"] is None,
                "DI_DUAL_HOLD")
    records.append([digest(partial),checks])
    require(len(grades)>=2 and totals["UNRESOLVED"] and totals["AUTOMATIC"]
            and totals["CONDITIONAL"],"DI_CONTRAST")
    return dict(anchor=digest(records),rosters=len(cases),schedules=len(axis),
                pairs=sum(totals.values()),partial=len(checks),status=dict(totals),reasons=dict(reasons),
                tallies=sum(grades.values()),classes=len(grades),actual_campaigns=0,
                strict_grants=0),records
