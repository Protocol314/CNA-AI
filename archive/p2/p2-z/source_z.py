"""Validate Y before accepting any new G.1 orders."""
from contextlib import redirect_stdout
from io import StringIO
import runpy
import sys

import custody
from custody import check,pinned
import source_y

PROFILE = "DEV-LAND-RESPONSE"
LOCAL = custody.LOCAL/"p2-z"
PARENT = "85d55a22925cbd6076638a1158d6ae672308e3aef26e643e612f11f1c5d53e87"
PROOF = custody.ROOT/"harness/p2/y-2026-12-17/verify.py"
VHASH = "da5a04de317408b5c8244792e58dac5eafddb3f7a467534b054cb831a830beae"


def _pack(doc):
    check(doc["stage"]=="P2-Y" and doc["parent"]==source_y.PARENT
          and len(doc["episodes"])==39 and doc["strict"]=="BLOCKED"
          and not doc["engine_input"] and not doc["game_ready"],"PARENT")
    pack = source_y.snapshot()
    check(pack.dp.graph.hash==doc["summary"]["graph_hash"] and
          all(pack.previous[k]==doc[k] for k in ("holds","lineage","pins","gaps","addendum","readings")),
          "INHERIT")
    pack.y_review = doc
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
