"""Authenticate the complete P2-K chain and pin the two readings for P2-L."""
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
import source_k
from types import SimpleNamespace

BASE = Path(__file__).resolve().parent
PROFILE = "DEV-LAND-RETURN"
LOCAL = custody.LOCAL/"p2-l"
PARENT = "e05cf165f39451d37ab46f8677410add3002efe31df2868740ae2b35b81eb977"
PROOF = custody.ROOT/"harness/p2/k-2026-12-16/verify.py"
VHASH = "f3d0de94e707cb78f1281e8ec33fd13cf0f3a656ff2f98dd200994b30c28652b"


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
          h["summary"]["samples"]==9 and h["summary"]["completed"]==20 and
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
    pinned(source_k.PROOF,source_k.VHASH)
    j,_ = runpy.run_path(str(source_k.PROOF))["assemble"]()
    return SimpleNamespace(dp=dp,archive=archive,parent=h,table=table,morale=first,second=second,
                           gaps=h["gaps"],sources=samples(h,j))


CASES = ("duty","links","capture","penalty","stand")


def samples(k,j):
    check(k["parent"]==source_k.PARENT and k["stage"]=="P2-K" and j["stage"]=="P2-J","ORIGIN")
    block = next(r for r in k["stops"] if r["id"]=="duty")
    check(block["reason"]=="UNRESOLVED_CW_DUTY" and block["node"]=="III.G.2","DUTY")
    refs = {r["id"]:r["source"] for r in k["screened"] if r["status"]!="QUIET_ELIGIBLE"}
    inherited = {r["id"]:r for r in j["episodes"] if r["id"] in refs}
    check(refs=={key:r["hash"] for key,r in inherited.items()} and set(refs)==set(CASES[1:]),"ORIGIN")
    return {"duty":block,**inherited}
