"""BD. Replay contiguous real-location samples against both independent clocks."""
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_operations import group,trace
from land import campaign,clock_audit,engine
from land.kernel import SIDES,digest,require


class Walk:
    """Deterministic host driving public orders. No direct writes to a game."""

    def __init__(self, domain, start, seed):
        self.game = engine.Engine(domain.name,start,seed)
        self.s = self.game.state
        self.rows = []
        self.path = list(self.s["via"])
        self.seals = []
        self.turns = []
        self.gt = self.s["date"][0]
        self.motion = 0

    def send(self, side, command, *args):
        old = self.s
        t = old["turn"]
        uid = "cmd-"+str(len(self.rows))
        self.game.submit(uid,self.game.version,side,command,list(args))
        s = self.s = self.game.state
        self.rows.append(dict(actor=side,action=command,args=list(args),before=old["date"],
                              after=s["date"],holder=t["winner"],first=t["first"],
                              active=t["active"],status=s["status"]))
        self.path.extend(s["via"])
        if command == "MARCH":
            self.motion += 1
        if s["completed"] > old["completed"]:
            require(s["last"]["previous"] == old["history"] and s["last"]["first"] == t["first"]
                    and s["last"]["at"] == old["date"] and t["first"] != side
                    and s["last"]["holder"] == t["winner"],"BD_CHAIN")
            self.seals.append(s["last"])
        if s["profile"]=="DEV-CAMPAIGN" and (s["date"][0] > self.gt or s["node"]=="LIMIT"):
            events = trace(self.path,self.gt,whole=True)
            self.turns.append([self.gt,len(events),digest(events)])
            self.path = []
            self.gt += 1

    def stage(self,first,*,move=False):
        if self.s["node"]=="I":
            self.send("AX","INITIATIVE")
        holder = self.s["turn"]["winner"]
        self.send(holder,"FIRST",first)
        self.send(holder,"DETERMINE")
        require(self.s["status"]=="RUNNING","BD_CONDITIONS")
        for side in (first,"CW" if first=="AX" else "AX"):
            self.send(side,"START")
            if move and side=="AX":
                moves = [args for op,args in self.game.candidates(side) if op=="MARCH"]
                require(moves,"BD_NO_ROUTE")
                self.send(side,"MARCH",*moves[0])
                if self.s["status"] != "RUNNING":
                    return
            self.send(side,"FINISH_MOVES")
            self.send(side,"END")
            self.send(side,"HANDOFF")
            if self.s["status"] != "RUNNING":
                return

    def verify(self,*,start=None,stop=None,policy=None):
        lower = [1,1] if start is None else start
        upper = [111,3] if stop is None else stop
        book = clock_audit.audit(self.rows,start=lower,stop=upper,policy=policy)
        s = self.s
        require(book == dict(stages=s["completed"],portions=s["portions"],turns=s["turns"],
                             at=s["date"],status=s["status"]) and len(self.seals) == book["stages"]
                and len(self.rows) == self.game.version == s["actions"],"BD_COUNTERS")
        package = self.game.checkpoint()
        other = engine.restore(package,expected=digest(package))
        require(other.state == s and other.record() == self.game.record(),"BD_REPLAY")
        return dict(package=package,book=book,trajectory=digest(self.rows),seals=self.seals,
                    turns=self.turns,partial=self.path,moves=self.motion)


def run():
    records = []
    for seed in range(2):
        c = group(last=111,seed=seed)
        start = campaign.opening(**c)
        trial = Walk(campaign,start,seed)
        for i in range(7):
            trial.stage(SIDES[(seed+i)%2],move=True)
        require(trial.s["date"] == [3,2] and trial.s["terminal"] is None
                and len(trial.turns)==2 and trial.s["status"]=="RUNNING","BD_PREFIX")
        records.append(trial.verify())
    return dict(samples=len(records),motions=sum(x["moves"] for x in records),
                commands=sum(len(x["package"]["record"]["events"]) for x in records),
                stages=sum(x["book"]["stages"] for x in records),
                portions=sum(x["book"]["portions"] for x in records),
                turns=sum(len(x["turns"]) for x in records),
                graph=sum(e[1] for x in records for e in x["turns"]),anchor=digest(records)),records


if __name__ == "__main__":
    print(json.dumps(run()[0],sort_keys=True))
