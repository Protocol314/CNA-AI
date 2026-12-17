"""Re-submit one N interruption, preserving the fork, graph and random stream."""
from dataclasses import replace
from types import SimpleNamespace
import assign_n
import battle_n
import battle_o
from custody import check,digest
import game_m
import game_n
from source_o import PROFILE
from stage_k import cursor
import window_k


class Session(game_n.Session):
    def __init__(self,p,number,mode):
        check(type(number) is int and 1<=number<=len(p.halted) and mode in ("LOW","HIGH"),"FORK")
        old = p.halted[number-1]
        pack = SimpleNamespace(**(vars(p)|dict(mode=mode)))
        ident = f"retry_{number:03}_{mode}"
        super().__init__(pack,ident,old["name"],old["depth"])
        self._base.update(profile=PROFILE,mode=mode,number=number,interruption=digest(old))
        self._tip = digest(self._base)

    def _offers(self,actor):
        if self._stage=="REPEAT" and self._rounds:
            return [(a,v) for a,v in super()._offers(actor) if a=="END"]
        return super()._offers(actor)

    def _resolve(self):
        self._info = assign_n.info(self._units,self._targets,self._assignment,len(self._combats),
                                   removed=self._removed)
        self._battle,self._menu = battle_o.roll(self._p,self._seed,self._index,self._seg,
                                               self._units,self._info)
        self._index = self._battle["index_end"]
        self._window("CLAIM",cursor(self._edges[10]["after"]))

    def _process(self,e):
        if e["action"]!="CLAIM":
            super()._process(e)
            if self._final:
                self._final.pop("hash")
                self._final["prisoners"] = battle_n.prisoners(
                    *self._opening,self._rounds,self._units,self._removed)
                self._tip = self._final["hash"] = digest(self._final)
            return
        self._locks = self._locks|{e["actor"]:e["args"]}
        if len(self._locks)<2:
            return
        old = self._seg
        self._seg,self._units,self._removed = battle_o.post(
            self._p,self._grid,old,self._units,self._removed,self._info,self._battle,self._locks)
        remaining = tuple(k for k in old.obligations if k not in self._info["defenders"])
        self._seg = replace(self._seg,obligations=remaining)
        detail = dict(info=self._info,battle=self._battle,claims=self._locks,
                      units=self._units,removed=self._removed)
        self._combats = self._combats+[detail]
        if len(self._combats)<len(self._targets):
            check(self._battle["surrender"]!=["AX"],"UNRESOLVED_VACANCY_RP")
            self._resolve()
        else:
            self._settled()


def resume(p,number,mode="LOW"):
    host = Session(p,number,mode)
    old = p.halted[number-1]
    for e in old["commands"]:
        check(e["node"]==host._cursor.node and e["graph_version"]==host._cursor.version,"WINDOW")
        host.submit(e["id"],e["version"],e["actor"],e["action"],e["args"])
    check(host._index==old["index"] and host._base["source"]==old["source"],"RETRY_STATE")
    host.submit("o"+str(host.version),host.version,old["actor"],**old["rejected"])
    return host


def run(p,number,mode="LOW",*,reverse=False,last=False):
    host = resume(p,number,mode)
    for _ in range(2):
        if host._stage!="CLAIM":
            break
        for side in (("CW","AX") if reverse else ("AX","CW")):
            command = host.candidates(side)[-1 if last else 0]
            host.submit("o"+str(host.version),host.version,side,**command)
    check(host._stage=="REPEAT","UNSETTLED")
    return game_m.play(host,[],reverse=reverse)


def replay(p,row):
    try:
        host = resume(p,row["number"],row["mode"])
        check(window_k._same(host._events,row["commands"][:len(host._events)]),"PREFIX")
        for e in row["commands"][len(host._events):]:
            host.submit(e["id"],e["version"],e["actor"],e["action"],e["args"])
        check(window_k._same(host.result(),row),"REPLAY")
        return row["hash"]
    except (KeyError,IndexError,TypeError,AttributeError,RecursionError) as exc:
        raise ValueError("SCHEMA") from exc
