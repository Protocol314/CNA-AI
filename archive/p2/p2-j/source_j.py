"""Authenticate the complete P2-I chain and pin the two readings for P2-J."""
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
PROFILE = "DEV-LAND-RECONSTITUTE"
LOCAL = custody.LOCAL/"p2-j"
PARENT = "4a5b69d7a19c5a5c0ef1eaa839596fd080230587acba9801e3084bfc1b5bd68d"
PROOF = custody.ROOT/"harness/p2/i-2026-12-16/verify.py"
VHASH = "4519555d9816385a847f4c1c72d5d08edbc0285aa813e2fcc148f600005eca05"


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
          h["summary"]["samples"]==12 and h["summary"]["completed"]==20 and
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


def addendum():
    import json
    raw = pinned(custody.directory(13)/"register-001.jsonl",
                 "d4560b0ff1c0f3b3010047084e4294d3fd64da1095968086f1d38408fc894ce7")
    entry = custody.unique([json.loads(line) for line in raw.splitlines()],"id")["ADD-13"]
    check(entry["status"]=="HOLD" and entry["strict"]=="UNRESOLVED"
          and entry["applied"] is False,"ADDENDUM")
    return entry
