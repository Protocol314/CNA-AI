"""Authenticate the complete P2-J chain and pin the two readings for P2-K."""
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
PROFILE = "DEV-LAND-SHORTFALL"
LOCAL = custody.LOCAL/"p2-k"
PARENT = "26a7b8c717324dcb18a09c2797280c35ee86a27462521ac3dc9e80029445b5be"
PROOF = custody.ROOT/"harness/p2/j-2026-12-16/verify.py"
VHASH = "911d610c6b653ce98b23b153adb9c35970c12728d175b5ad2a1f03757c46992a"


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
          h["summary"]["samples"]==11 and h["summary"]["completed"]==20 and
          [r["id"] for r in h["lineage"] if not r["closing_tip"]]==["missing"],"TRANSFER")
    check(h["summary"]["composition_holds"]==12 and h["addendum"]["status"]=="HOLD","INHERIT")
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
