"""BM. Independent custody sets and two sealed trials on the CW service calendar."""
from collections import Counter, defaultdict
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_calendar import ledger
from land_catalog import index, rows
from land_mixed import _read
from land_siting import archive, sources
from land import bindings, engine, service
from land.kernel import canonical, digest, require

_AX = "15448a99eb653d150122951e9418c5e96ad431bb6a9d0e58e9a45204d681dcf9"
_BL = "8474d5f84326476ad8a432416cea462d82333fd8b903c3a0e24d584f7420a247"
_TREE = ("2998e2fb147d49ae1b789c7b232479b1a32d89b16bd08164b94a1261be79f917",
         "a667760a6fd2873a5a804e1d6fe85dfb8fe71ceb2239e06660d18eb834073d1d")
_SEQ = ("23a0cc814e7d582cf2fb2ca40c8db0e93be5b35035c85bff1fdf267d8725cb14",
        "26e41f8fc82aa4d2594402a81c30fb63b03e0fd229628b7c5649882120f5f5d7")
_NOM = "484fd1c0693c532f0c07703e653b6750ab322ddf7ecf6385d08908b4df62bbc1"


def _compare(label,pins):
    a,b = [_read("p2-bm/"+label+"-"+k,pin) for k,pin in zip("ab",pins,strict=True)]
    require(canonical(a) == canonical(b),"BM_READINGS")
    return a


def _source():
    proof = sources()
    tree,seq = _compare("tree",_TREE),_compare("sequence",_SEQ)
    view = archive("AX",_AX)[0]
    evidence,decision = archive("BL",_BL)
    require(decision == bindings.bind(evidence,expected=decision["proof"]),"BM_BINDING")
    events,subjects,faces,_ = ledger()
    records = {e["id"]:e for e in events}
    rel = index("relations")
    targets = [e for e in events if e["kind"] in ("withdraw","return")]
    dates = Counter(tuple(e["at"]) for e in targets if e["kind"] == "return")
    h,n = ([records[k] for k in rel[q]["events"]] for q in ("HQ","NZ"))
    require(all(e["side"] == "CW" and not e["applied"] for e in targets)
            and [list(k)+[v] for k,v in sorted(dates.items())] == seq["returns"]
            and [h[0]["at"],h[1]["at"],rel["HQ"]["return_at"],h[2]["at"]] == seq["hq"][:4]
            and str(seq["hq"][4]) in subjects[h[2]["exclusions"][0]]["key"]
            and h[2]["exclusions"] == rel["HQ"]["exclusions"]
            and [x["at"] for x in n]+[rel["NZ"]["later_withdrawal"]] == seq["nz"]
            and n[0]["subject"] in n[1]["exclusions"]
            and seq["ratio"] == [3,4] and len(targets) == 59 and sum(dates.values()) == 21,
            "BM_RELATIONS")
    table = index("oa")
    cw = {k:p for k,p in view.items() if p["side"] == "CW"}
    address = {tuple(table[p["row"]]["locator"][1:]):k for k,p in cw.items()}
    require(len(address) == len(cw),"BM_DUPLICATE")
    parents = {}
    for pt,ranges in tree.items():
        key = tuple(map(int,pt.split(".")))
        for head,start,end in ranges:
            for line in range(start,end+1):
                uid = address[key+(line,)]
                require(uid not in parents and start == head+1 and end >= start,"BM_INDENT")
                parents[uid] = address[key+(head,)]
    groups = {g["kind"]:g for g in evidence["groups"]}
    spec = groups["CHOICE"]
    choices = [address[tuple(addr)] for addr in _read("p2-bm/choice-b",_NOM)]
    trial = {k:dict(side="CW",active=True,kind="infantry",size="battalion",strength=4,
                    full=4,physical=cw[k]["physical"],committed=False) for k in choices}
    nominees = bindings.nominate(spec,trial,choices,at=spec["at"])["selected"]
    tables = {table[cw[k]["row"]]["table"] if k in cw else k for k in
              [e["subject"] for e in targets]+nominees}
    roster = {}
    for uid,u in cw.items():
        parent = table[u["row"]]["table"]
        if parent in tables:
            require(u["at"] and faces[u["physical"]]["subject"] == uid,"BM_UNKNOWN")
            held = decision["aliases"].get(uid,{}).get("scope") == "PARENT_ONLY"
            roster[uid] = dict(group=parent,faces=[u["physical"]],first=u["at"],
                               parent=parents.get(uid,""),hold=held)
    uid = spec["parent"]
    arrival, = records[spec["event"]]["predecessors"]
    alts = subjects[uid]["face_ids"]
    require(len(alts) == 2 and all(faces[k]["status"] == "SPECIAL_ALTERNATE"
            and faces[k]["subject"] == uid for k in alts) and records[arrival]["kind"] == "arrive"
            and records[arrival]["subject"] == uid, "BM_ALTERNATES")
    roster[uid] = dict(group="alternates/"+uid,faces=alts,first=records[arrival]["at"],parent="",hold=False)
    g = groups["SCOPE"]
    assigned = {k:dict(active=u["first"] <= g["at"],assigned=u["group"],side="CW")
                for k,u in roster.items()}
    require(bindings.assigned(g,assigned,at=g["at"]) == sorted(g["refs"])
            and groups["RELATION"]["refs"] == [rel["NZ"]["subject"]],"BM_MEMBERS")
    proof = digest([proof,_AX,_BL,list(_TREE),list(_SEQ),_NOM])
    return proof,roster,targets,{spec["event"]:nominees},rel


