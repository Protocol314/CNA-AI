"""Load the sealed P2-P sources, including the earlier P2-O readings."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import runpy
import sys
import custody
from custody import check,pinned
import source_p

BASE = Path(__file__).resolve().parent
PROFILE = "DEV-LAND-PURSUIT"
LOCAL = custody.LOCAL/"p2-q"
PARENT = "ed1eec8ff849a2c0725d9cabc60f2100e7e6a3d6f01e2031d4bf33a9fd0edf7e"
PROOF = custody.ROOT/"harness/p2/p-2026-12-16/verify.py"
VHASH = "e3927b4b81fc33744e18cbf24cd22ad7edfe8cb17ae36f90fec2c1f4e26dc536"


def prior():
    pinned(PROOF,VHASH)
    previous = sys.path.copy()
    try:
        with redirect_stdout(StringIO()):
            proof = runpy.run_path(str(PROOF))
            check(proof["ANCHOR"]==PARENT,"PARENT")
            doc,meta = proof["assemble"]()
            proof["verify_traces"](doc)
            proof["reports"](doc,meta)
    finally:
        sys.path[:] = previous
    return doc


def _pack(parent):
    check(parent["stage"]=="P2-P" and parent["parent"]==source_p.PARENT
          and len(parent["episodes"])==18 and len(parent["camps"])==8
          and parent["strict"]=="BLOCKED" and not parent["engine_input"],"PARENT")
    pinned(source_p.PROOF,source_p.VHASH)
    base = runpy.run_path(str(source_p.PROOF))["assemble"]()[0]
    pack = source_p._pack(base)
    check(pack.dp.graph.hash==parent["summary"]["graph_hash"] and
          all(base[k]==parent[k] for k in ("holds","lineage","pins","gaps","addendum")),"INHERIT")
    pack.parent = parent
    return pack


def load():
    return _pack(prior())
