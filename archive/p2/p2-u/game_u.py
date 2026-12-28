"""P2-U: an authenticated continuation of the first assault through both III.H windows."""
from copy import deepcopy
from dataclasses import replace

import after_u
import battle_t
import board
import convoy_u
from custody import check,digest
import game_s
import game_t
import intake_t
import phase
from source_u import PARENT,PROFILE
from window_k import _same


class Session(game_t.Session):
    def __init__(self,p,ident,origin):
        super().__init__(p,ident,origin)
        row, = [r for r in p.previous["episodes"] if r["id"]==origin]
        # Fork before the S experimental redeployment. Its orders do not belong
        # to AX's combat segment. Reproduce the signed prefix when necessary.
        cut = next(i for i,e in enumerate(row["commands"]) if e["window"]=="REDEPLOY")
        if cut < len(row["commands"])-1:
            first = game_s.Session(p,origin,row["origin"],row["seed"])
            for e in row["commands"][:cut]:
                first.submit(e["id"],e["version"],e["actor"],e["action"],e["args"])
            self._state = first._state
        s = self._state
        prefix = row["commands"][cut-1]
        check(prefix["state"]==digest(s),"U_PREFIX")
        self._base.update(profile=PROFILE,parent=PARENT,initial=digest(s),prefix=prefix["hash"],
                          graph=p.dp.graph.hash)
        self._tip = digest(self._base)
        self._cursor = phase.Cursor(1,"III.G.3.f",os=1,holder="AX",first="AX",active="AX",cycle=1,organized=7)
        self._trace,self._steps = (),frozenset()
        # S pins a prior movement endpoint. Attackers were adjacent before
        # combat even if the last defender is now gone.
        self._repeat = bool(row["target"]) or after_u.near(s,self._camp,self._rules)
        self._donors.update({k:d["donor"] for k,d in s["guards"].items()})
        s.update(contact=[],awards=[],opened=list(row["report"]["opened"]))
        if row["target"]:
            if not any(u["at"]==row["target"] for u in s["units"].values()):
                s["opened"].append(row["target"])
            after_u.aftermath(s,[],row["target"],set(row["battle"]["charges"]),1,self._rules)
        s["opened"] = sorted(set(s["opened"])-{u["at"] for u in s["units"].values()})
        self._advance("ASSAULT" if row["target"] else "NONE","ACK")
        self._window = "REPEAT"

    def _advance(self,*choices):
        for op in choices:
            c = self._cursor
            _,edges = self._p.dp.graph.options(c)
            check(op in edges,"U_GRAPH_EDGE")
            edge = edges[op]
            self._trace += ([self.version,c.active,c.cycle,c.node,op],)
            self._cursor = replace(phase.EFFECTS[edge.effect](c),node=edge.target,version=c.version+1)

    def _quiet(self,actor):
        try:
            return not after_u.required(self._state,self._camp,self._rules,actor)
        except ValueError:
            return False

    def _moves(self,actor,*,entry=False):
        s,q,rules = self._state,self._camp,self._rules
        for k,u in sorted(s["units"].items()):
            if (not entry and k in self._steps) or u["side"]!=actor:
                continue
            if actor=="AX" and (k!="r" or not self._repeat):
                continue
            if actor=="CW" and k not in s["guards"]:
                continue
            for dest in sorted(self._grid.tiles):
                if not self._grid.adjacent(u["at"],dest):
                    continue
                try:
                    out = after_u.step(s,q,rules,actor,k,dest)
                    forced = after_u.required(out,q,rules,actor)
                    if forced and (entry or self._cursor.cycle!=2):
                        continue
                except ValueError:
                    continue
                yield "MOVE",[k,dest]

    def _options(self,actor):
        check(type(actor) is str and actor in board.SIDES,"ACTOR")
        c,w,s,q,r = self._cursor,self._window,self._state,self._camp,self._rules
        if w=="REPEAT" and actor==c.active:
            if (c.cycle<3 and self._repeat and "r" in s["units"] and
                    (c.cycle==1 or self._quiet(actor) or next(self._moves(actor,entry=True),None))):
                yield "AGAIN",[]
            yield "FINISH",[]
        elif w=="MOVE" and actor==c.active:
            if c.cycle==2 or self._quiet(actor):
                yield "STOP",[]
            yield from self._moves(actor)
        elif w=="WITHDRAW" and actor=="CW":
            yield "STAY",[]
            for args,out in after_u.retirements(s,q,r):
                try:
                    after_u.required(out,q,r,"AX")
                except ValueError:
                    continue
                yield "RETIRE",args
        elif w=="DECLARE" and actor=="AX":
            forced = after_u.required(s,q,r,actor)
            if not forced:
                yield "DECLARE",[]
            if "r" in s["units"] and s["units"]["r"]["at"]!="w":
                for h in forced or battle_t.targets(s,q,r):
                    if h!="w":
                        yield "DECLARE",[h]
        elif w in ("ROUTE","CLAIM","TRANSFER"):
            yield from super()._options(actor)
        elif w=="CONVOY" and actor==c.active:
            yield "PASS",[]
            relieved = any(e["action"]=="RELIEVE" and e["actor"]==actor for e in self._events)
            for op,args in convoy_u.options(s,q,r,actor):
                if op!="RELIEVE" or not relieved:
                    yield op,args

    def observe(self,actor):
        with self._lock:
            view = super().observe(actor)
            own = view["units"]
            view.update(phase=self._cursor.node,active=self._cursor.active,cycle=self._cursor.cycle)
            for kind in ("engaged","contact"):
                view[kind] = sorted({k for edge in self._state[kind] for k in edge if k in own})
            if self._window=="MOVE" and self._cursor.active==actor:
                view["opened"] = list(self._state["opened"])
            return view

    def _next(self):
        self._advance("ASSAULT" if self._target else "NONE","ACK")
        self._window = "REPEAT"

    def _apply(self,actor,op,args):
        c,s,q,r = self._cursor,self._state,self._camp,self._rules
        if op=="AGAIN":
            self._advance("AGAIN","NEXT")
            self._window,self._steps = "MOVE",frozenset()
        elif op=="MOVE":
            self._state = after_u.step(s,q,r,actor,*args)
            self._steps = self._steps|{args[0]}
        elif op=="STOP":
            self._state = s|dict(opened=[])
            self._advance("DONE","ACK","NEXT","ACK","ACK","NEXT")
            if actor=="AX" and c.cycle==2:
                self._window = "WITHDRAW"
                self._repeat = self._repeat and after_u.near(s,q,r)
            else:
                check(not after_u.required(s,q,r,actor),"UNRESOLVED_FOLLOWUP")
                # Fixed quiet segment, no vehicles, fire, reserves or further attack.
                self._advance("PASS","ACK","NONE","NONE","ACK","END")
                self._window = "CONVOY"
        elif op in ("STAY","RETIRE"):
            if args:
                self._state = next(out for a,out in after_u.retirements(s,q,r) if _same(a,args))
                self._retired = args[0]
            self._advance("RETREAT" if args else "PASS")
            self._window = "DECLARE"
        elif op=="DECLARE":
            self._advance("ACK","NONE")
            if args:
                # The T intake calculator takes its CW capture origin from
                # the camp. Project it onto this attack's actual starting hex.
                self._camp = deepcopy(q)
                self._camp["state"]["units"]["r"]["at"] = s["units"]["r"]["at"]
                super()._apply(actor,op,args)
                check(not self._battle["surrender"],"UNRESOLVED_SURRENDER_GAIN")
            else:
                self._next()
        elif op in ("ROUTE","CLAIM","TRANSFER"):
            super()._apply(actor,op,args)
            if op=="CLAIM" and len(self._claims)==2:
                participants = {battle_t.REAL.get(k,k) for k in self._battle["charges"]}
                after_u.aftermath(self._state,s["engaged"],self._target,participants,2,r)
            if self._window=="CLOSE":
                self._next()
        elif op=="FINISH":
            self._advance("END")
            self._state = s|dict(opened=[])
            self._window = "CONVOY"
        elif op in ("ESCORT","RELIEVE"):
            self._state = convoy_u.step(s,q,r,actor,op,args)
        else:
            check(op=="PASS" and c.node=="III.H","U_CLOCK")
            self._advance("ACK")
            if actor=="CW":
                self._advance("ACK")
            self._advance("NEXT","ACK","ACK","SKIP" if actor in c.engaged else "PASS")
            if actor=="AX":
                self._advance("SWAP","ACK","NEXT")
                self._window,self._steps = "MOVE",frozenset()
            else:
                self._advance("OS2")
                game_t._balance(s,q,self._donors)
                self._state = after_u.close(s,r)
                self._window = "DONE"

    def result(self):
        with self._lock:
            row = super().result()
            del row["hash"]
            row.update(trace=deepcopy(list(self._trace)),boundary=self._cursor.node)
            return row|dict(hash=digest(row))


