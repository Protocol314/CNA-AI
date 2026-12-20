"""AQ. Join authenticated, unapplied candidate schedules without activating them.

The host authenticates the complete inventory. Structural checks here also
work on a closed synthetic graph. Output retains private source metadata and
must remain inside the same boundary as the input.
"""
from collections import defaultdict
from copy import deepcopy

from .kernel import SIDES, integer, require, token


_SOURCE = {"initial": ("INITIAL",), "arrive": ("ARRIVE",), "withdraw": ("WD",),
           "return": ("RTN",), "attach": ("INITIAL", "ARRIVE"), "replace": ("REPLACE",)}
_KINDS = {"NOTE"} | {label for labels in _SOURCE.values() for label in labels}


def _date(at):
    require(type(at) is list and len(at) == 2 and all(integer(n, 1) for n in at)
            and at[0] <= 111 and at[1] <= 3, "AQ_DATE")


def _ids(items):
    require(type(items) is list and all(token(k) for k in items)
            and len(set(items)) == len(items), "AQ_IDS")
    return set(items)


def _index(table, dated=True):
    require(type(table) is dict, "AQ_INDEX")
    for key, row in table.items():
        require(token(key) and type(row) is dict and row.get("id") == key
                and row.get("side") in SIDES, "AQ_RECORD")
        if dated:
            _date(row.get("at"))


def _sources(contexts, mentions, subjects):
    seen = set()
    for key, c in contexts.items():
        require(c.get("propagate") is False and c.get("applied") is False, "AQ_SOURCE_HOLD")
        require(token(c.get("kind")) and c["kind"] in _KINDS, "AQ_CONTEXT_KIND")
        ids = _ids(c.get("mentions"))
        require(ids <= mentions.keys() and not ids & seen, "AQ_MENTION_LIST")
        seen.update(ids)
        _ids(c.get("scope"))
        excluded = c.get("row_exclusions")
        require(type(excluded) is dict and excluded.keys() <= ids, "AQ_EXCLUSION")
        _ids(list(excluded.values()))
        ordinals = set()
        for mid in ids:
            m = mentions[mid]
            require(m.get("row") == key and m["side"] == c["side"] and m["at"] == c["at"]
                    and m.get("kind") == c.get("kind") and integer(m.get("ordinal"), 1)
                    and token(m.get("status")) and token(m.get("role"))
                    and "subject" in m, "AQ_MENTION")
            ordinals.add(m["ordinal"])
            subject = m["subject"]
            if subject is None:
                require(m.get("status") == "AMBIGUOUS", "AQ_AMBIGUITY")
            else:
                require(token(subject) and subject in subjects
                        and subjects[subject]["side"] == m["side"]
                        and m.get("status") != "AMBIGUOUS", "AQ_MENTION_SUBJECT")
            require((mid in excluded) == (m.get("role") == "EXCLUDE")
                    and (mid not in excluded or excluded[mid] == subject), "AQ_EXCLUSION")
        require(ordinals == set(range(1, len(ids) + 1)), "AQ_ORDINAL")
    require(seen == mentions.keys(), "AQ_ORPHAN_MENTION")


def _earlier(keys, event, by_id):
    for key in _ids(keys):
        require(key in by_id and by_id[key]["at"] < event["at"]
                and by_id[key]["side"] == event["side"], "AQ_PREDECESSOR")


def _sequence(event, by_id):
    kind = event["kind"]
    prior = event.get("predecessors")
    _earlier(prior, event, by_id)
    require(event.get("requires_actual_withdrawal") is (kind == "return")
            and token(event.get("review")), "AQ_CONDITION")
    if kind == "return":
        require(prior and all(by_id[k]["kind"] == "withdraw" for k in prior), "AQ_RETURN")
    else:
        require(prior or event["review"] == "UNRESOLVED", "AQ_WITHDRAWAL")
    group = event["group"]
    if group is not None:
        require(type(group) is dict and group.get("applied") is False
                and group.get("inherit_members") is False, "AQ_GROUP_HOLD")
        _date(group.get("at"))
        require(all(group.get(k) == event[k]
                    for k in ("id", "at", "subject", "predecessors", "review")),
                "AQ_GROUP_LINK")
        for attr in ("support", "context_only", "blocked_by"):
            _earlier(group.get(attr), event, by_id)


