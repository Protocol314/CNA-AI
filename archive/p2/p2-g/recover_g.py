"""P2-G-COST. Reopen two authenticated *development* stops, never a strict game.

§6.12 points to the §6.3 summary. Its explicit passive-barrage entry is
applied once to the non-phasing occupants of the original hex (§§11.24-25).
The narrower list in §11.21 remains an open strict interpretation. No
allowance, vacancy award or new draw is inferred from mere withdrawal.

The caller authenticates both archives. Only terminal decisions after the
old stops are recorded here. Verification uses the alternate D/E readings,
and does not invoke the cost, movement, result or phase implementations.
"""
from copy import deepcopy
from fractions import Fraction

import audit_d
import audit_e
from custody import check, digest


def _prior(doc, stage, name, readings):
    check(doc["stage"]==stage and doc["strict"]=="BLOCKED","RECOVERY_SOURCE")
    raw, = [r for r in doc["setups"] if r["id"]==name]
    sample, = [r for r in doc["samples"] if r["id"]==name]
    trace = [r for r in doc["events"] if r["sample"]==name]
    check(len(trace)==sample["events"]>0 and digest(raw)==sample["setup_hash"]
          and raw["parent"]==sample["parent"] and raw["parent_tip"]==sample["parent_tip"],
          "RECOVERY_GENESIS")
    replay = audit_d.verify if stage=="P2-D" else audit_e.verify
    check(replay(raw,trace,readings)==sample["tip"]==sample["audit_tip"]==sample["replay_tip"],
          "RECOVERY_PRIOR_TIP")
    state = trace[-1]["state"]
    check(not sample["settled"] and not state["settled"] and state["hold"]==sample["stop"]
          and digest(state)==sample["last_state"],"RECOVERY_PRIOR_STATE")
    return raw,sample,state


def _parents(d,e,name,second):
    check(type(name) is str and name in ("incoming","partial"),"RECOVERY_SCOPE")
    original,source,prior = _prior(d,"P2-D",name,second["combat"])
    empty = name=="incoming"
    check(source["parent"]=="thin" and prior["barrage"]==[["g","b",1]]
          and prior["segment"]["obligations"]==["b","b2"] and not prior["pinned"]
          and not prior["waiting"] and prior["spent"]==(["b","b2"] if empty else ["b"])
          and all(not u["reserve"] and not u["motor"] for u in prior["segment"]["units"]),
          "RECOVERY_BARRAGE")
    if empty:
        check(prior["hold"]=="UNRESOLVED_VACATED" and not prior["probes"]
              and all(r[2]=="WITHHOLD" for r in prior["assignments"])
              and all(u["at"]!="h2" for u in prior["segment"]["units"]),"RECOVERY_EMPTY")
        return original,prior,source,prior
    raw,sample,state = _prior(e,"P2-E",name,second["result"])
    check(raw["parent"]==name and raw["parent_tip"]==source["tip"]
          and raw["parent_state"]==source["last_state"] and raw["initial"]["cursor"]==prior["cursor"]
          and raw["barrage"]==prior["barrage"] and raw["spent"]==prior["spent"]
          and raw["movement"]==original["movement"] and raw["target"]=="h2"
          and prior["hold"]=="CLOSE_HANDOFF" and prior["probes"]==[["h2","ASSAULT"]]
          and state["hold"]=="UNRESOLVED_BARRAGE_CP" and state["phase"]=="BLOCKED"
          and state["assignments"]==prior["assignments"] and state["result"]["retreat"]==1
          and not state["capture_dice"] and not state["result"]["engaged"]
          and state["quotes"]=={r["unit"]:r["cp"] for r in prior["quotes"]},
          "RECOVERY_HANDOFF")
    return original,prior,sample,state


