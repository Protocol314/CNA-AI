"""CN. Audit terminal identities, voluntary absences and disputed service dates."""
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_availability import _inputs
from land_siting import archive
from land_victory import settings
from land import availability, end_roster
from land.kernel import canonical, digest, require

_CK = "7f14d99a1e8dd025557c8de4938f29c63f4e08ea266bb9e9b28123fdaddefe1b"
_BR = "c982b9817285a1fea39cb5c9af5091214b7381f9c1232a6db1b016c7768a9981"


def _piece(c,side,where):
    n,w,f,t = c["rules"]["need"]
    return dict(side=side,site=where,kind="combat",toe=n,ready=[w,w,f,t])


def _compare(data):
    r = end_roster.compare(data,expected=digest(data))
    require(r["approved"] is False,"CN_PROMOTION")
    return r


def _active(cp):
    active,away,lost,hold = set(),{},set(),set()
    for k,u in cp["start"]["source"]["units"].items():
        (hold if u["hold"] else active).add(k)
    for event in cp["start"]["plan"]:
        for k in event["lost"]:
            active.remove(k)
            lost.add(k)
        for k in event["departed"]:
            active.remove(k)
            away[k] = event["id"]
        for k,prior in event["returned"].items():
            require(away.pop(k) == prior,"CN_RECEIPT")
            active.add(k)
    return active,away,lost,hold


def _baseline(cp,direct,base,claim):
    book = cp["start"]["source"]
    active,away,lost,hold = _active(cp)
    c = base["config"]
    people = {k:_piece(c,"CW",c["goals"][0][0]) for k in active}
    people["axis-probe"] = _piece(c,"AX","probe")
    require(claim["bundle"] == digest(cp) and len(people) == len(active)+1,"CN_CHAIN")
    data = dict(book=book,changes=direct,proof=digest([_CK,_BR,digest(cp)]),
                calendar=base["calendar"],config=c,orders=[],held=False,units=people,
                production={"x":["AX","armor",7,2],"y":["CW","gun",8,3]})
    result = _compare(data)
    require(result["present"]==sorted(active) and result["remaining"]==sorted(away)
            and result["lost"]==sorted(lost) and result["excluded"]==sorted(hold)
            and (result["common"] is None)==bool(hold),"CN_CENSUS")
    for policy in ("SCHEDULE","NOTE"):
        report = result[policy]["common"]
        require(report["winner"] is None and report["level"]=="DRAW"
                and report["withdrawal_half"]==0 and report["total_half"]=={"AX":10,"CW":10},
                "CN_CLOSED")
    return data,result


def _tamper(data):
    source = dict(book=data["book"],changes=data["changes"])
    windows = availability.compare(source,expected=digest(source))
    counts = Counter()
    for k in windows:
        units = dict(data["units"])
        if k in units:
            del units[k]
            defect = "missing"
        else:
            units[k] = _piece(data["config"],"CW",data["config"]["goals"][0][0])
            defect = "ghost"
        try:
            end_roster._roster(data | {"units":units},windows)
        except ValueError as exc:
            require(str(exc)=="CN_ROSTER","CN_REJECT")
            counts[defect] += 1
        else:
            raise ValueError("CN_FABRICATION")
    return counts


def _locations(data,survivor):
    c = data["config"]
    trials = []
    for i,area in enumerate(c["points"]):
        for j,side in enumerate(("AX","CW")):
            score = c["rules"]["sites"][i][j]
            name = "axis-probe" if j==0 else survivor
            modified = data["units"] | {name:_piece(c,side,area[0])}
            r = _compare(data|{"units":modified})
            for basis in ("NOTE","SCHEDULE"):
                tally = r[basis]["common"]
                require(tally["location"][side]==score and sum(tally["location"].values())==score
                        and tally["winner"]==side and tally["total_half"][side]==10+2*score,
                        "CN_POINTS")
            trials.append([i,side,digest(r)])
    return trials


