"""Authenticate the complete P2-H chain and pin the two readings for P2-I."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import runpy
import sys

import bridge
import chain_f
import custody
from custody import check,pinned
import evidence
import phase
import readings_e
import source_h

BASE = Path(__file__).resolve().parent
PROFILE = "DEV-LAND-CONVERGE"
LOCAL = custody.LOCAL/"p2-i"
PARENT = "18c869d61f12c22639452451e391609d857a9830ac8516feffd4485576c32808"
PROOF = custody.ROOT/"harness/p2/h-2026-12-16/verify.py"
VHASH = "c464d206b8eb3577bf9a32d024303814bbd9f95b7b096d76df857b00d3220a0f"


def prior():
    pinned(PROOF,VHASH)
    prev = sys.path.copy()
    try:
        with redirect_stdout(StringIO()):
            proof = runpy.run_path(str(PROOF))
            check(proof["ANCHOR"]==PARENT,"PARENT")
            h,meta = proof["assemble"]()
            proof["verify_traces"](h)
            proof["reports"](h,meta)
    finally:
        sys.path[:] = prev
    return h


def load():
    h = prior()
    archive,rules = evidence.source()
    graph = phase.Graph(archive["nodes"],archive["edges"])
    check(h["summary"]["graph_hash"]==graph.hash and h["holds"]==archive["holds"] and
          h["summary"]["samples"]==10 and h["summary"]["completed"]==20 and
          [r["id"] for r in h["lineage"] if not r["closing_tip"]]==["missing"],"TRANSFER")
    readings_e.check_links(archive)
    rates,barrage,secondary = bridge.readings()
    dp = bridge.Pack(graph,rules,rates,barrage,secondary["retreat_limit"],{})
    _,table,b = readings_e.read()
    first,other = chain_f.morale()
    second = dict(combat=secondary,result=b,morale=other)
    counts = source_h.crosscheck(table,first,second)
    check([(r["id"],r["blocked"],r["status"]) for r in h["gaps"]]==
          [("missing",3,"UNRESOLVED"),("morale",1,"UNRESOLVED")] and
          all(counts[r["id"]]==r["checked"] for r in h["gaps"]),"GAPS")
    return source_h.Pack(dp,archive,h,table,first,second,h["gaps"])
