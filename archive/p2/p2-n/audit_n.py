"""Check split locks, target-specific combat and prisoner balances from journal inputs."""
import audit_l
from audit_m import _pairs,_move,_declare
import check_battle_n
import check_post_n
import check_post_m
from custody import check,digest
import phase
from source_n import PROFILE
from window_k import _same
import window_m
from dataclasses import asdict
import re


class _Journal(audit_l._Commands):
    """Reuse the L command verifier with a new fork and a variable length."""
    def __init__(self,row,start):
        self.events = row["commands"]
        # Three terminal commands. Each round adds three CW decisions and
        # at most one joint assignment and two joint claims on this board.
        n = len(row["rounds"])
        check(type(self.events) is list and 3+3*n<=len(self.events)<=3+9*n,"FORK_COUNT")
        self.i,self.start,self.used = 0,start,set()
        self.tip = digest([PROFILE,row["id"],row["name"],row["depth"],row["source"]])

    def cw_order(self):
        # Inspect only the proposed target for each CW counter. accept()
        # checks both owners' complete payloads and order in this window.
        first,second = self.events[self.i:self.i+2]
        return (first if first["actor"]=="CW" else second)["args"]


def _fork(p,row):
    name,depth = row["name"],row["depth"]
    check(_same(row["profile"],PROFILE) and type(row["id"]) is str
          and re.fullmatch("[a-zA-Z0-9_-]{1,40}",row["id"])
          and type(name) is str and name in p.sources
          and type(depth) is int and 1<=depth<=3,"FORK_PROFILE")
    episode,seed = p.sources[name]
    check(episode["id"]==name and episode["hash"]==audit_l._hash(episode)
          and _same(row["source"],episode["hash"]),"FORK_SOURCE")
    previous = episode["rounds"][depth-1]
    # Before the chosen L repeat decision, including its stage engagement.
    at = phase.Cursor(1,"REPEAT",35+13*(depth-1),1,"AX","AX","CW",depth,7,phase.BOTH)
    check(_same(previous["edges"][9]["after"],asdict(at)|dict(engaged=list(phase.BOTH))),
          "FORK_CURSOR")
    live,dead = previous["units"],previous["removed"]
    return at,seed,(live,dead,previous["battle"]["index_end"],_pairs([previous["info"]],live))



def _lock(units,report,targets,journal,version):
    if not targets:
        return {}
    cw = {k:u["toe"] for k,u in units.items() if u["side"]=="CW" and
          any(u["at"] in report["origins"][t] for t in targets)}
    ax = [[k,u["at"],"CLOSE",u["toe"]] for k,u in sorted(units.items())
          if u["side"]=="AX" and u["at"] in targets]
    proposed = journal.cw_order()
    check(type(proposed) is list and len(cw)<=len(proposed)<=2*len(cw),"LOCK_COUNT")
    shares = {t:{} for t in targets}
    previous = ("","")
    for r in proposed:
        check(type(r) is list and len(r)==4,"LOCK_ROW")
        k,t,role,n = r
        check(type(k) is type(t) is str and (k,t)>previous and k in cw and t in shares
              and role=="CLOSE" and type(n) is int and 0<n<=cw[k]
              and units[k]["at"] in report["origins"][t],"LOCK_MEMBER")
        if k==previous[0]:
            check(check_post_m._distance(previous[1],t)==1,"LOCK_FAN")
        previous = k,t
        cw[k] -= n
        shares[t][k] = n
    check(not any(cw.values()) and all(shares.values()),"LOCK_TOE")
    journal.accept("ASSIGN","III.G.3.d",version+9,CW=proposed,AX=ax)
    return {t:dict(target=t,attackers=sorted(a),defenders=[k for k,h,*_ in ax if h==t],
                   origins=sorted({units[k]["at"] for k in a}),
                   shares=a|{k:n for k,h,_,n in ax if h==t}) for t,a in shares.items()}


