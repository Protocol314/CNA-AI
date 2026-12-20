"""BA. Host-only opening evidence under §§59, 60 and 64.3.

Accept authenticated schedule.link/muster.scan inputs. The opening is a
cross-reference of dated candidates, not a deployment or a count of units.
The original location tokens, including any unresolved names and ranges,
remain private. A table reference does not transfer authority to its members.
"""
from collections import Counter, defaultdict
import re

from . import muster, schedule
from .kernel import SIDES, require, token

_SITE = re.compile(r"[A-E](?:0[1-9]|[1-5][0-9]|60)(?:0[1-9]|[12][0-9]|3[0-4])")


def _location(values):
    require(schedule._ids(values), "BA_LOCATION")
    kinds = set()
    for value in values:
        if _SITE.fullmatch(value):
            kinds.add("SINGLE")
        elif _SITE.fullmatch(value[:5]) and re.fullmatch(r"\+[1-9][0-9]*", value[5:]):
            kinds.add("RADIUS")
        elif re.fullmatch("[A-E]", value):
            kinds.add("REGION")
        else:
            require(len(value) > 1 and value[0].isalpha() and
                    all(ch.isalpha() or ch in " .'-" for ch in value), "BA_LOCATION")
            kinds.add("NAME")
    if len(kinds) > 1:
        return "MIXED"
    mode = kinds.pop()
    return "CHOICE" if mode == "SINGLE" and len(values) > 1 else mode


def _rows(contexts, mentions, subjects):
    src = {k:r for k,r in contexts.items() if r["kind"] == "INITIAL"}
    refs = {k:m for k,m in mentions.items() if m["kind"] == "INITIAL" or m["row"] in src}
    require(src and refs, "UNRESOLVED_BA_OPENING")
    schedule._index(src)
    schedule._index(refs)
    schedule._sources(src, refs, subjects)
    rows, expected = {}, set()
    for rid, c in sorted(src.items()):
        require(c["at"] == [1, 1], "BA_ROW_DATE")
        mode = _location(c["location"])
        row = rows[rid] = dict(side=c["side"], sites=sorted(c["location"]), mode=mode,
                               direct=[], groups=[], attached=[], duplicates=[], excluded=[],
                               special=[], people=[], events=sorted(schedule._ids(c["events"])),
                               mentions=list(c["mentions"]), hold=[])
        if mode != "SINGLE":
            row["hold"].append("LOCATION_" + mode)
        seen = set()
        for ordinal, mid in enumerate(c["mentions"], 1):
            m = refs[mid]
            role, uid = m["role"], m["subject"]
            require(uid in subjects and m.get("key") == subjects[uid]["key"]
                    and m["ordinal"] == ordinal and (role, uid) not in seen,
                    "BA_MENTION_INDEX")
            require(role == "NAMED" or ("direct" not in m and subjects[uid]["scope"]
                                        == "ROW_REFERENCE"), "BA_ROLE")
            seen.add((role, uid))
            if role == "DUPLICATE":
                original = refs.get(m.get("same_as"))
                require(m["status"] == "D06" and original and original["role"] == "NAMED"
                        and original["subject"] == uid and original["row"] == rid,
                        "BA_DUPLICATE")
                row["duplicates"].append(uid)
                continue
            require(m["status"] == "LINK" and "same_as" not in m, "BA_LINK")
            if role == "EXCLUDE":
                row["excluded"].append(uid)
            else:
                require(role in ("NAMED", "ATTACHED"), "UNRESOLVED_BA_ROLE")
                expected.add(mid)
    return src, refs, rows, expected


