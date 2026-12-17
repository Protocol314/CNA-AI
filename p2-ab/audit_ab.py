"""Independent replay of the AA development windows, using secondary readings."""
from copy import deepcopy
import audit_r
import audit_u
import audit_x
import audit_y
from audit_z import _OTHER,_post,_entry,_walk,_roll
import check_battle_ab
import check_battle_aa
import check_recovery_ab as recovery
import check_lift_ab as lift
import check_barrage_ab
import check_convoy_w
import check_move_v
import check_routes_x
import check_transfer_w
import check_maneuver_z
import check_wear_ab as wear
from custody import check,digest
from scenarios_ab import opening
from window_k import _same


def _report(s,q,rules,actor):
    grid,stacks,zones = check_move_v._snapshot(s,q,rules,actor)
    units = s["units"]
    own = {k for k,u in units.items() if u["side"]==actor} - set(s["pinned"])
    active = {units[k]["at"] for k in own}
    lines = {units[k]["at"] for k in own-s["guards"].keys()}
    must = {h for h in zones if active.intersection(grid[h])}
    check(all(zones.isdisjoint(grid[h]) for h in active-lines),"UNRESOLVED_GUARD_ONLY_DUTY")
    for k,j,h in s["pledges"]:
        check(k in own and units[j]["at"]==h and units[k]["at"] in grid[h],"AB_PRIOR")
        must.add(h)
    check(len(must)<=2,"UNRESOLVED_MULTIPLE_DUTY")
    optional = {h for h,stack in stacks.items() if stack[0]["side"]!=actor
                and lines.intersection(grid[h])}-must
    return dict(mandatory=sorted(must),optional=sorted(optional)),grid


def _bill(p,s,side):
    fire = s["barrages"][-1]
    costs = p.second["combat"]["costs"]
    debit = {}
    for k in fire["affected"]:
        u = s["units"][k]
        rate = "defend"
        if u["side"]==side:
            rate = "under_barrage"
            if any(s["support"][j]["at"]==u["at"] for j,_,_ in fire["orders"][side]):
                rate = "attack"
        price = debit[k] = costs[rate]
        prior = int(u["spent"])
        u["spent"] = str(prior+price)
        u["cohesion"] -= max(0,price-max(0,u["cpa"]-prior))
        check(u["cohesion"]>p.dp.movement["collapse"],"AB_BARRAGE_EXCESS")
    s["fire_cost"] = debit
    fire["cost"] = debit.copy()


