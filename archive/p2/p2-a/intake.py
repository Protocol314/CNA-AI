"""Build a private, immutable P2-A index, graph and replay pack."""
from contextlib import redirect_stdout
import io
from pathlib import Path
import runpy
import sys

import custody as store
from custody import check, digest
import phase
import registry
import report
import scenarios

BASE = Path(__file__).resolve().parent
NUM = "P2-A"
LOCAL = store.LOCAL/"p2-a"
DEST = LOCAL/"review-001"
PARENT = "731851d9cbe811ef309fc1098ea23060c1f0b6c9d6c5a6ebef1f09295f9d5f5a"
PROOF = store.ROOT/"harness/p1/r13-2026-12-15/verify.py"
PROOF_SHA = "a37d5de317bdfba970fdef6585862af8630102fe6905d9b0c644c977ad55678a"
PINS = {
    "A": "a2221b29d63fa58474a497c457d91ef543901d993298f48a566a1243f63b4664",
    "B": "c55b7c6a8570d57a94c372293cee55875946d148cd83cf013303001fa746f7b7",
    "id-R": "7ecccc0bed37eec64cd7ae13e5e8b1eb9b8b32d876b062d5e242acbadc99da0b",
    "id-B": "aebeb659b09587c4ced76ee9778a3068a8e8255a6ac7b8c56c88159f65c8a811",
    "plan": "23780ee7eeaac47f741ec89473a5167d347885dca1d778eed7957ecd576fc9a8",
    "scope": "b27688a3be428e1deedf18e983e048101c88196baeeadcf2434534021cce113e",
}
CONTENT = "f32a357312df0a316fca6b64428a3c6bddd60a3d93672e3c430ef56919cf92fb"
TABLES = ("rules","controls","nodes","edges","links","charts","issues","reconciled","hooks","trace","samples")


def parent():
    store.pinned(PROOF,PROOF_SHA)
    with redirect_stdout(io.StringIO()):
        runpy.run_path(str(PROOF))["main"]()
    base = store.archive(13,PARENT)
    check(base["summary"]["p1_fixture_gate"]=="PASS" and
          base["holds"]=={f"H0{i}":"UNRESOLVED" for i in range(1,7)} and
          all(not r["released"] for r in base["findings"]) and
          base["distribution"]=="EXCLUDED" and not base["game_ready"],"P1")
    return base


def references(doc):
    refs = {f"land-rules:{i}" for i in range(1,48)}
    for row in doc["links"]:
        refs.update((row["source"],row["base"]))
    refs.update(r["source"] for r in doc["charts"])
    return refs


def open_session(anchor, *, gt=1, profile=phase.PROFILE, budget=2048, sample="local"):
    """Open a verified structural fixture, with no P1 game data in its cursor."""
    check(profile==phase.PROFILE,"PROFILE")
    doc = build()
    store.verify(sys.modules[__name__],doc,anchor)
    graph = phase.Graph(doc["nodes"],doc["edges"])
    check(graph.hash==doc["summary"]["graph_hash"],"GRAPH")
    return phase.Session(graph,gt=gt,profile=profile,budget=budget,sample=sample)


def build():
    base = parent()
    stage = sys.modules[__name__]
    notes = store.notes(stage)
    pages = store.pages()
    data = registry.build(base, notes, pages)
    graph = phase.Graph(data["nodes"],data["edges"])
    data.update(scenarios.exercise(graph,[r[0] for r in notes["B"]["sequence"]]))
    refs = sorted(references(data))
    sources = store.evidence(pages,refs)
    files = ("phase.py","registry.py","scenarios.py","independent.py","report.py","tests/test_independent.py")
    hashes = {name:store.sha((BASE/name).read_bytes()) for name in files}
    summary = dict(profile=phase.PROFILE,indexed=len(data["rules"]),sections=len(notes["A"]["sections"]),
                   printed=len(notes["A"]["sequence"]),nodes=len(graph.nodes),edges=len(data["edges"]),
                   cases_reconciled=len(data["reconciled"]),links=len(data["links"]),
                   charts=len(data["charts"]),charts_external=sum(r["match"]=="EXTERNAL" for r in data["charts"]),
                   controls=len(data["controls"]),issues=len(data["issues"]),
                   samples=len(data["samples"]),events=len(data["trace"]),
                   references=len(refs),holds_unresolved=len(base["holds"]),graph_hash=graph.hash,
                   structure="PASS",land_rules="PARTIAL",victory="NOT_RUN",full="BLOCKED")
    return dict(format="land-structure/1",stage=NUM,parent=PARENT,readings=PINS.copy(),
                source_lock=base["source_lock"],page_index=base["page_index"],pins=base["pins"],
                evidence=sources,rights=base["rights"],distribution="EXCLUDED",additional_build=hashes,
                profile=phase.PROFILE,strict="BLOCKED",holds=base["holds"],rules_applied=0,
                engine_input=False,game_ready=False,new_approvals=0,new_applied=0,
                summary=summary,**data)


def views(doc):
    # Locally useful graph and navigation CSV. The CLI will never publish these.
    dot = ["digraph phase {","  rankdir=LR;"]
    for n in doc["nodes"]:
        kind = {"AUTO":"box","STOP":"doublecircle"}.get(n["owner"],"ellipse")
        dot.append(f'  "{n["id"]}" [shape={kind},label="{n["id"]} / {n["owner"]}"];')
    for e in doc["edges"]:
        label = e["choice"] if e["guard"]=="ALWAYS" else e["choice"]+" / "+e["guard"]
        dot.append(f'  "{e["source"]}" -> "{e["target"]}" [label="{label}"];')
    dot.append("}")
    views = {"graph.dot":("\n".join(dot)+"\n").encode(),"phase.html":report.render(doc)}
    for group in sorted({r["inventory"] for r in doc["rules"]}):
        rows = [r for r in doc["rules"] if r["inventory"]==group]
        for start in range(0,len(rows),300):
            views[f"{group}-{start//300+1}.csv"] = store.csv_bytes(
                ("rule_id","page","section_label","origin","nodes","links","table_ref","status"),
                [(r["rule_id"],r["page"],r["section_label"],r["origin"]," ".join(r["nodes"]),
                  " ".join(r["links"])," ".join(r["table_ref"]),r["status"]) for r in rows[start:start+300]])
    return views
