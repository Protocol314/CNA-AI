"""CD. Reconcile a dated BN roster with AP charges under constructed losses."""
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_garrison import raw
from land_training import _read
from land import engine, garrison, hierarchy, vacancies
from land.kernel import digest, require
from tests_land.test_refit import stage


def _resolve():
    a = _read("a","7f459fbc82591e292f827f605934b3a4267035c8a00ffbf0b1335dadef9c0395")
    b = _read("b","f29e0c924f0bdbcae94cbd7a66a2a10dd870b13843c1acd6af94c6b4fe5be241")
    require(a == b,"CD_AP")
    items = []
    for reader,pin in (("first","f763a8d3c2a9904c90b8a98823108d02bbaa1047f016e9398af9b11c89e4cb74"),
                       ("second","6e3443ed42adb27b474ad9bca8ad785ff7f8b6fb8b5f58ade06c1eb215ea5539")):
        path = Path(__file__).resolve().parents[1]/"reference_pack/.local/p2-cd"/(reader+".json")
        data = path.read_bytes()
        require(sha256(data).hexdigest() == pin,"CD_PIN")
        item = json.loads(data)
        require(item["reader"] == reader,"CD_READER")
        items.append(item["values"])
    x,y = items
    require(x == y and x.keys() == {"small","required","hq_points","block","cost"}
            and all(a[k] == x[k] for k in x if k != "small"),"CD_AGREEMENT")
    return a,x["small"]


def _build(src,rates,small,hq,states):
    sample = stage()
    base,members = src["base"],src["assigned"]
    rules = sample["rules"] | rates
    site = src["site"]
    units = {k:sample["units"]["i"] | u | dict(at=site,steps=3)
             for k,u in sorted(src["units"].items())}
    units[base] = sample["units"]["h"] | dict(at=site,physical=src["physical"])
    lot = sample["points"]["r"] | dict(to=base,at=site,progress=rates["periods"]["infantry"])
    missing = {}
    if hq != "intact":
        missing[base] = hq
        units[base]["steps"] = 0
    for k,status in zip(members,states,strict=True):
        u = units[k]
        if status in ("combat","attrition"):
            u["steps"] = 0
            if status == "attrition":
                u["maximum"] = small[1]
            missing[k] = status
        elif status == "withdrawn":
            u["withdrawn"] = True
        elif status in ("reassigned","attached"):
            units["peer"] = sample["units"]["h"] | dict(at=site,physical="other")
            u["assigned" if status == "reassigned" else "attached"] = "peer"
    return dict(base=base,actor="CW",at=src["shift"],members=members,units=units,
                points={"lot":lot},rules=rules,node="III.C.1",cause=missing,small=small)


def _exercise(src,rates,small,hq,states):
    v = _build(src,rates,small,hq,states)
    base,members = src["base"],src["assigned"]
    opening = vacancies.opening(v,expected=digest(v))
    h = engine.Engine(vacancies.name,opening,0)
    available = sorted(set(src["units"])-set(members))
    def submit(op,*args):
        h.submit(str(h.version),h.version,"CW",op,list(args))
    reason = ("UNRESOLVED_CD_LOSS" if hq == "breakdown" else
              "UNRESOLVED_CD_FRAME" if hq != "intact" and
              set(states) & {"withdrawn","reassigned"} else "")
    require(opening["reason"] == reason,"CD_STOP")
    if reason:
        require(not h.candidates("CW") and not h.version,"CD_BLOCK")
    else:
        count = states.count("present")
        ratio = rates["required"]
        alive = hq == "intact"
        rebuild = not alive and count*ratio[1] >= len(members)*ratio[0]
        survivors = [k for k,status in zip(members,states,strict=True) if status == "present"]
        require(opening["eligible"] == survivors and
                (["REBUILD",["lot"]] in h.candidates("CW")) == rebuild,"CD_THRESHOLD")
        vacancies_for = [k for k,status in zip(members,states,strict=True)
                         if status in ("combat","attrition","reassigned")]
        for k in vacancies_for:
            choices = [args[1] for op,args in h.candidates("CW") if op == "REPLACE" and args[0]==k]
            require(choices == (available if alive else []),"CD_TARGETS")
            if alive:
                submit("REPLACE",k,available.pop(0))
        if rebuild:
            submit("REBUILD","lot")
        elif not alive:
            submit("RETARGET","lot",available[0])
            submit("REFIT","lot",rates["block"])
        else:
            submit("REFIT","lot",rates["block"])
        submit("CLOSE")
        s = h.state
        a = s["accounts"]
        post, = a["receipts"]
        amount = rates["hq_points"] if rebuild else rates["block"]
        expected = hierarchy.snapshot(v["units"],s["released"]+s["history"],v["at"]+[2,10])
        target = base if rebuild or alive else available[0]
        require(s["phase"] == "DONE" and not h.candidates("CW")
                and post["count"] == amount and post["cp"]*rates["block"] == amount*rates["cost"]
                and post["unit"] == target and post["billed"] == [target]
                and v["points"]["lot"]["count"] == amount+a["points"]["lot"]["count"]
                and len(s["history"]) == (len(vacancies_for) if alive else 0),"CD_BILL")
        for k,u in a["units"].items():
            before = v["units"][k]
            due = amount*rates["cost"]//rates["block"] if k == target else 0
            total = Fraction(before["spent"])+due
            penalty = max(0,total-before["cpa"])-max(0,total-due-before["cpa"])
            require(Fraction(u["spent"]) == total and u["cohesion"] == before["cohesion"]-penalty,
                    "CD_CHARGE")
            if not alive:
                require(u["assigned"] != base and u["attached"] != base,"CD_DISSOLUTION")
            require(u["physical"] == v["units"][k]["physical"] and
                    u["steps"] == v["units"][k]["steps"]+
                    (post["strength"] if k == post["unit"] else 0) and
                    all(u[f] == expected[k][f] for f in ("assigned","attached")),"CD_LINKS")
    bundle = h.checkpoint()
    require(engine.restore(bundle,expected=digest(bundle)).state == h.state and
            not h.disposition().strict and not h.candidates("AX"),"CD_REPLAY")
    return dict(hq=hq,states=list(states),bundle=bundle)


def run():
    src = raw()
    rates,small = _resolve()
    view = garrison.project(src,src["shift"]+[0],assault=False,expected=digest(src))
    require(view["mode"] == "MOBILE" and view["capacity"] == "WITHIN","CD_START")
    variants = ("present","combat","attrition","withdrawn","attached","reassigned")
    records = []
    results,ops = Counter(),Counter()
    for hq in ("intact","combat","attrition","breakdown"):
        for states in product(variants,repeat=len(src["assigned"])):
            row = _exercise(src,rates,small,hq,states)
            tape = row["bundle"]["record"]["events"]
            ops.update(event["action"] for event in tape)
            results[row["bundle"]["start"]["reason"] or "DONE"] += 1
            records.append(row)
    return dict(anchor=digest(records),replays=len(records),commands=sum(ops.values()),
                actions=dict(ops),results=dict(results),strict_grants=0),records