def _row(e, contexts, mentions, flags):
    kind = e["kind"]
    sequential = kind in ("return", "withdraw")
    excluded = _ids(e.get("exclusions" if sequential else "row_exclusions"))
    scopes = _ids(e.get("scope" if sequential else "row_scopes"))
    if e["row"] is None:
        allowed = ((kind == "initial" and "OA_DEPLOYED" in flags)
                   or (kind == "arrive" and flags & {"OA_ONLY", "R2_D08"})
                   or (kind == "withdraw" and e.get("review") == "AFTER_REPLACEMENT"))
        require(allowed and e["mention"] is None and not excluded and not scopes, "AQ_NO_ROW")
        return
    require(token(e["row"]) and e["row"] in contexts and token(e["mention"])
            and e["mention"] in mentions, "AQ_ROW")
    c, m = contexts[e["row"]], mentions[e["mention"]]
    require(c["side"] == e["side"] and c["at"] == e["at"] and c["kind"] in _SOURCE[kind]
            and m["row"] == c["id"] and m["subject"] == e["prior_subject"], "AQ_ORIGIN")
    roles = ("ATTACHED",) if kind == "attach" else ("OLD", "NEW") if kind == "replace" else ("NAMED",)
    require(m.get("role") in roles, "AQ_ROLE")
    require(scopes == set(c["scope"]) and excluded == set(c["row_exclusions"].values())
            and e["subject"] not in excluded, "AQ_SCOPE")


def link(events, subjects, contexts, mentions):
    """Check both directions of each association, then sort by stage and ID."""
    require(type(events) is list and all(type(e) is dict and token(e.get("id"))
            for e in events), "AQ_EVENTS")
    by_id = {e["id"]: e for e in events}
    require(len(by_id) == len(events), "AQ_DUPLICATE")
    _index(by_id)
    _index(subjects, dated=False)
    _index(contexts)
    _index(mentions)
    _sources(contexts, mentions, subjects)
    by_subject, by_row, used = defaultdict(set), defaultdict(set), set()
    for key, e in by_id.items():
        require(e.get("strict") == "UNRESOLVED" and e.get("applied") is False
                and e.get("inherit_members") is False, "AQ_HOLD")
        require(token(e.get("kind")) and e["kind"] in _SOURCE
                and all(k in e for k in ("row", "mention", "group")), "AQ_KIND")
        for attr in ("subject", "prior_subject"):
            require(token(e.get(attr)) and e[attr] in subjects
                    and subjects[e[attr]]["side"] == e["side"], "AQ_SUBJECT")
        flags = _ids(e.get("flags", []))
        require(e.get("rebound") is (e["subject"] != e["prior_subject"])
                and e["rebound"] == ("HQ_ONLY" in flags), "AQ_REBIND")
        require((e["kind"] == "attach") == ("NOT_ARRIVAL" in flags)
                and (e["kind"] == "replace") == ("REPLACEMENT_ONLY" in flags), "AQ_ACTION")
        if e["kind"] in ("withdraw", "return"):
            _sequence(e, by_id)
        else:
            require("flags" in e and e["group"] is None and "predecessors" not in e, "AQ_PROFILE")
        _row(e, contexts, mentions, flags)
        by_subject[e["subject"]].add(key)
        if e["row"] is not None:
            require(e["mention"] not in used, "AQ_REUSED_MENTION")
            used.add(e["mention"])
            by_row[e["row"]].add(key)
    for sid, s in subjects.items():
        require(s.get("strict") == "UNRESOLVED" and s.get("propagate") is False
                and _ids(s.get("event_ids")) == by_subject[sid], "AQ_SUBJECT_INDEX")
    for cid, c in contexts.items():
        require(_ids(c.get("events")) == by_row[cid]
                and bool(by_row[cid]) == (c["kind"] != "NOTE"), "AQ_ROW_INDEX")
    result = deepcopy(events)
    for e in result:
        e.setdefault("flags", [])
    return sorted(result, key=lambda e: (e["at"], e["id"]))