def replay(p,row):
    try:
        host = Session(p,row["id"],row["origin"])
        for e in row["commands"]:
            host.submit(e["id"],e["version"],e["actor"],e["action"],e["args"])
        check(_same(host.result(),row),"U_REPLAY")
        return row["hash"]
    except (KeyError,AttributeError,IndexError,TypeError,RecursionError) as exc:
        raise ValueError("U_SCHEMA") from exc

def send(h,side,op,args=None):
    h.submit("u"+str(h.version),h.version,side,op,[] if args is None else args)


def play(h,*,again=False,move="",retire=None,target="",route=0,claim=0,reverse=False,receive=0,
         follow="",ax=(),cw=(),guards=()):
    if again or move or retire or target:
        send(h,"AX","AGAIN")
        if move:
            send(h,"AX","MOVE",["r",move])
        send(h,"AX","STOP")
        send(h,"CW","RETIRE" if retire else "STAY",retire)
        send(h,"AX","DECLARE",[target] if target else [])
        if h._window=="ROUTE":
            choices = h.candidates("CW")
            send(h,"CW","ROUTE",choices[route]["args"] if type(route) is int else route)
        if target:
            for side in (("CW","AX") if reverse else ("AX","CW")):
                send(h,side,"CLAIM",h.candidates(side)[claim if side=="CW" else 0]["args"])
            for side in ("AX","CW"):
                if h._window=="TRANSFER" and (choices:=h.candidates(side)):
                    send(h,side,"TRANSFER",choices[receive]["args"])
    if follow:
        send(h,"AX","AGAIN")
        send(h,"AX","MOVE",["r",follow])
        send(h,"AX","STOP")
    else:
        send(h,"AX","FINISH")
    for op,args in ax:
        send(h,"AX",op,args)
    send(h,"AX","PASS")
    for k,dest in guards:
        send(h,"CW","MOVE",[k,dest])
    send(h,"CW","STOP")
    for op,args in cw:
        send(h,"CW",op,args)
    send(h,"CW","PASS")
    return h.result()

