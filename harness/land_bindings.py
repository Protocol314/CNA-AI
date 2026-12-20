"""BL. Verify dated identity evidence and scope without writing schedule events."""
from collections import Counter
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from land_calendar import ledger
from land_catalog import rows, index
from land_mixed import _read
from land_siting import archive, sources
from land import bindings, muster
from land.kernel import canonical, digest, require


_AX = "15448a99eb653d150122951e9418c5e96ad431bb6a9d0e58e9a45204d681dcf9"
_READING = "4bf019dbd570f90dea7b9c07de272efd288b4e4c563c07baa950de005ea1d1f6"
_PIN = "3102c06b8c2b028ee5a67b0224a25a4c51fa67fc9df7ba80ca212a7a2ae1f025"


def _physical(people, faces, table, view, labels, mentions, events):
    cases = sorted((people[f["subject"]]["locator"],f["subject"]) for f in faces.values()
                   if f["status"] == "POSSIBLE")
    out = []
    for (locator,uid),printed in zip(cases,labels,strict=True):
        src,p = people[uid],view[uid]
        issue,oa = src["entity_review"],table[p["row"]]
        face = faces[p["physical"]]
        require(face["primary"] and face["a"] == face["b"] == uid == issue["subject"]
                and face["position"] == issue["position"] and p["physical"] == issue["face"]
                and locator == oa["locator"] and issue["oa"] == p["row"]
                and not issue["applied"] and "IDENTITY" in p["hold"]
                and str(printed[0]) in re.findall("[0-9]+",oa["key"].split(".")[-1]), "BL_LINEAGE")
        basis = issue["basis"]
        other,mention = [],None
        if basis in ("PARENT_LEVEL_AND_TIME","ABBREVIATION_WITHIN_PARENT"):
            check = issue["rule"]
            mention = check["mention"]
            m = mentions[mention]
            require(check["new_event"] is False and check["one_reference"] is True
                    and m["role"] == "NAMED" and m["candidate"] == uid and m["subject"] is None
                    and m["status"] == "AMBIGUOUS" and m["at"] == p["at"] == oa["at"]
                    and m["side"] == p["side"] and m["kind"] == "ARRIVE"
                    and not p["direct"] and not p["groups"]
                    and str(printed[3]) in re.findall("[0-9]+",m["observed"].split("/")[-1]),
                    "BL_LOCAL_LINK")
            if basis == "PARENT_LEVEL_AND_TIME":
                # Same numeric suffix in another weapon family. Do not merge their histories.
                for key,row in view.items():
                    t = table[row["row"]]
                    if (key != uid and t["table"] == oa["table"]
                            and str(printed[2]) in re.findall("[0-9]+",t["key"].split(".")[-1])):
                        other.append(dict(uid=key,at=t["at"],other_arm=True))
                require(len(other) == 5 and len({tuple(x["at"]) for x in other}) == 1,
                        "BL_DISAMBIGUATE")
        elif basis == "MISPRINT_FOOTNOTE":
            require(events[p["direct"]]["subject"] == uid and issue["review"] == "DOCUMENTED",
                    "BL_FOOTNOTE_EVENT")
        else:
            context = issue["rule"]
            parent = events[next(k for k in context["parent_events"] if events[k]["kind"] == "withdraw")]
            identity = src["identity"]
            require(context["independent_identity"] is False and identity["create_event"] is False
                    and issue["at"] is None and identity["independent_arrival"] is None
                    and parent["subject"] == context["parent"] and not p["direct"]
                    and parent["at"] == context["schedule_wd"] != context["reader_wd"]
                    and [identity["oa_number"],identity["face_number"]] == printed[1:3],
                    "BL_PARENT_EVIDENCE")
        out.append(dict(uid=uid,face=p["physical"],physical=face["position"],table=oa["table"],
                        side=p["side"],at=p["at"],scheduled=issue["observed_schedule"],
                        mention=mention,printed=printed,distinct=other,basis=basis))
    return out