def _events(events, subjects, src, refs, rows, expected):
    sequence, direct, tables = {}, {}, defaultdict(list)
    row_events, subject_events = defaultdict(set), defaultdict(set)
    all_ids = set()
    for e in events:
        eid, uid, rid, kind = e["id"], e["subject"], e["row"], e["kind"]
        require(token(eid) and eid not in all_ids, "BA_EVENT_ID")
        all_ids.add(eid)
        if e["at"] != [1, 1] and kind != "initial" and rid not in src:
            continue
        schedule._date(e["at"])
        require(e["at"] == [1, 1] and kind in ("initial", "attach")
                and e["applied"] is False and e["inherit_members"] is False
                and e["strict"] == "UNRESOLVED" and e["group"] is None
                and uid in subjects and subjects[uid]["side"] == e["side"], "BA_EVENT")
        flags = schedule._ids(e["flags"])
        schedule._row(e, src, refs, flags)
        sequence[eid] = e
        subject_events[uid].add(eid)
        scope = subjects[uid]["scope"]
        rebound = uid != e["prior_subject"]
        required = {"NOT_ARRIVAL"} if kind == "attach" else ({"HQ_ONLY"} if rebound else set())
        if rid is None:
            required = {"OA_DEPLOYED"}
        elif scope == "SPECIAL":
            required = {"QUALIFIED"}
        elif scope == "ROW_REFERENCE" and subjects[uid]["entry"]["basis"] == "OA-3":
            required = {"OA-3-R4"}
        require(e["rebound"] is rebound and rebound == ("HQ_ONLY" in flags)
                and (kind == "attach") == ("NOT_ARRIVAL" in flags)
                and flags == required, "UNRESOLVED_BA_FLAGS")
        if rid is not None:
            mid = e["mention"]
            require(mid in expected and refs[mid].get("direct") == (uid if rebound else None),
                    "BA_DIRECT")
            expected.remove(mid)
            row_events[rid].add(eid)
        if kind == "attach":
            require(scope == "ROW_REFERENCE" and not rebound, "BA_ATTACH")
            rows[rid]["attached"].append(uid)
        elif scope == "ROW_REFERENCE":
            require(uid not in direct, "BA_REPEAT")
            direct[uid] = eid
            if rid is not None:
                rows[rid]["direct"].append(uid)
        elif scope == "TABLE":
            require(not rebound and rid is not None, "BA_TABLE")
            tables[uid].append(eid)
            rows[rid]["groups"].append(uid)
        else:
            require(scope == "SPECIAL" and not rebound and rid is not None
                    and "QUALIFIED" in flags, "UNRESOLVED_BA_SPECIAL")
            rows[rid]["special"].append(uid)
            rows[rid]["hold"].append("SPECIAL")
    require(not expected and all(row["events"] and row["events"] == sorted(row_events[rid])
                                 for rid,row in rows.items()), "BA_REVERSE_ROW")
    for uid, s in subjects.items():
        listed = schedule._ids(s["event_ids"])
        require(listed <= all_ids and listed & sequence.keys() == subject_events[uid],
                "BA_REVERSE_EVENT")
    return sequence, direct, tables


def _source_holds(view, line, entry, groups):
    holds = schedule._ids(view["hold"])
    if line["at"] is not None:
        schedule._date(line["at"])
    if line["at"] != view["at"]:
        require(entry["basis"] in ("D05", "OA-3", "HQ_DATE_NOT_INFERRED"), "BA_OVERRIDE")
    require(holds <= {"REVIEW", "IDENTITY", "CONDITION", "MULTIPLE_GROUPS", "DATE_OVERRIDE",
                      "NO_DIRECT_OR_GROUP"}
            and ("DATE_OVERRIDE" in holds) == (line["at"] != view["at"])
            and (not line["uncertain"] or "REVIEW" in holds)
            and ("CONDITION" in holds) == (entry["review"] in ("CONDITIONAL", "UNRESOLVED"))
            and ("MULTIPLE_GROUPS" in holds) == (len(groups) > 1)
            and ("NO_DIRECT_OR_GROUP" in holds) == (not groups and view["direct"] is None),
            "BA_HOLDS")
    return holds