# Values name immutable S forks and a sequence of actual owner decisions.
CASES = {
    "pressure": ("mixed",dict(move="e1",retire=[["b","c"],"n1"],target="n1",claim=2,follow="e2")),
    "quiet": ("quiet",{}),
    "prefix": ("reform",{}),
    "disengage": ("mixed",dict(move="n2")),
    "locked": ("mixed",dict(target="x")),
    "last": ("arrival",dict(target="x")),
    "partial": ("mixed",dict(guards=[("g1","w")])),
    "depart": ("mixed",dict(retire=[["g1"],"w"],target="x")),
    "breakaway": ("mixed",dict(target="x",follow="n2")),
    "withdraw": ("mixed",dict(retire=[["b","g1"],"w"],follow="x")),
    "contact": ("other",dict(move="n2")),
    "paid": ("clear",dict(move="n2")),
    "expire": ("branch",dict(again=True)),
    "twoGains": ("branch",dict(move="n2",target="n1",follow="n1",
                                ax=[("ESCORT",["againAX",["aAX"],"N"])])),
    "refusal": ("branch",dict(retire=[["g1"],"n2"],target="n2")),
    "vacated": ("branch",dict(retire=[["g1"],"n2"],target="n2",route=-1,follow="n2")),
    "held": ("mixedSplit",{}),
    "relief": ("share",dict(cw=[("ESCORT",["newCW",["g3"],"w"]),
                                ("RELIEVE",["newCW","g3","g1"])])),
    "release": ("share",dict(cw=[("ESCORT",["newCW",["g3","g4","g5"],"s"])])),
    "legacy": ("partial",dict(cw=[("ESCORT",["f",["g4"],"e1"])])),
    "march": ("line",dict(ax=[("ESCORT",["newAX",["dAX"],h]) for h in ("e1","e2","E","e2")])),
    "opposite": ("line",dict(ax=[("ESCORT",["newAX",["dAX"],"n2"])],
                              cw=[("ESCORT",["f",["g1"],"w"])])),
    "replace": ("partial",dict(cw=[("RELIEVE",["p","g5","c"])])),
    "transfer": ("mixedTransfer",dict(target="x",follow="x",ax=[("ESCORT",["againAX",["aAX"],"n2"])])),
    "shared": ("column",dict(target="n2")),
    "escape": ("column",dict(target="n2",receive=-1,reverse=True)),
    "advance": ("together",dict(move="n2")),
    "contactEscort": ("mixedPost",dict(cw=[("ESCORT",["newCW",["g1"],"w"])])),
    "mixed": ("mixedPost",dict(retire=[["b"],"u"],target="u")),
}


def sample(p,key):
    check(type(key) is str and key in CASES,"U_SAMPLE")
    return Session(p,key,CASES[key][0])


def run(p,key):
    return play(sample(p,key),**CASES[key][1])