def _post_partial(epack,prior,stopped,quotes,refuse):
    # Preserve E's completed dice and results. Resume at the distance choice.
    import damage
    start = epack.starts["partial"]
    check(start.raw["parent_tip"]==prior and damage.quotes(epack,start,stopped)==stopped["quotes"],
          "RECOVERY_RESULT")
    s = deepcopy(stopped)
    steps = 0 if refuse else s["result"]["retreat"]
    s.update(hold="",phase="LOSSES",steps=steps,quotes=quotes)
    decisions = [dict(actor="CW",action="DISTANCE",args=[steps])]
    for side,key in (("AX","a"),("CW","b2")):
        n,taken = damage.owed(s,side,epack.close)
        if n:
            claims = [[key,n,taken]]
            damage.validate(s,side,claims,epack.close)
            s["pending"][side] = claims
            decisions.append(dict(actor=side,action="CLAIM",args=claims))
    charges = damage.settle(epack,start,s)
    check(s["settled"] and not s["obligations"] and not s["pinned"],"RECOVERY_SETTLE")
    fields = ("side","at","spent","cohesion","toe","lost","captured","armor","engaged")
    units = {k:{field:u[field] for field in fields} for k,u in s["units"].items()}
    return units,decisions,charges


def run(pack,d,e,name,*,refuse=False):
    """Script the allowed continuation on a detached copy of an old stop."""
    import again_f
    import chain_f
    import gateway
    import points
    from dataclasses import replace

    check(type(refuse) is bool and (not refuse or name=="partial"),"RECOVERY_CHOICE")
    raw,prior,sample,state = _parents(d,e,name,pack.second)
    check(pack.lineage[name]["tip"]==sample["tip"] and pack.graph.hash==raw["graph_hash"]
          and pack.movement==pack.epack.movement==raw["movement"],"RECOVERY_BOUNDARY")
    prices = pack.second["combat"]["costs"]
    check(digest({k:pack.epack.rates[k] for k in prices})==digest(prices),"RECOVERY_PRICES")
    seg = gateway.segment(prior["segment"])
    before = gateway.segment(raw["initial"]["segment"])
    origin = before.unit(prior["barrage"][0][1]).at
    early = {u.key for u in before.units if u.side=="CW" and u.at==origin}
    due = {r["unit"]:r["cp"] for r in prior["quotes"]}
    disputed = {k for k,v in due.items() if v is None}
    check(disputed==early.intersection(prior["spent"]) and disputed,"RECOVERY_CHARGE_SCOPE")
    for k in disputed:
        due[k] = pack.epack.rates["defend"]
    if name=="incoming":
        units,decisions,charges = {},[],[]
        for card in raw["traits"]:
            k = card["key"]
            u = seg.unit(k)
            account = points.spend(u.account,Fraction(due.get(k,0)),pack.movement,movement=False)
            units[k] = dict(side=u.side,at=u.at,spent=str(account.spent),cohesion=account.cohesion,
                            toe=card["toe"],lost=0,captured=0,armor=0,engaged=list(u.engaged))
        actions = ("NONE","NONE","ACK","END")
    else:
        units,decisions,charges = _post_partial(pack.epack,sample["parent_tip"],state,due,refuse)
        actions = ("ASSAULT","ACK","END")
    cursor = chain_f.cursor(state["cursor"])
    cursor = replace(cursor,version=cursor.version+len(decisions))
    tail,cursor = again_f._end(pack.graph,cursor,actions)
    closing = dict(cursor=cursor,units=units,obligations=[],pinned=[],settled=True,hold="PHASE_END")
    item = dict(id=name,parent_tip=sample["tip"],before=sample["last_state"],decisions=decisions,
                quotes=due,charges=charges,tail=tail,closing=closing)
    return item|dict(hash=digest(item))


