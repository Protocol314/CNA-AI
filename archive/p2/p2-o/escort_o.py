"""Single-writer guard sessions forked from sealed P2-N placements."""
from copy import deepcopy
from threading import RLock
import board
from custody import check,digest
import escape_o
from fixtures_i import LAYOUT
import guard_o
from source_o import PROFILE
from window_k import _same


def _anchor(p,key):
    check(type(key) is str,"TRANSFER_ID")
    source = next((r for r in p.parent["transfers"] if r["id"]==key),None)
    check(source and source["status"]=="GUARD_PENDING" and
          source["hash"]==digest({k:v for k,v in source.items() if k!="hash"}),"TRANSFER_ID")
    if "units" in source["transfer"]:
        units = source["transfer"]["units"]
    else:
        ep = next(r for r in p.parent["episodes"] if r["hash"]==source["source"]["parent"])
        units = ep["rounds"][0]["combats"][0]["units"]
    return source,guard_o.initial(units,source["placement"])


def _recover(group,rules,lot):
    friends = sorted({u["at"] for u in group["units"].values() if u["side"]!=group["captor"]})
    return escape_o.start(list(map(list,LAYOUT)),int(rules["terrain"]["clear"][0]),
                          friends,lot["at"],lot["count"])


def balance(group,lots):
    totals = {k:sum(x[k] for x in lots) for k in ("active","waiting","training","recaptured","lost")}
    check(len(lots)==len(group["escapes"]) and group["held"]+sum(totals.values())==group["initial"]
          and all(a["count"]==b["initial"] for a,b in zip(group["escapes"],lots)),"POW_BALANCE")
    return totals|dict(held=group["held"],guards=sum(group["guards"].values()))


class Escort:
    """A captor can submit only guard orders. Time and external facts are host inputs."""
    def __init__(self,p,key,ident):
        check(board.token(ident),"GUARD_ID")
        source,self._state = _anchor(p,key)
        self._base = dict(id=ident,profile=PROFILE,name=key,source=source["hash"])
        self._tip = digest(self._base)
        self._rules = p.dp.movement
        self._lock = RLock()
        self._events,self._lots,self._used = [],[],set()

    @property
    def version(self):
        with self._lock:
            return len(self._events)

    def observe(self,actor):
        with self._lock:
            s = self._state
            check(type(actor) is str and actor==s["captor"],"GUARD_ACTOR")
            own = {k:s["line"][k] for k,u in s["units"].items() if u["side"]==actor}
            return dict(held=s["held"],at=s["at"],phase=s["phase"],spent=s["spent"],
                        camp=s["camp"],line=own,guards=s["guards"].copy(),version=self.version)

    def _apply(self,actor,action,args):
        after = guard_o.step(self._state,actor,action,args,self._rules)
        lost = after["escapes"][len(self._lots):]
        lots = self._lots+[_recover(after,self._rules,x) for x in lost]
        balance(after,lots)
        return after,lots

    def candidates(self,actor):
        with self._lock:
            view = self.observe(actor)
            orders = [(a,[]) for a in ("SETTLE","STOP","ABANDON")]
            for key,n in sorted(view["line"].items()):
                orders.extend(("DETAIL",[key,i]) for i in range(1,n))
                orders.extend(("RETURN",[key,i]) for i in range(1,view["guards"].get(key,0)+1))
            orders.extend((a,[h]) for a in ("MOVE","STEP") for h,_,_ in LAYOUT)
            valid = []
            for action,args in orders:
                try:
                    self._apply(actor,action,args)
                except ValueError:
                    continue
                valid.append(dict(action=action,args=args))
            return valid

    def submit(self,cmd,version,actor,action,args):
        with self._lock:
            check(type(version) is int and version==self.version,"VERSION")
            check(board.token(cmd) and cmd not in self._used,"COMMAND")
            payload = deepcopy(args)
            after,lots = self._apply(actor,action,payload)
            e = dict(id=cmd,version=version,actor=actor,action=action,args=payload,prev=self._tip,
                     state=digest([after,lots]))
            e["hash"] = digest(e)
            self._state,self._lots,self._tip = after,lots,e["hash"]
            self._events.append(e)
            self._used.add(cmd)
            return dict(id=cmd,version=self.version)

    def result(self):
        with self._lock:
            check(self._state["phase"] in ("EMPTY","SECURE"),"GUARD_UNSETTLED")
            r = self._base|dict(commands=self._events,state=self._state,lots=self._lots,
                                totals=balance(self._state,self._lots))
            return deepcopy(r|dict(hash=digest(r)))


CASES = {
    "camp":("offer_cw",[("DETAIL",["p",2]),("SETTLE",[]),("RETURN",["p",1])]),
    "convoy":("offer_cw",[("DETAIL",["p",4]),("SETTLE",[]),("MOVE",["x"]),
                          ("STEP",["e1"]),("STEP",["e2"]),("STEP",["E"]),("STOP",[])]),
    "shortage":("forced",[("DETAIL",["a",1]),("DETAIL",["p",1]),("MOVE",["u"]),("STOP",[])]),
    "change":("forced",[("DETAIL",["p",3]),("MOVE",["s"]),("STOP",[]),
                        ("DETAIL",["f",1]),("MOVE",["w"]),("STOP",[]),("RETURN",["p",3])]),
    "breakaway":("forced",[("DETAIL",["a",1]),("MOVE",["u"]),("ABANDON",[])]),
    "unguarded":("offer_ax",[("SETTLE",[])]),
    "recover":("offer_wait",[("SETTLE",[])]),
    "small":("ordinary",[("DETAIL",["p",1]),("SETTLE",[])]),
    "return_guard":("offer_cw",[("DETAIL",["p",1]),("SETTLE",[]),("ABANDON",[]),("RETURN",["p",1])]),
}


def run(p,ident):
    key,orders = CASES[ident]
    host = Escort(p,key,ident)
    for i,(action,args) in enumerate(orders):
        host.submit("g"+str(i),i,host._state["captor"],action,args)
    return host.result()


def replay(p,row):
    host = Escort(p,row["name"],row["id"])
    for e in row["commands"]:
        host.submit(e["id"],e["version"],e["actor"],e["action"],e["args"])
    check(_same(host.result(),row),"GUARD_REPLAY")
    return row["hash"]
