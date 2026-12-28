"""Reconstruct the second printed sequence from its authenticated declaration.

This verifier never imports the movement session, assignment engine or combat
settler. It only recognizes the closed full-strength line-counter scripts.
"""
from copy import deepcopy

import audit_again
import audit_f
from custody import check,digest

BOTH = ["AX","CW"]
G = "III.G.3"
FOUR = "III.G.4"


def same(actual,expected):
    check(digest(actual)==digest(expected),"TAIL_MISMATCH")


def assignment(raw,s,tip,item,second):
    h = s["orders"][0]["target"]
    cards = deepcopy(raw["cards"])
    for card in cards:
        card["toe"] = s["toe"][card["key"]]
    init = dict(cursor=s["cursor"],segment=s["segment"],waiting=[],stance=[],barrage=[],
                pinned=[],spent=[],assignments=[],probes=[],quotes=[],settled=False,index=0,hold="")
    genesis = dict(raw["assignment_base"],id=raw["id"],parent=raw["id"],graph_hash=raw["graph_hash"],
                   parent_tip=tip,parent_state=digest(s),seed=raw["seed"],traits=cards,
                   duties=[],orders=s["orders"],initial=init,movement=raw["movement"])
    head = digest(genesis)
    check(item["assignment_hash"]==head,"ASSIGNMENT_START")
    state = deepcopy(init)
    plan = [("NEXT",G+".a"),("POSITION",None),("POSITION",G+".b"),
            ("BARRAGE",None),("BARRAGE","RESOLVE"),("RESOLVE",G+".c"),
            ("PASS",G+".d"),("ASSIGN",None),("ASSIGN",G+".e"),("NONE",G+".f")]
    for (action,dest),row in zip(plan,item["assignment"],strict=True):
        before = digest(state)
        c = state["cursor"]
        node,version = c["node"],c["version"]
        choice = action
        args = []
        if action in ("POSITION","BARRAGE","ASSIGN"):
            actor = row["actor"]
            check(actor in BOTH,"ACTOR")
            if action=="ASSIGN":
                args = [[u["key"],"" if u["key"]=="g" else h,
                         "WITHHOLD" if u["key"]=="g" else "CLOSE",s["toe"][u["key"]]]
                        for u in s["segment"]["units"] if u["side"]==actor]
            if dest:
                who,first = state["waiting"][0]
                check(who!=actor,"JOINT")
                state["waiting"] = []
                choice = "ACK"
                if action=="ASSIGN":
                    state["assignments"] = sorted(first+args)
                    state["probes"] = [[h,"ASSAULT"]]
                    state["quotes"] = [dict(unit=k,cp=second["combat"]["costs"]["attack"]
                                                   if k=="a" else None)
                                       for k in sorted(s["toe"]) if k!="g"]
            else:
                state["waiting"] = [[actor,sorted(args)]]
                choice = ""
        else:
            actor = "CW" if action=="PASS" else "ENGINE"
            if action=="RESOLVE":
                choice = "NEXT"
            elif action=="NONE":
                state["hold"] = "CLOSE_HANDOFF"
        c.update(node=dest or node,version=version+1)
        expected = dict(sample=raw["id"],id=("auto" if actor=="ENGINE" else "d")+str(version),
                        actor=actor,action=action,args=args,version=version+1,node=node,choice=choice,
                        target=c["node"],rolls=[],charges=[],before=before,after=digest(state),
                        state=state,prev=head)
        head = digest(expected)
        same(row,expected|{"hash":head})
    return state["cursor"]


def _closing(raw,s,c,result):
    final = deepcopy(s)
    seg = final["segment"]
    if result:
        for u in seg["units"]:
            k = u["key"]
            row = result["units"][k]
            u["account"].update(cohesion=row["cohesion"],spent=row["spent"])
            u.update(at=row["at"],engaged=row["engaged"])
            if k!="g":
                u["defense"] = row["toe"]
            final["toe"][k] = row["toe"]
            for f in ("lost","captured"):
                final["casualties"][k][f] += row[f]
        for stock in final["stocks"]:
            stock["ready"] = final["toe"][stock["key"]]
        final["contacts"] = [] if result["steps"] or result["result"]["engaged"] else ["a"]
    elif s["hold"]=="NO_ASSAULT":
        final["contacts"] = [] if s["steps"] else list(s["contacts"])
    for k,n in final["toe"].items():
        losses = final["casualties"][k]
        broken = sum(m["amount"] for m in final["markers"] if m["unit"]==k)
        check(0<=losses["captured"]<=losses["lost"] and
              n+broken+losses["lost"]+losses["armor"]==raw["maximum"][k],"TOE_CONSERVATION")
    seg.update(advance=[],obligations=[])
    final.update(checked=False,orders=[],hold="PHASE_END",cursor=c)
    return final


def verify(raw,events,item,second):
    try:
        tip = audit_f.verify(raw,events,second)
        s = events[-1]["state"]
        c = deepcopy(s["cursor"])
        result = None
        transitions = []
        if s["hold"]=="RENEWAL_HANDOFF":
            c = assignment(raw,s,tip,item,second)
            result = item["outcome"]
            audit_again.verify(raw,s,result,second)
            transitions.append(("ASSAULT",FOUR,["AX"]))
        else:
            check(item["assignment"]==[] and item["assignment_hash"]=="","UNEXPECTED_COMBAT")
            if s["hold"]=="NO_ASSAULT":
                check(not s["orders"] and not s["segment"]["obligations"],"OPEN_DUTY")
                tiles = {t["key"]:(t["q"],t["r"]) for t in raw["tiles"]}
                for u in s["segment"]["units"]:
                    for v in s["segment"]["units"]:
                        if u["key"] in raw["guns"] and v["side"]=="CW":
                            x,y = tiles[u["at"]]
                            q,r = tiles[v["at"]]
                            check(max(abs(q-x),abs(r-y),abs(q+r-x-y))>1,"OPTIONAL_COMBAT")
                transitions.extend([("NEXT",G+".a",["ENGINE"]),("ACK",G+".b",BOTH),
                                    ("ACK","RESOLVE",BOTH),("NEXT",G+".c",["ENGINE"]),
                                    ("PASS",G+".d",["CW"]),("ACK",G+".e",BOTH),
                                    ("NONE",G+".f",BOTH),("NONE",FOUR,["AX"])])
            else:
                check(s["hold"]=="PHASE_END","INCOMPLETE")
        if transitions:
            transitions.extend([("ACK","REPEAT",["AX"]),("END","III.H",["AX"])])
        tail = []
        for choice,dest,owners in transitions:
            tail.append(dict(node=c["node"],choice=choice,target=dest,actors=owners,version=c["version"]+1))
            c.update(node=dest,version=c["version"]+1)
            if choice=="ASSAULT":
                c["engaged"] = sorted(set(c["engaged"]+["AX"]))
        check(c["node"]=="III.H","TERMINAL")
        expected = dict(id=raw["id"],parent=tip,assignment=item["assignment"],
                        assignment_hash=item["assignment_hash"],outcome=result,tail=tail,
                        closing=_closing(raw,s,c,result))
        same(item,expected|dict(hash=digest(expected)))
        return item["hash"]
    except (TypeError,AttributeError,KeyError,IndexError,ArithmeticError) as err:
        raise ValueError("TAIL_SCHEMA") from err
