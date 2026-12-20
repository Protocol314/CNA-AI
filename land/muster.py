"""AX. One candidate per physical counter across the entire first-entry calendar.

Inputs are authenticated, unapplied staging records. Uncertain and missing rows
stay in the result. A group row is corroboration only, never a second arrival.
"""
from collections import defaultdict
from copy import deepcopy

from .kernel import SIDES, integer, require, token
from .calendar import _date


def _physical(faces, people):
    seen, owners = set(), {}
    for key, face in faces.items():
        pos = face.get("position")
        require(key == face["id"] and token(key) and type(pos) is list and len(pos) == 3
                and all(integer(v, 1) for v in pos) and tuple(pos) not in seen
                and type(face["primary"]) is bool, "AX_POSITION")
        seen.add(tuple(pos))
        uid = face["subject"]
        if not face["primary"]:
            require(face["status"] in ("SPECIAL_SINGLE","SPECIAL_ALTERNATE")
                    and uid not in people, "AX_ALTERNATE")
            continue
        require(uid in people and uid not in owners and face["a"] == uid
                and (face["b"] == uid or face["status"] == "ROOT_REREAD" and face["b"] is None)
                and face["status"] in ("AGREE","REVIEW_MATCH","POSSIBLE","ROOT_REREAD"),
                "AX_FACE")
        owners[uid] = key
    require(owners.keys() == people.keys(), "AX_MISSING_FACE")
    return owners


def _roster(oa, people, subjects):
    primary, all_rows = {}, defaultdict(set)
    for key, row in oa.items():
        uid, role = row["subject"], row["role"]
        parent = subjects.get(row["table"])
        require(token(key) and key == row["id"] and parent and parent["scope"] == "TABLE"
                and parent["side"] == row["side"] and type(row["uncertain"]) is bool, "AX_TABLE")
        if role == "NO_SUBJECT":
            require(uid is None, "AX_EMPTY_ROW")
            continue
        require(uid in people and people[uid]["side"] == row["side"], "AX_OWNER")
        if role == "ALIAS":
            require(row.get("alias") == people[uid]["key"], "AX_ALIAS")
        else:
            require(role == "PRIMARY" and uid not in primary and row["key"] == people[uid]["key"],
                    "AX_PRIMARY")
            primary[uid] = key
        all_rows[uid].add(key)
    require(primary.keys() == people.keys(), "AX_MISSING_ROW")
    return primary, all_rows


def _references(events, subjects, people):
    seen, direct, groups = set(), {}, defaultdict(list)
    for e in events:
        uid = e["subject"]
        require(token(e["id"]) and e["id"] not in seen and uid in subjects
                and e["side"] == subjects[uid]["side"] and e["applied"] is False
                and _date(e["at"]) and e["inherit_members"] is False, "AX_SOURCE")
        seen.add(e["id"])
        if e["kind"] not in ("initial", "arrive"):
            continue
        if uid in people:
            require(uid not in direct, "AX_DUPLICATE_START")
            direct[uid] = e
        elif subjects[uid]["scope"] == "TABLE":
            exclusions = e["row_exclusions"]
            require(type(exclusions) is list and len(set(exclusions)) == len(exclusions)
                    and all(k in subjects and subjects[k]["side"] == e["side"]
                            for k in exclusions), "AX_EXCLUSION")
            groups[uid].append(e)
    return direct, groups


