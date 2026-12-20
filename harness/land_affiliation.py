"""AO. Check both open P1 exceptions without inferring lifetimes or activating them."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from land_catalog import index, rows
from land import hierarchy, organization
from land.kernel import require, digest


def run():
    entries, exceptions = index("subjects"), rows("exceptions")
    finding = index("findings", 13)["H03"]
    require(not finding["released"] and finding["strict"] == "UNRESOLVED"
            and finding["observed"]["open_exceptions"] == len(exceptions), "AO_HOLD")
    # The levels and coordinates below are synthetic scaffolding only.
    base, events = {}, []
    for row in exceptions:
        child, parent = row["subject"], row["parent"]
        require(row["kind"] == "ASSIGNMENT" and not row["applied"] and row["until"] is None
                and entries[child]["side"] == entries[parent]["side"], "AO_EXCEPTION")
        for key, level in ((parent, "brigade"), (child, "battalion")):
            base[key] = dict(side=entries[key]["side"], level=level,
                             at=key, assigned=None, attached=None)
        events.append(dict(time=row["at"]+[1, 1], unit=child, relation="assigned",
                           before=None, after=parent))
    events.sort(key=lambda e:e["time"])
    records = []
    # Scan the entire timeline, including each relevant organization window.
    for gt in range(1, 112):
        for os in range(1, 4):
            for window in (1, 2):
                at = [gt, os, window, 1]
                tree = hierarchy.snapshot(base, events, at)
                for row in exceptions:
                    subject = tree[row["subject"]]
                    require(subject["attached"] is None and
                            (subject["assigned"] == row["parent"]) == (at[:2] >= row["at"]), "AO_DRIFT")
                records.append([at, digest(tree)])
    parents = sorted(set(row["parent"] for row in exceptions))
    try:
        organization.dissolve(tree, parents, at, confirmed=finding["released"])
    except ValueError as e:
        require(str(e) == "UNRESOLVED_AO_DISSOLUTION", "AO_UNKNOWN_HOLD")
    else:
        raise ValueError("AO_UNAPPROVED")
    return dict(windows=len(records), open_exceptions=len(exceptions), approvals=0,
                anchor=digest(records)), records


if __name__ == "__main__":
    print(json.dumps(run()[0], sort_keys=True))
