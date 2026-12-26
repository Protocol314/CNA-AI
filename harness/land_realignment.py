"""CL. Compare dated HQ capacities with AO and enumerate possible removals."""
from collections import Counter
from fractions import Fraction
from itertools import combinations, combinations_with_replacement
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_availability import _BM
from land_garrison import raw,_test_limit
from land_siting import archive
from land_terrain import _tables
from land import availability, engine, realignment
from land.kernel import digest, require


_BN = "db7d38b94f333c841a2e55fe0d2726fa1f41340e79fcc95bd761b9a08e960fca"
_CK = "7f14d99a1e8dd025557c8de4938f29c63f4e08ea266bb9e9b28123fdaddefe1b"
_TYPES = ("tank","gun","recce","infantry","other")


def _first(kinds,chart):
    for count in range(len(kinds)+1):
        for dropped in combinations(range(len(kinds)),count):
            survivors = [s for j,s in enumerate(kinds) if j not in dropped]
            if (len(survivors)<=chart[1] and all(n is None or survivors.count(k)<=n
                        for k,n in zip(_TYPES,chart[2:]+[None],strict=True))):
                return ["trial"+str(j) for j in dropped]
    raise ValueError("CL_SUBSET")


def _trial(v,policy,removed,rules):
    people = {k:dict(cpa=18,spent="0",cohesion=0,training=False)
              for k in [v["base"],*v["units"]]}
    source = dict(post=v,policy=policy,rules=rules,people=people)
    result = realignment.rehearse(source,removed,expected=digest(source))
    cp = result["bundle"]
    h = engine.restore(cp,expected=digest(cp))
    require(not h.disposition().strict and h.record()["cursor"]==0 and h.state["done"]
            and result["after"]["minimum"]==0 and not result["approved"]
            and h.version==len(removed)+1,"CL_REPLAY")
    for k,u in h.state["units"].items():
        count = len(removed) if k==v["base"] else int(k in removed)
        require(Fraction(u["spent"])==count*rules["detach"] and not u["cohesion"],"CL_PRICE")
        if count and k!=v["base"]:
            require(u["attached"] is None,"CL_NOT_REMOVED")
    return cp


def _combinations(base,rules):
    for size in range(max(c[1] for c in base["chart"])+2):
        for kinds in combinations_with_replacement(_TYPES,size):
            units = {k:dict(base["units"][k],attached=base["base"]) for k in base["assigned"]}
            for i,kind in enumerate(kinds):
                key = "trial"+str(i)
                units[key] = dict(physical=key,assigned=None,attached=base["base"],site=base["site"],
                                  side="CW",level="battalion",kind=kind)
            v = base | dict(units=units)
            choices = {}
            for policy,chart in zip(("TABLE","UNIT"),v["chart"],strict=True):
                a = realignment.audit(v,v["shift"]+[0],policy=policy,expected=digest(v))
                choice = _first(kinds,chart)
                require(a["minimum"] == len(choice)
                        and (not choice)==_test_limit(v,kinds,chart)==(a["result"]=="WITHIN"),
                        "CL_MINIMUM")
                choices[policy] = choice
            common = realignment.audit(v,v["shift"]+[0],policy="AGREE",expected=digest(v))
            status = common["result"]
            require((status=="UNRESOLVED") == (bool(choices["UNIT"])!=bool(choices["TABLE"])),
                    "CL_PREVIOUS")
            checkpoint = (_trial(v,"UNIT",choices["UNIT"],rules)
                          if not choices["TABLE"] and choices["UNIT"] else None)
            yield dict(kinds=list(kinds),minimum=choices,bundle=checkpoint,status=status)


def _links(v):
    after = v["dissolve"]+[1]
    history = realignment.exit_post(v,after,cause="DISBAND",lost=[],expected=digest(v))
    require(history["held"]==v["assigned"] and not history["independent"]
            and history["cost"] is None,"CL_RETIREMENT")
    evidence = archive("CK",_CK)[0]
    pair = evidence["context"]["pair"]
    require(len(pair)==2 and set(pair)<=set(history["detached"]),"CL_COHORT")
    bundle,log,away = archive("BM",_BM)[0]
    book = bundle["start"]["source"]
    trial = dict(book=book,changes=evidence["direct"])
    summaries = availability.compare(trial,expected=digest(trial))
    checks = []
    for uid in pair:
        require(book["units"][uid]["faces"] == [v["units"][uid]["physical"]]
                and not history["survivors"][uid]["attached"]
                and not history["survivors"][uid]["assigned"]
                and summaries[uid].at(v["dissolve"])=="PRESENT","CL_SURVIVOR")
        out,back = [entry for entry in book["events"] if entry["target"]==uid]
        require(v["dissolve"] < out["at"] < back["at"] and
                summaries[uid].at(out["at"])=="AWAY" and
                summaries[uid].at(back["at"])=="PRESENT" and back["prior"]==[out["id"]],
                "CL_SERVICE")
        checks.append([uid,out["id"],back["id"]])
    hypothetical = []
    for count in range(len(v["units"])+1):
        for losses in combinations(sorted(v["units"]),count):
            q = realignment.exit_post(v,v["shift"]+[1],cause="ELIMINATED",
                                      lost=list(losses),expected=digest(v))
            require(set(q["independent"])==set(v["assigned"])-set(losses) and
                    set(q["survivors"])==set(v["units"])-set(losses)
                    and not q["held"] and not q["approved"],"CL_HYPOTHESIS")
            hypothetical.append([list(losses),digest(q)])
    return dict(exit=history,service=checks,loss=hypothetical)


def run():
    v,prior,summary = archive("BN",_BN)
    require(v == raw(),"CL_PARENT")
    cut = v["dissolve"]+[1]
    windows = 0
    pin = digest(v)
    for at,g in prior:
        out = realignment.audit(v,at,policy="AGREE",expected=pin)
        windows += len(g["findings"])==2
        require(g["capacity"] == out["result"] == ("INACTIVE" if at>=cut else "WITHIN"),
                "CL_HISTORICAL")
    full = _tables()[0]
    rules = {k:full[k] for k in ("attach","detach","collapse","bonus_limit",
                                  "vacate_gain","idle_gain","static_cpa")}
    real = [_trial(v,p,[],rules) for p in ("UNIT","TABLE")]
    checks = _links(v)
    records = list(_combinations(v,rules))
    kind = Counter(r["status"] for r in records)
    require(dict(kind)==summary,"CL_CONSENSUS")
    cp = [r["bundle"] for r in records if r["bundle"]]
    counts = Counter(str(len(t["record"]["events"])-1) for t in cp)
    log = [dict(profiles=real,links=checks),*records]
    return dict(combinations=len(records),boundaries=windows,counts=dict(kind),
                adjusted=len(cp),sizes=dict(counts),prior_excess=kind["UNRESOLVED"]-len(cp),
                commands=sum(len(t["record"]["events"]) for t in cp+real),
                cohorts=len(checks["service"]),elimination_trials=len(checks["loss"]),
                unconfirmed=len(checks["exit"]["held"]),strict_grants=0,anchor=digest(log)),log
