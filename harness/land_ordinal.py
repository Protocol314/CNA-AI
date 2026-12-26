"""CJ. Compare a closed formation against the retained service ledger."""
from collections import Counter
from copy import deepcopy
from itertools import permutations, product
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_calendar import ledger
from land_catalog import index
from land_mixed import _read
from land_service import _BL, _reference, _source
from land_siting import archive
from land import engine, ordinal, service
from land.kernel import canonical, digest, require


_BM = "2b6675ddb87794355dd025b561abcd2db2a434e03ac914bbcffd69820a07efe0"
_FIRST = "2c904066540fd63c01f9ddf72d2374234acc673c5b45db33e64e5f97abefcba1"
_SECOND = "ed03a1c8d6ffb7220c1e33c9475923e8e4162254c1ebde0c8cf1c958614e7dd6"


def census(src):
    values = []
    for k,pin in (("first",_FIRST),("second",_SECOND)):
        t = _read("p2-cj/"+k,pin)
        require(t["reader"]==k,"CJ_LABEL")
        values.append(t["values"])
    require(canonical(values[0]) == canonical(values[1]),"CJ_READINGS")
    a = values[0]
    data,links = archive("BL",_BL)
    case, = [r for r in data["issues"] if r["basis"]=="CONFLICTING_ORDINAL"]
    uid,group = case["uid"],case["table"]
    require(links["aliases"][uid]["scope"]=="PARENT_ONLY","CJ_BL")
    events,subjects,physical,_ = ledger()
    oa = index("oa")
    u = subjects[uid]
    loc = oa[u["entity_review"]["oa"]]["locator"][:3]
    selected = [r for r in oa.values() if r["table"]==group and r["locator"][:3]==loc]
    lines = {r["locator"][3]:r["subject"] for r in selected}
    require(len(selected)==len(lines)==16 and {k for k,p in src[1].items() if p["group"]==group}
            == set(lines.values()),"CJ_DIVISION")
    leaders = {n:lines[r] for r,n in zip((2,7,12),sorted({q[1] for q in a["roster"]}),strict=True)}
    prefix = str(a["group"])+"D."
    require(all(subjects[k]["key"] == prefix+str(n)+"B" for n,k in leaders.items()),"CJ_PARENTS")
    positions = {tuple(r["position"]):k for k,r in physical.items() if r["primary"]}
    def row(n,num,symbol):
        return dict(parent=leaders[n],group=group,arm=a["arm"],size=a["size"],
                    ordinal=num,code=symbol,side=case["side"])
    roster = {lines[i]:row(n,num,abbr) for i,n,num,abbr,_ in a["roster"]}
    faces = {positions[(case["physical"][0],r,c)]:row(n,num,abbr)
             for r,c,n,num,abbr in a["tokens"]}
    require(len(roster)==len(faces)==len(a["roster"])==len(a["tokens"])==9
            and set(roster)=={lines[i] for head in (2,7,12) for i in range(head+1,head+4)}
            and {physical[k]["subject"] for k in faces}==set(roster),"CJ_TABLE")
    parent = leaders[a["parent"]]
    schedule = [e for e in events if e["subject"] in (parent,group)]
    require([e["at"] for e in schedule] == a["calendar"] and
            [e["kind"] for e in schedule]==["arrive","withdraw","return","withdraw"]
            and [r["id"] for r in schedule[:3]] == u["identity"]["history"]
            and not any(e["subject"]==uid for e in events) and
            schedule[2]["predecessors"] == [schedule[1]["id"]] and
            u["identity"]["independent_arrival"] is None,"CJ_DATES")
    return dict(lines=roster,faces=faces,issue=case,expected={k:3 for k in leaders.values()},
                times=a["calendar"],excluding=leaders[a["excluded"]])


