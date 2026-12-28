"""Validate X before accepting any new G.1 orders."""
from contextlib import redirect_stdout
from io import StringIO
import runpy
import sys

import custody
from custody import check,pinned
import source_x

PROFILE = "DEV-LAND-REPEATED-FRONTS"
LOCAL = custody.LOCAL/"p2-y"
PARENT = "f9973ae2fe3337284400df136652afa2624587bde1bbe9c92811ec80066ba41f"
PROOF = custody.ROOT/"harness/p2/x-2026-12-17/verify.py"
VHASH = "b4e902a9d5c301adfbc14ee2df7a8a20a09b2fc2a8505e6e55db40791566b779"


def _pack(doc):
    check(doc["stage"]=="P2-X" and doc["parent"]==source_x.PARENT
          and len(doc["episodes"])==26 and doc["strict"]=="BLOCKED"
          and not doc["engine_input"] and not doc["game_ready"],"PARENT")
    pack = source_x.snapshot()
    check(pack.dp.graph.hash==doc["summary"]["graph_hash"] and
          all(pack.previous[k]==doc[k] for k in ("holds","lineage","pins","gaps","addendum","readings")),
          "INHERIT")
    pack.x_review = doc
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
                proof["verify_traces"](doc)
                proof["reports"](doc,meta)
    finally:
        sys.path[:] = previous
    return _pack(doc)


def load():
    return snapshot(full=True)
