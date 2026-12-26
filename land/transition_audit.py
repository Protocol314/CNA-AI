"""BY. Replay a linked OS, then independently check five specific effects.

This is an audit of receipts and accounting. Re-submission deliberately uses
the original writer. The separate effect checks do not re-implement a battle.
"""
from collections import Counter
from fractions import Fraction
from hashlib import sha256

from . import disengage, engine, exchange, fallback, rearguard, sortie
from .kernel import SIDES, canonical, digest, integer, require

DOMAINS = {d.name[:2]:d.name for d in (fallback,disengage,rearguard,exchange,sortie)}
TRIPLES = {
    "RETREAT":("III.G.3.c","III.G.3.d"),
    "ACTIVE":("III.G.3.e","III.G.3.f"),
    "OTHER":("III.G.3.e","III.G.3.f"),
    "BOTH":("III.G.3.e","III.G.3.f"),
    "PATROL":("III.L","HANDOFF"),
}


def retire(start,end,k,path):
    log = end["retirements"]
    require(len(log) == len(start["retirements"])+1 and log[:-1] == start["retirements"],
            "BY_RETIREMENT")
    row = log[-1]
    first,last = start["positions"][k],end["positions"][k]
    price = [Fraction(v) for v in row["cp"]]
    a,b = start["turn"],end["turn"]
    require(path and row["unit"] == k and row["path"] == path and row["origin"] == first["at"]
            and a["active"] == row["active"] != first["side"] and row["cycle"] == a["cycle"]
            and path[-1] == last["at"] != first["at"] and len(path) == len(price)
            and all(n > 0 for n in price) and k in end["retiring"]["moved"]
            and Fraction(a["units"][k]["spent"])+sum(price) == Fraction(b["units"][k]["spent"]),
            "BY_RETREAT")
    return len(path)


def volley(start,end,choice):
    active = start["turn"]["active"]
    b = start["allocation"]
    require(b and b["phase"] == "ABSORB" and len(end["exchanges"]) == len(start["exchanges"])+1,
            "BY_ALLOCATION")
    row = end["exchanges"][-1]
    require(row["active"] == active and row["assignments"] == b["assignments"]
            and row["damage"] == b["damage"] and row["fire"] == choice,"BY_EXCHANGE")
    shooters = set()
    total = 0
    for k,u in b["units"].items():
        n = row["assignments"].get(k,[0])[0]
        stock = start["stats"][k]["ready"]
        if n:
            shooters.add(u["side"])
            total += n
            require(type(stock) is list and len(stock) == 4 and integer(stock[2],1),"BY_SUPPLY")
            stock = stock.copy()
            stock[2] -= 1
        require(canonical(stock) == canonical(end["stats"][k]["ready"])
                and start["stats"][k]["toe"]-end["stats"][k]["toe"] ==
                end["losses"][k]-start["losses"][k] == row["losses"][k],"BY_AMMO")
    label = ("BOTH" if shooters == set(SIDES) else "ACTIVE" if active in shooters else
             "OTHER" if shooters else "NONE")
    require(label == choice and set(end["participated"]) == set(start["participated"]) | shooters,
            "BY_FIRERS")
    return total


def dispatch(start,end,site,party):
    a,b = start["patrolling"],end["patrolling"]
    active = start["turn"]["active"]
    require(a and b and a["phase"] == "L" and a["active"] == active == b["active"]
            and active not in start["participated"] and party and all(
                start["positions"][k]["side"] == active and integer(n,1) for k,n in party.items())
            and any(u["side"] != active and u["at"] == site for u in start["positions"].values()),
            "BY_PROVENANCE")
    origins = Counter()
    for k,n in party.items():
        origins[start["positions"][k]["at"]] += n
    require(a["available"] == b["available"] and Counter(a["detached"])+Counter(party) == b["detached"]
            and all(n <= a["available"].get(k,0) for k,n in b["detached"].items()) and
            Counter(a["dispatched"])+origins == b["dispatched"] and
            Counter(a["visited"])+Counter({site:sum(party.values())}) == b["visited"],"BY_POINTS")
    rates = start["scouts"]["rules"]
    require(end["stores"] == {k:[ammo-origins[k]*rates["ammo"],fuel-origins[k]*rates["fuel"]]
            for k,(ammo,fuel) in start["stores"].items()},"BY_PAID")
    return sum(party.values())


