"""BF. Independent state-by-state replay for the sealed BC, BD and BE trials.

Accepted scope: isolated infantry movement, one declared BC duel, two-sided
handoffs, weather, short inventory holds and the closed campaign ledger.
Other orders and unresolved outcomes require their own independent verifier.
The input must have an external commitment. No operational engine imports.
"""
from copy import deepcopy
from fractions import Fraction

from .replay_audit import _digest, audit
from .replay_duel import resolve
from .replay_opening import DOMAINS, SIDES, build, capacity, need, short_holder, terminal, turn
from .replay_outcome import probe


def _dice(event, faces):
    batch = event["draws"]
    need(all(row["faces"] == faces for row in batch),"FACES")
    return [row["raw"] % faces + 1 for row in batch if row["accepted"]]


def _initiative(s, event):
    t = s["turn"]
    values = _dice(event,6)
    need(2 <= len(values) <= 256 and len(values)%2 == 0 and not t["winner"],"INITIATIVE")
    scores = [[a+t["ratings"]["AX"],b+t["ratings"]["CW"]]
              for a,b in zip(values[::2],values[1::2],strict=True)]
    x,y = scores[-1]
    need(all(a == b for a,b in scores[:-1]) and x != y,"TIE")
    side = "AX" if x > y else "CW"
    t.update(winner=side,scores=scores,phase="FIRST")
    s.update(node="III.A",via=["TIE"]*(len(scores)-1)+[side,"NEXT","ACK","ACK","NEXT"])


def _weather(s,event):
    data = s["config"]["spec"]["weather"]
    r,gt = data["rules"],s["date"][0]
    dice = _dice(event,r["faces"])
    need(len(dice) in (2,3),"CLIMATE")
    def seasons(table):
        return [k for k,spans in table.items() for i,j in spans if i <= gt <= j]
    dev = data.get("dev_rows",{}).get(str(gt))
    a,b = seasons(r["seasons"]),seasons(data["calendar"])
    if dev is None:
        need(a == b and len(a) == 1,"SEASON")
    else:
        need(dev in a+b,"CHOICE")
    season = dev or a[0]
    kind, = [k for k,(low,high) in r["weather"][season].items()
             if divmod(low,10) <= tuple(dice[:2]) <= divmod(high,10)]
    local = kind in ("rain","sand")
    need(len(dice) == 2+int(local) and kind in ("rain","sand","normal","hot"),"WEATHER_ROLL")
    area = r["zones"][dice[2]-1] if local else "ABCDE"
    s["conditions"] = dict(date=list(s["date"]),weather=kind,season=season,area=area,
                           mode="DEV_ROW" if dev else "AGREED")
    for k,store in s["sites"].items():
        need(store["kind"] in ("land","delta","coast"),"SURFACE")
        skip = local and store["section"] not in area or kind == "sand" and store["kind"] == "delta"
        effect = s["weather"][k] = "normal" if skip else kind
        if effect == "hot":
            for key in ("fuel","water"):
                n = Fraction(store.get(key,0))
                store[key] = str(n-n*r["loss"]/100)
        if effect == "rain":
            store["well"] = store["capacity"]
    s.update(node="III.F",via="ACK ONE ACK TWO NEXT NEXT ACK THREE NEXT NEXT ACK ADVANCE NEXT NEXT ACK ACK".split())


def _post(u, cost, penalty=0, *, move=False):
    amount = Fraction(u["spent"])+cost
    extra = max(0,amount-u["cpa"])
    need(not (move and extra) and extra.denominator == 1 and cost > 0,"COST")
    u.update(spent=str(amount),cohesion=u["cohesion"]-int(extra)-penalty)


def _march(s,actor,uid,route):
    need(type(uid) is str and type(route) is list and all(type(leg) is list and
         len(leg) == 2 and all(type(k) is str for k in leg) for leg in route),"ROUTE")
    pos = s["positions"]
    p = pos[uid]
    t = s["turn"]
    u = t["units"][uid]
    board = s["config"]["setup"]["config"]["board"]
    spec = s["config"]["spec"]
    rates = spec["terrain"]
    need(p["side"] == actor and uid not in s["moved"] and not s["pairs"] and
         t["rules"]["collapse"] < u["cohesion"] and 1 <= len(route) <= spec["reach"],"MOVEMENT")
    crossed = {p["at"]}
    enemies = {q["at"] for q in pos.values() if q["side"] != actor}
    cost = Fraction()
    for i,(dest,way) in enumerate(route):
        cell = board["cells"][dest]
        need(dest not in crossed and way == "" and [p["at"],dest,"",""] in board["edges"]
             and [dest,p["at"],"",""] in board["edges"] and cell["land"] == "clear"
             and board["cells"][p["at"]]["sheet"] == cell["sheet"] and
             (actor != "CW" or not cell["west"]),"EDGE")
        need(dest not in enemies and not any(x in (p["at"],dest) and y in enemies
             for x,y,_,_ in board["edges"]),"CONTACT")
        crossed.add(dest)
        cp = Fraction(rates["terrain"]["clear"][0])
        cost += cp * (rates["sand_factor"] if s["weather"][dest] == "sand" else 1)
        p.update(at=dest,on_route=False)
        if i+1 < len(route):
            # Multi-step occupancy of a victory objective is not certified.
            outcome = spec["outcome"]
            if outcome is not None:
                need(not s["held"],"INTERMEDIATE_HOLD")
                probe(s)
                need(s["terminal"] is None,"EARLY_STOP")
    _post(u,cost,move=True)
    capacity(board,pos)
    s["moved"].append(uid)
    probe(s)


