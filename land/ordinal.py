"""CJ. Verify a closed ordinal dispute without renaming the physical token."""
from collections import Counter
from copy import deepcopy
import json

from . import bindings, service
from .kernel import canonical, digest, integer, require, token
from .schedule import _date


def _index(items,table,expected):
    require(type(items) is dict and items,"CJ_INVENTORY")
    result = {}
    for uid,row in items.items():
        require(token(uid) and type(row) is dict and row.keys() ==
                {"parent","group","side","arm","size","code","ordinal"} and
                row["group"] == table and row["side"] == "CW" and row["arm"] == "infantry"
                and row["size"] == "battalion" and token(row["code"]) and token(row["parent"])
                and integer(row["ordinal"],1),"CJ_CLASS")
        key = row["parent"],row["code"].replace(" ","")
        require(key not in result,"UNRESOLVED_CJ_AMBIGUOUS")
        result[key] = uid
    require(dict(Counter(parent for parent,_ in result)) == expected,"CJ_CLOSED_SET")
    return result


def match(census):
    """Match independently of order. The two populations are external commitments."""
    require(type(census) is dict and census.keys() ==
            {"issue","lines","faces","expected","times","excluding"},"CJ_CENSUS")
    claim,times = census["issue"],census["times"]
    require(bindings.classify(claim)["scope"] == "PARENT_ONLY" and claim["side"] == "CW"
            and claim["mention"] is None and not claim["distinct"],"CJ_DISPUTE")
    require(type(times) is list and len(times)==4,"CJ_TIME")
    for at in times:
        _date(at)
    require(times[0] == claim["at"] and all(a<b for a,b in zip(times,times[1:])),"CJ_TIMELINE")
    table,uid = claim["table"],claim["uid"]
    expected = census["expected"]
    require(type(expected) is dict and expected and
            all(token(k) and integer(v,1) and k!=table for k,v in expected.items()),"CJ_COUNTS")
    lines,faces = census["lines"],census["faces"]
    left,right = (_index(items,table,expected) for items in (lines,faces))
    require(left.keys() == right.keys() and uid in lines and
            not set(lines) & set(faces) and not (set(lines)|set(faces)) & (set(expected)|{table}),
            "CJ_FAMILY")
    pairs = {left[k]:right[k] for k in sorted(left)}
    diff = {u for u,f in pairs.items() if lines[u]["ordinal"] != faces[f]["ordinal"]}
    require(diff == {uid} and pairs[uid] == claim["face"] and
            [lines[uid]["ordinal"],faces[pairs[uid]]["ordinal"]] == claim["printed"][1:3]
            and token(census["excluding"]) and census["excluding"] in expected
            and census["excluding"] != lines[uid]["parent"],"CJ_CONFLICT")
    return dict(pairs=pairs,disputed=uid,renamed=False,activated=False,strict="UNRESOLVED")


def _events(census,base,report):
    plan = service._compile(base)
    units,events = base["units"],base["events"]
    uid = report["disputed"]
    claim = census["issue"]
    parent = census["lines"][uid]["parent"]
    for key,face in report["pairs"].items():
        require(key in units and units[key]["faces"] == [face] and
                units[key]["group"] == claim["table"] and
                units[key]["parent"] == census["lines"][key]["parent"] and
                units[key]["hold"] is (uid==key),"CJ_BINDING")
    require(units[uid]["first"] == claim["at"] == units[parent]["first"],"CJ_FIRST")
    require(not any(uid == e["target"] or uid in e["exclude"]+e["add"] for e in events)
            and all(u["parent"] != uid for u in units.values()),"CJ_EXPLICIT")
    scope = [e for e,row in zip(events,plan,strict=True) if uid in row["held"]]
    require(len(scope)==3 and [e["at"] for e in scope] == census["times"][1:],"CJ_HELD")
    first,back,last = scope
    require([e["kind"] for e in scope]==["withdraw","return","withdraw"]
            and first["target"] == back["target"] == parent and back["prior"] == [first["id"]]
            and last["target"] == claim["table"] and not first["exclude"] and not back["exclude"]
            and last["exclude"] == [census["excluding"]] and not any(e["add"] for e in scope),
            "CJ_CYCLE")
    return [e["id"] for e in scope]


def project(v,*,expected,facts):
    """Create a new service trial with a nonphysical stand-in and fixed assignments."""
    require(type(v) is dict and v.keys() == {"census","book"} and digest(v) == expected
            and type(v["book"]) is dict and type(facts) is dict,"CJ_MANIFEST")
    report = match(v["census"])
    # Distinct events may share an in-memory mapping, never a serialized one.
    trial = json.loads(canonical(v["book"]))
    first,back,last = _events(v["census"],trial,report)
    require(first in facts and set(facts) == ({first,last} if service._qualifies(facts[first])
            else {first}),"CJ_FACTS")
    for values in facts.values():
        service._qualifies(values)
    units = trial["units"]
    slot = units.pop(report["disputed"])
    proxy = "proxy/"+expected
    marker = "test/"+expected
    require(proxy not in units and marker not in slot["faces"] and proxy != report["disputed"]
            and all(proxy not in (u["group"],u["parent"]) and marker not in u["faces"]
                    for u in units.values()),"CJ_COLLISION")
    units[proxy] = slot | dict(faces=[marker],hold=False)
    for event in trial["events"]:
        k = event["id"]
        if k in facts:
            event["checks"][proxy] = deepcopy(facts[k])
    trial["proof"] = digest([trial["proof"],expected,facts,proxy,marker])
    service._compile(trial)
    return trial,report | dict(proxy=proxy,cycle=[first,back,last],trial=digest(trial))