def scan(subjects, faces, oa, events):
    """Return host-only candidates with evidence, discrepancies and explicit holds."""
    require(all(type(v) is dict for v in (subjects, faces, oa)) and type(events) is list,
            "AX_SCHEMA")
    people = {k:s for k,s in subjects.items() if s["scope"] == "ROW_REFERENCE"}
    require(all(token(v.get("key")) and v.get("side") in SIDES for v in people.values())
            and len({(v["side"], v["key"]) for v in people.values()}) == len(people), "AX_KEY")
    require(people and all(token(k) and k == v["id"] and v["side"] in SIDES
            and v["scope"] in ("ROW_REFERENCE","SPECIAL","TABLE") for k,v in subjects.items())
            and all(v["subject"] in subjects for v in faces.values()), "AX_INDEX")
    physical = _physical(faces, people)
    primary, links = _roster(oa, people, subjects)
    direct, groups = _references(events, subjects, people)
    projected = {}
    for uid, person in sorted(people.items()):
        ref, side = person["entry"], person["side"]
        require(type(ref) is dict and ref.get("review") in
                ("INDEXED","PROJECT_MATCH","DOCUMENTED","CONDITIONAL","UNRESOLVED")
                and ref.get("basis") in ("OA_ONLY","CORROBORATED","OA_DEPLOYED","D05","R3",
                                        "MISSING","HQ_DATE_NOT_INFERRED","OA-3"), "AX_REVIEW")
        fid, oid = physical[uid], primary[uid]
        face, row = faces[fid], oa[oid]
        require(person["face_ids"] == [fid] and type(person["oa_ids"]) is list
                and set(person["oa_ids"]) == links[uid] and len(person["oa_ids"]) == len(links[uid])
                and ref["id"] == uid and ref["side"] == side and ref["face"] == fid
                and ref["oa"] == oid and ref["applied"] is False, "AX_JOIN")
        stamp, event, hold = ref["at"], direct.get(uid), []
        require((stamp is None or _date(stamp)) and (row["at"] is None or _date(row["at"]))
                and ref["start"] == (event["id"] if event else None)
                and (not event or event["at"] == stamp), "AX_EVENT")
        if stamp != row["at"]:
            require(ref["basis"] in ("D05","OA-3","HQ_DATE_NOT_INFERRED"), "AX_DATE_DRIFT")
            hold.append("DATE_OVERRIDE")
        if stamp is None:
            hold.append("UNDATED")
        if face["status"] == "POSSIBLE":
            hold.append("IDENTITY")
        if face["status"] == "ROOT_REREAD" or row["uncertain"]:
            hold.append("REVIEW")
        if ref["review"] in ("UNRESOLVED","CONDITIONAL"):
            hold.append("CONDITION")
        accepted, excluded = [], []
        for parent in groups[row["table"]]:
            if parent["at"] != stamp:
                continue
            dest = excluded if uid in parent["row_exclusions"] else accepted
            dest.append(parent["id"])
        if len(accepted) > 1:
            hold.append("MULTIPLE_GROUPS")
        if not event and not accepted:
            hold.append("NO_DIRECT_OR_GROUP")
        projected[uid] = dict(side=side, physical=fid, row=oid, at=deepcopy(stamp),
                              direct=ref["start"], groups=sorted(accepted), excluded=sorted(excluded),
                              hold=hold, activated=False)
    return projected


def first(index, at, *, supported_only=False):
    """Dated candidates. Never a current force count or a deployment command."""
    require(_date(at) and type(supported_only) is bool, "AX_QUERY")
    return sorted(uid for uid, value in index.items() if value["at"] == at
                  and (not supported_only or not value["hold"]))


def footnote(index, faces, note, printed, corrected):
    """Record a host-authenticated spelling correction without removing a hold."""
    uid = note.get("subject")
    require(token(uid) and uid in index and note.get("basis") == "MISPRINT_FOOTNOTE"
            and note.get("review") == "DOCUMENTED" and note.get("applied") is False
            and note.get("strict") == "UNRESOLVED" and token(printed) and token(corrected)
            and printed != corrected, "AX_FOOTNOTE")
    v = index[uid]
    face = faces[v["physical"]]
    require(v["hold"] == ["IDENTITY"] and not v["activated"] and v["direct"] is not None
            and v["physical"] == note["face"] and v["row"] == note["oa"]
            and face["subject"] == uid and face["status"] == "POSSIBLE" and face["primary"]
            and _date(note["at"]) and note["at"] == v["at"] and _date(note["observed_schedule"])
            and note["observed_schedule"] == v["at"] and type(note["position"]) is list
            and all(integer(n, 1) for n in note["position"])
            and note["position"] == face["position"], "AX_PROOF")
    return dict(subject=uid, face=v["physical"], at=v["at"].copy(), approved=False,
                scope="SPELLING_ONLY", printed=printed, corrected=corrected)
