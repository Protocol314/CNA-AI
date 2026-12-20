"""BF. Development evidence only. Rebuild from pinned, local source snapshots.

The engine drives the invariant experiments. Separate readers recompute every
after-state for the four linked checkpoint families used by BC, BD and BE.
"""
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from harness import land_registry, land_regression, land_trace
from harness.land_catalog import LOCAL
from land import campaign, engine, replay_audit, replay_outcome, replay_return, replay_stage
from land.kernel import SIDES, digest, require
from tests_land.test_campaign import setup
from tests_land.test_weather import table


_PRIOR = "a3ea62d9f1eb28c7070598cd9c1bb36c8cab22cf6bed3fd8c374483311959214"


def verify_log(path, anchor):
    rows = list(map(json.loads,path.read_bytes().splitlines()))
    require(rows and digest(rows) == anchor,"BF_PARENT_LOG")
    return rows


def _previous(book, step):
    pin = book[step]["local"]["anchor"]
    run = "run-001" if step == "AD" else "run-"+pin[:16]
    return verify_log(LOCAL/("p2-"+step.lower())/run/"replay.jsonl",pin)


def _past():
    folder = LOCAL/"p2-bf/legacy-001"
    suites = land_regression.suites()
    require(set(p.stem for p in folder.glob("*.json")) == set(suites),"BF_SUITE_SET")
    results = []
    for name in suites:
        record = json.loads((folder/(name+".json")).read_bytes())
        require(record["suite"] == name,"BF_SUITE_MIX")
        land_regression.validate(record)
        results.append(record)
    require(digest(results) == _PRIOR,"BF_REGRESSION")
    return results


def matrix(index, series):
    lookup = {r["id"]:r | {"references":[]} for r in index}
    require(len(lookup) == len(index) > 0,"BF_KEY")
    for stage in series:
        for item in stage["samples"]:
            require(item["strict"] == "UNRESOLVED" and set(item["ids"]) <= lookup.keys(),
                    "BF_CROSSWALK")
            for key in item["ids"]:
                lookup[key]["references"].append([item["stage"],item["test"]])
    for row in lookup.values():
        require(row["strict"] == "UNRESOLVED","BF_PROMOTION")
        row["status"] = ("DEV_REFERENCE" if row["groups"] or row["references"] else
                         "STRUCTURE_ONLY" if row["nodes"] else "NO_DIRECT_LINK")
    return list(lookup.values())


def stress(seed):
    case = setup(seed=seed)
    contract = case["spec"]
    contract["weather"]["rules"]["weather"]["warm"] = table()["weather"]["warm"]
    contract["terrain"]["terrain"]["clear"][0] = "3/2"
    h = engine.Engine(campaign.name,campaign.opening(**case),seed)
    rejected = 0

    def reject(*request):
        nonlocal rejected
        try:
            h.submit(*request)
        except ValueError:
            rejected += 1
        else:
            raise ValueError("BF_ACCEPTED")

    def submit(side, op, *args):
        other = "CW" if side == "AX" else "AX"
        v = h.version
        uid = "stress-"+str(v)
        old = h.record()
        reject(uid,v-1 if v else v+1,side,op,list(args))
        reject(uid,v,other,op,list(args))
        reject(uid,v,side,op,[True,"unexpected"])
        require(h.record() == old and h.version == v and digest(h.state) == old["state"],"BF_ROLLBACK")
        h.submit(uid,v,side,op,list(args))
        new = h.record()
        reject(uid,v+1,side,op,list(args))
        require(h.version == v+1 and h.record() == new and digest(h.state) == new["state"],
                "BF_RETRY")

    skies = []
    for i in range(4):
        if i == 3:
            submit("AX","INITIATIVE")
        owner = h.state["turn"]["winner"]
        lead = SIDES[(seed >> i)&1]
        submit(owner,"FIRST",lead)
        submit(owner,"DETERMINE")
        skies.append(h.state["conditions"]["weather"])
        for side in ((lead,"CW") if lead == "AX" else (lead,"AX")):
            info = h.observe(side)
            own = {"l"} if side == "AX" else {"r"}
            require(set(info["positions"]) == set(info["units"]) == own and
                    not set(info).intersection(("seed","config","record","history","link")),"BF_VIEW")
            info["positions"].clear()
            submit(side,"START")
            uid,sites = ("l","ab") if side == "AX" else ("r","fg")
            if (seed+i+(side == "AX"))%3:
                old = h.state["positions"][uid]["at"]
                submit(side,"MARCH",uid,[[sites[old == sites[0]],""]])
            for op in ("FINISH_MOVES","END","HANDOFF"):
                submit(side,op)
        require(h.state["completed"] == i+1 and all(a["spent"] == "0" for a in
                h.state["turn"]["units"].values()),"BF_CLOSE")
    package = h.checkpoint()
    check = replay_stage.review(package,expected=digest(package))
    require(check["final"] == digest(h.state) and check["status"] == "RUNNING" and
            check["at"] == [2,2] and check["stages"] == 4 and check["commands"]*4 == rejected,
            "BF_STRESS")
    return check | dict(seed=seed,skies=skies,rejected=rejected,manifest=digest(package))


