"""CK. Inspect two disputed withdrawal windows without emitting new events."""
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_catalog import index
from land_mixed import _read
from land_ordinal import _BM
from land_season_clock import raw
from land_siting import archive, sources
from land import availability, service
from land.kernel import canonical, digest, require

_READ = ("a3756d7c316972dd238760fa7fdc1b6145694c86bc123bcb2a8f2dafc0628813",
         "6cd42d76d7299ace9d8967e33305f40ec7ccd59dfed30c2e90d20ac56a8b9dbd")
_CJ = "9746ed8254c8616ab2c87902199825162066246376f1bccac866b3d807671c26"


def _inputs():
    sources()
    left,right = [_read("p2-ck/"+tag,pin) for tag,pin in zip(("first","second"),_READ,strict=True)]
    require(left["reader"]=="first" and right["reader"]=="second" and
            canonical(left["values"])==canonical(right["values"]),"CK_READINGS")
    data = left["values"]
    cj = archive("CJ",_CJ)
    stock = archive("BM",_BM)
    trials = [r[0] for r in stock]+[r["bundle"] for r in cj[1:]]
    q = cj[0]["census"]
    subjects,rel,oa = index("subjects"),index("relations")["HQ"],index("oa")
    group = q["issue"]["table"]
    parents = {subjects[u]["key"]:u for u in q["expected"]}
    keys = [parents[str(data["division"])+"D."+str(b)+"B"] for b in (data["inside"],data["except"])]
    events = stock[0][0]["start"]["source"]["events"]
    direct = []
    weeks = raw()["dates"]
    for i,(k,at,note,month) in enumerate(zip(keys,data["dates"],data["notes"],
                                                data["note_months"],strict=True)):
        e, = [e for e in events if e["at"]==at and e["target"]==(group if i==0 else k)]
        require(e["kind"]=="withdraw" and
                (e["exclude"]==[q["excluding"]] and e["id"]==rel["events"][-1] if i==0 else
                 not e["exclude"] and q["excluding"]==k)
                and weeks[note[0]-1][:2] == [data["separation"][0],month],"CK_OBLIGATION")
        direct.append(dict(leader=k,event=e["id"],at=note))
    # The two named subunits were separately withdrawn and returned.
    pair = [r["subject"] for r in oa.values() if r["table"]==group
            and r["locator"][-1] in data["sites"]]
    early,change,back = data["transfer"]
    require(len(pair)==2 and early<change<back and not rel["create_event"]
            and rel["independent_return"] is None,"CK_HISTORY")
    for uid in pair:
        history = [e for e in events if e["target"]==uid]
        require(q["lines"][uid]["parent"]==keys[0] and [e["at"] for e in history]==[early,back]
                and history[1]["prior"] == [history[0]["id"]],"CK_PAIR")
    period = availability.month(weeks,data["separation"])
    affected = [gt for gt,w in enumerate(weeks,1) if w[:2]==data["separation"]]
    require(period==([min(affected),1],[max(affected),3]),"CK_MONTH")
    return trials,direct,dict(leader=rel["subject"],away=rel["events"][1],pair=sorted(pair),
                              assignment=change,month=list(period),calendar=digest(weeks))


def _idx(at):
    return at[0]*3+at[1]-4


def _reference(book,plan):
    # Independent, dense post-window array. All returns use the earlier receipt.
    reference,away = {},{}
    for uid,u in book["units"].items():
        n = _idx(u["first"])
        reference[uid] = ["BEFORE"]*n+["HELD" if u["hold"] else "PRESENT"]*(333-n)
    for e,r in zip(book["events"],plan,strict=True):
        i = _idx(e["at"])
        for uid,key in r["returned"].items():
            require(away.pop(uid)==key and reference[uid][i]=="AWAY","CK_RETURN")
            reference[uid][i:] = ["PRESENT"]*(333-i)
        for uid in r["departed"]+r["lost"]:
            require(reference[uid][i]=="PRESENT","CK_WITHDRAWAL")
            away[uid] = e["id"]
            reference[uid][i:] = ["AWAY" if uid in r["departed"] else "LOST"]*(333-i)
    return reference,away


def _inspect(cp,direct,context):
    source = cp["start"]["source"]
    plan = service._compile(source)
    require(cp["domain"]==service.name and plan==cp["start"]["plan"] and
            len(plan)==len(cp["record"]["events"]),"CK_REPLAY")
    original = dict(book=source,changes=direct)
    windows = availability.compare(original,expected=digest(original))
    baseline,away = _reference(source,plan)
    alternate = {k:row[:] for k,row in baseline.items()}
    counts,disagreements = Counter(),Counter()
    units = source["units"]
    expected = {}
    for item in direct:
        i, = [j for j,e in enumerate(plan) if e["id"]==item["event"]]
        t,u = _idx(source["events"][i]["at"]),_idx(item["at"])
        members = {k for k,p in units.items() if item["leader"] in (k,p["parent"])}
        require(members and members<=set(plan[i]["departed"]),"CK_SELECTED")
        for k in members:
            alternate[k][min(t,u):max(t,u)] = ["AWAY" if u<t else "PRESENT"]*abs(t-u)
        expected[item["event"]] = [len(members),abs(t-u),len(members)*abs(t-u)]
    require(away[context["leader"]]==context["away"] and all(
        windows[u].at(context["assignment"])=="AWAY" for u in context["pair"]),"CK_HQ")
    for k,w in windows.items():
        for t,(one,two) in enumerate(zip(baseline[k],alternate[k],strict=True)):
            at = [t//3+1,t%3+1]
            merged = w.at(at)
            require(w.at(at,"SCHEDULE")==one and w.at(at,"NOTE")==two and
                    merged == (one if one==two else "UNRESOLVED"),"CK_RESULT")
            counts[one] += 1
            if merged=="UNRESOLVED":
                disagreements[k] += 1
    require(sum(counts.values())==333*len(units) and
            sum(disagreements.values())==sum(e[2] for e in expected.values()),"CK_TOTAL")
    return dict(bundle=digest(cp),status=dict(counts),gaps=dict(disagreements),
                spans=expected,schedule=digest(baseline),notes=digest(alternate))


def run():
    trials,direct,context = _inputs()
    cases = [_inspect(cp,direct,context) for cp in trials]
    reference = cases[0]
    require(all(e["gaps"]==reference["gaps"] and e["spans"]==reference["spans"] for e in cases),
            "CK_STABLE")
    records = [dict(direct=direct,context=context),*cases]
    return dict(trials=len(trials),baseline=reference["status"],disputed_events=len(direct),
                affected_units=len(reference["gaps"]),gap_per_trial=sum(reference["gaps"].values()),
                spans=sorted(reference["spans"].values()),months_checked=1,
                unit_windows=sum(sum(r["status"].values()) for r in cases),
                new_returns=0,strict_grants=0,anchor=digest(records)),records
