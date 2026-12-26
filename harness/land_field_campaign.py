"""BZ. Compare live clocks, carry receipts and predecessor command streams."""
from collections import Counter
from copy import deepcopy
from fractions import Fraction
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_campaign import Walk
from land_season_clock import raw
from land_siting import archive
from land_sortie import readings
from land_terrain import _tables
from land import engine, field_campaign as field, orders, season_clock, transition_audit
from land.kernel import SIDES,digest,require
from tests_land.test_field_campaign import order


_BX = "721eea94f854b1d91b2fa340695f6647775f4116be042c33ea9525d725e70519"
_BY = "d0f739808475505da32f398a54d0b89663ac3a8aa3e5f18633dca6c039695305"


class Calendar(Walk):
    def __init__(self,c,seed):
        super().__init__(field,field.opening(**c),seed)
        self.costs = deepcopy(self.s["stores"])
        self.previous = self.s["field_history"]
        self.segments = 0
        self.phasing = ""
        self.weather = Counter()

    def send(self,side,command,*args):
        before = self.s
        if command == "FIRST":
            require(self.phasing == "" and self.segments%2 == 0,"BZ_SIDE")
            self.phasing = args[0]
        if command == "START":
            require(side == self.phasing,"BZ_ACTIVE")
        super().send(side,command,*args)
        s = self.s
        if command == "PATROL":
            for k,n in args[1].items():
                at = before["positions"][k]["at"]
                for i,key in enumerate(("ammo","fuel")):
                    self.costs[at][i] -= n*before["scouts"]["rules"][key]
        if command == "DETERMINE" and s["status"] == "BLOCKED":
            require(not s["conditions"] and s["sites"] == before["sites"],"BZ_NO_WEATHER")
        elif command == "DETERMINE":
            self.weather[s["conditions"]["weather"]] += 1
            rule = s["config"]["spec"]["weather"]["rules"]
            for k,site in s["sites"].items():
                for key in ("fuel","water"):
                    expected = Fraction(before["sites"][k][key])
                    if s["weather"][k] == "hot":
                        expected *= Fraction(100-rule["loss"],100)
                    require(Fraction(site[key]) == expected,"BZ_DECAY")
        if command == "HANDOFF":
            require(side == self.phasing,"BZ_HANDOFF")
            if before["custody"]:
                require(s["reason"] == "UNRESOLVED_BZ_CUSTODY" and not s["via"],"BZ_GUARD")
            else:
                self.segments += 1
                self.phasing = orders._other(side) if self.segments%2 else ""
                if self.segments%2 == 0:
                    last = s["field_last"]
                    require(last["previous"] == self.previous and last["at"] == before["date"] and
                            last["closing"] == digest(self.costs) and
                            last["opening"] == digest(before["depot_start"]) and
                            last["reports"] == digest(before["intel"]) and
                            all(last["effects"][k] == digest(before[k]) for k in
                                ("arrival_log","retirements","exchanges","patrol_log")),"BZ_CONTENT")
                    self.previous = digest(last)
                for key in ("positions","stats","losses","stores","sites","contact","pairs","broken"):
                    require(before[key] == s[key],"BZ_RESET_"+key)
        at_close = (s["status"] == "TERMINAL" and command == "HANDOFF"
                    and s["node"] in ("VI","LIMIT"))
        current = self.segments//2-int(at_close)
        require(s["date"] == [1+current//3,1+current%3] and s["stores"] == self.costs and
                s["completed"] == self.segments//2 and s["portions"] == self.segments and
                s["history"] == (digest(s["last"]) if s["last"] else before["history"]) and
                s["turns"] == self.segments//6,"BZ_CLOCK")

    def quiet(self,first):
        if self.s["node"] == "I":
            self.send("AX","INITIATIVE")
        holder = self.s["turn"]["winner"]
        self.send(holder,"FIRST",first)
        self.send(holder,"DETERMINE")
        for who in (first,orders._other(first)):
            self.send(who,"START")
            self.send(who,"FINISH_MOVES")
            self.send(orders._other(who),"STAY")
            self.send(who,"DECLINE")
            self.send(who,"END")
            self.send(who,"CLOSE_PATROL")
            self.send(who,"HANDOFF")

    def proof(self):
        cp = self.game.checkpoint()
        restored = engine.restore(cp,expected=digest(cp))
        raw,accepted = transition_audit._random(cp["seed"],cp["record"]["events"])
        require(restored.state == self.s and cp["record"]["cursor"] == raw and
                self.s["field_history"] == self.previous and self.s["actions"] == len(self.rows),
                "BZ_RESTORE")
        return dict(bundle=cp,turns=self.turns,tail=self.path,status=self.s["status"],
                    stopped=self.s["reason"],accepted=accepted,elapsed=self.s["completed"],
                    portions=self.segments,weather=dict(self.weather),orders=digest(self.rows))


def _continue(row):
    cp = row["bundle"]
    base = cp["start"]
    c = deepcopy(base["config"])
    c["spec"]["ratings"] = {str(i):c["spec"]["ratings"]["1"] for i in range(1,112)}
    setup = dict(config=c,sinks=base["sinks"],weapons=base["weapons"],
                 scouts=base["scouts"],**base["retreat_rules"])
    sim = Calendar(setup,cp["seed"])
    original = engine.Engine(cp["domain"],base,cp["seed"])
    for e in cp["record"]["events"]:
        sim.send(e["actor"],e["action"],*e["args"])
        if sim.s["status"] == "RUNNING":
            original.submit(e["id"],e["version"],e["actor"],e["action"],e["args"])
        state = original.state
        require(all(state[k] == sim.s[k] for k in
                    ("stats","losses","stores","positions","turn","custody","contact","sites")),
                "BZ_PREFIX_LEDGER")
        if sim.s["status"] == "BLOCKED":
            break
    record = sim.game.record()["events"]
    require(all(a["draws"] == b["draws"] for a,b in
                zip(record,cp["record"]["events"][:len(record)],strict=True)),"BZ_PREFIX")
    if sim.s["status"] == "RUNNING":
        require(not row.get("captures") and sim.s["completed"] == 1,"BZ_PRIOR")
        for side in ("CW","AX","CW"):
            sim.quiet(side)
        require(sim.s["date"] == [2,2] and len(sim.turns) == 1,"BZ_WEEK")
    else:
        require(row.get("captures") and sim.s["reason"] == "UNRESOLVED_BZ_CUSTODY","BZ_STOP")
    return sim.proof() | {"prior":digest(cp)}


def _boundaries():
    from tests_land.test_campaign import held_game
    samples = []
    for case in ("turn_end","next_turn","calendar"):
        c = order()
        if case == "turn_end":
            combat = c["config"]["spec"]["combat"]
            c["config"] = held_game()
            c["config"]["spec"]["combat"] = combat
            c["config"]["spec"]["idle"].remove("PATROL")
            c["weapons"]["wing"] = dict(c["weapons"]["l"])
            c["scouts"]["roles"]["wing"] = ["line","aux"]
        elif case == "next_turn":
            c["config"]["spec"]["outcome"]["config"]["rules"].update(first=2,cw=1)
        else:
            c["config"]["spec"]["weather"]["calendar"] = {"warm":[[1,1]],"cool":[[2,111]]}
        sim = Calendar(c,0)
        for _ in range(3):
            sim.quiet("AX")
        if case == "calendar":
            sim.send("AX","INITIATIVE")
            holder = sim.s["turn"]["winner"]
            sim.send(holder,"FIRST","AX")
            sim.send(holder,"DETERMINE")
            require(sim.s["reason"] == "UNRESOLVED_AV_CONFLICT" and
                    not sim.game.record()["events"][-1]["draws"],"BZ_CLOSED_CALENDAR")
        else:
            turn_end = case == "turn_end"
            require(sim.s["status"] == "TERMINAL" and sim.s["terminal"]["reason"] == "AUTOMATIC"
                    and sim.s["date"] == ([1,3] if turn_end else [2,1]) and
                    sim.s["terminal"]["winner"] == ("AX" if turn_end else "CW"),"BZ_AUTOMATIC")
        samples.append(sim.proof() | dict(boundary=case))
    return samples


def _actions(first):
    # Artificial no-capture outcomes isolate repeated expenditure from custody.
    c = order(first=first,objective=[1,0])
    sim = Calendar(c,11)
    other = orders._other(first)
    for index in range(4):
        if sim.s["node"] == "I":
            sim.send("AX","INITIATIVE")
        holder = sim.s["turn"]["winner"]
        who = first if index%2 == 0 else other
        sim.send(holder,"FIRST",who)
        sim.send(holder,"DETERMINE")
        for actor in (who,orders._other(who)):
            enemy = orders._other(actor)
            k,d = ("l","r") if actor == first else ("r","l")
            sim.send(actor,"START")
            sim.send(actor,"FINISH_MOVES")
            sim.send(enemy,"STAY")
            sim.send(actor,"DECLINE")
            sim.send(actor,"END")
            if index < 3:
                sim.send(actor,"PATROL",sim.s["positions"][d]["at"],{k:1})
                sim.send(enemy,"LOSE",d)
            else:
                require(sim.game.candidates(actor) == [["CLOSE_PATROL",[]]],"BZ_EMPTY")
            sim.send(actor,"CLOSE_PATROL")
            sim.send(actor,"HANDOFF")
        require(sim.s["losses"] == dict.fromkeys(("l","r"),min(index+1,3)) and
                all(sim.s["stores"][site] == [2*max(0,2-index),4*max(0,2-index)] for site in "cd"),
                "BZ_CONSECUTIVE")
    return sim.proof() | {"repeated":first}


def _long():
    c = order()
    spec = c["config"]["spec"]
    v = raw()
    selected = season_clock.opening(v,policy="TEXT",expected=digest(v))["weeks"]
    spec["weather"].update(rules=v["rules"],calendar=v["calendar"],
            dev_rows={str(i):x["selected"] for i,x in enumerate(selected,1)})
    rates,_ = _tables()
    spec["ratings"] = {str(gt):orders.ratings(rates,gt,leader=False,german=False)
                       for gt in range(1,112)}
    rules,tables,_ = readings()
    c["scouts"].update(rules=rules,tables=tables)
    sim = Calendar(c,9)
    for i in range(333):
        sim.quiet(SIDES[i%2])
        require(sim.seals[-1]["conditions"]["season"] == selected[i//3]["text"],"BZ_SEASON")
    require(sim.s["status"] == "TERMINAL" and sim.s["terminal"]["reason"] == "NORMAL"
            and sim.s["date"] == [111,3] and len(sim.turns) == 111 and not sim.path
            and all(not sim.game.candidates(who) for who in SIDES),"BZ_FINAL")
    return sim.proof() | {"long":True,"election":digest(v)}


def run():
    rows = archive("BX",_BX)
    prev = archive("BY",_BY)[:-1]
    require([r["receipt"] for r in prev if r["stage"] == "BX"] ==
            [digest(r["bundle"]) for r in rows],"BZ_PROVENANCE")
    records = [_continue(r) for r in rows]
    carried = sum(r["elapsed"] == 4 for r in records)
    records.extend(_actions(first) for first in SIDES)
    edges = _boundaries()
    records.extend(edges)
    long = _long()
    records.append(long)
    return dict(prefixes=len(rows),stopped=dict(Counter(r["stopped"] for r in records if r["stopped"])),
                carried=carried,repeated=len(SIDES),boundaries={e["boundary"]:e["status"] for e in edges},
                long_os=long["elapsed"],long_gt=len(long["turns"]),weather=long["weather"],
                portions=sum(r["portions"] for r in records),accepted=sum(r["accepted"] for r in records),
                commands=sum(len(r["bundle"]["record"]["events"]) for r in records),
                strict_grants=0,anchor=digest(records)),records


if __name__ == "__main__":
    print(json.dumps(run()[0],sort_keys=True))