def _groups(v, events, mentions, table, observed):
    groups = []
    for x in rows("scopes"):
        kind = x["kind"]
        e, = [q for q in events if q["row"] == x["row"]]
        members = sorted(x["reference_members"])
        require(x["id"] in e.get("scope",e.get("row_scopes",[])) and x["at"] == e["at"]
                and x["side"] == e["side"] and not x["selected"] and not x["applied"]
                and all(mentions[k]["row"] == x["row"] and mentions[k]["role"] == kind
                        and mentions[k]["collection"] == x["id"] and mentions[k]["subject"] is None
                        and mentions[k]["at"] == e["at"] for k in x["mentions"])
                and all(v[k]["side"] == e["side"] for k in members), "BL_SCOPE_LINEAGE")
        if kind != "SCOPE":
            require(sorted(x["members"]) == members,"BL_MEMBER_SET")
        parents = {table[v[k]["row"]]["table"] for k in members}
        if kind in ("SET","EXCLUDE_SET"):
            require(len(parents) == 1 and e["kind"] == "arrive"
                    and len(members) == observed[int(kind=="EXCLUDE_SET")], "BL_SOURCE_SET")
            if kind == "SET":
                require(all(v[k]["at"] == e["at"] and not v[k]["direct"] and not v[k]["groups"]
                            for k in members), "BL_UNIQUE_SET")
            else:
                require(parents == {e["subject"]} and all(v[k]["at"] > e["at"] and v[k]["direct"]
                        and any(t["id"] == v[k]["direct"] and t["subject"] == k
                                and t["at"] == v[k]["at"] and t["kind"] == "arrive" for t in events)
                        for k in members), "BL_STAGGERED")
        else:
            require(e["kind"] == "withdraw", "BL_DIRECTION")
            if kind == "CHOICE":
                require(x["runtime_count"] == observed[2] and not parents, "BL_CHOICES")
            else:
                require(kind in ("SCOPE","RELATION") and parents == {e["subject"]}
                        and observed[3 if kind == "SCOPE" else 4] is True, "BL_ATTACHED")
        groups.append(dict(id=x["id"],side=x["side"],at=x["at"],kind=kind,
                           parent=e["subject"],mentions=x["mentions"],refs=members,event=e["id"],
                           count=x["runtime_count"],omit=sorted(e.get("row_exclusions",[])),
                           issued=False))
    return groups


def raw():
    proof = sources()
    a,b = [_read("p2-bl/check-"+k,_READING) for k in "ab"]
    require(canonical(a) == canonical(b), "BL_READINGS")
    events, people, faces, _ = ledger()
    table, mentions = index("oa"),index("mentions")
    view = archive("AX",_AX)[0]
    require(view == muster.scan(people,faces,table,events), "BL_ARCHIVE")
    pending = sorted(k for k,m in mentions.items() if m["status"] == "AMBIGUOUS")
    issues = _physical(people, faces, table, view, a["faces"], mentions, {e["id"]:e for e in events})
    groups = _groups(view,events,mentions,table,a["groups"])
    return dict(proof=digest([proof,_AX,_READING]),issues=issues,groups=groups,pending=pending)


def run():
    v = raw()
    result = bindings.bind(v,expected=_PIN)
    decisions = result["directives"]
    aliases = Counter(p["scope"] for p in result["aliases"].values())
    scopes = Counter(g["kind"] for g in v["groups"] for _ in g["mentions"])
    require(aliases == {"SPELLING":1,"LOCAL":2,"PARENT_ONLY":1} and len(scopes) == 5
            and sum(scopes.values()) == 12 and len(result["mentions"]) == 14, "BL_COUNT")
    added = [u for d in decisions.values() for u in d["add"]]
    omitted = [u for d in decisions.values() for u in d["omit"]]
    require(len(set(added+omitted)) == len(added)+len(omitted) and not result["events"]
            and not result["activated"], "BL_DISTINCT")
    records = [v,result]
    return dict(identities=dict(aliases),groups=dict(scopes),bound=len(result["mentions"]),
                added_members=len(added),excluded=len(omitted),new_events=0,activated=0,
                anchor=digest(records)),records


if __name__ == "__main__":
    print(json.dumps(run()[0],sort_keys=True))
