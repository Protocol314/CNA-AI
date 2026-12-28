"""Independent journal check using only the second readings and authenticated start.

The post-action roster is audited separately in balance_e. No production
session, table resolver or allocation code is imported here.
"""
from collections import Counter
from copy import deepcopy
from fractions import Fraction
from hashlib import sha256
import re

import balance_e
from custody import check,digest

SIDES = ("AX","CW")
ANTI = "III.G.3.e"
CLOSE = "III.G.3.f"


def same(a,b,label):
    check(type(a) is type(b) and digest(a)==digest(b),label)


def value(b,i,defense,faces):
    x,y = faces
    pair = 10*x+y
    band,lo,hi = b["defense_gap"]
    fix = b["erratum"]
    if i>=len(b["bands"]):
        i,b = i-len(b["bands"]),b["overrun"]
    upper = b["bands"][i]
    if defense and upper==band and lo<=pair<=hi:
        return None
    rows = b["defense_min" if defense else "attack_min"]
    # The first ascending percentage whose interval starts at or before
    # this ordered pair. The one corrected boundary is scoped to one cell.
    for pct in sorted(map(int,rows)):
        lower = rows[str(pct)][i]
        if defense and upper==fix["band"] and pct==fix["percent"]:
            lower = fix["to"]
        if 0<lower<=pair:
            return pct
    raise ValueError("UNREADABLE_CELL")


def result(b,i,ax,cw):
    loss = value(b,i,True,cw)
    if loss is None:
        return None
    attack = value(b,i,False,ax)
    if i>=len(b["bands"]):
        i,b = i-len(b["bands"]),b["overrun"]
    x,y = sum(ax),sum(cw)
    distance = sum(n for n,key in enumerate(("retreat_one","retreat_two","retreat_three"),1)
                   if format(y,"x") in b[key][i])
    return dict(loss_a=attack,loss_d=loss,capt_a=x<=b["attacker_capture_max"][i],
                capt_d=y<=b["defender_capture_max"][i],retreat=distance,
                engaged=not distance and format(x,"x") in b["engage"][i])


def _calc(b,s,morale):
    units = s["units"]
    ranks = ["company","battalion","brigade"]
    strength,size = {},{}
    for side in SIDES:
        active = {k:n for k,_,role,n in s["assignments"]
                  if role=="CLOSE" and units[k]["side"]==side}
        strength[side] = sum(active.values())
        if not active:
            check(side=="CW","ATTACK")
            return None
        scores = []
        for k in active:
            count = sum(n for key,_,r,n in s["assignments"] if r!="WITHHOLD" and key==k)
            score = ranks.index(units[k]["size"])
            scores.append(score-int(Fraction(count,units[k]["maximum"])<Fraction(b["shell_fraction"])))
        size[side] = ranks[max(scores)]
    delta = next((shift if big==size["AX"] else -shift for big,small,shift in b["sizes"]
                  if {big,small}==set(size.values())),0)
    a,d = strength.values()
    div = b["rates"]["divisor"]
    def scale(n):
        q,remainder = divmod(n,div)
        return q+int(2*remainder>=div)
    x,y = (a,d) if max(a,d)<div else (scale(a),scale(d))
    bonus = b["rates"]["shift"] if max(a,d)>=b["rates"]["double"]*min(a,d) else 0
    if d>a:
        bonus = -bonus
    limits = b["bands"]+b["overrun"]["bands"]
    pos = sum(n<x-y for n in limits[:-1])
    pos = min(len(limits)-1,max(0,pos+delta+bonus+morale))
    bound = limits[pos] if pos<=limits.index(0) else limits[pos-1]+1
    return dict(raw_a=a,raw_d=d,actual_a=x,actual_d=y,basic=x-y,ratio=bonus,size=delta,
                morale=morale,column=pos,final=bound)