def _candidates(view, subjects, oa, sequence, direct, tables):
    people, faces = {}, set()
    indexed = {k:s for k,s in subjects.items() if s["scope"] == "ROW_REFERENCE"}
    require(view.keys() == indexed.keys() and len({(s["side"], s["key"]) for s in indexed.values()})
            == len(indexed), "BA_VIEW_INDEX")
    primary, links = muster._roster(oa, indexed, subjects)
    for uid, v in sorted(view.items()):
        s = subjects[uid]
        entry = s["entry"]
        require(v["at"] == entry["at"] and v["activated"] is False, "BA_VIEW_DATE")
        if v["at"] != [1, 1]:
            continue
        schedule._date(v["at"])
        schedule._date(entry["at"])
        key, face = v["row"], v["physical"]
        line, side = oa[key], v["side"]
        table = line["table"]
        require(side in SIDES and side == s["side"] == entry["side"] == line["side"]
                == subjects[table]["side"] and subjects[table]["scope"] == "TABLE"
                and token(face) and face not in faces and face == entry["face"]
                and s["face_ids"] == [face] and key == primary[uid] == entry["oa"]
                and links[uid] == schedule._ids(s["oa_ids"])
                and line["role"] == "PRIMARY" and line["key"] == s["key"]
                and uid == line["subject"] == entry["id"] and entry["applied"] is False
                and v["direct"] == entry["start"] == direct.get(uid), "BA_PERSON")
        faces.add(face)
        excluded = {eid for eid in tables[table] if uid in sequence[eid]["row_exclusions"]}
        groups = set(tables[table]) - excluded
        require(schedule._ids(v["groups"]) == groups and schedule._ids(v["excluded"]) == excluded,
                "BA_TABLE_LINK")
        holds = _source_holds(v, line, entry, groups)
        positive = {sequence[k]["row"] for k in groups}
        if uid in direct:
            event = sequence[direct[uid]]
            if event["rebound"]:
                require(event["prior_subject"] == table, "BA_HQ_TABLE")
            holds.update(event["flags"])
            if event["row"] is not None:
                positive.add(event["row"])
        elif groups:
            holds.add("TABLE_ONLY")
        people[uid] = dict(side=side, physical=face, oa=key, table=table,
                           aliases=sorted(links[uid] - {key}),
                           rows=sorted(positive), sites=[], hold=sorted(holds),
                           direct=v["direct"], groups=sorted(groups), excluded=sorted(excluded),
                           attachments=[], exclusions=[], duplicates=[], activated=False)
    require(direct.keys() <= people.keys(), "BA_UNDATED_DIRECT")
    return people


def _join(people, rows):
    for rid, row in rows.items():
        for role, target in (("excluded", "exclusions"), ("attached", "attachments"),
                             ("duplicates", "duplicates")):
            for uid in row[role]:
                if uid in people:
                    people[uid][target].append(rid)
                else:
                    require(role == "excluded", "UNRESOLVED_BA_UNDATED")
        for key in ("direct", "groups", "excluded", "attached", "duplicates", "special"):
            row[key].sort()
        row["hold"] = sorted(set(row["hold"]))
    for uid, person in people.items():
        holds = set(person["hold"])
        sites = set()
        for rid in person["rows"]:
            row = rows[rid]
            require(uid not in row["excluded"] and row["side"] == person["side"], "BA_EXCLUSION")
            row["people"].append(uid)
            sites.update(row["sites"])
            if row["mode"] != "SINGLE":
                holds.add("LOCATION_" + row["mode"])
        if not sites:
            holds.add("NO_LOCATION")
        if len(person["rows"]) > 1:
            holds.add("MULTIPLE_ROWS")
        if person["attachments"]:
            holds.add("ATTACHMENT_ONLY" if not sites else "ATTACHMENT")
        if person["exclusions"]:
            holds.add("ROW_EXCLUSION")
        if person["duplicates"]:
            holds.add("D06")
        person.update(sites=sorted(sites), hold=sorted(holds))


def reconcile(view, subjects, oa, events, contexts, mentions):
    """Join first-stage candidates to scenario rows without allocating a hex.

    Person rows/sites are positive evidence only. The negative and attachment
    references are separate, retaining original scope and non-arrival status.
    The caller verifies source fingerprints and complete totals independently.
    """
    require(all(type(x) is dict for x in (view, subjects, oa, contexts, mentions))
            and type(events) is list, "BA_INPUT")
    try:
        schedule._index(subjects, dated=False)
        require(all(s["strict"] == "UNRESOLVED" and s["propagate"] is False
                    for s in subjects.values()), "BA_SUBJECT")
        src, refs, rows, expected = _rows(contexts, mentions, subjects)
        sequence, direct, tables = _events(events, subjects, src, refs, rows, expected)
        people = _candidates(view, subjects, oa, sequence, direct, tables)
        _join(people, rows)
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("BA_SCHEMA") from exc
    linked = sum(bool(p["rows"]) for p in people.values())
    summary = dict(candidates=len(people), rows=len(rows), mentions=len(refs),
                   events=len(sequence), linked=linked, unlinked=len(people)-linked,
                   holds=dict(Counter(h for p in people.values() for h in p["hold"])),
                   modes=dict(Counter(r["mode"] for r in rows.values())),
                   roles=dict(Counter(m["role"] for m in refs.values())),
                   direct=len(direct), tables=sum(map(len, tables.values())),
                   special=sum(len(r["special"]) for r in rows.values()))
    return dict(people=people, rows=rows, summary=summary, approved=False, strict="UNRESOLVED")
