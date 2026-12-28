"""Validate U before accepting any new G.1 orders."""
from contextlib import redirect_stdout
from io import StringIO
import runpy
import sys

import custody
from custody import check,pinned
import source_u

PROFILE = "DEV-LAND-REPEATED-DUTY"
LOCAL = custody.LOCAL/"p2-v"
PARENT = "0dfb3ef5690f8b761b03b84411b76c03fb7920cedb423a09463389aa4097ebb4"
PROOF = custody.ROOT/"harness/p2/u-2026-12-16/verify.py"
VHASH = "4161b3f80246193c37d94fdf75159dc9e28d96cfb1f3b98e010d7d18836b841a"


def _pack(doc):
    check(doc["stage"]=="P2-U" and doc["parent"]==source_u.PARENT
          and len(doc["episodes"])==29 and doc["strict"]=="BLOCKED"
          and not doc["engine_input"] and not doc["game_ready"],"PARENT")
    pack = source_u.snapshot()
    check(pack.dp.graph.hash==doc["summary"]["graph_hash"] and
          all(pack.previous[k]==doc[k] for k in ("holds","lineage","pins","gaps","addendum","readings")),
          "INHERIT")
    pack.u_review = doc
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
