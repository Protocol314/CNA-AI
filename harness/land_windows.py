"""BG private cross-check of authenticated windows and completed boundaries.

The A samples exercise structural alternatives. The BC/BD/BE cohort is
reconstructed separately from receipts. Short and vehicle checkpoints
have their own calendars and may never pad the Land graph counts.
"""
from collections import Counter, defaultdict
from dataclasses import asdict
from hashlib import sha256
import json
import re

from land import integration, qualification, replay_return, replay_stage
from land.kernel import canonical, digest, integer, require

_A = "646e95b17524c604d98bee8a10b91e0533619247896f297349a9be4116d7bba6"


def legacy_digest(value):
    """P1-R10 / P2-A used UTF-8 text and JSON arrays for cursor tuples."""
    raw = json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)
    return sha256(raw.encode("utf8")).hexdigest()


def partition(path, turns, tail):
    """Split regenerated choices using only the stored GT lengths and checksums."""
    require(type(path) is list and path and all(type(e) is str and e for e in path)
            and type(turns) is list and len(turns) <= 111 and type(tail) is list,"BG_PATH")
    parts,pos = [],0
    for i,row in enumerate(turns,1):
        require(type(row) is list and len(row) == 3,"BG_CUT")
        gt,n,pin = row
        require(integer(gt,1) and gt == i and integer(n,1) and pos+n <= len(path)
                and type(pin) is str and re.fullmatch("[0-9a-f]{64}",pin),"BG_TURN_KEY")
        parts.append((gt,path[pos:pos+n],pin))
        pos += n
    require(path[pos:] == tail and (not tail or len(turns) < 111),"BG_TAIL")
    if tail:
        parts.append((len(turns)+1,tail,None))
    return parts


def _original(phase, model, trace):
    from harness.land_catalog import LOCAL, _raw
    folder = LOCAL/"p2-a/review-001"
    pins = json.loads(_raw(folder/"manifest.json",_A))["sha256"]

    def table(name):
        return list(map(json.loads,_raw(folder/name,pins[name]).splitlines()))

    hooks = table("hooks-001.jsonl")
    expected = {("I","SCENARIO","P2","H02"),("II","LOGISTICS","P3","H05"),
                ("III","AIR","P4","H05"),("VI","VICTORY","P2","H04")}
    require(len(hooks) == 4 and {(e["at"],e["kind"],e["stage"],e["hold"]) for e in hooks} == expected
            and all(e["status"] == "BLOCKED" and e["relation"] == "REVIEW_SCOPE_ONLY"
                    for e in hooks),"BG_HOOKS")
    samples = table("samples-001.jsonl")
    graph_pin = legacy_digest([phase.PROFILE,table("nodes-001.jsonl"),table("edges-001.jsonl")])
    groups = defaultdict(list)
    for name in sorted(p for p in pins if p.startswith("trace-") and p.endswith(".jsonl")):
        for e in table(name):
            groups[e["sample"]].append(e)
    require({s["id"] for s in samples} == groups.keys() and len(groups) == len(samples) == 6,"BG_SAMPLES")
    for spec in samples:
        key = spec["id"]
        raw = groups[key]
        c = phase.Cursor(spec["gt"])
        tip = legacy_digest([key,graph_pin,asdict(c)])
        events = trace([r["choice"] for r in raw],c.gt,whole=True)
        for row,step in zip(raw,events,strict=True):
            body = {k:v for k,v in row.items() if k != "hash"}
            option = model.options(c)[1][row["choice"]]
            new = phase.replace(phase.EFFECTS[option.effect](c),node=option.target,version=c.version+1)
            require(canonical({k:row[k] for k in step}) == canonical(step)
                    and row["version"] == c.version and row["before"] == legacy_digest(asdict(c))
                    and row["after"] == legacy_digest(asdict(new)) and row["previous"] == tip
                    and legacy_digest(body) == row["hash"],"BG_A_EVENT")
            c,tip = new,row["hash"]
        require(len(events) == spec["events"] and tip == spec["tip"] and c.node == spec["stop"],"BG_A_CLOSE")
        yield key,events


