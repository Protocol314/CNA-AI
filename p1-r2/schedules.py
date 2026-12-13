"""Fixed sample, identified by sheet and row. Never join on a number alone."""
from collections import Counter
from dataclasses import asdict
import re

from provenance import AX, CW, SEP, AIR, IntegrityError, exact, digest
from inputs import oa_date
from timeline import Moment, Event, Ledger, replay

# Tuple positions and identities are defined in READERS.md. OA uses OS/GT.
SCHEMA = {
    "AX0": ("location",)*3, "AX1": ("oa",)*3, "AX2": ("gt",),
    "AX3": ("oa",)*7, "AX4": ("gt",)*6, "AX5": ("oa", "change"), "AX6": ("count",)*4,
    "CW0": ("location",)*3, "CW1": ("oa",)*7, "CW2": ("gt",)*6, "CW3": ("gt",)*2,
    "CW4": ("gt", "gt", "gt", "ref", "gt", "gt"), "CW5": ("gt", "gt", "ref", "ref"),
    "CW6": ("present", "other")*2,
}
PAGES = {
    "AX0": [AIR, 31], "AX1": [SEP, 4], "AX2": [AX, 2], "AX3": [AX, 19],
    "AX4": [AX, 2], "AX5": [AX, 19], "AX6": [AX, 2, 3],
    "CW0": [AIR, 31], "CW1": [CW, 6, 15, 10, 8], "CW2": [CW, 3],
    "CW3": [CW, 3], "CW4": [CW, 4], "CW5": [SEP, 1], "CW6": [CW, 3, 4],
    "CW7": [CW, 3], "CW8": [CW, 4],
}
CASES = {
    "AX0": "§60.31", "AX1": "§4.44b(1)", "AX2": "§4.43b",
    "AX3": "OA", "AX4": "§4.43b", "AX5": "OA.note-a", "AX6": "§4.43b",
    "CW0": "§60.41", "CW1": "OA", "CW2": "§4.43a", "CW3": "§4.43a",
    "CW4": "§4.43a", "CW5": "§4.43a", "CW6": "§4.43a", "CW7": "§4.43a", "CW8": "§4.43a",
}
SPLIT_PAGES = {"AX6": [2, 2, 3, 3], "CW1": [6, 15, 15, 15, 10, 8, 6], "CW6": [3, 3, 4, 4]}
TOKENS = {"change": ("WD", "REPLACE", "ARRIVE"), "present": ("ABSENT", "PRESENT"),
          "other": ("YES", "NO")}


def date(text, order):
    if order == "OA":
        return list(oa_date(text))
    if order != "GT" or type(text) is not str or not re.fullmatch(r"[1-9][0-9]{0,2}/[1-3]", text):
        raise ValueError("DATE")
    gt, os = map(int, text.split("/"))
    Moment(gt, os, 1)
    return [gt, os]


def field(kind, value):
    if type(value) is not str or not 1 <= len(value) <= 16:
        raise ValueError("FIELD")
    if value in ("?", "NONE"):
        return
    if kind == "location":
        if value != "DETACHED" and not re.fullmatch(
                r"[A-E](?:0[1-9]|[1-5][0-9]|60)(?:0[1-9]|[12][0-9]|3[0-4])", value):
            raise ValueError("POSITION")
    elif kind == "gt":
        date(value, "GT")
    elif kind == "oa":
        if value != "D":
            date(value, "OA")
    elif kind == "ref":
        if not re.fullmatch(r"[1-9][0-9]{0,2}/[1-9][0-9]{0,2}", value) or max(map(
                int, value.split("/"))) > 111 or min(map(int, value.split("/"))) > 3:
            raise ValueError("REF")
    elif kind == "count":
        if not re.fullmatch(r"0|[1-9][0-9]?", value):
            raise ValueError("COUNT")
    elif value not in TOKENS[kind]:
        raise ValueError("ENUM")


def reconcile(x, y):
    return x if x == y and x != "?" else None


def markers(a, b):
    def inventory(rows):
        if type(rows) is not list or not 1 <= len(rows) <= 128:
            raise ValueError("MARKERS")
        last = [0, 0]
        for token in rows:
            if token == "?":
                continue
            if type(token) is not str or not re.fullmatch(r"(?:WD|RTN)@[1-9][0-9]{0,2}/[1-3]", token):
                raise ValueError("MARKER")
            at = date(token.split("@")[1], "GT")
            if at < last:
                raise ValueError("MARKER_ORDER")
            last = at
        return Counter(v for v in rows if v != "?")
    first, second = inventory(a), inventory(b)
    both = first & second
    return {"agreed": {k: sum(n for t, n in both.items() if t.startswith(k+"@"))
                        for k in ("WD", "RTN")},
            "common": dict(both), "exact": a == b and "?" not in a,
            "only_A": dict(first-second), "only_B": dict(second-first),
            "unknown": [a.count("?"), b.count("?")]}