def _audit(d,e,name,record,second):
    raw,prior,sample,state = _parents(d,e,name,second)
    rates = second["combat"]["costs"]
    move = raw["movement"]
    cards = {t["key"]:t for t in raw["traits"]}
    old = {u["key"]:u for u in raw["initial"]["segment"]["units"]}
    units = {}
    for u in prior["segment"]["units"]:
        k = u["key"]
        acct = u["account"]
        units[k] = dict(side=u["side"],at=u["at"],spent=acct["spent"],cohesion=acct["cohesion"],
                        toe=cards[k]["toe"],lost=0,captured=0,armor=0,engaged=u["engaged"])
    # Reconstruct costs from the two occupancies instead of patching the quote.
    firing = {old[k]["at"] for k,_,_ in prior["barrage"]}
    hit = {old[target]["at"] for _,target,_ in prior["barrage"]}
    assault = {units[k]["at"] for k,_,role,_ in prior["assignments"]
               if role=="CLOSE" and units[k]["side"]=="AX"}
    due = {}
    for k,u in units.items():
        if old[k]["at"] in firing or u["at"] in assault:
            due[k] = rates["attack"]
        elif old[k]["at"] in hit:
            due[k] = rates["defend"]
    check(all(row["cp"] is None or row["cp"]==due[row["unit"]] for row in prior["quotes"]),
          "RECOVERY_PREVIOUS_QUOTE")
    decisions,charges = [],[]
    c = deepcopy(state["cursor"])
    if name=="partial":
        steps, = record["decisions"][0]["args"]
        check(type(steps) is int and steps in (0,1),"RECOVERY_DISTANCE")
        decisions.append(dict(actor="CW",action="DISTANCE",args=[steps]))
        result = state["result"]
        rules = second["result"]["rates"]
        # Only the remaining defender is present at this assault. The earlier
        # withdrawal is already in its account and can never absorb losses.
        check(not result["loss_a"] and state["differential"]["column"]<len(second["result"]["bands"]),
              "RECOVERY_LOSS_SCOPE")
        pool, = [n for k,_,role,n in prior["assignments"] if k=="b2" and role=="CLOSE"]
        pct = result["loss_d"]+rules["refusal"]*(result["retreat"]-steps)
        loss = pool*pct//100
        if loss:
            decisions.append(dict(actor="CW",action="CLAIM",args=[["b2",loss,0]]))
            units["b2"]["lost"] = loss
            units["b2"]["toe"] -= loss
            if loss*100>=rules["dp_pct"]*pool:
                units["b2"]["cohesion"] -= rules["dp"]
        if steps:
            price = Fraction(move["terrain"]["clear"][0])
            charges.append(dict(unit="b2",origin="h2",to="h3",way="",cp=str(price),bp="0"))
            units["b2"].update(at="h3",spent=str(Fraction(units["b2"]["spent"])+price))
            units["a"]["cohesion"] = min(move["bonus_limit"],units["a"]["cohesion"]+move["vacate_gain"])
        c["version"] += len(decisions)
        sequence = [("ASSAULT","III.G.4",["AX"])]
    else:
        sequence = [("NONE","III.G.3.f",["AX","CW"]),("NONE","III.G.4",["AX"])]
    for k,u in units.items():
        total = Fraction(u["spent"])+due.get(k,0)
        check(total<=old[k]["account"]["cpa"],"RECOVERY_CPA_SCOPE")
        u["spent"] = str(total)
    tail = []
    for choice,dest,actors in sequence+[("ACK","REPEAT",["AX"]),("END","III.H",["AX"])]:
        tail.append(dict(node=c["node"],choice=choice,target=dest,actors=actors,version=c["version"]+1))
        c.update(node=dest,version=c["version"]+1)
        if choice=="ASSAULT":
            c["engaged"] = ["AX"]
    final = dict(cursor=c,units=units,obligations=[],pinned=[],settled=True,hold="PHASE_END")
    expected = dict(id=name,parent_tip=sample["tip"],before=sample["last_state"],decisions=decisions,
                    quotes=due,charges=charges,tail=tail,closing=final)
    tip = digest(expected)
    check(digest(record)==digest(expected|dict(hash=tip)),"RECOVERY_MISMATCH")
    return tip


def verify(d,e,name,record,second):
    """Authenticate both prior journals and independently recompute the closing ledger."""
    try:
        return _audit(d,e,name,record,second)
    except (TypeError,KeyError,IndexError,ArithmeticError,AttributeError) as exc:
        raise ValueError("RECOVERY_SCHEMA") from exc
