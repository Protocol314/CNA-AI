"""R2 same-row optical audit. No movement graph or terrain permissions."""
import re

from provenance import exact, IntegrityError
from seams import build_seams

JOINS = ("AB", "BC", "CD", "DE")
COLUMNS = ("33", "34", "01")


def validated(batch, who, source):
    exact(batch, ("reader", "sha256", "seams"))
    if batch["reader"] != who or batch["sha256"] != source:
        raise IntegrityError("MAP_SOURCE")
    exact(batch["seams"], JOINS)
    for cols in batch["seams"].values():
        exact(cols, COLUMNS)
        for word in cols.values():
            if type(word) is not str or not re.fullmatch(r"[LSMlsmNX?]{60}", word):
                raise ValueError("COLUMN")
    return batch["seams"]


def positions(seam, row):
    return [sheet + f"{row:02}" + c for sheet, c in zip(seam[0]*2+seam[1], COLUMNS)]


def previous_marks(previous):
    result = {}
    for item in previous["observations"]:
        key = item["id"]
        if item["source_id"] != "maps" or key[3:] not in COLUMNS:
            continue
        number, boundary, field = item["value"]
        mark = {"LAND": "L", "SEA": "S", "MIXED": "M", "UNKNOWN": "N"}[field]
        result[key] = "N" if number == "NONE" else mark if boundary == "CLOSED" else mark.lower()
    return result


def classify(seam, row, marks):
    if marks == "NNN":
        return "OUTSIDE"
    if any(m in "SsMm" for m in marks):
        return "COAST"
    if marks not in ("LNL", "LLL", "LLl"):
        return "NO_PAIR"
    left, overlap, right = positions(seam, row)
    # N is a joint observation of no printed number. It creates no phantom position.
    samples = {key: (key[1:], "CLOSED" if mark == "L" else "OPEN", "LAND")
               for key, mark in zip((left, overlap, right), marks) if mark != "N"}
    graph = build_seams(samples)
    if marks == "LLl":
        if graph.candidates.get(right) != overlap or right not in graph.blocked:
            raise IntegrityError("OPEN_PAIR")
        return "OPEN_PAIR"
    end = graph.canonical(right)
    if (end != (right if marks == "LNL" else overlap)
            or end not in graph.neighbors[left] or left not in graph.neighbors[end]):
        raise IntegrityError("ASYMMETRIC")
    if marks == "LNL":
        # A recorded observation of an unnumbered half is not a missing observation.
        # Preserve the more restrictive R1 result alongside the D02 geometry probe.
        explicit = build_seams({**samples, overlap: ("NONE", "OPEN", "UNKNOWN")})
        if not {overlap, right} <= explicit.blocked or right in explicit.neighbors[left]:
            raise IntegrityError("R1_PARTIAL")
        return "PROVISIONAL_ADJACENCY"
    return "ALIAS"


def survey(a, b, source, baseline):
    first, second = validated(a, "A", source), validated(b, "B", source)
    rows = []
    for seam in JOINS:
        for row in range(1, 61):
            x, y = ("".join(reader[seam][c][row-1] for c in COLUMNS)
                    for reader in (first, second))
            issues = []
            for key, m, n in zip(positions(seam, row), x, y):
                if "?" in (m, n):
                    issues.append("UNREADABLE")
                elif "X" in (m, n):
                    issues.append("NUMBER")
                elif m != n:
                    issues.append("DISAGREE")
                elif baseline.get(key, m) != m:
                    issues.append("R1_MISMATCH")
            status = issues[0] if issues else classify(seam, row, x)
            record = {"seam": seam, "row": row, "A": x, "B": y, "matched": 3-len(issues),
                      "issues": issues, "status": status, "access": "UNRESOLVED"}
            if status == "PROVISIONAL_ADJACENCY":
                record.update(explicit_half="BLOCKED", omit_unnumbered="SYMMETRIC")
            rows.append(record)
    return rows


def inspect_edges(rows, recheck):
    """Non-blind review may hold an alias. It can never promote a disputed probe."""
    zoom, east = recheck["zoom"], recheck["east_closure"]
    to_zoom, to_check = set(), set()
    for r in rows:
        keys = positions(r["seam"], r["row"])
        to_zoom.update(k for k, a, b in zip(keys, r["A"], r["B"]) if "?" in (a, b))
        if r["status"] == "ALIAS":
            to_check.add(keys[2])
    exact(zoom, to_zoom)
    exact(east, to_check)
    if (any(x not in ("?", "L") for x in east.values()) or
            any(type(x) is not str or not re.fullmatch(r"[LSMlsmNX?]", x) for x in zoom.values())):
        raise IntegrityError("RECHECK")
    for r in rows:
        right = positions(r["seam"], r["row"])[2]
        if r["status"] == "ALIAS" and east[right] != "L":
            r["status"] = "CHECK_CLOSURE"
    return {"zoom": zoom, "east_closure": east, "review": "NONBLIND", "promotions": 0}
