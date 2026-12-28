"""Validate AA before accepting any new G.1 orders."""
from contextlib import redirect_stdout
from io import StringIO
import runpy
import sys

import custody
from custody import check,pinned
import source_aa

PROFILE = "DEV-LAND-TRANSPORT"
LOCAL = custody.LOCAL/"p2-ab"
PARENT = "007633152c26242396cc6cdcf5e49b6b86ef47623e7fc157cdc8433e3bb3d698"
PROOF = custody.ROOT/"harness/p2/aa-2026-12-17/verify.py"
VHASH = "18e3597a89948ea0bed248f2b6bd9e185aed7ac7612e96e4131bcebd58069fd6"


def _pack(doc):
    check(doc["stage"]=="P2-AA" and doc["parent"]==source_aa.PARENT
          and len(doc["episodes"])==40 and doc["strict"]=="BLOCKED"
          and not doc["engine_input"] and not doc["game_ready"],"PARENT")
    pack = source_aa.snapshot()
    check(pack.dp.graph.hash==doc["summary"]["graph_hash"] and
          all(pack.previous[k]==doc[k] for k in ("holds","lineage","pins","gaps","addendum","readings")),
          "INHERIT")
    pack.aa_review = doc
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
    import json
    raw = pinned(custody.directory(10)/"decisions-001.jsonl",
                 "0e4ddab51b1463daf660c734224854a2cd75498fb3d9a0e953cee1ecc6a9fa52")
    row = custody.unique([json.loads(x) for x in raw.splitlines()])["SEP-033-1"]
    link = custody.unique(archive["links"])["SEP-033-1"]
    check(row["outcome"]==link["status"]=="SPLIT" and link["locator"]=="§15.56"
          and not (row["approved"] or row["applied"] or link["project_effect"] or link["applied_private"])
          and link["strict"]==row["strict"]=="UNRESOLVED","AB_PIN_SCOPE")
    return custody.digest(row)
