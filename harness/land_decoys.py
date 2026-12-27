"""DB. Reconcile two new readings with AN and BX and audit paired reports."""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_catalog import LOCAL,_raw,index
from land_garrison import chart_sources
from land_mixed import _read
from land_sortie import readings
from land import decoys as m,engine
from land.kernel import canonical,digest,require
from tests_land.test_decoys import cmd,scout,fixture,fight,absorb,unarmored,setup
from tests_land.test_assault_balance import run as fight_orders


_A = "0db96e8aad715a5628e2a36d091e1644250ca691eeefc1bac0d9e04ffc0b3cdf"
_B = "9e2cacb0893058df34c353ee8991066fd8e8927a859f6b5333cce49a17bc9284"
_LINKS = "19e3e4fc529a4427380864a4a2106e11f4c7c07cfe370e4d773e8d3776d89bb9"


def inputs():
    a,b = [_read("p2-db/"+k,p) for k,p in (("first",_A),("second",_B))]
    require(a["reader"]=="first" and b["reader"]=="second"
            and canonical(a["values"])==canonical(b["values"]),"DB_READING")
    x,y = a["values"],b["values"]
    limits,tables,last = readings()
    require(all(x[k]==v for k,v in (limits|last).items() if k!="recon")
            and x["recon"]==list(map(list,zip(*last["recon"],strict=True)))
            and all(x[k] for k in ("battalion","duplicate","freedom","close","unarmored",
                                    "depleted","can_exclude"))
            and not any(x[k] for k in ("base","italian","effective","solo","convert"))
            and x["per_hex"]==1 and x["fallback"]==["truck","aa","engineer","hq"]
            and x["banned"]==["hq","aa"] and set(x["relaxed"])==set(m._TYPES),"DB_PRIOR")
    links = {q["id"]:q for q in map(json.loads,
             _raw(LOCAL/"p2-a/review-001/links-001.jsonl",_LINKS).splitlines())}
    ledger,review = index("register",13),index("dispositions",13)
    for k,sec in zip(("ADD-03","ADD-04","ADD-05","ADD-12","SEP-036-1"),
                     ("3.6","3.61","3.62","16.51","16.11"),strict=True):
        src = "land-rules:45" if k.startswith("ADD") else "errata-1979-09:2"
        status = "SPLIT" if k in ("ADD-05","ADD-12") else "SUPPORTED"
        require(links[k]["index_case"]==sec and links[k]["source"]==src
                and links[k]["status"]==ledger[k]["status"]==status
                and not links[k]["applied_private"] and not ledger[k]["applied"]
                and ledger[k]["strict"]=="UNRESOLVED" and review[k]["population"]=="UNAPPROVED",
                "DB_REGISTRY")
    certificate = dict(proof=digest([chart_sources(),_A,_B,_LINKS]),limit=x["limit"],
                       price=x["cost"],stock=x["cost"])
    return certificate,limits,tables,y


def _draws(seed,faces):
    dice,raw = [],[]
    while len(dice)<3:
        i = len(raw)
        n = sha256(f"land/v1/{seed}/{i}".encode()).digest()[0]
        accepted = n<256//faces*faces
        raw.append(dict(index=i,raw=n,faces=faces,accepted=accepted))
        if accepted:
            dice.append(n%faces)
    return dice,raw


def _seeds(faces):
    pairs = {}
    for seed in range(10000):
        dice,raw = _draws(seed,faces)
        pairs.setdefault(tuple(dice[:2]),(seed,dice,raw))
        if len(pairs)==faces**2:
            return [pairs[k] for k in sorted(pairs)]
    raise ValueError("DB_SEED_COVERAGE")


def _start(v,seed):
    return engine.Engine(m.name,m.opening(v,expected=digest(v)),seed)


def _plan(src,policy,tables,recce,real):
    p = fixture()
    u = p["units"]
    p["rules"].update(policy)
    p["tables"] = tables
    kind = "recon" if recce else "motor"
    u["scout"].update(kind=kind,motor=True,steps=4)
    p["cells"]["c"]=p["cells"]["a"].copy()
    p["edges"].append(["b","c",["recon","motor","light"]])
    u["extra"]=u["scout"]|dict(at="c",designation="Gold")
    for tag in ("Birch","Cedar"):
        u[tag]=u["hidden"]|dict(designation=tag)
    if real:
        u["real"]=u["hidden"]|dict(motor=True,kind="armor",designation="Cobalt")
    return scout(p,**src)


def _path(plan,real,n,seed,r):
    h = _start(plan,seed)
    views = []
    def act(who,op,*args):
        views.append([h.observe("AX"),h.candidates("AX")])
        cmd(h,who,op,*args)

    if real:
        act("CW","PASS")
    else:
        act("CW","BUILD","hidden","Cobalt",3)
    lead = min(r["source_limit"],n)
    assignment = {"scout":lead}
    if lead<n:
        assignment["extra"]=n-lead
    act("AX","PATROL","b",assignment)
    for _ in range(16):
        phase = h.state["phase"]
        if phase in ("DONE","BLOCKED"):
            break
        if phase=="REPORT":
            menu = h.candidates("CW")
            mark = "real" if real else "screen"
            choices = [a for op,a in menu if op=="REPORT" and a[1]==3]
            row = next((x for x in choices if x[0]==mark),choices[0])
            act("CW","REPORT",*row)
        elif phase=="PATROL_LOSS":
            act("AX","LOSE",h.candidates("AX")[0][1][0])
        elif phase=="OBJECTIVE":
            act("CW","LOSE","hidden")
        elif phase=="L":
            act("AX","END")
        else:
            raise ValueError("DB_UNEXPECTED")
    else:
        raise ValueError("DB_STALL")
    views.append([h.observe("AX"),h.candidates("AX")])
    cp,s = h.checkpoint(),h.state
    if phase=="DONE":
        out = m.release(cp,expected=digest(cp))
        require(not out["strict"] and "screen" not in out["units"] and
                out["stock"]==(r["cost"] if real else 0),"DB_OUTPUT")
    else:
        require(engine.restore(cp,expected=digest(cp)).state==s,"DB_HELD")
    for at,count in (("a",lead),("c",n-lead)):
        for k in ("ammo","fuel"):
            before = plan["body"]["cells"][at][k]
            require(before-count*r[k]==s["body"]["cells"][at][k],"DB_STORE")
    return cp,s["body"],views


