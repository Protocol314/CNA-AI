"""Load the sealed P2-Q sources, including the earlier P2-P readings."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import json
import runpy
import sys
import custody
from custody import check,pinned
import source_q

BASE = Path(__file__).resolve().parent
PROFILE = "DEV-LAND-GUARD-COMBAT"
LOCAL = custody.LOCAL/"p2-r"
PARENT = "cf5e3973b78be9e96c1c788633c7b6fb91d36f8aa02e8740dd1842cb3db80a95"
PROOF = custody.ROOT/"harness/p2/q-2026-12-16/verify.py"
VHASH = "1e2f4d4e16c5228958446894e467a12c118fa2f678c323cf18aceea1c97f0076"


PINS = {"positive-A":"87533a306e13cb97ab687c843fd53b22763aa311af2cd8c67a792ecc45298488",
        "positive-B":"4ac5c64ccaa7e1f13069cbbfaffbad1c5f9490ebf2c8513165e02a3b5a596a11"}


def positive():
    a,b = [json.loads(pinned(LOCAL/(key+".json"),h)) for key,h in PINS.items()]
    check(a.keys()==b.keys()==set(map(str,range(4,9))),"LEVELS")
    for level in a:
        for x in range(1,7):
            for y in range(1,7):
                code = 10*x+y
                top = next((v for hi,v in a[level] if code<=hi),None)
                bottom = next((v for lo,v in reversed(b[level]) if lo<=code),None)
                check(type(top) is type(bottom) is int and top==bottom,"MODIFIER")
    return a,b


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
    check(parent["stage"]=="P2-Q" and parent["parent"]==source_q.PARENT
          and len(parent["episodes"])==17 and len(parent["camps"])==15
          and parent["strict"]=="BLOCKED" and not parent["engine_input"],"PARENT")
    pinned(source_q.PROOF,source_q.VHASH)
    base = runpy.run_path(str(source_q.PROOF))["assemble"]()[0]
    pack = source_q._pack(base)
    check(pack.dp.graph.hash==parent["summary"]["graph_hash"] and
          all(base[k]==parent[k] for k in ("holds","lineage","pins","gaps","addendum")),"INHERIT")
    a,b = positive()
    check(a.keys().isdisjoint(pack.morale) and b.keys().isdisjoint(pack.second["morale"]),"OVERLAP")
    pack.morale.update(a)
    pack.second["morale"].update(b)
    pack.parent = parent
    return pack


def load():
    return _pack(prior())
