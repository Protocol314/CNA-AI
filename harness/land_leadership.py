"""DC. Reconcile a dated reinforcement, command table and presence clock."""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_catalog import LOCAL,_raw,index
from land_garrison import chart_sources
from land_mixed import _read
from land_terrain import _tables
from land import engine,leadership as m
from land.kernel import canonical,digest,require
from tests_land.test_leadership import rules,scene,mission,frame,watch,send


_A = "71dec2d94d84b05abc3f7a5fdc4e256d171884ee4ca3aa7febc82f7a51a1bff7"
_B = "b53c2224cc53a66368a26e28eca8653404ea8b4eb720382f9fdbf19a6537b981"
_AU = "6dd485c92ded1fafd8af1ddb5b6d2ff33823d7bd290a3cbba352dab60611c73e"
_RAIDERS = "59699124b750c559eaedd42559b5f00cfd16fe0fcef36f0d1b3046e7852262d6"
_LINKS = "19e3e4fc529a4427380864a4a2106e11f4c7c07cfe370e4d773e8d3776d89bb9"


def inputs():
    a,b = [_read("p2-dc/"+k,p) for k,p in (("first",_A),("second",_B))]
    x,y = a["values"],b["values"]
    require(a["reader"]=="first" and b["reader"]=="second"
            and x.pop("xref")==y.pop("clause")=="27.64"
            and x.pop("clause")==y.pop("heading")=="27.6"
            and canonical(x)==canonical(y) and x["procedure"]=="27.63"
            and x["chart"]=="27.54" and x["guard"]=="EITHER"
            and x["except"]=="LRDG" and x["truck"]=="M"
            and all(x[k] for k in ("entire","ignore","empty_dies"))
            and not any(x[k] for k in ("stack","combat","offmap"))
            and x["bounds"][1]+x["morale_bonus"]==x["boosted"],"DC_READING")
    au = _read("p2-au/command-a",_AU)
    cap = _read("p2-au/reader-a",_RAIDERS)
    require(cap==_read("p2-au/reader-b",_RAIDERS),"DC_LIMIT")
    x["allowance"]=cap["allowance"]
    t = _tables()[0]
    require(all(x[k]==au[k] for k in ("faces","absent_sum","absent_initiative","cpa_bonus",
                "morale_bonus","campaign_limit","scenario_limit","rommel","rommel_cost","temporary"))
            and x["cw"]==t["cw"] and x["faces"]==t["faces"]
            and x["ax"]==[t["ax"][k] for k in ("leader","german","other")],"DC_EARLIER")
    links = {r["id"]:r for r in map(json.loads,
             _raw(LOCAL/"p2-a/review-001/links-001.jsonl",_LINKS).splitlines())}
    k = "SEP-037-1"
    link,ref = links[k],index("register",13)[k]
    require(link["index_case"]=="17.28" and link["source"]=="errata-1979-09:2"
            and link["base"]=="land-rules:27" and link["status"]==ref["status"]=="SUPPORTED"
            and not link["applied_private"] and not ref["applied"]
            and ref["strict"]=="UNRESOLVED" and index("dispositions",13)[k]["population"]=="UNAPPROVED",
            "DC_CAP")
    c, = (r for r in index("contexts").values() if r["locator"]==["charts-axis",2,2,1])
    ref, = c["mentions"]
    key, = c["events"]
    mention,event = index("mentions")[ref],index("events")[key]
    oa, = (r for r in index("oa").values() if r["locator"]==["charts-axis",21,3,1])
    who = index("subjects")[oa["subject"]]
    face = index("faces")[who["entry"]["face"]]
    require(c["at"]==x["at"]==oa["at"]==event["at"]==mention["at"]==who["entry"]["at"]
            and c["side"]==mention["side"]==event["side"]==oa["side"]=="AX"
            and mention["role"]=="NAMED" and mention["status"]=="LINK" and event["kind"]=="arrive"
            and event["mention"]==ref and mention["row"]==event["row"]==c["id"]
            and event["subject"]==mention["subject"]==oa["subject"]==face["a"]==face["b"]==face["subject"]
            and mention["key"]==oa["key"]==who["key"] and oa["role"]=="PRIMARY" and not oa["uncertain"]
            and who["entry"]["basis"]=="CORROBORATED" and who["entry"]["start"]==key
            and face["primary"] and face["status"]=="AGREE" and face["position"]==[2,16,11]
            and not event["applied"] and event["strict"]=="UNRESOLVED","DC_LINK")
    proof = digest([chart_sources(),_A,_B,_AU,_RAIDERS,_LINKS,c,mention,event,oa,face,who])
    return dict(proof=proof,arrival=c["at"],id=who["id"],
                rules={k:x[k] for k in rules()}|{"ax":t["ax"]})


