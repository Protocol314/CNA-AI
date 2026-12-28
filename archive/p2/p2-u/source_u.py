"""Authenticate T and fork its S combat receipts before hypothetical convoy orders."""
from contextlib import redirect_stdout
from io import StringIO
import runpy
import sys

import custody
from custody import check,pinned
import source_t

PROFILE = "DEV-LAND-STAGE-CONTINUATION"
LOCAL = custody.LOCAL/"p2-u"
PARENT = "4e7af19cc1fbdbe7606b0f82d2dafe4c3efeae307b1b21b4c68f894b663587e5"
PROOF = custody.ROOT/"harness/p2/t-2026-12-16/verify.py"
VHASH = "7ab4a2235b12888bfc3cd21fc5df2b721def311ea6ea484be13f33c967f938e5"


def _pack(doc):
    check(doc["stage"]=="P2-T" and doc["parent"]==source_t.PARENT
          and len(doc["episodes"])==28 and doc["strict"]=="BLOCKED"
          and not doc["engine_input"] and not doc["game_ready"],"PARENT")
    pack = source_t.snapshot()
    check(pack.dp.graph.hash==doc["summary"]["graph_hash"] and
          all(pack.previous[k]==doc[k] for k in ("holds","lineage","pins","gaps","addendum","readings")),
          "INHERIT")
    pack.t_review = doc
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
