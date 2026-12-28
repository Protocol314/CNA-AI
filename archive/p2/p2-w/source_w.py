"""Validate V before accepting any new G.1 orders."""
from contextlib import redirect_stdout
from io import StringIO
import runpy
import sys

import custody
from custody import check,pinned
import source_v

PROFILE = "DEV-LAND-CUSTODY-CHAIN"
LOCAL = custody.LOCAL/"p2-w"
PARENT = "1888a5862c56b6307d4c4aea6a832410e4ed38bbc8b504d28d90ed886cec4a8e"
PROOF = custody.ROOT/"harness/p2/v-2026-12-17/verify.py"
VHASH = "b0544467a32f0bee975a14b8167964c9bbece39cac010fae374e88d91e52da12"


def _pack(doc):
    check(doc["stage"]=="P2-V" and doc["parent"]==source_v.PARENT
          and len(doc["episodes"])==28 and doc["strict"]=="BLOCKED"
          and not doc["engine_input"] and not doc["game_ready"],"PARENT")
    pack = source_v.snapshot()
    check(pack.dp.graph.hash==doc["summary"]["graph_hash"] and
          all(pack.previous[k]==doc[k] for k in ("holds","lineage","pins","gaps","addendum","readings")),
          "INHERIT")
    pack.v_review = doc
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