def _reference(src, adverse):
    """Oracle uses sets held by withdrawal, independent of the engine's forward index."""
    proof,units,events,added,relations = src
    stock,failed,history,expected = defaultdict(set),set(),[],[]
    n = relations["NZ"]
    exceptional = {(n["events"][0],n["subject"]):[True,2,4],
                   (events[0]["id"],events[0]["subject"]):[False,4,4]} if adverse else {}
    for e in events:
        key,at = e["id"],e["at"]
        withdraw = e["kind"] == "withdraw"
        prior = [] if withdraw else e["predecessors"]
        candidate = {k for k,u in units.items() if u["first"] <= at and (e["subject"] in
                     (k,u["parent"],u["group"]) or k in added.get(key,[]))
                     and not set(e["exclusions"]) & {k,u["parent"]}}
        hold = {k for k in candidate if units[k]["hold"]}
        live = candidate - hold - failed
        arguments,back,crossed,bad = {},{},set(),set()
        if withdraw:
            live.difference_update(*stock.values())
            arguments = {u:exceptional.get((key,u),[True,3,4]) for u in live}
            bad = {u for u in live if (key,u) in exceptional}
            failed.update(bad)
            crossed = live-bad
            stock[key] = crossed.copy()
        else:
            for k in prior:
                subset = stock[k] & live
                require(not back.keys() & subset,"BM_DUPLICATE")
                stock[k] -= subset
                back.update(dict.fromkeys(subset,k))
        history.append(dict(id=key,at=at,kind=e["kind"],target=e["subject"],exclude=e["exclusions"],
                            prior=prior,add=added.get(key,[]),checks=arguments))
        expected.append(dict(id=key,departed=sorted(crossed),held=sorted(hold),lost=sorted(bad),returned=back))
    require(len(failed) == len(exceptional),"BM_ADVERSE")
    return dict(proof=proof,units=units,events=history),expected,{u:k for k,us in stock.items() for u in us}


def _exercise(src,adverse):
    v,expected,remaining = _reference(src,adverse)
    start = service.opening(v,expected=digest(v))
    game = engine.Engine(service.name,start,0)
    for i,e in enumerate(expected):
        game.submit("step"+str(i),i,"CW","process",[e["id"]])
    cp,s = game.checkpoint(),game.state
    check = engine.restore(cp,expected=digest(cp))
    require(game.record() == check.record() and game.record()["cursor"] == 0
            and s["log"] == expected and s["away"] == remaining and s["phase"] == "REVIEWED"
            and not game.disposition().strict,"BM_REPLAY")
    log = {r["id"]:r for r in expected}
    h,n = (src[-1][k] for k in ("HQ","NZ"))
    uid = n["subject"]
    a,b,c,d,e = n["events"]
    require(remaining.get(h["subject"]) == h["events"][1]
            and h["subject"] not in log[h["events"][2]]["departed"]
            and uid not in log[b]["departed"] and
            (uid in log[a]["lost"] and uid in s["lost"] and
             all(uid not in log[k]["returned"] and uid not in log[k]["departed"] for k in (c,d,e))
             if adverse else log[c]["returned"][uid] == a and log[e]["returned"][uid] == d),
            "BM_REGRESSION")
    counts = {k:sum(len(r[k]) for r in expected) for k in ("departed","returned","lost","held")}
    counts["linked"] = sum(bool(r["returned"]) for r in expected)
    counts["outstanding"] = len(remaining)
    require(counts["departed"] == counts["returned"]+counts["outstanding"],"BM_BALANCE")
    return counts,[cp,expected,remaining]


def run():
    src = _source()
    ok,a = _exercise(src,False)
    loss,b = _exercise(src,True)
    records = [a,b]
    return dict(anchor=digest(records),units=len(src[1]), events=len(src[2]),trials=2,
                regular=ok,adverse=loss,activated=0),records
