"""Pin the P2-R review and recover the same authenticated Q camp forks."""
from contextlib import redirect_stdout
from io import StringIO
import runpy
import sys
import custody
from custody import check,pinned
import source_r

PROFILE = "DEV-LAND-GUARD-SPLIT"
LOCAL = custody.LOCAL/"p2-s"
PARENT = "9d1a834f57b390ce41bf002468785476410cd7e5163d485b4a91592b875ecdeb"
PROOF = custody.ROOT/"harness/p2/r-2026-12-16/verify.py"
VHASH = "041b25734f71883de826bc2b5bb0d38edbe39df78baa38b76826831e1ab501d8"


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
    check(parent["stage"]=="P2-R" and parent["parent"]==source_r.PARENT
          and len(parent["episodes"])==25 and parent["strict"]=="BLOCKED"
          and not parent["engine_input"] and parent["readings"]==source_r.PINS,"PARENT")
    pinned(source_r.PROOF,source_r.VHASH)
    base = runpy.run_path(str(source_r.PROOF))["assemble"]()[0]
    pack = source_r._pack(base)
    check(pack.dp.graph.hash==parent["summary"]["graph_hash"] and
          all(base[k]==parent[k] for k in ("holds","lineage","pins","gaps","addendum")),"INHERIT")
    pack.previous = parent
    return pack


def load():
    return _pack(prior())