def timeline(subject, ops):
    scope = digest(["reference-check/2", subject, ops])
    events = [Event(f"{subject}-{i}", Moment(*when, i), kind, subject, "", ref)
              for i, (kind, when, ref) in enumerate(ops, 1)]
    if len({(e.at.gt, e.at.os) for e in events}) != len(events):
        raise ValueError("SAME_TIME")
    ledger = Ledger(scope)
    end = ledger.append(0, events)
    if replay(scope, ledger.records(), end.tip).state_hash != end.state_hash:
        raise IntegrityError("REPLAY")
    return {"subject": subject, "scope": scope, "tip": end.tip, "state_hash": end.state_hash,
            "events": [asdict(e) for e in events],
            "active": [subject in ledger.at(e.at).active for e in events]}


def fields(a, b):
    values, disputes = {}, []
    for r in a, b:
        exact(r, PAGES)
        for key, kinds in SCHEMA.items():
            if type(r[key]) is not list or len(r[key]) != len(kinds):
                raise ValueError("COUNT")
            for kind, value in zip(kinds, r[key]):
                field(kind, value)
    for key in SCHEMA:
        for i, (x, y) in enumerate(zip(a[key], b[key])):
            ref = f"{key}.{i}"
            values[ref] = reconcile(x, y)
            if values[ref] is None:
                disputes.append(ref)
    return values, disputes


def compare_dates(v, previous):
    rows = []
    for loc, oa in (("AX0.0", "AX1.0"), ("AX0.1", "AX1.1"), ("AX0.2", "AX1.2"),
                    ("CW0.0", "CW1.0"), ("CW0.1", "CW1.1"), ("CW0.2", "CW1.2")):
        where, when = v[loc], v[oa]
        status = "CHECK"
        if where and when and when != "NONE":
            if where not in ("DETACHED", "NONE") and when == "D":
                status = "DEPLOYED"
            elif where in ("DETACHED", "NONE") and when != "D":
                status = "SEPARATE" if where == "DETACHED" else "NOT_LISTED"
        rows.append({"kind": "opening", "refs": [loc, oa], "status": status})

    def compare(oa, schedule, kind, order="GT"):
        x, y = v[oa], v[schedule]
        status, first, second = "CHECK", None, None
        if x not in ("D", "NONE", None) and y not in ("D", "NONE", None):
            first, second = date(x, "OA"), date(y, order)
            status = "SAME_DATE" if first == second else "DATE_CONFLICT"
        rows.append({"kind": kind, "refs": [oa, schedule], "oa": first, "other": second,
                     "status": status})
    compare("AX1.2", "AX2.0", "axis_supplement")
    for i in range(6):
        compare(f"AX3.{i}", f"AX4.{i}", "axis_schedule")
    compare("AX3.6", "AX5.0", "axis_note", "OA")
    if v["AX5.1"] != "REPLACE":
        rows[-1]["status"] = "CHECK"
    compare("CW1.2", "CW2.0", "cw_schedule")
    compare("CW1.4", "CW3.1", "cw_schedule")
    compare("CW1.5", "CW5.0", "cw_supplement")
    # The matching date of a different formation cannot override a conflict.
    prior = {r["id"]: r["value"] for r in previous["observations"]}
    if prior["DATELEGEND"] != ["OS", "GT"] or prior["DEPLOY"] != ["D", "1", "1"]:
        raise IntegrityError("LEGEND")
    if v["CW1.4"] != prior["CW1"][1]:
        rows[-2]["status"] = "R1_MISMATCH"
    for oa, other in (("CW1.4", "CW3.0"), ("CW1.0", "CW4.0")):
        same = (v[oa] not in (None, "NONE", "D") and v[other] not in (None, "NONE")
                and date(v[oa], "OA") == date(v[other], "GT"))
        rows.append({"kind": "identity", "refs": [oa, other], "status": "KEEP_SEPARATE",
                     "same_date": same})
    return rows