def _triples(model):
    return {(node,e.choice,e.target) for node,options in model.edges.items() for e in options}


class _Coverage:
    def __init__(self,model):
        self.nodes,self.edges = set(),set()
        self.model = model
        self.counts = Counter()
        self.turns = self.fragments = self.transitions = 0

    def record(self,events,whole):
        windows = integration.project(events,whole=whole)
        self.turns += int(whole)
        self.fragments += int(not whole)
        self.transitions += len(events)
        self.counts.update(row["key"] for row in windows)
        for e in events:
            self.nodes.update((e["node"],e["target"]))
            self.edges.add((e["node"],e["choice"],e["target"]))
        return dict(gt=events[0]["gt"],whole=whole,length=len(events),stop=events[-1]["target"],
                    trace=digest(events),visits=len(windows),projection=digest(windows))

    def summary(self):
        edges = _triples(self.model)
        require(self.edges <= edges and self.nodes <= self.model.nodes.keys()
                and set(self.counts) <= {p.key for p in integration.PORTS},"BG_EDGE_SET")
        return dict(turns=self.turns,fragments=self.fragments,transitions=self.transitions,
                    nodes=len(self.nodes),edges=len(self.edges),missing=len(edges-self.edges),
                    distinct_ports=len(self.counts),opportunities=sum(self.counts.values()),
                    tactical=self.counts["TACTICAL"],returns=self.counts["AIR_RETURN"])


def _linked(step,item,expected,trace,cohort):
    vehicle = type(item) is list
    package = item[-1] if vehicle else item["bundle" if step == "BC" else "package"]
    pin = expected["manifest"]
    domain = package["domain"]
    if vehicle:
        checked = replay_return.review(package,expected=pin)
        path = []
    else:
        checked = replay_stage.review(package,expected=pin,with_path=True)
        path = checked.pop("path")
    require(canonical(checked | dict(step=step,manifest=pin)) == canonical(expected),"BG_CHECKPOINT")
    snapshot = package["start"] | {k:checked.get(k) for k in ("status","terminal","assessment")}
    scope = qualification.assess(domain,snapshot)
    require(not scope.ranked and not scope.strict and scope.access == "UNRESTRICTED"
            and not scope.variants,"BG_PROMOTION")
    row = dict(step=step,manifest=pin,kind=scope.scope,result=scope.outcome,parts=[])
    if vehicle:
        require(step == "BC" and scope.scope == "RETURN" and scope.outcome == "CLOSED","BG_VEHICLE")
    elif scope.scope == "SHORT":
        require(step == "BE" and path == item["partial"] and not item["turns"]
                and path.count("SHORT_NEXT")+1 == checked["stages"]
                and path.count("SHORT_LIMIT") == 1 and path[-1] == "SHORT_LIMIT"
                and scope.outcome == "UNRESOLVED","BG_SHORT")
    elif step == "BC":
        events = trace(path)
        require(scope.scope == "OPERATION" and canonical(events) == canonical(item["trace"]),"BG_OPERATION")
        row["parts"].append(cohort.record(events,False))
    else:
        require(scope.scope == "CAMPAIGN_SAMPLE","BG_FAMILY")
        for gt,choices,anchor in partition(path,item["turns"],item["partial"]):
            events = trace(choices,gt,whole=anchor is not None)
            require(anchor is None or digest(events) == anchor,"BG_GT_TRACE")
            row["parts"].append(cohort.record(events,anchor is not None))
        if scope.outcome == "NORMAL":
            require(len(row["parts"]) == 111 and all(p["whole"] for p in row["parts"])
                    and row["parts"][-1]["stop"] == "LIMIT","BG_NORMAL")
        if scope.outcome == "AUTOMATIC":
            row["winner"] = checked["terminal"]["winner"]
    return row