class Reader(audit_x.Reader):
    def __init__(self, p, row):
        self.p, self.rules = p, p.dp.movement
        self.base, self.s, self.q, self.side = opening(p, row["id"], wear, recovery)
        self.trace, self.cycle = [], 1
        audit_r._Journal.__init__(self, self.base, row["commands"])

    def event(self,window,action,args=None,actor=None):
        state = self.s if self.trace and self.trace[-1][-1]=="OS3" else lift.snapshot(self.s)
        self.accept(actor or self.side,window,action,[] if args is None else args,state)

    def settled(self,phase):
        wear.settle(self.s,self.base["seed"],phase)
        recovery.settle(self.s)
        lift.apply(self.s,self.rules,phase)

    def mark(self, node, action):
        self.trace.append([self.i, self.side, self.cycle, node, action])

    def close_battle(self):
        super().close_battle()
        if not self.s["pending"] and len(self.s["resolved"])==len(self.s["plan"]):
            self.s["pinned"] = []

    def transfers(self,combat):
        while self.s["pending"]:
            current = self.s["pending"][0]
            args = self.events[self.i]["args"]
            owner = current["owner"]
            self.s = check_transfer_w.step(self.s,self.q,self.rules,owner,args)
            if args[1]=="FORM":
                check(args[2] not in self.s["fire_cost"] and args[2] not in self.s["transport"],"AB_RESERVE")
                later = self.s["plan"][len(self.s["resolved"]):]
                check(all(self.s["units"][args[2]]["at"]!=h and k!=args[2] for h,k in later),
                      "AB_RESERVED")
                if not combat and args[2] in self.s["retired"]:
                    self.s["retired"].append("d"+current["group"])
            if combat:
                self.close_battle()
            self.event("TRANSFER","TRANSFER",args,owner)

    def responses(self,reacting):
        actor = _OTHER[self.side]
        window = "REACT" if reacting else "WITHDRAW"
        op = "REACT" if reacting else "RETREAT"
        used = "reacted" if reacting else "retired"
        while self.events[self.i]["action"]==op:
            old,args = self.s,self.events[self.i]["args"]
            if not reacting:
                check(args[0] in old["segments"][-1]["withdraw_pool"],"AB_EXTRA_RETREAT")
            s = self.s = check_maneuver_z.validate(old,None,self.q,self.rules,actor,op,args,
                                               pending=old["responders"],used=old[used],pinned=old["pinned"])
            for pledge in old["pledges"]:
                if pledge[1]==args[0]:
                    s["lapsed"].append(pledge)
                    s["pledges"].remove(pledge)
            wear.travel(s,old,self.rules,op,[args])
            recovery.travel(s,old,self.q,self.rules,op,[args])
            if not reacting:
                self.settled(op)
            s["pending"].extend(_entry(s,old,actor,[args],op))
            s[used].append(args[0])
            s["responses"].append([self.i,actor,op,args])
            self.event(window,op,args,actor)
            self.transfers(False)
        if reacting:
            self.mark("REACT","REACT" if self.s["reacted"] else "PASS")
            self.s.update(responders=[],reacted=[])
            self.event("REACT","RESUME",actor=actor)

    def movement(self):
        while self.events[self.i]["action"]=="MOVE":
            args = self.events[self.i]["args"]
            old = self.s
            check(type(args) is list and len(args) in (2,3) and wear.available(old,args[0]),"AB_MOVE")
            s = self.s = check_move_v.step(old,self.q,self.rules,self.side,*args[:2])
            enemy = ""
            if len(args)==3:
                k,dest,enemy = args
                j = old["units"][enemy]
                h = j["at"]
                grid,_,_ = check_move_v._snapshot(old,self.q,self.rules,self.side)
                check(j["side"]!=self.side and h in grid[dest] and len(s["pledges"])<2
                      and all(p[2]!=h for p in s["pledges"]),"AB_PRIOR_TARGET")
                s["pledges"].append([k,enemy,h])
                s["stopped"] = sorted(set(s["stopped"])|{k})
            wear.travel(s,old,self.rules,"MOVE",[[args[0],[args[1]]]])
            recovery.travel(s,old,self.q,self.rules,"MOVE",[[args[0],[args[1]]]])
            if args[0] in s["transport"] and args[0] not in s["motorized"]:
                enemy = ""
            s["pending"].extend(_entry(s,old,self.side,[(args[0],[args[1]])],"MOVE"))
            s["vacated"] = sorted(set(s["vacated"])-{u["at"] for u in s["units"].values()})
            s["responders"] = [j for j in check_maneuver_z.audit_triggers(old,s,self.q,self.rules,args[0],enemy)
                               if wear.available(s,j)]
            if s["responders"]:
                self.mark("III.G.1","CONTACT")
            self.event("MOVE","MOVE",args)
            self.transfers(False)
            if self.s["responders"]:
                self.responses(True)
        walk = self.s["walk"]
        s = self.s = check_move_v.finish(self.s,self.q,self.rules,self.side)
        self.settled("III.G.2")
        s["segments"].append(dict(side=self.side,cycle=self.cycle,walk=walk,
                                  start=len(s["rounds"]),plan=[],paid={},resolved=[],
                                  vacancies=[],eligible=s["eligible"].copy()))
        for node,op in (("III.G.1","DONE"),("III.G.2","ACK"),("III.G.3","NEXT"),("III.G.3.a","ACK")):
            self.mark(node,op)
        self.event("MOVE","STOP")
        for last in (False,True):
            e = self.events[self.i]
            actor,args = e["actor"],e["args"]
            s = self.s = check_barrage_ab.step(self.s,self.q,self.rules,actor,args,self.base["seed"])
            if last:
                self.mark("III.G.3.b","ACK")
                self.mark("RESOLVE","NEXT")
                _bill(self.p,s,self.side)
                lift.apply(s,self.rules,"BARRAGE")
                grid,stacks,_ = check_move_v._snapshot(s,self.q,self.rules,self.side)
                own = {h for h,v in stacks.items() if v[0]["side"]==self.side}
                pool = sorted(k for k,v in s["units"].items() if v["side"]!=self.side)
                s["adjacent_start"] = [k for k in pool if not own.isdisjoint(grid[s["units"][k]["at"]])]
                s["segments"][-1]["withdraw_pool"] = pool
            self.event("BARRAGE","BARRAGE",args,actor)
        self.responses(False)
        s = self.s
        s["report"],grid = _report(s,self.q,self.rules,self.side)
        s["opened"] = sorted(set(s["vacated"])-{u["at"] for u in s["units"].values()})
        s["segments"][-1].update(report=s["report"],retired=s["retired"].copy(),
                                 vacated=s["opened"].copy(),pledges=s["pledges"],lapsed=s["lapsed"],
                                 pinned=s["pinned"])
        self.mark("III.G.3.c","RETREAT" if s["retired"] else "PASS")
        self.event("WITHDRAW","STAY",actor=_OTHER[self.side])
        args = self.events[self.i]["args"]
        audit_x._declare(s,self.side,grid,args)
        check(all(k not in s["pinned"] for _,k in args)
              and all([h,k] in args for k,_,h in s["pledges"]),"AB_DECLARE")
        check(all({h,s["units"][k]["at"]}.isdisjoint({"N","E","west","far","rear"}) and
                  sum(u["at"]==h for u in s["units"].values())<=4 for h,k in args),"AB_FRONT")
        if args:
            self.event("DECLARE", "DECLARE", args)
        self.mark("III.G.3.d", "ACK")
        self.mark("III.G.3.e", "NONE")
        if args:
            self.event("LOCK", "LOCK", actor=_OTHER[self.side])
        else:
            self.mark("III.G.3.f", "NONE")
            self.mark("III.G.4", "ACK")
            s["pinned"] = []
            self.event("DECLARE", "DECLARE")

    def fight(self):
        s, side = self.s, self.side
        i = len(s["resolved"])
        target, key = s["plan"][i]
        price = self.p.second["combat"]["costs"]["attack"]
        origin = s["units"][key]["at"]
        credits = {s["fire_cost"].get(k,0) for k,v in s["units"].items() if v["at"]==origin}
        check(len(credits)==1,"AB_ORIGIN")
        price -= credits.pop()
        aliases, roster, arrivals, prepaid = audit_y._prepare(s,side,key,target,price,self.rules)
        joined = arrivals
        pre = sorted(set(s["retired"]).intersection(aliases.values()))
        pins = sorted(set(s["pinned"]).intersection(aliases.values()))
        for a,j in aliases.items():
            if a!="r" and s["fire_cost"].get(j):
                prepaid[a] = max(prepaid.get(a,0),s["fire_cost"][j])
        arrivals = sorted(set(joined)|set(pre))
        check(len(arrivals)<len(roster)-1 or not joined,"UNRESOLVED_ALL_REJOINED")
        excluded = tuple(a for a,j in aliases.items() if j in arrivals or j in pins)
        inputs = self.p, self.base["seed"], s["index"], roster, target, excluded
        empty = len(excluded)==len(roster)-1
        all_pinned = len(pins)==len(roster)-1
        if all_pinned:
            check(not arrivals and len(s["plan"])==1 and not set(pins).intersection(s["guards"]),
                  "UNRESOLVED_PIN_COMBINED")
            roll = check_battle_ab.roll
        elif empty:
            check(not (pins or joined or prepaid),"UNRESOLVED_SEP_033_1")
            roll = _roll
        else:
            roll = check_battle_aa.roll
        b, menu = roll(*inputs, prepaid=prepaid)
        turn = dict(side=side, target=target, attacker=key, aliases=aliases, arrivals=arrivals,
                    withdrawn=pre,joined=joined,pinned=pins,battle=b, claims={}, route=[])
        if all_pinned:
            turn["all_pinned"] = True
        s["rounds"].append(turn)
        s["index"] = b["index_end"]
        self.event("FIGHT", "FIGHT")
        if b["result"] and b["result"]["retreat"]:
            plan = self.events[self.i]["args"]
            check_routes_x.validate(s, self.q, self.rules, side, key, target,
                                    b["result"]["retreat"], ("E", "N"), plan)
            check(all(not path or wear.available(s,k) for k,path in plan),"AB_MOTOR_ROUTE")
            routes = dict(plan)
            paths = {a: routes[k] for a, k in aliases.items() if a != "r"}
            updated, menu = roll(*inputs, prepaid=prepaid, paths=paths)
            check(updated["index_end"] == s["index"] and _same(updated["rolls"], b["rolls"]),
                  "AB_RETREAT_STREAM")
            turn.update(route=plan, battle=updated)
            self.event("ROUTE", "ROUTE", plan, _OTHER[side])
        for last in (False, True):
            event = self.events[self.i]
            owner, args = event["actor"], event["args"]
            check(owner in _OTHER and owner not in turn["claims"], "AB_CLAIM_OWNER")
            role = "AX" if owner == side else "CW"
            check(any(_same(args, sorted([aliases[a], n, c] for a, n, c in rows))
                      for rows in menu[role]), "AB_CLAIM")
            turn["claims"][owner] = args
            if last:
                before = deepcopy(s)
                self.s = _post(s, self.q, self.rules, self.cycle)
                wear.travel(self.s,before,self.rules,"ROUTE",turn["route"])
                recovery.travel(self.s,before,self.q,self.rules,"ROUTE",turn["route"])
                self.settled("ROUTE")
                self.close_battle()
            self.event("CLAIM", "CLAIM", args, owner)
        self.transfers(True)

    def stage(self, first):
        attacked = False
        while True:
            self.movement()
            attacked |= bool(self.s["plan"])
            while len(self.s["resolved"]) < len(self.s["plan"]):
                self.fight()
            s = self.s
            s["segments"][-1].update(plan=s["plan"], paid=s["paid"], resolved=s["resolved"],
                                     vacancies=s["opened"].copy())
            s.update(pledges=[],lapsed=[],fire_cost={},pinned=[])
            if self.events[self.i]["action"] == "FINISH":
                self.mark("REPEAT", "END")
                s.update(eligible=[],opened=[],retired=[],adjacent_start=[],vacated=[])
                self.event("REPEAT", "FINISH")
                break
            check(self.cycle < 4 and s["eligible"], "AB_AGAIN")
            self.mark("REPEAT", "AGAIN")
            self.cycle += 1
            self.mark("III.G", "NEXT")
            s.update(report={},plan=[],paid={},resolved=[],retired=[],adjacent_start=[],vacated=[])
            self.event("REPEAT", "AGAIN")
        while self.events[self.i]["action"] in ("ESCORT","WALK"):
            if self.events[self.i]["action"]=="WALK":
                args = self.events[self.i]["args"]
                _walk(self.s,self.q,self.rules,self.side,args)
                self.event("CONVOY","WALK",args)
                continue
            old, args = self.s, self.events[self.i]["args"]
            self.s = check_convoy_w.step(old, self.q, self.rules, self.side, "ESCORT", args)
            steps = [(k, [args[2]]) for k in args[1]]
            self.s["pending"].extend(_entry(self.s, old, self.side, steps, "ESCORT"))
            recovery.travel(self.s,old,self.q,self.rules,"ESCORT",[[k,path] for k,path in steps])
            self.event("CONVOY", "ESCORT", args)
            self.transfers(False)
        side = self.side
        self.mark("III.H", "ACK")
        if side == "CW":
            self.mark("III.J", "ACK")
        self.mark("III.K", "NEXT")
        self.event("CONVOY","PASS",actor=side)
        while self.events[self.i]["action"]=="TOW":
            args = self.events[self.i]["args"]
            recovery.step(self.s,self.q,self.rules,side,args)
            self.event("TOW","TOW",args,side)
        recovery.finish(self.s,side)
        self.mark("III.K.1", "ACK")
        self.mark("III.K.2", "ACK")
        self.mark("III.L", "SKIP" if attacked else "PASS")
        if first:
            self.mark("HANDOFF", "SWAP")
            self.side, self.cycle = _OTHER[side], 1
            self.mark("III.F", "ACK")
            self.mark("III.G", "NEXT")
            lines = sorted(k for k, u in self.s["units"].items()
                           if u["side"] == self.side and k not in self.s["guards"])
            self.s.update(eligible=lines, report={}, plan=[], paid={}, resolved=[])
        else:
            self.mark("HANDOFF", "OS3")
            self.s = lift.snapshot(self.s)
            audit_u._settle(self.s)
            wear.close(self.s)
        self.event("TOW","END_TOW",actor=side)


def verify(p, row):
    try:
        check(type(row) is dict and type(row["commands"]) is list
              and 8 <= len(row["commands"]) <= 180, "AB_LENGTH")
        reader = Reader(p, row)
        reader.stage(True)
        reader.stage(False)
        check(reader.i == len(reader.events), "AB_TAIL")
        result = reader.base | dict(commands=reader.events, trace=reader.trace, state=reader.s,
                                    boundary="V", totals=audit_x._account(reader.s))
        check(_same(result | dict(hash=digest(result)), row), "AB_RECORD")
        return row["hash"]
    except (AttributeError, KeyError, IndexError, TypeError, ArithmeticError,
            RecursionError, StopIteration) as exc:
        raise ValueError("AB_SCHEMA") from exc