def supplement(v, inventory, routes):
    route = routes["SEP-006-1"]
    if (route["decision_id"] != "D08" or route["source_id"] != SEP or route["pdf_page"] != "1"
            or route["applied"] != "NO" or route["strict_resolution"] != "UNRESOLVED"):
        raise IntegrityError("D08")
    proposals = []
    for i, op in enumerate(("arrive", "withdraw")):
        scheduled = v[f"CW5.{i}"]
        other = v[f"CW6.{2*i+1}"]
        eligible = (scheduled not in (None, "NONE") and v[f"CW6.{2*i}"] == "ABSENT"
                    and other in ("YES", "NO"))
        if eligible and i == 0:
            eligible = (v["CW1.5"] not in ("NONE", "D", None) and
                        date(v["CW1.5"], "OA") == date(scheduled, "GT"))
        if eligible and i == 1:
            eligible = (v["CW1.6"] not in ("NONE", "D", None) and
                        v["CW4.2"] not in (None, "NONE") and
                        date(v["CW1.6"], "OA") < date(scheduled, "GT") < date(v["CW4.2"], "GT")
                        and "RTN@"+v["CW4.2"] in inventory["CW8"]["common"])
        proposals.append({"op": op, "date": scheduled, "other_event": other,
                          "status": "CANDIDATE" if eligible else "CHECK"})
    ref_ok = (proposals[1]["status"] == "CANDIDATE" and v["CW4.3"] not in (None, "NONE")
              and v["CW4.3"] == v["CW5.2"] and v["CW5.2"] != v["CW5.3"]
              and v["CW5.3"] == v["CW5.1"])
    proposals.append({"op": "redirect", "status": "CANDIDATE" if ref_ok else "CHECK",
                      "refs": ["CW4.3", "CW5.2", "CW5.3"]})
    return {"id": route["link_id"], "side": "CW", "proposals": proposals,
            "existing_events_removed": 0, "applied": False}


def traces(v, inventory, checks, extra):
    results = []
    def trace(unit, start, follow, eligible, dependency=None):
        entries = []
        if eligible and v[start] not in ("NONE", None):
            first = [1, 1] if v[start] == "D" else date(v[start], "OA")
            entries.append(("arrive", first, start))
            for op, ref, page in follow:
                value = v[ref]
                if value in ("NONE", None):
                    break
                if page:
                    label = "WD@" if op == "withdraw" else "RTN@"
                    if label+value not in inventory[page]["common"]:
                        break
                entries.append((op, date(value, "GT"), ref))
        if len(entries) != 1+len(follow) or any(a[1] >= b[1] for a, b in zip(entries, entries[1:])):
            results.append({"subject": unit, "status": "CHECK"})
            return
        results.append({**timeline(unit, entries), "dependency": dependency,
                        "status": "CONDITIONAL" if dependency else "REFERENCE"})

    passed = {r["refs"][0] for r in checks if r["status"] in ("DEPLOYED", "SAME_DATE", "SEPARATE")}
    trace("CW-DIV", "CW1.1", [("withdraw", "CW2.4", "CW7"), ("return", "CW2.5", "CW7")],
          "CW0.1" in passed)
    trace("CW-BDE", "CW1.2", [("withdraw", "CW2.1", "CW7"), ("return", "CW2.2", "CW7"),
                              ("withdraw", "CW4.1", "CW8")],
          {"CW0.2", "CW1.2"} <= passed)
    trace("CW-DET", "CW1.3", [("withdraw", "CW2.3", "CW7")], v["CW1.3"] == "D")
    eligible = [p["status"] == "CANDIDATE" for p in extra["proposals"]]
    trace("CW-ADD-A", "CW1.5", [("withdraw", "CW4.4", "CW8"), ("return", "CW4.5", "CW8")],
          eligible[0], extra["id"])
    trace("CW-ADD-B", "CW1.6", [("withdraw", "CW5.1", None), ("return", "CW4.2", "CW8")],
          all(eligible[1:]), extra["id"])
    return results


def audit_roster(a, b, previous, routes):
    v, disputed = fields(a, b)
    inventory = {k: markers(a[k], b[k]) for k in ("CW7", "CW8")}
    checks = compare_dates(v, previous)
    extra = supplement(v, inventory, routes)
    return {"A": a, "B": b, "locators": PAGES, "case_id": CASES, "split_pages": SPLIT_PAGES,
            "disputed": disputed, "matched": len(v)-len(disputed),
            "checks": checks, "cw_markers": inventory, "axis_marker_counts": [
                v[f"AX6.{i}"] for i in range(4)], "axis_change": v["AX5.1"],
            "supplement": extra, "traces": traces(v, inventory, checks, extra),
            "strict": "BLOCKED", "hold": "H02", "scope": "SAMPLED_REFERENCE_ONLY"}
