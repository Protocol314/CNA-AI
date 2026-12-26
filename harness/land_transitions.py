"""BY. Join the retained BG population to new receipts, without padding."""
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from land_siting import archive
from land_operations import graph, trace
from land_windows import _Coverage, _triples
from land import integration, transition_audit as audit
from land.kernel import SIDES, canonical, digest, require


_PINS = {
    "BG":"3f59cce425c5ba13f5d88f5c390f6380d07a08a6c47923398bfa983182fb1c8b",
    "BT":"0a86f41b4fee7589741803cfdced49f893b577d53616819310dd140df31ac824",
    "BU":"b66b2326e46f39ac925af52b28bfa1e5be56e80be0f9fff8a282cfe3f9d38f65",
    "BV":"5401006a18ce949fe3cc330f0a3070d3f6ed206fc82606ea3406d48be077dd5c",
    "BW":"bf4a151e50e4a49789853d0aae0570c26c6d2f0bc75949e62d453f2d120f76bf",
    "BX":"721eea94f854b1d91b2fa340695f6647775f4116be042c33ea9525d725e70519",
}


def _review(step,item,cohort):
    packet = item["bundle"]
    require(packet["domain"] == audit.DOMAINS[step],"BY_SCOPE")
    row = audit.check(packet,expected=digest(packet))
    events = trace(row.pop("path"))
    require(canonical(events) == canonical(item["trace"]) and
            canonical(row["bounds"]) == canonical(item["steps"]) and
            all(i and events[i-1]["target"] == at for at,i in row["bounds"]) and
            row["status"] == item["status"] and row["reason"] == item["reason"],"BY_MATCH")
    seen = {i for i,e in enumerate(events) if e["choice"] in audit.TRIPLES}
    for w in row["witnesses"]:
        i = w["index"]
        require(i in seen and all(events[i][k] == w[k] for k in
                ("node","target","active","cycle","choice")) and
                (not w["event"] or row["bounds"][w["event"]-1][1] == i),"BY_WINDOW")
        seen.remove(i)
    require(not seen,"BY_CAUSE")
    control = ((step == "BX" and item["label"] == "control")
               or (step == "BW" and item["back"])
               or (step == "BU" and item["label"] == "pass")
               or (step == "BT" and item["mode"] in ("baseline","control")))
    return row | dict(stage=step,control=control,part=cohort.record(events,False))


def run():
    _,model,_,_ = graph()
    catalog = _triples(model)
    prior = archive("BG",_PINS["BG"])
    gaps = {tuple(r) for r in prior[-1]["remaining"]}
    require(gaps == {(src,k,dst) for k,(src,dst) in audit.TRIPLES.items()} and
            gaps < catalog and len(catalog) == 67 and len(model.nodes) == 45 and
            {(a,b) for a,_,b in catalog} == integration.LINKS,"BY_BASELINE")
    cohort = _Coverage(model)
    records = []
    for step in audit.DOMAINS:
        rows = archive(step,_PINS[step])
        if step in ("BV","BW"):
            require(type(rows[0]) is list,"BY_METADATA")
            rows = rows[1:]
        records.extend(_review(step,item,cohort) for item in rows)
    require(cohort.edges <= catalog,"BY_GRAPH")
    subset = [r for r in records if r["status"] == "OS_COMPLETE"]
    causes = [w for r in subset for w in r["witnesses"]]
    core = [w for r in subset if not r["control"] for w in r["witnesses"]]
    actual = {(w["node"],w["choice"],w["target"]) for w in core}
    require(actual == gaps and actual <= cohort.edges and
            all({w["active"] for w in core if w["choice"] == k} == set(SIDES)
                for k in audit.TRIPLES),"BY_PARTIES")
    total = catalog-gaps | actual
    require(len({r["receipt"] for r in records}) == len(records)
            == len({r["orders"] for r in records}),"BY_DUPLICATE")
    counts = dict(by_stage=dict(Counter(r["stage"] for r in records)),
                  statuses=dict(Counter(r["status"] for r in records)),
                  stopped=dict(Counter(r["reason"] for r in records if r["reason"])),
                  witnesses=dict(Counter(w["choice"] for w in causes)),
                  controls=sum(r["control"] for r in records),
                  excluding_controls=dict(Counter(w["choice"] for w in core)),
                  commands=sum(r["commands"] for r in records),accepted=sum(r["accepted"] for r in records),
                  raw=sum(r["draws"] for r in records),new_transitions=cohort.transitions,
                  new_edges=len(cohort.edges),catalog=len(catalog),prior=len(catalog-gaps),
                  reached=len(total),missing=len(catalog-total),ports=len(integration.PORTS),
                  strict_grants=0,live_dependencies=0)
    records.append(dict(base=_PINS,projected=dict(cohort.counts),gaps=prior[-1]["remaining"]))
    return counts | dict(anchor=digest(records)),records


if __name__ == "__main__":
    print(json.dumps(run()[0],sort_keys=True))