def _independent(census):
    # Exhaust the small product of within-brigade permutations.
    q = census
    orders = []
    for p in q["expected"]:
        left = [u for u,x in q["lines"].items() if x["parent"]==p]
        right = [u for u,x in q["faces"].items() if x["parent"]==p]
        orders.append([list(zip(left,order,strict=True)) for order in permutations(right)])
    accepted,counts = [],Counter()
    for assignment in product(*orders):
        pairs = [pair for block in assignment for pair in block]
        scores = [q["lines"][k]["code"] == q["faces"][f]["code"] for k,f in pairs]
        exact = sum(s and q["lines"][k]["ordinal"]==q["faces"][f]["ordinal"]
                    for s,(k,f) in zip(scores,pairs,strict=True))
        counts[str(exact)] += 1
        if all(scores):
            accepted.append(dict(pairs))
    require(len(accepted)==1 and sum(counts.values())==216 and counts["9"]==0 and counts["8"]==1,
            "CJ_ORACLE")
    return accepted[0],dict(counts)


def _trial(pop,original,label,mapping):
    cp,expected,away = original
    trial = dict(census=pop,book=cp["start"]["source"])
    uid = pop["issue"]["uid"]
    first,back,last = [r["id"] for r in expected if uid in r["held"]]
    facts = {first:[True,3,4],last:[True,3,4]}
    if label == "LATE":
        facts = {first:[False,4,4]}
    elif label == "WEAK":
        facts = {first:[True,2,4]}
    elif label == "LAST_LOSS":
        facts[last] = [False,4,4]
    v,report = ordinal.project(trial,expected=digest(trial),facts=facts)
    require(report["pairs"]==mapping and not report["activated"]
            and report["cycle"]==[first,back,last],"CJ_NEW_MAP")
    proxy = report["proxy"]
    updated = deepcopy(expected)
    pending = dict(away)
    for row in updated:
        if uid not in row["held"]:
            continue
        row["held"].remove(uid)
        if row["id"] == first:
            row["departed" if last in facts else "lost"].append(proxy)
        elif last in facts:
            if row["id"] == back:
                row["returned"][proxy] = first
            elif label == "LAST_LOSS":
                row["lost"].append(proxy)
            else:
                row["departed"].append(proxy)
                pending[proxy] = last
        row["departed"].sort()
        row["lost"].sort()
    h = engine.Engine(service.name,service.opening(v,expected=report["trial"]),cp["seed"])
    for e in cp["record"]["events"]:
        h.submit(*(e[k] for k in ("id","version","actor","action","args")))
    bundle = h.checkpoint()
    require(h.state["log"] == updated and h.state["away"] == pending
            and (proxy in h.state["lost"]) == (label != "OK")
            and engine.restore(bundle,expected=digest(bundle)).state == h.state
            and h.record()["cursor"] == 0 and not h.disposition().strict,"CJ_SERVICE")
    totals = {key:sum(len(r[key]) for r in updated) for key in ("departed","returned","lost","held")}
    require(totals["departed"] == totals["returned"]+len(pending),"CJ_CONSERVATION")
    return dict(name=label,bundle=bundle,proof=report,totals=totals)


def run():
    src = _source()
    population = census(src)
    mapping,comparison = _independent(population)
    baseline = archive("BM",_BM)
    trials = []
    for j,prior in enumerate(baseline):
        v,log,away = _reference(src,bool(j))
        require([v,log,away]==[prior[0]["start"]["source"],*prior[1:]] and
                engine.restore(prior[0],expected=digest(prior[0])).state["log"]==log,"CJ_REFERENCE")
        trials.extend(_trial(population,prior,label,mapping)
                      for label in ("OK","LATE","WEAK","LAST_LOSS"))
    records = [dict(census=population,scores=comparison,prior=_BM),*trials]
    return dict(pairs=len(mapping),exact=len(mapping)-1,assignments=sum(comparison.values()),
                complete=0,unique_without_ordinal=1,retained_holds=3,trials=len(trials),
                baseline=[r["totals"] for r in trials if r["name"]=="OK"],
                commands=sum(len(r["bundle"]["record"]["events"]) for r in trials),
                activated=0,strict_grants=0,anchor=digest(records)),records
