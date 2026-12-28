"""Validate W before accepting any new G.1 orders."""
from contextlib import redirect_stdout
from io import StringIO
import runpy
import sys

import custody
from custody import check,pinned
import source_w

PROFILE = "DEV-LAND-MULTI-GUARD"
LOCAL = custody.LOCAL/"p2-x"
PARENT = "b5fe5a581941c8d12e337ebed659a32be1c70e6f2af171be37c9bad29714b2b4"
PROOF = custody.ROOT/"harness/p2/w-2026-12-17/verify.py"
VHASH = "f51ebe3d359110024e7aa2357e5799cf7214dc55d485472249976ce5f10074d3"


def _pack(doc):
    check(doc["stage"]=="P2-W" and doc["parent"]==source_w.PARENT
          and len(doc["episodes"])==29 and doc["strict"]=="BLOCKED"
          and not doc["engine_input"] and not doc["game_ready"],"PARENT")
    pack = source_w.snapshot()
    check(pack.dp.graph.hash==doc["summary"]["graph_hash"] and
          all(pack.previous[k]==doc[k] for k in ("holds","lineage","pins","gaps","addendum","readings")),
          "INHERIT")
    pack.w_review = doc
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