def _claims(units,info,battle,actual):
    choices = {}
    for side in phase.BOTH:
        for plan in check_battle_n.choices(units,info,battle,side):
            rows = list(map(list,plan))
            if _same(actual[side],rows):
                choices[side] = rows
                break
    check(len(choices)==2 and _same(actual,choices),"FORK_CLAIMS")
    return choices


def _round(p,seed,journal,at,state,r):
    live,dead,index,pairs = state
    rules,version = p.dp.movement,at.version
    journal.accept("AGAIN","REPEAT",version,CW=[])
    orders,targets = r["orders"],r["targets"]
    live,moves,report = _move(live,rules,orders,pairs)
    journal.accept("MOVE","III.G.1",version+2,CW=orders)
    _declare(report,targets)
    journal.accept("DECLARE","III.G.3",version+4,CW=targets)
    locks = _lock(live,report,targets,journal,version)
    combats = r["combats"]
    check(type(combats) is list and len(combats)==len(targets),"FORK_COMBATS")
    paid = set()
    for target,c in zip(targets,combats):
        original = locks[target]
        active = [k for k in original["attackers"] if k in live]
        check(active,"UNRESOLVED_VACANCY")
        origins = sorted({live[k]["at"] for k in active})
        prepaid = sorted(k for k,u in live.items() if u["at"] in paid.intersection(origins))
        shares = {k:min(live[k]["toe"],n) for k,n in original["shares"].items() if k in live}
        info = original|dict(attackers=active,origins=origins,prepaid=prepaid,shares=shares)
        battle = check_battle_n.read(p,seed,index,live,info)
        check(target==targets[-1] or battle["surrender"]!=["AX"],"UNRESOLVED_VACANCY_RP")
        claims = _claims(live,info,battle,c["claims"])
        journal.accept("CLAIM","III.G.3.f",version+11,**claims)
        live,dead = check_post_n.post(live,dead,info,battle,claims,rules)
        check(_same(c,dict(info=info,battle=battle,claims=claims,units=live,removed=dead)),
              "FORK_COMBAT")
        index = battle["index_end"]
        paid.update(origins)
    at = window_m.audit(p.dp.graph,at,"combat" if targets else "quiet",r["edges"])
    check(_same(r,dict(orders=orders,moves=moves,report=report,targets=targets,
                       combats=combats,edges=r["edges"])),"FORK_ROUND")
    return at,(live,dead,index,_pairs(locks.values(),live))


def _read(p,row):
    check(type(row) is dict and row.keys()=={"id","profile","name","depth","source","rounds",
          "tail","finish","before","closing","commands","hash","prisoners"},"FORK_SCHEMA")
    rounds = row["rounds"]
    check(type(rounds) is list and len(rounds)<=32,"FORK_LIMIT")
    at,seed,state = _fork(p,row)
    opening = state[:2]
    journal = _Journal(row,at.version)
    for i,r in enumerate(rounds):
        at,state = _round(p,seed,journal,at,state,r)
        if i+1<len(rounds):
            check(r["targets"] and len({u["side"] for u in state[0].values()})==2
                  and not any(c["battle"]["surrender"]==["AX"] for c in r["combats"]),"AFTER_END")
    live,dead,index,_ = state
    check(_same(row["before"],dict(units=live,removed=dead)),"FORK_BEFORE")
    journal.accept("END","REPEAT",at.version,CW=[])
    at = window_m.audit(p.dp.graph,at,"end",row["tail"])
    closing = check_post_m.close(live,p.dp.movement)
    journal.accept("ORGANIZE","III.C.1",at.version,AX=[],CW=[])
    check(journal.i==len(journal.events),"FORK_EXTRA")
    finish = audit_l._finish(p.dp.graph,at)
    check(_same(row["finish"],finish),"FORK_FINISH")
    check(_same(row["closing"],dict(units=closing,removed=dead,index=index,
                                     cursor=finish["after"])),"FORK_CLOSING")
    ledger = check_post_n.ledger(*opening,rounds,closing,dead)
    check(_same(row["prisoners"],ledger),"PRISONER_LEDGER")
    check(_same(row["hash"],audit_l._hash(row)),"FORK_HASH")
    return row["hash"]


