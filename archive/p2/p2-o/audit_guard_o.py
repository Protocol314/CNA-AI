"""Secondary checks for guard orders, escaped lots and external event receipts."""
import re
import check_escape_o as escape
import check_guard_o as guard
from custody import check,digest
from fixtures_i import LAYOUT
from source_o import PROFILE
from window_k import _same


def _initial(p,name):
    r = next(x for x in p.parent["transfers"] if x["id"]==name)
    check(digest({k:v for k,v in r.items() if k!="hash"})==r["hash"]
          and r["status"]=="GUARD_PENDING","POST_SOURCE")
    if len(r["commands"])==2:
        roster = r["transfer"]["units"]
    else:
        first = next(e for e in p.parent["episodes"] if e["id"]==r["source"]["name"])
        check(r["source"]["parent"]==first["hash"],"POST_PARENT")
        roster = first["rounds"][0]["combats"][0]["units"]
    return r["hash"],guard.initial(roster,r["placement"])


def _escort(p,r):
    marker,s = _initial(p,r["name"])
    header = dict(name=r["name"],source=marker,id=r["id"],profile=PROFILE)
    check(re.fullmatch(r"[a-zA-Z0-9_-]{1,40}",r["id"]) and type(r["commands"]) is list,
          "POST_ID")
    tip,used = digest(header),set()
    sites = sorted({u["at"] for u in s["units"].values() if u["side"]!=s["captor"]})
    lots = []
    for i,e in enumerate(r["commands"]):
        check(re.fullmatch(r"[a-zA-Z0-9_-]{1,40}",e["id"]) and e["id"] not in used,"POST_ORDER")
        used.add(e["id"])
        s = guard.step(s,e["actor"],e["action"],e["args"],p.dp.movement)
        lots = [escape.start([list(h) for h in LAYOUT],int(p.dp.movement["terrain"]["clear"][0]),
                             sites,q["at"],q["count"]) for q in s["escapes"]]
        expected = dict(id=e["id"],version=i,actor=s["captor"],action=e["action"],args=e["args"],
                        prev=tip,state=digest([s,lots]))
        tip = digest(expected)
        check(_same(e,expected|dict(hash=tip)),"POST_EVENT")
    check(s["phase"] in ("SECURE","EMPTY"),"POST_PENDING")
    totals = dict.fromkeys(("active","training","waiting","lost","recaptured"),0)
    for lot in lots:
        for k in totals:
            totals[k] += lot[k]
    check(sum(totals.values())+s["held"]==s["initial"],"POST_POW")
    totals.update(held=s["held"],guards=sum(s["guards"].values()))
    expected = header|dict(commands=r["commands"],state=s,lots=lots,totals=totals)
    check(_same(r,expected|dict(hash=digest(expected))),"POST_RECEIPT")
    return r["hash"]


def verify(p,r):
    try:
        return _escort(p,r)
    except (IndexError,KeyError,AttributeError,TypeError,StopIteration,ArithmeticError) as exc:
        raise ValueError("POST_SCHEMA") from exc


def fate(row,escorts):
    from events_o import LINKED,REMOTE
    ident = row["id"]
    if ident in LINKED:
        name,ix,events = LINKED[ident]
        source = next(r for r in escorts if r["id"]==name)
        state = source["lots"][ix]
        origin = dict(escort=source["hash"],index=ix)
    else:
        check(ident in REMOTE,"ESCAPE_ID")
        n,events = REMOTE[ident]
        state = escape.start([[f"q{i}",i,0] for i in range(8)],2,["q7"],"q0",n)
        origin = dict(fixture="CLEAR_8",count=n)
    data = dict(id=ident,source=origin,initial=state)
    tip = digest(data)
    trace = []
    for i,(kind,args) in enumerate(events):
        state = escape.event(state,kind,args)
        entry = dict(prev=tip,version=i,kind=kind,args=args,state=state)
        tip = digest(entry)
        trace.append(entry|dict(hash=tip))
    expected = data|dict(events=trace,closing=state)
    check(_same(row,expected|dict(hash=digest(expected))),"ESCAPE_HISTORY")
    return row["hash"]
