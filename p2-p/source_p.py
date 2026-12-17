"""Verify P2-O review 002 before reconstructing source inputs for DEV-LAND-HANDOFF."""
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
import source_o
from types import SimpleNamespace

BASE = Path(__file__).resolve().parent
PROFILE = "DEV-LAND-HANDOFF"
LOCAL = custody.LOCAL/"p2-p"
PARENT = "4ad5cff2d727bdcebf51f5abc28c0c5ba252115061b96d50110973b3c8a7314a"
PROOF = custody.ROOT/"harness/p2/o-2026-12-16/verify.py"
VHASH = "6ee079e90d8cf3939799b7ace17104f8713312d3c4213251bc49efc6a3ceb648"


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
    return _pack(prior())


def _pack(parent):
    # O verifies the N replay. Read N again only for original intake receipts.
    check(parent["parent"]==source_o.PARENT and parent["summary"]["interruptions"]==329
          and parent["stage"]=="P2-O" and len(parent["escorts"])==9 and len(parent["fates"])==7,
          "PREDECESSOR")
    pinned(source_o.PROOF,source_o.VHASH)
    h = runpy.run_path(str(source_o.PROOF))["assemble"]()[0]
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
    first.update(a)
    other.update(b)
    return SimpleNamespace(extra=extra,dp=dp,archive=archive,parent=parent,transfers=h,table=table,morale=first,second=second,
                           gaps=h["gaps"],sources=source_m.samples(l),mode="LOW")