class Audit:
    def __init__(self,raw,b):
        self.raw,self.b = raw,b
        self.head = digest(raw)
        self.s = deepcopy(raw["initial"])
        self.ids = set()
        self.expected = {}
        self.prefix = b"CNA-AI/land-result/sha256-byte/v1\0"+raw["seed"].to_bytes(8,"big")

    def draw(self,label,n=2):
        start = self.s["index"]
        sample,dice = [],[]
        while len(dice)<n:
            check(len(sample)<256,"RNG_LIMIT")
            byte = sha256(self.prefix+self.s["index"].to_bytes(8,"big")).digest()[0]
            self.s["index"] += 1
            sample.append(byte)
            if byte<252:
                dice.append(1+byte%6)
        self.rolls.append(dict(label=label,index=start,raw=sample,faces=dice))
        return dice

    def anti(self):
        s = self.s
        self.firing = []
        for side in SIDES:
            units = s["units"]
            points = sum(units[k]["anti"]*n for k,_,r,n in s["assignments"]
                         if units[k]["side"]==side and r=="ANTI")
            if not points:
                continue
            self.firing.append(side)
            protected = [k for k,u in units.items() if u["side"]!=side and u["protection"]]
            if not protected:
                self.expected[side] = "DECLINE"
                continue
            k, = protected
            dice = self.draw("ANTI_"+side)
            s["anti_dice"].append(dice)
            q,r = divmod(points,self.b["rates"]["divisor"])
            power = q+int(r*2>=self.b["rates"]["divisor"])
            column = self.b["anti_by_power"][power]
            i = (dice[0]-1)*3+(dice[1]-1)//2
            s["damage"][k] = column[max(0,i-int(side=="AX"))]
            if s["damage"][k]:
                self.expected[units[k]["side"]] = "REMOVE"
        s["phase"] = "ANTI_DECISION"
        self.next_action = "ANTI_APPLY"

    def exchange(self):
        s = self.s
        rows = sorted(r for group in s["pending"].values() for r in group)
        pools = {(k,h,r):n for k,h,r,n in s["assignments"]}
        for k,h,r,n in rows:
            pools[k,h,r] -= n
            s["units"][k]["toe"] -= n
            s["units"][k]["armor"] += n
        marks = [dict(key=k,at=u["at"],amount=u["armor"]) for k,u in sorted(s["units"].items())
                 if u["armor"]]
        s.update(assignments=[[*r,n] for r,n in sorted(pools.items()) if n],
                 markers=marks,pending={},phase="CLOSE",anti_losses=rows)
        self.next_action = "CLOSE"
        return "BOTH" if len(self.firing)==2 else "ACTIVE" if self.firing==["AX"] else "OTHER"

    def close(self,e):
        s,b = self.s,self.b
        guarded = any(r=="CLOSE" and s["units"][k]["side"]=="CW" for k,h,r,n in s["assignments"])
        if guarded:
            mods = []
            for side in SIDES:
                x,y = self.draw("MORALE_"+side)
                mods.append(b["morale_zero"].get(str(x*10+y),0))
            diff = _calc(b,s,mods[0]-mods[1])
            s["differential"] = diff
            r = result(b,diff["column"],self.draw("CLOSE_AX"),self.draw("CLOSE_CW"))
            if r is None:
                s.update(hold="UNRESOLVED_TABLE_GAP",phase="BLOCKED")
                return
            for side,flag in zip(SIDES,(r["capt_a"],r["capt_d"])):
                if flag:
                    s["capture_dice"][side] = self.draw("CAPTURE_"+side,1)[0]
        else:
            s["steps"] = b["rates"]["empty_steps"]
            r = dict(loss_a=0,loss_d=0,capt_a=False,capt_d=False,retreat=s["steps"],engaged=False)
        # balance_e independently reconstructs the amounts, then the event
        # equality checks that the exact quotes persisted through settlement.
        s.update(result=r,quotes=e["state"]["quotes"])
        if None in s["quotes"].values():
            s.update(hold="UNRESOLVED_BARRAGE_CP",phase="BLOCKED")
        elif guarded and r["retreat"]:
            self.expected = {"CW":"DISTANCE"}
            s["phase"] = "DISTANCE"
        else:
            self.claims()

    def claims(self):
        s = self.s
        s["phase"] = "LOSSES"
        self.next_action = "SETTLE"
        for side,label in zip(SIDES,("loss_a","loss_d")):
            pool = sum(n for k,h,r,n in s["assignments"] if r=="CLOSE" and s["units"][k]["side"]==side)
            rate = s["result"][label]
            if side=="CW":
                rate += self.b["rates"]["refusal"]*(s["result"]["retreat"]-s["steps"])
            diff = s["differential"]
            up = side=="AX" or (diff and diff["column"]>=len(self.b["bands"]))
            if pool*rate >= (1 if up else 100):
                self.expected[side] = "CLAIM"

    def settle(self,e):
        s = self.s
        final = e["state"]
        balance_e.verify(self.raw,final,self.b)
        for side,rows in s["pending"].items():
            check(len({r[0] for r in rows})==len(rows),"DUPLICATE_LOSS")
            expect = sorted([k,u["lost"],u["captured"]] for k,u in final["units"].items()
                            if u["side"]==side and u["lost"])
            same(sorted(rows),expect,"CLAIMS")
        keys = sorted(k for k,u in s["units"].items() if u["at"]==self.raw["target"])
        price = str(Fraction(self.raw["movement"]["terrain"]["clear"][0]))
        for step in range(s["steps"]):
            self.charges.extend(dict(unit=k,origin=f"h{2+step}",to=f"h{3+step}",way="",cp=price,bp="0")
                                for k in keys)
        s.update(units=final["units"],settled=True,hold="SEGMENT_COMPLETE",phase="END",
                 obligations=[],pending={},pinned=[])

    def visit(self,e):
        s = self.s
        check(not s["hold"],"EXTRA")
        if not self.ids:
            self.next_action = "ANTI" if s["cursor"]["node"]==ANTI else "CLOSE"
        actor,ident,args = e["actor"],e["id"],e["args"]
        check(type(args) is list and type(ident) is str and re.fullmatch("[a-zA-Z0-9_-]{1,40}",ident)
              and (actor,ident) not in self.ids,"COMMAND_ID")
        self.ids.add((actor,ident))
        self.rolls,self.charges = [],[]
        before = digest(s)
        c = s["cursor"]
        node,choice = c["node"],""
        if self.expected:
            action = self.expected.pop(actor)
            if action=="DISTANCE":
                check(len(args)==1 and type(args[0]) is int and 0<=args[0]<=s["result"]["retreat"],"STEPS")
                s["steps"] = args[0]
                self.claims()
            else:
                check((action=="DECLINE")== (not args) and all(type(row) is list and
                      s["units"][row[0]]["side"]==actor for row in args),"OWNER")
                s["pending"][actor] = args
        else:
            check(actor=="ENGINE" and ident==f'auto{c["version"]}' and not args,"AUTO")
            action = self.next_action
            if action=="ANTI":
                self.anti()
            elif action=="ANTI_APPLY":
                choice = self.exchange()
                c.update(node=CLOSE,engaged=sorted(set(c["engaged"]+self.firing)))
            elif action=="CLOSE":
                self.close(e)
            elif action=="SETTLE":
                self.settle(e)
                choice = "ASSAULT"
                c.update(node="III.G.4",engaged=sorted(set(c["engaged"]+["AX"])))
        c["version"] += 1
        expected = dict(sample=self.raw["id"],id=ident,actor=actor,action=action,args=args,
                        version=c["version"],node=node,choice=choice,target=c["node"],prev=self.head,
                        rolls=self.rolls,charges=self.charges,before=before,after=digest(s),state=s)
        self.head = digest(expected)
        same(e,expected|{"hash":self.head},"TRACE")


def verify(raw,events,b):
    try:
        audit = Audit(raw,b)
        check(type(events) is list and events,"EMPTY")
        for e in events:
            audit.visit(e)
        check(audit.s["hold"] and not audit.expected,"INCOMPLETE")
        balance_e.verify(raw,audit.s,b)
        return audit.head
    except (KeyError,TypeError,IndexError,ArithmeticError,AttributeError) as exc:
        raise ValueError("JOURNAL_SCHEMA") from exc
