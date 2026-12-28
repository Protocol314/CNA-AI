"""Authenticate the complete P2-M journal and its interrupted decisions for P2-N."""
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
from types import SimpleNamespace

BASE = Path(__file__).resolve().parent
PROFILE = "DEV-LAND-SPLIT-ASSAULT"
LOCAL = custody.LOCAL/"p2-n"
PARENT = "f0b51d77fb9b01904b46f1a0fa1787c7c386e9f437a3232f55f21798d1bcc7c1"
PROOF = custody.ROOT/"harness/p2/m-2026-12-16/verify.py"
VHASH = "69d97e549adbd2681fbe0936d122c64d832def35b2f2dcb0c4bcecd9c1b30bf8"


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
          h["summary"]["samples"]==15 and h["summary"]["completed"]==20 and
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
    check(h["readings"]==source_m.PINS,"READINGS")
    pinned(source_m.PROOF,source_m.VHASH)
    l = runpy.run_path(str(source_m.PROOF))["assemble"]()[0]
    halted = runpy.run_path(str(PROOF))["trials"]("holds")
    check(len(halted)==8 and h["parent"]==source_m.PARENT,"INTERRUPTS")
    first.update(a)
    other.update(b)
    return SimpleNamespace(extra=extra,dp=dp,archive=archive,parent=h,table=table,morale=first,second=second,
                           gaps=h["gaps"],sources=source_m.samples(l),halted=halted)