def _finish(s,actor,args):
    board = s["config"]["setup"]["config"]["board"]
    rates = s["config"]["spec"]["terrain"]
    pos = s["positions"]
    nearby = [(a,d) for a,p in pos.items() for d,q in pos.items()
              if p["side"] == actor and q["side"] != actor
              and any(edge[:2] == [p["at"],q["at"]] for edge in board["edges"])]
    # The BC duel is a declaration outside forced combat. No other contact is replayable.
    if nearby:
        need(len(pos) == 2 and len(nearby) == 1 and rates["zoc_stack"] >= 1,"ZOC")
    s["via"] = "DONE ACK NEXT ACK ACK NEXT PASS ACK NONE".split()
    if args:
        need("completed" not in s and tuple(args) in nearby and s["battle"] is None,"DUEL")
        a,d = args
        need([pos[a]["at"],pos[d]["at"],"",""] in board["edges"] and
             all(board["cells"][pos[k]["at"]]["land"] == "clear" and
                 s["turn"]["units"][k]["cohesion"] > rates["collapse"] for k in (a,d)),"GROUND")
        s.update(node="III.G.3.f",pending=args)
    else:
        s["via"].extend(["NONE","ACK"])
        s["node"] = "REPEAT"


def _duel(s,e):
    a,d = e["args"]
    chart = s["config"]["spec"]["combat"]["tables"]["close"]
    result = resolve(s,a,d,_dice(e,len(chart["prisoners"])))
    report = s["battle"] = result["report"]
    if result["reason"]:
        s.update(status="BLOCKED",reason=result["reason"])
        return
    t = s["turn"]
    for k in (a,d):
        _post(t["units"][k],result["charges"][k],report["penalty"][k])
        need(t["units"][k]["cohesion"] > t["rules"]["collapse"],"COLLAPSE")
        loss = result["losses"][k]
        s["losses"][k] += loss
        s["stats"][k]["toe"] -= loss
        s["stats"][k]["ready"][2] -= 1
    if result["engaged"]:
        s["pairs"] = [[a,d]]
        s["engaged"] = sorted([a,d])
    need(t["cycle"] < t["cycles"],"CYCLE")
    t["phase"] = "G4"
    s.update(pending=[],fought=sorted([a,d]),participated=[t["active"]],node="III.G.4",via=["ASSAULT"])
    probe(s)

def _close(s,t):
    for u in t["units"].values():
        if u["spent"] == "0" and u["cohesion"] < 0:
            u["cohesion"] += min(-u["cohesion"],t["rules"]["idle_gain"])
        u["spent"] = "0"
    t.update(first="",active="",portion=0)
    gt,os = s["date"]
    t.update(phase="DONE" if os == 3 else "FIRST",os=min(os+1,3))
    s.update(node=("IV","V","VI")[os-1],via=[("OS2","OS3","END_OS")[os-1]])
    if "completed" not in s:
        s["status"] = "OS_COMPLETE"
        return
    s["turns"] += int(os == 3)
    s["completed"] += 1
    material = [s[k] for k in ("positions","stats","parked","vehicles","broken","sites",
                                "engaged","pairs","losses")]
    material.append(t["units"])
    s["last"].update(carry=_digest(material),completed=s["completed"],conditions=s["conditions"],
                     held=s["held"],participated=sorted(s["participated"]))
    s["history"] = _digest(s["last"])
    next_date = [gt+1,1] if os == 3 else [gt,os+1]
    spec = s["config"]["spec"]
    if s["profile"] == "DEV-SHORT":
        w = s["config"]["setup"]["config"]["window"]
        if s["date"] == w["stop"]:
            need(w["length"] == s["completed"],"SHORT_COUNT")
            t.update(os=os,phase="DONE")
            s["via"].append("SHORT_LIMIT")
            s.update(node="SHORT_LIMIT",status="SHORT_COMPLETE",
                     assessment=dict(status="UNRESOLVED",reason="UNRESOLVED_BE_INVENTORY",result=None))
            return
        holder = short_holder(w,next_date,t["winner"])
        s["via"].append("SHORT_NEXT")
        s["turn"] = turn(spec,t["units"],next_date,holder)
    else:
        if os == 3:
            probe(s,end=True)
            if s["terminal"]:
                if s["terminal"]["reason"] == "NORMAL":
                    s["via"].append("LIMIT")
                    s["node"] = "LIMIT"
                return
            s["turn"] = turn(spec,t["units"],next_date,"")
        s["via"].append("NEXT")
    s.update(date=next_date,conditions=None,weather={},participated=[],battle=None,
             node="III.A" if s["turn"]["winner"] else "I")
    if os == 3:
        probe(s,fresh=True)