def _stream(seed,raw):
    while True:
        i = len(raw)
        n = sha256(f"land/v1/{seed}/{i}".encode()).digest()[0]
        raw.append(dict(index=i,raw=n,faces=6,accepted=n<252))
        if n<252:
            yield n%6+1


def _initiative(stream,ax,cw):
    scores = []
    for _ in range(128):
        first,last = ax+next(stream),cw+next(stream)
        scores.append([first,last])
        if first!=last:
            return scores,"AX" if first>last else "CW"
    raise ValueError("DC_TIES")


def _cw(r,gt):
    n, = (score for a,b,score in r["cw"] if a<=gt<=b)
    return n


def _verify(h,raw):
    c = h.checkpoint()
    record = c["record"]
    require(record["cursor"]==len(raw)
            and raw==[x for e in record["events"] for x in e["draws"]],"DC_RANDOM")
    if h.state["phase"]=="CLOSED":
        out = m.release(c,expected=digest(c))
        require(not out["strict"] and not out["ranked"] and out["turns"]==h.state["turns"],"DC_RELEASE")
    else:
        require(h.state["phase"]=="UNRESOLVED"
                and engine.restore(c,expected=digest(c)).state==h.state,"DC_STOP")
    return c


def _calendar(root,seed,entry):
    raw,rows = [],[]
    stream = _stream(seed,raw)
    gt0,os = root["arrival"]
    r = root["rules"]
    german = [gt>=gt0 for gt in range(1,112)]
    v = scene(**root,entry=entry,first=1,last=111,german=german,preset="CW")
    h = engine.Engine(m.name,m.opening(v,expected=digest(v)),seed)
    counts = Counter()
    for gt in range(1,112):
        dice = [next(stream),next(stream)] if entry and gt>entry[0] else []
        present = bool(dice) and sum(dice)!=r["absent_sum"]
        ax = r["ax"]["leader" if present else "german" if german[gt-1] else "other"]
        if dice and not present:
            ax = r["absent_initiative"]
        cw = _cw(r,gt)
        scores,winner = _initiative(stream,ax,cw) if gt>1 else ([],"CW")
        rows.append(dict(gt=gt,present=present,dice=dice,ratings=dict(AX=ax,CW=cw),
                         reduced=False,scores=scores,winner=winner))
        send(h)
        counts["checks"]+=bool(dice)
        counts["away"]+=bool(dice) and not present
        counts["ties"]+=max(0,len(scores)-1)
    require(canonical(h.state["turns"])==canonical(rows),"DC_CLOCK")
    return _verify(h,raw),dict(counts)


def _seeds(root):
    pairs = {}
    r = root["rules"]
    gt = root["arrival"][0]
    for seed in range(10000):
        raw = []
        stream = _stream(seed,raw)
        _initiative(stream,r["ax"]["german"],_cw(r,gt))
        pair = next(stream),next(stream)
        pairs.setdefault(pair,seed)
        if len(pairs)==36:
            return [pairs[k] for k in sorted(pairs)]
    raise ValueError("DC_PAIR_COVERAGE")


