"""Authenticate the complete P2-N seal, interrupted branches and originating L snapshots."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import json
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
import source_m
import source_n
from types import SimpleNamespace

BASE = Path(__file__).resolve().parent
PROFILE = "DEV-LAND-CUSTODY"
LOCAL = custody.LOCAL/"p2-o"
PARENT = "af26f0c4f818bfa66e3204adc94425d561c4b38a58023db8938afbc0e0320623"
PROOF = custody.ROOT/"harness/p2/n-2026-12-16/verify.py"
VHASH = "aebb017e26873ed7b7837447ba56d9992091a36e63523c6b61e97fccd2415e05"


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
          h["summary"]["samples"]==14 and h["summary"]["completed"]==20 and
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
    a,b,extra = source_m.supplement()
    check(h["parent"]==source_n.PARENT and len(h["transfers"])==5,"READINGS")
    pinned(source_m.PROOF,source_m.VHASH)
    l = runpy.run_path(str(source_m.PROOF))["assemble"]()[0]
    halted = runpy.run_path(str(PROOF))["trials"]("holds")
    check(len(halted)==329 and len({custody.digest(r) for r in halted})==329,"INTERRUPTS")
    check(custody.digest(halted)==json.loads((PROOF.parent/"result.json").read_bytes())["sweep"]["holds_digest"],
          "INTERRUPT_HASH")
    first.update(a)
    other.update(b)
    return SimpleNamespace(extra=extra,dp=dp,archive=archive,parent=h,table=table,morale=first,second=second,
                           gaps=h["gaps"],sources=source_m.samples(l),halted=halted,mode="LOW")
