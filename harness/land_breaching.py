"""CP. Compare the charge ledger to the independent terrain and point readings."""
from collections import Counter
from fractions import Fraction
from itertools import product
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_mixed import _read
from land_catalog import index
from land_siting import archive, sources
from land_terrain import _tables, LAND, _read as read_points
from land import availability, breaching, engine
from land.kernel import canonical, digest, require
from tests_land.test_breaching import game, order, source

_READINGS = ("1dc22633e86561131bd884698c717704d6e96d66936ca7601e5bbcabc134bf4d","0f698dcf6e42b44daf589e65f712b64f00673cdb188508c5481126df06891858")
_AT = "7beba2c27b3e926268d45eedffd34857be6339c3dba420ee1cafc58f18cc1cef"
_TARIFF = "710f27256d3fcac79cf19258258cca11d55593f7398f1abdc2d549fc9da4b20b"


def _sources():
    ab = [_read("p2-cp/"+file,pin) for file,pin in zip(("first","second"),_READINGS,strict=True)]
    require([r["reader"] for r in ab]==["first","second"]
            and canonical(ab[0]["values"])==canonical(ab[1]["values"]),"CP_READERS")
    a,b = (item["values"] for item in ab)
    rules,rows = _tables()
    original = read_points("B",_TARIFF)["cp"]["rows"]
    def additional(k):
        amount = original[k][1].split("+")[0]
        return amount if amount=="CPA" else int(amount)
    for name,start,label in (("friendly",6,"friendly"),("chart",8,"enemy_engineer"),
                             ("ordinary",10,"enemy")):
        require(rules["mine"][label]==b[name]==[additional(start),additional(start+1)],"CP_TABLE")
    require(a["hit"]==_read("p2-at/reader-a",_AT)["hit"] and
            rules["mine"]["friendly_engineer"]==[additional(5)]*2,"CP_PRIOR")
    rules.update(hit=a["hit"],mine_bp=[int(row[3]) for row in rows[-2:]],
                 escort_extra=a["escort_extra"],escort_total=a["escort_total"])
    proof = digest([sources(),list(_READINGS),_AT,_TARIFF])
    return rules,rows,b,proof


def _make(rule,proof,side,escort,pool,**kwargs):
    v = source(side=side,escort=escort,pool=pool,**kwargs)
    v.update(rates=rule,proof=proof,
             dp={k:rule[k] for k in ("bonus_limit","collapse","idle_gain","vacate_gain","static_cpa")})
    for account in v["ledger"].values():
        account["cpa"] = 16
    for u in v["parties"].values():
        u["limit"] = "50"
    return v


def _close(h):
    while h.state["phase"]=="MOVE":
        order(h,"CLOSE")
    cp = h.checkpoint()
    require(engine.restore(cp,expected=digest(cp)).record()==h.record()
            and not h.disposition().strict,"CP_REPLAY")
    return cp


def _escorted(data,rows,reference):
    case = []
    for side,land,motor,policy in product(("AX","CW"),("clear","gravel","rough","vegetation","desert"),
                                          (0,1),("COMMON","CHART","ENGINEERS","MINE")):
        v = _make(*data,side,True,"mounted" if motor else "foot",mode=policy)
        v["marker"]["terrain"] = land
        row = rows[LAND.index(land)]
        floor = Fraction(row[1+motor])
        values = {"MINE":floor+reference["escort_extra"],"CHART":floor+reference["chart"][motor],
                  "ENGINEERS":Fraction(reference["escort_total"][motor])}
        matches = len(set(values.values()))==1
        h = game(v)
        uncertain = policy=="COMMON" and not matches
        require((h.observe(side)["disputed"]==["one"])==uncertain,"CP_SCOPE")
        if uncertain:
            require(h.candidates(side)==[["CLOSE",[]]],"CP_UNCERTAIN")
        else:
            order(h,"ENTER","one")
            expected = values.get(policy,values["CHART"])
            wear = Fraction(row[3])+Fraction(rows[-1][3]) if motor else 0
            for k in ("e","x"):
                r = h.state["moved"][k]
                require(Fraction(r["cp"])==expected and Fraction(r["bp"])==wear and
                        r["die"] is None and h.state["ledger"][k]["spent"]==str(expected),"CP_PRICE")
        case.append([side,land,motor,policy,uncertain,_close(h)])
    return case


def _exposure(data,rows,reference):
    cases = []
    for side,pool,seed in product(("AX","CW"),("mounted","tank","trucks"),range(6)):
        group = []
        for dummy,policy in ((False,"COMMON"),(True,"INERT"),(True,"EXPOSE"),(True,"COMMON")):
            v = _make(*data,side,False,pool,dummy=dummy)
            v["dummy_loss"] = policy
            h = game(v,seed)
            view = digest([h.observe(side),h.candidates(side)])
            require(not group or group[0][0]==view,"CP_DISCLOSURE")
            order(h,"ENTER","one")
            r,book = h.state["moved"]["x"],h.state["ledger"]["x"]
            base = int(rows[0][2])
            require(int(r["cp"])==v["ledger"]["x"]["cpa"]+base and book["cohesion"]==-base
                    and int(r["bp"])==int(rows[0][3])+int(rows[-1][3]),"CP_EXCESS")
            draws = [d["raw"]%6+1 for d in h.record()["events"][0]["draws"] if d["accepted"]]
            exposed = not dummy or policy=="EXPOSE"
            require(len(draws)==int(exposed) and r["die"]==(draws[0] if exposed else None)
                    and r["steps"]==v["parties"]["x"]["steps"]-
                    int(exposed and draws[0]>=reference["hit"]),"CP_RISK")
            require((h.state["phase"]=="HELD")==bool(dummy and policy=="COMMON"),"CP_HOLD")
            group.append([view,_close(h)])
        require(group[0][1]["record"]["events"][0]["draws"]==
                group[2][1]["record"]["events"][0]["draws"],"CP_SAME_DICE")
        cases.extend(q for _,q in group)
    return cases


