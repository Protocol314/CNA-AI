"""FG. Replay the FA through FF decisions at their original, uninterrupted byte positions."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_front_approach import inputs as visits
from land_front_commitment import terms,_FA
from land_front_outcome import sources,stream,_FB
from land_front_losses import _FC
from land_front_guards import _FD,terms as guards
from land_front_sequence import _FE
from land_loadout import _DO
from land_siting import archive
from land import engine,front_operation as m
from land.kernel import digest,canonical,require


_FF="6e409697e851b303ad8dda6b48cb1b3a03b02c4b0ca0f9c309b378e604875710"


def inputs():
    rates,reading=terms()
    book,_=sources()
    rules=guards()
    systems=archive("DO",_DO)[0]["index"]
    for tags,a,prices in visits():
        base=dict(approach=a,reading=reading,threshold=rates["threshold"],fuel="ASSUMED",
                  systems=systems)
        yield tags,dict(base=base,book=book,escort=rules),prices


def _guard(handoff):
    if handoff is None:
        return None
    h=deepcopy(handoff)
    uid=h["guard"].pop("id")
    require(uid==h["prisoners"].pop("custodian") and uid.startswith("guard/"),"FG_HOST")
    return h


def _paths(archive_iter,assignment):
    a,b,c,d=archive_iter
    serial,key,firsts=next(a)
    ready=assignment["status"]=="BASIC"
    require(key==assignment["seal"] and len(firsts)==(len(assignment["parts"]) if ready else 0),
            "FG_BATCH")
    if not ready:
        yield serial,[],[],None
    for first,r in firsts:
        k,loss,post=next(b)
        code,guard,record,_=next(c)
        require(first["seed"]==serial and first["start"]["plan"]["receipt"]==assignment
                and k==r["seal"] and code==post["seal"] and record["prior"]==code
                and first==loss["start"]["parent"] and loss["seed"]==guard["seed"]==serial,
                "FG_FIRST")
        older=[first,loss,guard]
        seen=[(r["report"],post["settlement"],record["handoff"])]
        ledger=None
        if r["report"]["pending"]:
            ref,second,tx=next(d)
            require(ref==key and second["start"]["loss"]==loss and second["start"]["post"]==guard
                    and second["seed"]==serial and tx["phase"]=="COMPLETE","FG_SECOND")
            older.append(second)
            ledger=tx["ledger"]
            at=tx["settlement"]["at"]
            seen.append((tx["report"],tx["settlement"],ledger["sites"][at]["guard"]))
        yield serial,older,seen,ledger


def _verify(out,walk,assignment,seen,prior,c):
    require(out["activated"] is False and out["strict"]=="UNRESOLVED" and not out["reason"]
            and out["supply"]==out["fuel"]=="ASSUMED" and not out["remaining"]
            and out["walk"]=={k:walk[k] for k in ("at","way","spent","cohesion","duties")}
            |dict(status="DUTY"),"FG_WALK")
    require(out["parts"]=={k:assignment[k] for k in ("status","parts","report")}|dict(defend=True)
            and len(out["combats"])==len(seen),"FG_PARTS")
    ledger=out["ledger"]
    if not seen:
        require(out["phase"]=="SHORTFALL" and ledger is None,"FG_STOP")
        c["shortfall"]+=1
        return
    require(out["phase"]=="COMPLETE" and ledger["sites"].keys()==set(walk["duties"]),
            "FG_FINISH")
    a=ledger["attack"]
    if prior:
        require(prior["attack"]==a,"FG_PRIOR")
    captives=losses=0
    ids=set()
    for row,(report,settlement,post) in zip(out["combats"],seen,strict=True):
        require(row["report"]==report and row["settlement"]==settlement and
                _guard(row["handoff"])==_guard(post),"FG_FIGHT")
        at=report["at"]
        site=ledger["sites"][at]
        party=settlement["attack"]
        defense=settlement["defense"]
        require(site["guard"]==row["handoff"] and site["defense"]==defense
                and site["assigned"]==party["assigned"] and site["remaining"]==
                party["assigned"]-party["loss"] and site["engaged"]==settlement["engaged"]
                and site["contact"]==settlement["contact"],"FG_FIELD")
        left={k:x["after"] for k,x in defense["units"].items()}
        if post:
            uid=site["guard"]["guard"]["id"]
            require(uid not in ids and uid!=post["guard"]["id"],"FG_NEW")
            ids.add(uid)
            left[post["donor"]["unit"]]-=1
        require(left==site["field"] and sum(left.values())+int(bool(post))==defense["after"],
                "FG_RESERVE")
        if prior:
            require(prior["sites"][at]|dict(guard=site["guard"])==site,"FG_STEPS")
        losses+=party["loss"]
        captives+=party["captives"]
        c["combats"]+=1
    require(a["before"]-losses==a["after"] and a["held"]==assignment["report"]["held"]
            and a["captives"]==captives and a["other"]==losses-captives
            and a["spent"]==seen[0][0]["attack"]["spent"]
            and a["cohesion"]==seen[-1][1]["attack"]["cohesion"],"FG_SUM")
    c["single" if len(seen)==1 else "pair"]+=1
    c["guards"]+=len(ids)
    c["captives"]+=captives
    c["attacker_loss"]+=losses


def run():
    a,b=iter(archive("FA",_FA)),iter(archive("FB",_FB))
    prior=[iter(archive(k,pin)) for k,pin in (("FC",_FC),("FD",_FD),("FE",_FE),("FF",_FF))]
    rows=[]
    counts=Counter()
    group=set()
    seeds=set()
    for tags,v,prices in inputs():
        p=m.bind(v,expected=digest(v))
        group.add(p["walk"]["manifest"])
        for (at,way),spent in sorted(prices.items()):
            tag,contact,walk=next(a)
            ids,tip,runs=next(b)
            require(tag==tags==ids and contact["record"]["tip"]==tip and walk["proof"]==digest(contact)
                    and (walk["at"],walk["way"],walk["spent"])==(at,way,spent),"FG_ROUTE")
            for orders,assignment in runs:
                require(digest(orders)==assignment["proof"],"FG_ORDER")
                for seed,rest,seen,ledger in _paths(prior,assignment):
                    seeds.add(seed)
                    h=engine.Engine(m.name,m._start(p,seed),seed)
                    events=[e for r in [contact,orders,*rest] for e in r["record"]["events"]]
                    for i,e in enumerate(events):
                        h.submit("step"+str(i),i,e["actor"],e["action"],e["args"])
                    cp=h.checkpoint()
                    r=m._inspect(p,cp,expected=digest(cp))
                    tape=stream(cp)
                    observed=cp["record"]["events"]
                    require(len(observed)==len(events) and all(not e["draws"] for e in observed[:9])
                            and len(tape)==sum(8+int(bool(post)) for _,_,post in seen)
                            and [e["draws"] for e in observed]==[e["draws"] for e in events],
                            "FG_DRAWS")
                    _verify(r,walk,assignment,seen,ledger,counts)
                    counts["commands"]+=h.version
                    counts["accepted"]+=len(tape)
                    counts["bytes"]+=cp["record"]["cursor"]
                    rows.append([tags,cp,r])
    require(all(next(x,None) is None for x in [a,b,*prior]) and len(rows)==328 and len(group)==8
            and seeds==set(range(1,217)) and counts["pair"]==224 and counts["single"]==96 and
            counts["shortfall"]==8 and counts["combats"]==544,"FG_POPULATION")
    return dict(anchor=digest(rows),paths=len(rows),openings=len(group),orders=len(seeds),
                counts=dict(counts),activated=0,strict_grants=0),rows
