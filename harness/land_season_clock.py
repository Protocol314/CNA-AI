"""BQ. Campaign-length weather histories with a second date and inventory check."""
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_catalog import index
from land_garrison import chart_sources
from land_mixed import _read
from land_siting import archive
from land_weather import settings
from land import engine, season_clock
from land.kernel import canonical,digest,require


_A = "d6438ff21e1395f22deb4f237556f9bd13b4ca98a91629365a3c2aaf42ddbee3"
_B = "7f865a323c45e7ddd193c1bdc9378076d58311f82d9e6fac0cb40e4ea21aecdc"
_AV = "6ca48877834c2c4708663a542cbfd33caef4689dcb19d7d729889f9daf60534c"


def raw():
    proof = chart_sources()
    a,b = [_read("p2-bq/dates-"+k,pin) for k,pin in zip("ab",(_A,_B),strict=True)]
    require(canonical(a) == canonical(b) and not a["diff"] and len(a["dates"]) == 111
            and a["locations"][0] != a["locations"][1] and not index("decisions",13)["D01"]["approved"],
            "BQ_READINGS")
    archived = archive("AV",_AV)[0]
    rules,second,local = settings()
    require(len(archived) == 111 and all(tag.endswith("CONFLICT") for gt,tag in archived[:-1])
            and archived[-1][1].endswith("DATE") and rules["weather"] == second["weather"],"BQ_PARENT")
    sites = {k:dict(section=k,kind="land",well=0,capacity=100,water=200,fuel=300)
             for k in "ABCDE"}
    sites["delta"] = dict(sites["E"],kind="delta")
    sites["off"] = dict(sites["A"],kind="outside")
    return dict(a,proof=digest([proof,_A,_B,_AV]),rules=rules,calendar=local["calendar"],
                sites=sites,initiative=["CW" if i%2 else "AX" for i in range(len(a["dates"])*3)])


def _verify(v,cp,end,trail):
    draws,faces = 0,v["rules"]["faces"]
    zones = v["rules"]["zones"]
    hot,wet = Counter(),set()
    rules = v["rules"]
    for i,(entry,sky) in enumerate(zip(cp["record"]["events"],trail,strict=True)):
        dice = []
        for x in entry["draws"]:
            raw = sha256(("land/v1/%d/%d"%(cp["seed"],draws)).encode()).digest()[0]
            ok = raw < (256//faces)*faces
            require(x == dict(index=draws,raw=raw,faces=faces,accepted=ok),"BQ_RANDOM")
            if ok:
                dice.append(raw%faces+1)
            draws += 1
        gt,os = divmod(i,3)
        row = cp["start"]["weeks"][gt]["selected"]
        code = 10*dice[0]+dice[1]
        kind, = (name for name,(lo,hi) in rules["weather"][row].items() if lo <= code <= hi)
        storm = kind in ("rain","sand")
        area = zones[dice[-1]-1] if storm else "ABCDE"
        require(len(dice) == 2+int(storm) and dice == sky["dice"] and entry["actor"] == v["initiative"][i]
                and sky["weather"] == kind and sky["area"] == area and sky["season"] == row
                and sky["date"] == [gt+1,os+1] and sky["mode"] == "DEV_ROW","BQ_ROLL")
        for k,p in v["sites"].items():
            if p["kind"] == "outside":
                continue
            if kind == "hot":
                hot[k] += 1
            if kind == "rain" and p["section"] in area:
                wet.add(k)
    for k,p in v["sites"].items():
        q = end["sites"][k]
        factor = Fraction(100-rules["loss"],100)**hot[k]
        require(q["well"] == (p["capacity"] if k in wet else p["well"])
                and all(Fraction(q[f]) == p[f]*factor for f in ("water","fuel")),"BQ_STORES")
    require(draws == cp["record"]["cursor"],"BQ_CURSOR")


def _exercise(v,policy):
    start = season_clock.opening(v,policy=policy,expected=digest(v))
    game = engine.Engine(season_clock.name,start,29)
    trace = []
    for i,actor in enumerate(v["initiative"]):
        if not game.candidates(actor):
            break
        game.submit("os"+str(i),i,actor,"determine",[])
        trace.append(game.observe(actor)["last"])
    cp,s = game.checkpoint(),game.state
    require(engine.restore(cp,expected=digest(cp)).record() == game.record()
            and not game.disposition().strict,"BQ_REPLAY")
    _verify(v,cp,s,trace)
    return [cp,trace,s["receipts"],s["phase"]]


def run():
    v = raw()
    text,alternate,common = (_exercise(v,k) for k in ("TEXT","EXAMPLE","COMMON"))
    rows = text[0]["start"]["weeks"]
    different = []
    for gt,(date,row) in enumerate(zip(v["dates"],rows,strict=True),1):
        week = date[1:]
        label, = (label for label,r in zip(("spring","summer","fall","winter"),v["seasons"],strict=True)
                  if (r[:2] <= week <= r[2:] if r[:2] < r[2:] else week >= r[:2] or week <= r[2:]))
        require(row["text"] == label and row["printed"] != label
                and (row["printed"] is None) == (gt == 111),"BQ_LABEL")
        if label != row["example"]:
            different.append(gt)
            require(week in (v["examples"][0][:2],v["examples"][1][2:]),"BQ_DELTA")
    require(len(different) == 4 and common[-1] == "UNRESOLVED"
            and len(common[1]) == (different[0]-1)*3
            and common[0]["record"]["cursor"] == sum(len(e["draws"]) for e in
                text[0]["record"]["events"][:len(common[1])])
            and all(x[-1] == "END" and len(x[1]) == 333
                    and x[1][-1]["date"] == [111,3] for x in (text,alternate)),"BQ_TERMINAL")
    records = [text,alternate,common]
    return dict(anchor=digest(records),weeks=len(rows),common=len(rows)-len(different),
                disputed=len(different),runs=[len(x[1]) for x in records],
                draws=[x[0]["record"]["cursor"] for x in records],
                verified=sum(len(x[1]) for x in records),approved=0),records