def _scores(book):
    base,*cases = _previous(book,"BB")
    results = []
    for net,p,date,held,end,log,expected in cases:
        try:
            result = replay_outcome.decision(base | {"network":net},p,date,held,end,log)[1]
        except ValueError as exc:
            require(str(exc).startswith("UNRESOLVED_BB_"),"BF_JUDGMENT")
            result = str(exc)
        require(digest(result) == digest(expected),"BF_OUTCOME")
        results.append(digest(result))
    require(len(results) == book["BB"]["local"]["cases"],"BF_BOUNDARIES")
    return results


def classify(step,domain,row):
    allowed = {("BC","BC/linked-os-v1"):{"BLOCKED","OS_COMPLETE"},
               ("BC","BC/vehicle-return-v1"):{"CLOSED"},
               ("BD","BD/campaign-v1"):{"RUNNING"},
               ("BE","BD/campaign-v1"):{"TERMINAL"},
               ("BE","BE/short-v1"):{"SHORT_COMPLETE"}}
    require(row["status"] in allowed.get((step,domain),set()),"BF_STAGE")
    if step == "BD":
        require(row["at"] == [3,2] and row["stages"] == 7,"BF_PREFIX")
    if row["status"] == "TERMINAL":
        verdict = row["terminal"]
        require(verdict["strict"] is False and ((verdict["reason"] == "NORMAL" and
                row["stages"] == 333 and row["at"] == [111,3]) or
                (verdict["reason"] == "AUTOMATIC" and 0 <= row["stages"] < 333)),"BF_LIMIT")


def _checkpoints(book):
    require(set(engine.packages()) == replay_audit.DOMAINS,"BF_DOMAINS")
    visited = []
    for step in ("BC","BD","BE"):
        archive = _previous(book,step)
        if step == "BE":
            extra = archive.pop()
            require(set(extra) == {"points"} and len(extra["points"]) == book[step]["local"]["allocations"],
                    "BF_EXTRA")
        for item in archive:
            if step == "BC" and type(item) is list:
                _,mobile,package = item
                checked = replay_return.review(package,expected=digest(package))
                require(checked["moved"] is mobile,"BF_RETURN")
            else:
                package = item["bundle" if step == "BC" else "package"]
                checked = replay_stage.review(package,expected=digest(package))
                if step == "BC":
                    require(checked["status"] == item["status"] and
                            checked["reason"] == item["reason"],"BF_LINK")
                else:
                    require(checked["terminal"] == item.get("ending") and
                            checked["boundary"] == item.get("event") and
                            checked["assessment"] == item.get("assessment") and
                            checked["seals"] == digest(item["seals"]) and
                            all(checked[k] == item["book"][k] for k in
                                ("at","status","stages","turns","portions")),
                            "BF_CLOSE_LINK")
            classify(step,package["domain"],checked)
            visited.append(checked | dict(step=step,manifest=digest(package)))
    require(len(visited) == len({r["manifest"] for r in visited}) == 36,"BF_POPULATION")
    require(Counter(r["status"] for r in visited) == dict(OS_COMPLETE=9,BLOCKED=1,CLOSED=10,
            RUNNING=2,SHORT_COMPLETE=11,TERMINAL=3),"BF_REPLAY_SET")
    return visited

def run():
    past = _past()
    book = land_trace.reports()
    results = _scores(book)
    sequences = _checkpoints(book)
    registry,entries = land_registry.run()
    measures,late = land_trace.run(entries)
    controls = [stress(seed) for seed in range(32)]
    require({k for row in controls for k in row["skies"]} == {"normal","rain","sand","hot"},
            "BF_SKY")
    rules = matrix(entries,late)
    frequencies = Counter(r["status"] for r in rules)
    require(len(rules) == 982 and frequencies["DEV_REFERENCE"] == measures["union"],"BF_MATRIX")
    items = dict(prior=past,legacy=registry,trace=late,outcomes=results,linked=sequences,stress=controls)
    sections = {str(n):dict(Counter(r["status"] for r in rules if r["section"] == n))
                for n in range(1,33)}
    require(all(sections.values()) and sum(sum(row.values()) for row in sections.values()) == len(rules),
            "BF_SECTIONS")
    records = [items]+rules
    return dict(index=registry,observed=measures,by_status=dict(frequencies),sections=sections,
                legacy_suites=len(past),p1=sum(len(r["methods"]) for r in past[29:]),
                p2=sum(len(r["methods"]) for r in past[:29]),boundaries=len(results),
                independent=len(sequences),commands=sum(r["commands"] for r in sequences),
                draws=sum(r["draws"] for r in sequences),status=dict(Counter(r["status"] for r in sequences)),
                trials=len(controls),accepted=sum(r["commands"] for r in controls),
                rejected=sum(r["rejected"] for r in controls),anchor=digest(records)),records


if __name__ == "__main__":
    print(json.dumps(run()[0],sort_keys=True))