def _random(seed,events):
    index = accepted = 0
    for e in events:
        require(type(e) is dict and e.keys() == {"actor","id","version","action","args","before",
                "after","draws"} and type(e["draws"]) is list,"BY_EVENT")
        last = True
        for r in e["draws"]:
            require(type(r) is dict and "faces" in r,"BY_DRAW")
            faces = r["faces"]
            require(integer(faces,2) and faces <= 256,"BY_FACES")
            v = sha256(f"land/v1/{seed}/{index}".encode("ascii")).digest()[0]
            last = v//faces < 256//faces
            require(canonical(r) == canonical(dict(faces=faces,index=index,raw=v,accepted=last)),
                    "BY_DICE")
            index += 1
            accepted += int(last)
        require(last,"BY_UNFINISHED_DRAW")
    return index,accepted


def _witness(a,b,op,args,actor,unspent):
    active = a["turn"]["active"]
    if op == "RETIRE" and b["status"] != "BLOCKED":
        require(actor != active,"BY_RETIRING_SIDE")
        unspent["RETREAT"] += retire(a,b,*args)
    if op == "PATROL":
        require(actor == active,"BY_PATROLLING_SIDE")
        unspent["PATROL"] += dispatch(a,b,*args)
    via = b["via"]
    result = []
    for n,choice in enumerate(via):
        if choice not in TRIPLES:
            continue
        source,target = TRIPLES[choice]
        require(source == a["node"] and n == 0 and active in SIDES,"BY_SOURCE")
        if choice == "RETREAT":
            quantity = unspent.pop(choice,0)
            require(op == "STAY" and actor != active and a["retiring"]["moved"],"BY_MOVED")
        elif choice == "PATROL":
            quantity = unspent.pop(choice,0)
            require(op == "CLOSE_PATROL" and a["patrolling"]["phase"] == "L" and actor == active
                    and b["patrolling"] is None and b["node"] == target and
                    b["patrol_log"][-1]["active"] == active and
                    sum(b["patrol_log"][-1]["visited"].values()) == quantity,"BY_DEPLOYED")
        else:
            require(op == "ABSORB","BY_SETTLED")
            quantity = volley(a,b,choice)
        require(integer(quantity,1),"BY_MISSING_EFFECT")
        result.append(dict(node=source,choice=choice,target=target,active=active,
                           cycle=a["turn"]["cycle"],quantity=quantity))
    if op == "ABSORB" and via == ["NONE"]:
        require(volley(a,b,"NONE") == 0,"BY_WITHHELD")
    if op in ("STAY","CLOSE_PATROL","HANDOFF") and b["status"] == "RUNNING":
        require(not unspent,"BY_UNUSED")
    return result


def check(bundle,*,expected):
    try:
        return _check(bundle,expected)
    except (KeyError,TypeError,AttributeError,IndexError) as exc:
        raise ValueError("BY_SCHEMA") from exc


def _check(bundle,expected):
    require(digest(bundle) == expected and type(bundle) is dict and
            bundle.keys() == {"domain","start","seed","profile","record"} and
            bundle["domain"] in DOMAINS.values() and bundle["profile"] == "DEV-LAND","BY_PACKET")
    seed,data = bundle["seed"],bundle["record"]
    require(type(data) is dict and type(data.get("events")) is list and
            data.keys() == {"root","cursor","tip","state","events"},"BY_RECORD")
    h = engine.Engine(bundle["domain"],bundle["start"],seed,profile=bundle["profile"])
    a = h.state
    path,bounds,witnesses = a["via"].copy(),[],[]
    cursor,accepted = _random(seed,data["events"])
    unspent = Counter()
    for i,e in enumerate(data["events"]):
        op,args,actor = e["action"],e["args"],e["actor"]
        h.submit(e["id"],e["version"],actor,op,args)
        b = h.state
        require(e["after"] == digest(b) and e["version"] == i,"BY_POST")
        for row in _witness(a,b,op,args,actor,unspent):
            witnesses.append(row | dict(index=len(path),event=i))
        path.extend(b["via"])
        bounds.append([b["node"],len(path)])
        a = b
    require(cursor == data["cursor"] and canonical(data) == canonical(h.record())
            and not h.disposition().strict,"BY_PROOF")
    if a["status"] == "OS_COMPLETE":
        require(not unspent and a["node"] in ("IV","V","VI"),"BY_HANDOFF")
    orders = digest([data["root"],[[e["actor"],e["action"],e["args"]] for e in data["events"]]])
    return dict(receipt=expected,orders=orders,commands=len(bounds),draws=cursor,accepted=accepted,
                bounds=bounds,path=path,witnesses=witnesses,status=a["status"],reason=a["reason"])
