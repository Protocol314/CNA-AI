"""Validate AB before accepting any new G.1 orders."""
from contextlib import redirect_stdout
from io import StringIO
import runpy
import sys

import custody
from custody import check,pinned
import source_ab

PROFILE = "DEV-LAND-REPAIR"
LOCAL = custody.LOCAL/"p2-ac"
PARENT = "c5ebeaa31df244f8e2c5771dbd734f844a7e8dc22350e62257388bd5481a21d3"
PROOF = custody.ROOT/"harness/p2/ab-2026-12-17/verify.py"
VHASH = "4a630bf4e1eb7e7416f9267844815301113593c24d0e157ecbb30e6e715d3772"


def _pack(doc):
    check(doc["stage"]=="P2-AB" and doc["parent"]==source_ab.PARENT
          and len(doc["episodes"])==48 and doc["strict"]=="BLOCKED"
          and not doc["engine_input"] and not doc["game_ready"],"PARENT")
    pack = source_ab.snapshot()
    check(pack.dp.graph.hash==doc["summary"]["graph_hash"] and
          all(pack.previous[k]==doc[k] for k in ("holds","lineage","pins","gaps","addendum","readings")),
          "INHERIT")
    pack.ab_review = doc
    decision(pack.archive)
    return pack


def snapshot(*,full=False):
    pinned(PROOF,VHASH)
    previous = sys.path.copy()
    try:
        with redirect_stdout(StringIO()):
            proof = runpy.run_path(str(PROOF))
            check(proof["ANCHOR"]==PARENT,"PARENT")
            doc,meta = proof["assemble"]()
            if full:
                proof["verify_traces"](doc,recursive=False)
            proof["reports"](doc,meta)
    finally:
        sys.path[:] = previous
    return _pack(doc)


def load():
    return snapshot(full=True)

def decision(archive):
    """Read only. Existing private corrections and DEV proposals stay separate."""
    links = custody.unique(archive["links"])
    scoped = {}
    for name,locator,applied in (
        ("SEP-013-1","§8.17",True),("SEP-014-1","§8.23",True),
        ("SEP-022-1","§10.3",False),("SEP-024-1","§12.44",False),
        ("SEP-047-1","§22.34",True),("SEP-048-1","§22.8",False),
        ("ADD-16","§21.63",False)):
        row = links[name]
        check(row["status"]==("APPLIED_PRIVATE" if applied else "SUPPORTED")
              and row["locator"]==locator and row["applied_private"] is applied
              and not row["project_effect"] and row["strict"]=="UNRESOLVED","AC_SCOPE")
        scoped[name] = custody.digest(row)
    return scoped
