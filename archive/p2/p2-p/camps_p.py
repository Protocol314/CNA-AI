"""Single-writer handoff from combat or a frozen escape trajectory.

The captor submits only DETAIL/RETURN/SETTLE/MOVE/STEP/STOP/ABANDON.
Each escape is keyed by its chronological index in this session. Entrants
and time belong to the host, never to the guard command payload.
"""
from copy import deepcopy
from threading import RLock

import board
from custody import check,digest
import escape_o
from fixtures_p import CASES,REMOTE,ROUTES,corridor,ORIGINS
import game_p
import pool_p
import prison_n
from source_p import PARENT,PROFILE
from window_k import _same


def _archive(p):
    return next(e for e in p.parent["fates"] if e["id"]=="recapture")


def _from_combat(p,key,episodes):
    name,paths = ROUTES[key]
    episode, = [e for e in episodes if e["id"]==name]
    check(episode["hash"]==game_p.replay(p,episode) and
          episode["hash"]==ORIGINS[name],"HANDOFF_SOURCE")
    segment, = episode["rounds"]
    lots = episode["prisoners"]["lots"]
    check(episode["prisoners"]["added"]=={"CW":sum(t["count"] for t in lots),"AX":0},
          "HANDOFF_AMOUNT")
    receipts,rows = [],[]
    # Validate §28.12 against the board at that particular target, not the
    # later vacancy of a neighbouring defender. The whole route is pinned.
    for lot in lots:
        target = lot["target"]
        combat, = [c for c in segment["combats"] if c["info"]["target"]==target]
        check(lot["round"]==1 and lot["captor"]=="CW" and lot["cause"]=="SURRENDER"
              and combat["vacancy"] and lot["source"] in combat["info"]["defenders"],
              "HANDOFF_LOT")
        place = prison_n.relocate(combat["units"],p.dp.movement,[lot],paths[target])
        receipts.append([lot["source"],place])
        rows.append([lot["source"],place["at"],place["count"]])
    return episode["hash"],receipts,pool_p.initial(episode["before"]["units"],"CW",rows,p.dp.movement)


def _begin(p,key,episodes):
    check(type(key) is str and key in CASES,"POOL_ID")
    if key in ROUTES:
        source,placements,state = _from_combat(p,key,episodes)
    else:
        fate = _archive(p)
        source,placements = fate["hash"],[]
        roster,rows = corridor(key)
        state = pool_p.initial(roster,"AX",rows,p.dp.movement,layout=fate["initial"]["layout"])
    return dict(profile=PROFILE,id=key,parent=PARENT,source=source,placements=placements,
                initial=digest(state)),state


def _enter(s,donor,cell,lots):
    # The time and entry are a certified fixture boundary, not an extra
    # movement action sold to the captor. There must be just this lot.
    check(cell not in s["sites"] and not any(u["at"]==cell for u in s["units"].values())
          and not any(l["closing"]["phase"]=="FREE" and l["closing"]["at"]==cell
                      for l in lots),"ENTRY_OCCUPIED")
    u = s["units"][donor]
    check(u["side"]==s["captor"] and s["line"][donor]==u["toe"] and not u["engaged"]
          and escape_o._grid(s["layout"]).adjacent(u["at"],cell),"ENTRY_ACTOR")
    u["at"] = cell


def _escape(p,key,s,lots):
    i = len(lots)
    escaped = s["escapes"][i]
    contacts = sorted({u["at"] for u in s["units"].values() if u["side"]!=s["captor"]})
    cost = int(p.dp.movement["terrain"]["clear"][0])
    initial = escape_o.start(s["layout"],cost,contacts,escaped["at"],escaped["count"])
    entrant,orders = REMOTE.get(key,{}).get(escaped["id"],(None,[]))
    closing,events = initial,[]
    for j,(kind,args) in enumerate(orders):
        if kind=="ENTRY":
            check(j==len(orders)-1 and entrant and closing["at"]==args[0],"ENTRY_ORDER")
            _enter(s,entrant,closing["at"],lots)
        closing = escape_o.event(closing,kind,args)
        events.append(dict(kind=kind,args=args.copy(),state=closing))
    if key=="archive" and escaped["id"]=="origin":
        fate = _archive(p)
        expected = [{k:e[k] for k in ("kind","args","state")} for e in fate["events"]]
        check(_same([initial,events,closing],[fate["initial"],expected,fate["closing"]]),
              "ARCHIVE_RECAPTURE")
    if entrant:
        check(orders and orders[-1][0]=="ENTRY","ENTRY_MISSING")
        s = pool_p.recapture(s,i,closing,p.dp.movement)
    return s,lots+[dict(index=i,initial=initial,events=events,entrant=entrant,closing=deepcopy(closing))]


