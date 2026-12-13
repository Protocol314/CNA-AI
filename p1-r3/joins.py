"""Fieldwise boundary rereads. No-derived-position and no-traversal contract."""
from collections import Counter
import re

from lineage import exact
from boundaries import positions, classify


def projection(mark):
    if type(mark) is not str or not re.fullmatch(r"[YXN?][CO?][LSM?]", mark):
        raise ValueError("PROBE")
    if mark[0] == "N":
        return "N"
    if mark[0] != "Y" or "?" in mark:
        return "?"
    return mark[2] if mark[1] == "C" else mark[2].lower()


def resolve(a, b, prior):
    projection(a)
    projection(b)
    if "X" in (a[0], b[0]):
        return "WRONG_NUMBER"
    if any(x != y and "?" not in (x,y) for x,y in zip(a,b)):
        return "DISPUTED"
    if "?" in a+b:
        return "INCOMPLETE"
    if prior != "?" and prior != projection(a):
        return "PRIOR_CONFLICT"
    return "SUPPORTED"


def prior_differences(reading, prior):
    if prior == "?":
        return []
    reference = "N??" if prior == "N" else "Y" + ("C" if prior.isupper() else "O") + prior.upper()
    return [label for label,old,new in zip(("digits","closure","surface"),reference,reading)
            if "?" not in (old,new) and old != new]


def targets(previous):
    held = {}
    for r in previous["seams"]:
        for k, a, b in zip(positions(r["seam"], r["row"]), r["A"], r["B"]):
            if "?" in (a,b):
                held[k] = b if a == "?" else a
            if r["status"] == "CHECK_CLOSURE" and k.endswith("01"):
                held[k] = a
    if len(held) != 50:
        raise ValueError("R2_TARGETS")
    return held


def audit(previous, first, second):
    keys = targets(previous)
    for batch, who in ((first, "R"), (second, "M")):
        if batch["reader"] != who or batch["sha256"] != previous["sources"]["maps"]:
            raise ValueError("MAP_SOURCE")
        exact(batch["rows"], keys)
    inspected, groups = {}, []
    for key, prior in sorted(keys.items()):
        a, b = first["rows"][key], second["rows"][key]
        decision = resolve(a,b,prior)
        fields = [x if x == y else "?" for x, y in zip(a, b)]
        inspected[key] = {"R": a, "M": b, "prior": prior, "status": decision,
                          "prior_differences":{"R":prior_differences(a,prior),
                                               "M":prior_differences(b,prior)},
                          "agreed_fields": "".join(fields), "projection": projection(a)
                          if decision == "SUPPORTED" else None}
    for row in previous["seams"]:
        seam, n = row["seam"], row["row"]
        cells = positions(seam, n)
        if not set(cells).intersection(keys):
            continue
        proposed = [inspected[k]["projection"] if k in keys else m
                    for k, m in zip(cells, row["A"])]
        after = "HOLD"
        if None not in proposed and "?" not in proposed:
            after = classify(seam, n, "".join(proposed))
        groups.append({"seam": seam, "row": n, "prior": row["status"],
                       "review": after, "access": "UNRESOLVED"})
    return {"probes": inspected, "groups": groups, "source_id": "maps",
            "prior_unchanged": True, "access": "BLOCKED", "hold": "H01"}


def summary(report):
    data = list(report["probes"].values())
    return {"probes": len(data), "fields": {
                k: sum(d["agreed_fields"][i] != "?" for d in data)
                for i,k in enumerate(("digits","closure","surface"))},
            "by_status": dict(Counter(d["status"] for d in data)),
            "prior_differences":sum(any(d["prior_differences"].values()) for d in data),
            "by_row": dict(Counter(d["review"] for d in report["groups"])),
            "rows": len(report["groups"]), "access": "BLOCKED"}
