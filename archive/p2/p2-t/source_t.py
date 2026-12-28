"""Pin the P2-S review and recover the same authenticated Q camp forks."""
from contextlib import redirect_stdout
from io import StringIO
import runpy
import sys
import custody
from custody import check,pinned
import source_s

PROFILE = "DEV-LAND-GUARD-CONVOY"
LOCAL = custody.LOCAL/"p2-t"
PARENT = "cfdf0ea6fe0f37d78df4ecc650cb4477e0a9c0ed4af60f7028ef345a0501f6be"
PROOF = custody.ROOT/"harness/p2/s-2026-12-16/verify.py"
VHASH = "2e96d66e8143bdac492390fa809eabf889b9b6b593cbab13d3af031898d712ef"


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



def _pack(previous):
    check(previous["stage"]=="P2-S" and previous["parent"]==source_s.PARENT
          and len(previous["episodes"])==28 and previous["strict"]=="BLOCKED"
          and not previous["engine_input"] and not previous["game_ready"],"PARENT")
    pinned(source_s.PROOF,source_s.VHASH)
    base = runpy.run_path(str(source_s.PROOF))["assemble"]()[0]
    pack = source_s._pack(base)
    check(pack.dp.graph.hash==previous["summary"]["graph_hash"] and
          all(base[k]==previous[k] for k in ("holds","lineage","pins","gaps","addendum","readings")),"INHERIT")
    pack.previous = previous
    return pack


def snapshot():
    """Pinned local inputs for isolated tests. Full ancestry is checked in load()."""
    pinned(PROOF,VHASH)
    proof = runpy.run_path(str(PROOF))
    check(proof["ANCHOR"]==PARENT,"PARENT")
    return _pack(proof["assemble"]()[0])


def load():
    return _pack(prior())