def verify(p,row):
    """Verify one JSON journal against source_n.load(), returning the final hash."""
    try:
        return _read(p,row)
    except (KeyError,TypeError,AttributeError,IndexError,ArithmeticError,RecursionError) as exc:
        raise ValueError("FORK_SCHEMA") from exc



def retry(p,row):
    """Prove that an N result actually re-submitted the interrupted M command."""
    key = row["id"]
    if key in ("price","surrender"):
        old = next(r for r in p.parent["stops"] if r["id"]==key)
        parent = next(e for e in p.parent["episodes"] if e["hash"]==old["source"])
        prefix = parent["commands"][:-3]+old["commands"]
        actor = "CW"
    else:
        check(re.fullmatch("held[1-8]",key),"RETRY_ID")
        parent = old = p.halted[int(key[-1])-1]
        prefix,actor = old["commands"],old["actor"]
    check((row["name"],row["depth"],row["source"])==
          (parent["name"],parent["depth"],parent["source"]),"RETRY_FORK")
    receipt = lambda e: {k:v for k,v in e.items() if k not in ("prev","hash")}
    commands = row["commands"]
    check(_same(list(map(receipt,commands[:len(prefix)])),list(map(receipt,prefix)))
          and len(commands)>len(prefix),"RETRY_HISTORY")
    event = commands[len(prefix)]
    check(event["actor"]==actor and _same(dict(action=event["action"],args=event["args"]),
                                          old["rejected"]),"RETRY_COMMAND")
    index = sum(e["action"]=="CLAIM" for e in prefix)//2
    attempts = [c for r in row["rounds"] for c in r["combats"]]
    if event["action"]=="CLAIM":
        index += 1
    battle = attempts[index]["battle"]
    check(battle["index_start"]==old["index"],"RETRY_STREAM")
    return dict(id=key,previous=digest(old),reason=old["reason"],offset=len(prefix),
                index=battle["index_start"],result=row["hash"],status="DEV_REPLAYED")


def transfers(p,episodes,rows):
    """Only a sealed REPEAT or the authenticated first combat can supply a party."""
    import check_prison_n as other
    rules = p.dp.movement
    check([r["id"] for r in rows]==["offer_cw","offer_ax","offer_wait","forced","ordinary"],
          "TRANSFER_COUNT")
    for row in rows:
        source,commands = row["source"],row["commands"]
        name = source["name"]
        if row["id"].startswith("offer_"):
            offer,place = commands
            parent = p.sources[name][0]
            depth = source["depth"]
            check(type(depth) is int and 1<=depth<=3,"TRANSFER_DEPTH")
            old = parent["rounds"][depth-1]
            edge = old["edges"][9]["after"]
            check(edge["node"]=="REPEAT" and _same(source,dict(name=name,depth=depth,
                  version=edge["version"],parent=parent["hash"])),"TRANSFER_WINDOW")
            check(offer.keys()=={"actor","action","args"} and offer["action"]=="SURRENDER"
                  and type(offer["args"]) is list and len(offer["args"])==2,"TRANSFER_COMMAND")
            posted = other.voluntary(old["units"],old["removed"],rules,offer["actor"],*offer["args"])
            live = posted["units"]
        else:
            place, = commands
            parent = next(e for e in episodes if e["id"]==name)
            check(_same(source,dict(name=name,parent=parent["hash"])),"TRANSFER_SOURCE")
            combat = parent["rounds"][0]["combats"][0]
            live = combat["units"]
            posted = dict(lots=[z for z in parent["prisoners"]["lots"] if
                                z["round"]==1 and z["target"]==combat["info"]["target"]])
        check(_same(posted,row["transfer"]) and place.keys()=={"actor","action","args"}
              and place["action"]=="PLACE" and place["actor"]==posted["lots"][0]["captor"],
              "TRANSFER_OWNER")
        result = other.relocate(live,rules,posted["lots"],place["args"])
        check(_same(result,row["placement"]) and row["status"]=="GUARD_PENDING"
              and row["profile"]==PROFILE and row["hash"]==audit_l._hash(row),"TRANSFER_END")