def _sample(root,seed,policy,cover,empty,personal):
    gt,os = root["arrival"]
    raw = []
    stream = _stream(seed,raw)
    r = root["rules"]
    credit = 0 if empty else 1
    raid = mission(os,gt,left=credit+r["rommel_cost"],personal=personal,
                   combat=cover=="unit",hq=cover=="post")
    w = watch(gt+1,1,units={"u":[8,r["bounds"][1]],"v":[7,0]},
              frames=[frame(),frame(contact="u",approach="OTHER")])
    v = scene(**root,entry=root["arrival"],first=gt,last=gt+3,guard=policy,raids=[raid],escorts=[w])
    h = engine.Engine(m.name,m.opening(v,expected=digest(v)),seed)
    first,winner = _initiative(stream,r["ax"]["german"],_cw(r,gt))
    send(h)
    require(h.state["turns"][0]["scores"]==first and h.state["turns"][0]["winner"]==winner,
            "DC_FIRST")
    send(h,"RAID")
    dice = [next(stream),next(stream)]
    total = sum(dice)+int(personal)
    tag = r["rommel"][total-2] if total<=12 else None
    ambiguous = tag=="guard" and not empty and not cover and policy=="COMMON"
    lost = empty or (None if ambiguous or tag is None else tag=="guard" and (bool(cover) or policy=="SELF"))
    expected = dict(at=root["arrival"],team=raid["team"],dice=dice,total=total,left=credit,lost=lost,tag=tag)
    require(h.state["attempts"]==1 and canonical(h.state["raids"])==canonical([expected])
            and h.state["dead"]==([raid["team"]] if lost else []),"DC_OUTCOME")
    if ambiguous or tag is None:
        reason = "UNRESOLVED_DC_GUARD" if ambiguous else "UNRESOLVED_DC_TABLE"
        require(h.state["reason"]==reason and not h.candidates("AX"),"DC_REASON")
        return _verify(h,raw),reason
    for turn in range(gt+1,gt+4):
        send(h)
        row = h.state["turns"][-1]
        dice = [] if tag=="permanent" else [next(stream),next(stream)]
        here = bool(dice) and sum(dice)!=r["absent_sum"]
        reduced = tag=="temp" and turn<=gt+r["temporary"]
        ax = r["ax"]["leader"] if here and not reduced else r["absent_initiative"]
        scores,winner = _initiative(stream,ax,_cw(r,turn))
        require(row["scores"]==scores and row["winner"]==winner and row["dice"]==dice
                and row["present"]==here and row["reduced"]==reduced,"DC_DURATION")
        if turn==gt+1:
            post, = h.state["escorts"]
            effect = post["effects"][1]
            require(post["maximum"]=={"u":8+int(here)*r["cpa_bonus"],"v":7}
                    and effect["morale"]==({"u":r["bounds"][1]+r["morale_bonus"]} if here else {})
                    and effect["react"]==effect["retreat_zoc"]==here,"DC_ESCORT")
    require(not h.state["pending"] and h.state["removed"]==(tag=="permanent"),"DC_FINAL")
    return _verify(h,raw),tag


def run():
    root = inputs()
    gt,os = root["arrival"]
    records,clocks = [],[]
    for entry in (None,[gt,os],[gt+2,1]):
        cp,stats = _calendar(root,17,entry)
        records.append(cp)
        clocks.append(stats)
    sums = Counter()
    settings = (("COMMON","",False),("SELF","",False),("OTHER","",False),
                ("COMMON","unit",False),("COMMON","post",False),("COMMON","",True))
    for seed,personal,opts in product(_seeds(root),(False,True),settings):
        cp,tag = _sample(root,seed,*opts,personal)
        sums[tag]+=1
        records.append(cp)
    return dict(clocks=clocks,turns=111*len(clocks),raids=sum(sums.values()),results=dict(sums),
                commands=sum(len(c["record"]["events"]) for c in records),
                draws=sum(c["record"]["cursor"] for c in records),strict_grants=0,
                anchor=digest(records)),records