def _waves(data,rows):
    records = []
    for side,mode in product(("AX","CW"),("REVEAL","SEGMENT","PHASE","COMMON")):
        v = _make(*data,side,False,"foot",dummy=True)
        v["remove"] = mode
        h = game(v)
        order(h,"ENTER","one")
        if mode!="COMMON":
            order(h,"CLOSE")
            order(h,"ENTER","two")
            expected = Fraction(rows[0][1])+int(rows[-1][1])*int(mode=="PHASE")
            require(Fraction(h.state["moved"]["y"]["cp"])==expected,"CP_LATER")
        else:
            require(h.state["hold"]=="UNRESOLVED_CP_REMOVAL","CP_TIME")
        records.append(_close(h))
    return records


_PAIR = "3ebf8bb07d49c55743c01d00de84930e0d1df6d4dddf439583bd9f140a194307"
_BM = "2b6675ddb87794355dd025b561abcd2db2a434e03ac914bbcffd69820a07efe0"


def _clearance(proof):
    table = _read("p2-cp/clearance",_PAIR)
    subjects,faces,oa = map(index,("subjects","faces","oa"))
    pair,locations = {},[]
    for key,(unit,face) in table["pair"].items():
        u,f = subjects[unit],faces[face]
        line, = u["oa_ids"]
        require(u["key"]==key and u["side"]=="CW" and u["face_ids"]==[face]
                and u["locator"][0]=="charts-cw" and oa[line]["subject"]==unit
                and f["a"]==f["b"]==unit and f["status"]=="AGREE","CP_CLEAR_LINK")
        locations.append(u["locator"][1:])
        pair[unit] = face
    require(len(pair)==2 and sorted(locations)==table["locations"],"CP_CLEAR_PAIR")
    n = table["minimum"]
    cases = []
    for trial,(cp,_,_) in enumerate(archive("BM",_BM)):
        book,plan = cp["start"]["source"],cp["start"]["plan"]
        q = dict(book=book,changes=[])
        windows = availability.compare(q,expected=digest(q))
        seal = digest([proof,_PAIR,_BM,digest(cp)])
        for unit,face in sorted(pair.items()):
            u = book["units"][unit]
            require(u["faces"]==[face] and not u["hold"],"CP_CLEAR_SERVICE")
            dates = {tuple(u["first"]):"PRESENT"}
            for e,r in zip(book["events"],plan,strict=True):
                for field,status in (("departed","AWAY"),("returned","PRESENT"),("lost","LOST")):
                    if unit in r[field]:
                        require(tuple(e["at"]) not in dates,"CP_CLEAR_ORDER")
                        dates[tuple(e["at"])] = status
            require(list(dates.values())==["PRESENT","AWAY","PRESENT"],"CP_CLEAR_WINDOW")
            status = "BEFORE"
            for gt,os in product(range(1,112),range(1,4)):
                status = dates.get((gt,os),status)
                stamp = [gt,os]
                w = windows[unit].at(stamp)
                require(status==w,"CP_CLEAR_PRESENCE")
                for delta in (-1,0,1):
                    # Equipment levels and uninterrupted occupancy are counterfactual.
                    v = dict(proof=seal,pair=pair,unit=unit,face=face,minimum=n,service=w,at=stamp,
                             marker=dict(at="field",terrain="clear",known=True,mine=True,
                                         mine_owner="AX",decoy=False),
                             visits=[["field",n+1,"0","0"],["field",n+delta,"0","0"]],complete=True)
                    result = breaching.clearance(v,expected=digest(v))
                    wanted = ("UNAVAILABLE" if status!="PRESENT" else
                              "BELOW" if delta<0 else "CLEARED")
                    require(result["status"]==wanted and not result["approved"]
                            and result["ground"]["mine"]==(wanted!="CLEARED"),"CP_CLEAR_RESULT")
                    cases.append([trial,unit,gt,os,delta,status,wanted,digest(result)])
    return cases


def run():
    rules,rows,reference,proof = _sources()
    data = (rules,proof)
    covered = _escorted(data,rows,reference)
    exposed = _exposure(data,rows,reference)
    waves = _waves(data,rows)
    clear = _clearance(proof)
    records = [covered,exposed,waves,clear]
    books = [u[-1] for u in covered]+exposed+waves
    events = [e for cp in books for e in cp["record"]["events"]]
    return dict(anchor=digest(records),escorted=len(covered),cost_disputes=sum(r[4] for r in covered),
                hidden_pairs=len(exposed)//4,exposure=len(exposed),waves=len(waves),
                replays=len(books),commands=len(events),draws=sum(len(e["draws"]) for e in events),
                clearance_probes=len(clear),clearance=dict(Counter(r[-2] for r in clear)),
                clearance_links=len({r[1] for r in clear}),before_entry_disclosures=0,
                strict_grants=0),records