def review(book):
    from harness import land_probes
    from harness.land_coverage import _previous
    from harness.land_operations import graph, trace
    phase,model,_,_ = graph()
    edges = _triples(model)
    require(len(model.nodes) == 45 and len(edges) == 67 and
            {(a,b) for a,_,b in edges} == integration.LINKS,"BG_GRAPH")
    structural,linked = _Coverage(model),_Coverage(model)
    samples = [dict(sample=key,part=structural.record(events,True))
               for key,events in _original(phase,model,trace)]
    require(structural.edges == edges and structural.nodes == model.nodes.keys() and
            set(structural.counts) == {p.key for p in integration.PORTS},"BG_STRUCTURE")
    audit,*rules = _previous(book,"BF")
    require(len(rules) == len({r["id"] for r in rules}) == 982 and
            all(r["strict"] == "UNRESOLVED" for r in rules) and
            sum(r["section"] == 32 and r["inventory"] == "INV-04" for r in rules) == 61,
            "BG_RULE_REGISTRY")
    weak_links = {}
    for section in range(1,33):
        rows = [r for r in rules if r["section"] == section]
        require(Counter(r["status"] for r in rows) == book["BF"]["local"]["sections"][str(section)],
                "BG_SECTION")
        weak_links[str(section)] = dict(kind="VARIANT_ONLY" if section == 32 else "NO_DIRECT_TEST",
                                       ids=[r["id"] for r in rows if r["status"] != "DEV_REFERENCE"])
    plans = []
    for step in ("BC","BD","BE"):
        records = _previous(book,step)
        if step == "BE":
            points = records.pop()
            require(set(points) == {"points"} and len(points["points"]) == book[step]["local"]["allocations"],
                    "BG_POINTS")
        plans.extend((step,r) for r in records)
    trials = [_linked(step,r,entry,trace,linked)
              for (step,r),entry in zip(plans,audit["linked"],strict=True)]
    kinds = Counter(r["result"] for r in trials)
    require(kinds == dict(OS_COMPLETE=9,BLOCKED=1,CLOSED=10,RUNNING=2,UNRESOLVED=11,
                          NORMAL=1,AUTOMATIC=2) and len({r["manifest"] for r in trials}) == 36
            and sorted(r["winner"] for r in trials if "winner" in r) == ["AX","CW"],"BG_COHORT")
    require(linked.turns == 149 and linked.counts["TACTICAL"] > 333 and
            linked.counts["REACTION"] == 0 and structural.counts["REACTION"] > 0,"BG_POPULATIONS")
    # Keep additional synthetic evidence out of the frozen BF denominator.
    extra = _Coverage(model)
    probes = []
    for key in land_probes.CASES:
        sample = land_probes.probe(key)
        sample["part"] = extra.record(trace(sample["path"]),False)
        probes.append(sample)
    missing = edges-linked.edges
    gap = missing-extra.edges
    require(len(missing) == 10 and {choice for _,choice,_ in gap} ==
            {"RETREAT","PATROL","ACTIVE","BOTH","OTHER"} and len(gap) == 5
            and linked.nodes | extra.nodes == structural.nodes
            and set(linked.counts) | set(extra.counts) == set(structural.counts),"BG_GAPS")
    # AX can finish on arrival at VI. A completed OS3 can therefore have
    # no outgoing VI edge. The clock and full-graph counts differ by one.
    completed = sum(r["turns"] for r in audit["linked"] if r["step"] in ("BD","BE")
                    and r["status"] != "SHORT_COMPLETE")
    require(completed == linked.turns+1 == linked.counts["AIR_RETURN"] and
            linked.counts["OUTCOME"] == linked.turns,"BG_COMPLETED_GT")
    totals = dict(structure=structural.summary(),linked=linked.summary(),completed_gt=completed,
                  extra=extra.summary(),sample_status=dict(kinds),extra_cases=len(probes),
                  extra_commands=sum(r["receipt"]["commands"] for r in probes),
                  union_edges=len(edges-gap),union_nodes=len(linked.nodes|extra.nodes),
                  union_ports=len(set(linked.counts)|set(extra.counts)),remaining=len(gap),
                  hooks=4,scored_short=0,admitted=0,live_effects=0)
    gaps = dict(prior_missing=[list(t) for t in sorted(missing)],remaining=[list(t) for t in sorted(gap)],
                weak_links=weak_links,structural=dict(structural.counts),
                linked=dict(linked.counts),extra=dict(extra.counts))
    return totals, samples+trials+probes+[gaps]
