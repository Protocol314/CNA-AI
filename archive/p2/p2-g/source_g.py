"""Pinned parents and fixture boundaries. Only the host loads this context."""
from dataclasses import dataclass
from pathlib import Path
import runpy

import chain_f
import custody
from custody import check,digest,pinned

BASE = Path(__file__).resolve().parent
LOCAL = custody.LOCAL/"p2-g"
PROFILE = "DEV-LAND-EXTENDED"
PARENT = "205dd9767d07625996d1ed2b561d37711ac082574e828a6ef83c8d15d1061e18"
PROOF = custody.ROOT/"harness/p2/f-2026-12-16/verify.py"
VHASH = "09983b3dddcf63892d213cf539bb14d569286bbf1c969cfceaef26e0fe15ef3b"


@dataclass(frozen=True,slots=True)
class Context:
    pack: chain_f.Pack
    d: dict
    e: dict
    f: dict


def prior():
    pinned(PROOF,VHASH)
    v = runpy.run_path(str(PROOF))
    check(v["ANCHOR"]==PARENT,"ANCHOR")
    f,m = v["assemble"]()
    v["reports"](f,m)
    return v,f


def load():
    _,f = prior()
    pack = chain_f.load()
    d,e = (runpy.run_path(str(PROOF.parent.parent/(k+"-2026-12-16")/"verify.py"))["assemble"]()[0]
           for k in ("d","e"))
    check(f["parent"]==chain_f.PARENT and f["holds"]==pack.archive["holds"]
          and f["summary"]["graph_hash"]==pack.graph.hash and f["prefix"]==pack.prefix
          and {x["id"]:x for x in f["lineage"]}==pack.lineage,"LINEAGE")
    for item in f["setups"]:
        check(digest(pack.starts[item["id"]].raw)==digest(item),"TRANSFER")
    return Context(pack,d,e,f)


def get(doc,key,name):
    row, = [r for r in doc[key] if r["id"]==name]
    return row


def stopped(doc,name,reason):
    sample = get(doc,"samples",name)
    raw = get(doc,"setups",name)
    row, = [e for e in doc["events"] if e["hash"]==sample["tip"]]
    check(digest(raw)==sample["setup_hash"] and row["sample"]==name
          and digest({k:v for k,v in row.items() if k!="hash"})==sample["tip"]
          and sample["stop"]==row["state"]["hold"]==reason
          and digest(row["state"])==row["after"]==sample["last_state"] and not sample["settled"],"HOLD")
    return raw,row