def _stamp(t):
    return [t//3+1,t%3+1]


def _tick(at):
    return 3*at[0]+at[1]-4


def _order(c,uid,start,back):
    return dict(id=uid,side="CW",kind="infantry",size="battalion",combat=True,
                strength=5,maximum=5,site=c["goals"][0][0],start=_stamp(start),back=_stamp(back))


def _timing(data,plan):
    book = data["book"]
    c = data["config"]
    delay = c["rules"]["months"]*12
    rows = []
    for change in data["changes"]:
        pos, = [e for e in book["events"] if e["id"]==change["event"]]
        schedule,note = _tick(pos["at"]),_tick(change["at"])
        early,late = sorted([schedule,note])
        for k,u in sorted(book["units"].items()):
            if change["leader"] not in (k,u["parent"]):
                continue
            lower = _tick(u["first"])
            for e,r in zip(book["events"],plan,strict=True):
                if k in r["returned"] and _tick(e["at"])<early:
                    lower = max(lower,_tick(e["at"])+1)
            # Each endpoint represents all earlier starts within this open interval.
            # Only the validity tests, not points, are independent of the start.
            for back in range(lower+1,late+1):
                start = lower
                claim = _order(c,k,start,back)
                r = _compare(data|{"orders":[claim]})
                observed = []
                for basis,cut in (("SCHEDULE",schedule),("NOTE",note)):
                    status = r[basis].get("blocked","CLEAR")
                    expected = ("BR_OVERLAP" if back>=cut else "UNRESOLVED_BR_COOLDOWN"
                                if back+delay>cut else "CLEAR")
                    require(status == expected,"CN_TIME")
                    if status == "CLEAR":
                        price,cap,fee = c["rules"]["half"]
                        expected = min(price*((back-start)//3),cap)-fee
                        require(r[basis]["elapsed"]["withdrawal_half"]==expected,"CN_CREDIT")
                    observed.append(status)
                rows.append([k,back,*observed,digest(r),back-lower])
    return rows


def run():
    trials,direct,context = _inputs()
    ck = archive("CK",_CK)
    br = archive("BR",_BR)[0]
    base = br[0]
    require(base["config"]==settings() and ck[0]==dict(direct=direct,context=context)
            and len(trials)==len(ck)-1,"CN_PRIOR")
    records = [dict(duty=_CK,calendar=_BR)]
    damage,final = Counter(),Counter()
    witness = None
    for cp,claim in zip(trials,ck[1:],strict=True):
        data,output = _baseline(cp,direct,base,claim)
        faults = _tamper(data)
        require(sum(faults.values())==len(data["book"]["units"]),"CN_TOTAL")
        damage.update(faults)
        final["conditional" if output["common"] is not None else "held"] += 1
        records.append(dict(bundle=claim["bundle"],input=digest(data),output=output,
                            rejects=dict(faults)))
        if witness is None and output["common"] is not None and output["present"]:
            witness = data,output["present"][0],cp["start"]["plan"]
    require(witness,"CN_WITNESS")
    data,uid,plan = witness
    locations = _locations(data,uid)
    timing = _timing(data,plan)
    outcomes = Counter((r[2],r[3]) for r in timing)
    valid = sum(r[-1] for r in timing if "CLEAR" in r[2:4])
    require(len(outcomes)>1 and timing and valid == 0 and
            {r[0] for r in timing}==set(ck[1]["gaps"]),"CN_SPLIT")
    records.extend([locations,timing])
    return dict(anchor=digest(records),trials=len(trials),terminal=dict(final),rejected=dict(damage),
                locations=len(locations),timing=len(timing),starts=sum(r[-1] for r in timing),
                valid=valid,outcomes=sorted([a,b,n] for (a,b),n in
                outcomes.items()),changed=sum(n for (a,b),n in outcomes.items() if a!=b),
                strict_grants=0),records