def balance(s,lots):
    groups = s["groups"]
    check(len(s["escapes"])==len(lots),"LOT_COUNT")
    for i,(e,r) in enumerate(zip(s["escapes"],lots)):
        z = r["closing"]
        check(r["index"]==i and e["count"]==z["initial"] and
              bool(z["recaptured"])==("child" in e),"LOT_HISTORY")
        if "child" in e:
            check(groups[e["child"]]["initial"]==z["recaptured"] and e["lost"]==z["lost"],
                  "LOT_REISSUE")
    totals = {k:sum(r["closing"][k] for r in lots) for k in ("lost","active","waiting","training")}
    issued = sum(g["initial"] for k,g in groups.items() if not k.startswith("R_"))
    held = sum(g["held"] for g in groups.values())
    check(held+sum(totals.values())==issued,"POOL_CONSERVATION")
    return totals|dict(initial=issued,held=held,guards=sum(sum(g["guards"].values()) for g in groups.values()),
                       reissued=sum(r["closing"]["recaptured"] for r in lots))

class Camp:
    def __init__(self,p,key,episodes):
        self._base,self._state = _begin(p,key,episodes)
        self._tip = digest(self._base)
        self._p,self._key,self._lock = p,key,RLock()
        self._events,self._lots,self._ids = [],[],set()

    @property
    def version(self):
        with self._lock:
            return len(self._events)

    def observe(self,actor):
        with self._lock:
            s = self._state
            check(type(actor) is str and actor==s["captor"],"POOL_ACTOR")
            own = {k:s["line"][k] for k,u in s["units"].items() if u["side"]==actor}
            return deepcopy(dict(groups=s["groups"],sites=s["sites"],line=own,version=self.version))

    def _apply(self,actor,action,args):
        state = pool_p.step(self._state,actor,action,args,self._p.dp.movement)
        lots = self._lots
        while len(lots)<len(state["escapes"]):
            state,lots = _escape(self._p,self._key,state,lots)
        balance(state,lots)
        return state,lots

    def candidates(self,actor):
        with self._lock:
            view = self.observe(actor)
            menu = []
            for k,g in sorted(view["groups"].items()):
                orders = [(a,[k]) for a in ("SETTLE","STOP","ABANDON")]
                for u,n in sorted(view["line"].items()):
                    orders.extend(("DETAIL",[k,u,j]) for j in range(1,n))
                    orders.extend(("RETURN",[k,u,j]) for j in range(1,g["guards"].get(u,0)+1))
                orders.extend((a,[k,h]) for a in ("MOVE","STEP") for h,_,_ in self._state["layout"])
                for action,args in orders:
                    try:
                        self._apply(actor,action,args)
                    except ValueError:
                        continue
                    menu.append(dict(action=action,args=args))
            return menu

    def submit(self,cmd,version,actor,action,args):
        with self._lock:
            check(type(version) is int and version==self.version,"VERSION")
            check(board.token(cmd) and cmd not in self._ids,"COMMAND")
            payload = deepcopy(args)
            after,lots = self._apply(actor,action,payload)
            event = dict(id=cmd,version=version,actor=actor,action=action,args=payload,
                         prev=self._tip,state=digest([after,lots]))
            event["hash"] = digest(event)
            self._state,self._lots,self._tip = after,lots,event["hash"]
            self._events.append(event)
            self._ids.add(cmd)
            return dict(id=cmd,version=self.version)

    def result(self):
        with self._lock:
            check(all(g["phase"] in ("EMPTY","SECURE") for g in self._state["groups"].values()),
                  "POOL_PENDING")
            r = self._base|dict(commands=self._events,state=self._state,lots=self._lots,
                                totals=balance(self._state,self._lots))
            return deepcopy(r|dict(hash=digest(r)))


def run(p,episodes,key):
    host = Camp(p,key,episodes)
    for i,(action,args) in enumerate(CASES[key]):
        host.submit("p"+str(i),i,host._state["captor"],action,args)
    return host.result()


def replay(p,episodes,row):
    try:
        host = Camp(p,row["id"],episodes)
        for e in row["commands"]:
            host.submit(e["id"],e["version"],e["actor"],e["action"],e["args"])
        check(_same(row,host.result()),"POOL_REPLAY")
        return row["hash"]
    except (TypeError,KeyError,IndexError,AttributeError,RecursionError) as exc:
        raise ValueError("POOL_SCHEMA") from exc
