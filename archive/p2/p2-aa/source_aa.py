"""Validate Z before accepting any new G.1 orders."""
from contextlib import redirect_stdout
from io import StringIO
import runpy
import sys

import custody
from custody import check,pinned
import source_z

PROFILE = "DEV-LAND-MOTOR-COMMIT"
LOCAL = custody.LOCAL/"p2-aa"
PARENT = "b3f971f48740e2684728fba8b7fbee4ed1f903b7e95e8150deed28ac79d74869"
PROOF = custody.ROOT/"harness/p2/z-2026-12-17/verify.py"
VHASH = "cb87f23e95a0dc5fcd94abada52d8a479c2066eac593eced7f0d61d61079d5f4"


def _pack(doc):
    check(doc["stage"]=="P2-Z" and doc["parent"]==source_z.PARENT
          and len(doc["episodes"])==39 and doc["strict"]=="BLOCKED"
          and not doc["engine_input"] and not doc["game_ready"],"PARENT")
    pack = source_z.snapshot()
    check(pack.dp.graph.hash==doc["summary"]["graph_hash"] and
          all(pack.previous[k]==doc[k] for k in ("holds","lineage","pins","gaps","addendum","readings")),
          "INHERIT")
    pack.z_review = doc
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