_ALLOWED = {"I":{"INITIATIVE"},"III.A":{"FIRST"},"III.B":{"DETERMINE"},"III.F":{"START"},
            "III.G.1":{"MARCH","ATTACK","FINISH_MOVES"},"III.G.3.f":{"ASSAULT"},
            "III.G.4":{"LOCK"},"REPEAT":{"END"},"HANDOFF":{"HANDOFF"}}
_ARGS = {"FIRST":1,"MARCH":2,"ATTACK":2,"ASSAULT":2}


def _step(s,e):
    t = s["turn"]
    op,who,args = e["action"],e["actor"],e["args"]
    need(s["status"] == "RUNNING" and op in _ALLOWED[s["node"]]
         and len(args) == _ARGS.get(op,0),"ORDER")
    role = "AX" if op == "INITIATIVE" else t["winner"] if op in ("FIRST","DETERMINE") else t["active"]
    need(role == who and (op in ("INITIATIVE","DETERMINE","ASSAULT") or not e["draws"]),"ACTOR")
    s["via"] = []
    if "actions" in s:
        s["actions"] += 1
    if op == "INITIATIVE":
        _initiative(s,e)
    elif op == "FIRST":
        need(args[0] in SIDES,"SIDE")
        t.update(first=args[0],active=args[0],phase="F")
        s.update(node="III.B",via=["FIRST" if who == args[0] else "SECOND"])
    elif op == "DETERMINE":
        _weather(s,e)
    elif op == "START":
        t["phase"] = "G"
        s.update(node="III.G.1",via=["ACK","NEXT"])
    elif op == "MARCH":
        _march(s,who,*args)
    elif op in ("FINISH_MOVES","ATTACK"):
        _finish(s,who,args)
    elif op == "ASSAULT":
        _duel(s,e)
    elif op == "LOCK":
        s.update(node="REPEAT",via=["ACK"])
    elif op == "END":
        path = ["END","ACK"] + (["ACK"] if who == "CW" else [])
        s.update(node="HANDOFF",via=path+["NEXT","ACK","ACK",
                 "SKIP" if who in s["participated"] else "PASS"])
    else:
        need(op == "HANDOFF","HANDOFF")
        s.update(moved=[],fought=[],responsible=[])
        if "portions" in s:
            s["portions"] += 1
        if who == t["first"]:
            t.update(active=next(k for k in SIDES if k != who),portion=1,phase="F")
            s.update(node="III.F",via=["SWAP"])
        else:
            if "completed" in s:
                s["last"] = dict(first=t["first"],holder=t["winner"],at=s["date"],previous=s["history"])
            _close(s,t)
    if "actions" in s:
        terminal(s)


def review(bundle, *, expected, with_path=False):
    """Recalculate every state. Unsupported domains and commands fail closed."""
    try:
        data = deepcopy(bundle)
        receipt = audit(data,expected=expected)
        s = build(data["domain"],data["start"])
        need(type(with_path) is bool,"PATH_FLAG")
        path = list(s["via"]) if with_path else None
        seals = []
        for event in data["record"]["events"]:
            closed = s.get("completed",0)
            _step(s,event)
            need(_digest(s) == event["after"],"AFTER_"+str(event["version"]))
            if with_path:
                path.extend(s["via"])
            if closed != s.get("completed",0):
                seals.append(s["last"])
        need(_digest(s) == receipt["final"],"FINAL")
        if with_path:
            receipt["path"] = path
        return receipt | dict(status=s["status"],reason=s["reason"],terminal=s["terminal"],
                 boundary=s.get("terminal_event"),assessment=s.get("assessment"),
                 seals=_digest(seals),stages=len(seals),at=s["date"],
                 portions=s.get("portions"),turns=s.get("turns"))
    except (TypeError,IndexError,KeyError,ZeroDivisionError,AttributeError) as exc:
        raise ValueError("BF_REBUILD_SCHEMA") from exc
