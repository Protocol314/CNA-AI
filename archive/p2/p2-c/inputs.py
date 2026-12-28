"""Verify the prior private packs and reconcile two independently encoded readings."""
from contextlib import redirect_stdout
from dataclasses import dataclass
import io
from itertools import product
import json
import runpy

import custody as store
from custody import check, digest, pinned
import evidence
import phase

PARENT = "193359a84fc7a0fe862b68fe02c2b004632c69c1e21b8704a8d59721c59b2fd2"
PROOF = store.ROOT/"harness/p2/b-2026-12-15/verify.py"
VHASH = "286ad078932f5cfd3d579028cb392a095d613ed3fbfe17f0e5087f5ae1d8925b"
LOCAL = store.LOCAL/"p2-c"
PINS = {"endpoints":"e8b45bfc3b9b75fdf0a9cb334950507181e4a39b1cdf38fcee0b0a59308ec985",
        "wear-A":"9859ccf1320457a45d92985a2d9f911962835121c544099208286c16d473bb6e",
        "wear-B":"e8a03fcd1aa3e2c00513a97923cec938f83fff45e230e7d16c5918c2754072d4"}


@dataclass(frozen=True, slots=True)
class Config:
    graph: phase.Graph
    movement: dict
    wear: dict
    endpoints: dict


def reconcile(a, b):
    for key in ("bar", "bar_range", "hot", "faces", "single_ignore", "alternate"):
        check(digest(a[key]) == digest(b[key]), "WEAR_CONSTANT")
    check(a["faces"] == 6 and len(a["lower"]) == len(b["last_pair"]) == 9 and
          b["ceilings"][-1] is None and b["threshold"] == b["ceilings"][0] and
          a["lower"] == [0, *(n+1 for n in b["ceilings"][:-1])], "WEAR_COLUMNS")
    check([p for p, _ in a["rows"]] == b["percent"] and
          all(len(line)==len(a["lower"]) for _, line in a["rows"]), "WEAR_ROWS")
    count = 0
    for col, caps in enumerate(b["last_pair"]):
        check(len(caps) == len(a["rows"]) and caps == sorted(caps), "WEAR_CAPS")
        for x, y in product(range(1, 1+b["faces"]), repeat=2):
            pair = x*10+y
            left = [p for p,row in a["rows"] if row[col] and row[col][0]<=pair<=row[col][1]]
            right = [p for p,last in zip(b["percent"],caps,strict=True) if pair<=last]
            check(len(left)==1 and left==right[:1], "WEAR_CELL")
            count += 1
    return count


def readings():
    a, b = (json.loads(pinned(LOCAL/(name+".json"), PINS[name])) for name in ("wear-A","wear-B"))
    reconcile(a, b)
    return a, b


def prior():
    pinned(PROOF, VHASH)
    pinned(evidence.LOCAL/"review-001/manifest.json", PARENT)
    with redirect_stdout(io.StringIO()):
        verifier = runpy.run_path(str(PROOF))
        prior, meta, notes = verifier["assemble"]()
        verifier["verify_traces"](prior,notes)
        verifier["reports"](prior,meta)
    archive, rules = evidence.source()
    check(prior["parameters"] == rules and prior["holds"] == archive["holds"] and
          len(prior["issues"]) == 13 and not prior["new_applied"], "PRIOR")
    links = store.unique(archive["links"])
    for key, case in (("ADD-15","21.11"), ("SEP-046-1","21.12"),
                      ("SEP-022-1","10.3"), ("SEP-023-1","11.32")):
        link = links[key]
        check(link["index_case"] == case and link["strict"]=="UNRESOLVED" and
              not link["applied_private"] and not link["project_effect"], "CORRECTIONS")
    graph = phase.Graph(archive["nodes"],archive["edges"])
    check(graph.hash == prior["summary"]["graph_hash"], "GRAPH")
    limits = json.loads(pinned(LOCAL/"endpoints.json",PINS["endpoints"]))
    return Config(graph,rules,readings()[0],limits), archive


def config():
    return prior()[0]