def _compare(c,b,dice,raw,n,recce,r):
    a,f,g = dice
    lost = r["survival"][a+1-int(recce)*r["recon_adjust"]]
    alive = n-sum(lost)
    drawn = [x for e in c["record"]["events"] for x in e["draws"]]
    accepted = 1 if alive<0 else 2+int(alive>0)
    count = [i+1 for i,x in enumerate(raw) if x["accepted"]][accepted-1]
    require(canonical(drawn)==canonical(raw[:count]),"DB_DICE")
    if alive<0:
        require(b["phase"]=="BLOCKED" and b["reason"]=="UNRESOLVED_AN_OVERLOSS","DB_OVERLOSS")
        return "UNRESOLVED"
    require(b["phase"]=="DONE","DB_COMPLETE")
    received = r["recon"][f][alive-1] if alive else 0
    notes = b["reports"]
    require(len(notes)==(4 if received<0 else received)
            and (not notes or notes[0]==dict(designation="Cobalt",at="b",kind="armor",motor=True,
                                              estimate=3)),"DB_COUNT")
    objective = r["objective"][g if alive else f]
    captured = Counter(p["captor"] for p in b["prisoners"])
    require(captured["CW"]==lost[1] and captured["AX"]==(objective[1] if alive else 0)
            and sum(b["units"][k]["steps"] for k in ("scout","extra"))==8-sum(lost)
            and b["units"]["hidden"]["steps"]==3-sum(objective),"DB_CASUALTIES")
    return "REPORT" if received else "NO_REPORT"


def _eligibility(proof,policy,tables,r):
    marks = Counter()
    for branch,kind,side in product(("COMMON","BODY","ERRATA"),r["relaxed"],("AX","CW")):
        if (side=="AX" and kind=="STUART") or (side=="CW" and kind=="L6"):
            continue
        v = _plan(proof,policy,tables,False,False)
        b = v["body"]
        del b["units"]["extra"]
        b["units"]["scout"].update(kind="line",side=side)
        target = "AX" if side=="CW" else "CW"
        for k in ("hidden","Cedar","Birch"):
            b["units"][k]["side"]=target
        b.update(first=side,active=side)
        v.update(edition=branch,extras={"scout":kind},crew={"hidden":"CW" if target=="CW" else "DE"})
        h = _start(v,11)
        cmd(h,target,"PASS")
        success = any(op=="PATROL" for op,args in h.candidates(side))
        require(success==(branch=="ERRATA"),"DB_EXTRA")
        marks[branch]+=int(success)
    return dict(marks)


def _battles(proof):
    records,outcomes = [],Counter()
    for mode in ("ACTUAL","RAW","AGREED"):
        for v in (unarmored(),unarmored(reply=4),setup(0),setup(3)):
            for seed in (2,5):
                game = _start(fight(v,mode,**proof),seed)
                cmd(game,"CW","BUILD","CWi","Cobalt",3)
                fight_orders(game)
                if game.state["phase"]=="RETURN_LOSS":
                    require(game.state["body"]["transfer"]==0 and not game.state["body"]["raw_bonus"],
                            "DB_DECOY_BONUS")
                    absorb(game)
                cp = game.checkpoint()
                packet = m.release(cp,expected=digest(cp))
                require(packet["removed"] and not packet["markers"] and not packet["stock"]
                        and not packet["strict"],"DB_CONTACT_LOSS")
                outcomes[packet["removed"]]+=1
                records.append(cp)
    return records,dict(outcomes)


def run():
    proof,policy,tables,r = inputs()
    checks = _eligibility(proof,policy,tables,r)
    samples,events = _battles(proof)
    faces = tables["faces"]
    seeds = _seeds(faces)
    counts,records = Counter(),[]
    for recce,n in product((True,False),range(1,r["target_limit"]+1)):
        plans = [_plan(proof,policy,tables,recce,real) for real in (False,True)]
        for seed,dice,raw in seeds:
            pair = [_path(p,real,n,seed,r) for real,p in enumerate(plans)]
            require(canonical(pair[0][2])==canonical(pair[1][2]),"DB_VISIBILITY")
            results = [_compare(c,b,dice,raw,n,recce,r) for c,b,_ in pair]
            require(results[0]==results[1],"DB_OUTCOME")
            counts[results[0]]+=1
            records.append([digest(pair[0][2]),pair[0][0],pair[1][0]])
    history = [checks]+records+samples
    runs = [c for row in records for c in row[1:]]+samples
    return dict(pairs=len(records),outcomes=dict(counts),contact=events,supplement=checks,
                draws=sum(c["record"]["cursor"] for c in runs),
                commands=sum(len(c["record"]["events"]) for c in runs),strict_grants=0,
                anchor=digest(history)),history
