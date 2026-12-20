"""BA. Verify the private §64 setup inventory and a separate development sample."""
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from land_catalog import index
from land_calendar import ledger
from land_mixed import _read
from land_scenarios import _fragment, _sources, _verify_sites, _windows
from land_terrain import _tables
from land import initial, initial_roster, muster
from land.kernel import SIDES, Session, canonical, digest, require


def _delta(a,b):
    require(type(a) is type(b) or None in (a,b), "BA_ENCODING")
    if isinstance(a, dict):
        require(a.keys() == b.keys(), "BA_KEYS")
        return sum(_delta(a[k],b[k]) for k in a)
    if isinstance(a, list):
        return sum(_delta(x,y) for x,y in zip(a,b,strict=True))
    return int(a != b)


def _readings():
    first = _read("p2-ba/reader-a","d2b60233ca031bbd8c47b147a5ed2efb0e976db12e34ec6c2b3db61411770b2c")
    pin = "ea3d9fb84eec65f737625abc2e72df8efb1756302fc9dbf6ee348ad6bd74576c"
    other, final = (_read("p2-ba/reader-"+i,pin) for i in "br")
    require(_delta(first,other) == 8 and canonical(other) == canonical(final), "BA_DIFFERENCES")
    shared = []
    for label, pin in [
        ("context", "c96e5cb978e11cb8e333bd03342276d6ae176152c05d48c8e8b17edb181dbc58"),
        ("surface", "cf6efaf35cfa51c31fa0f9b8846a13dbb3a1ecf59884aad46ca26731228075f4")]:
        a,b = (_read("p2-ba/"+label+"-"+i,pin) for i in "ab")
        require(canonical(a) == canonical(b), "BA_READING")
        shared.append(a)
    labels = _read("p2-ba/labels-r","6ed8ae3136660561464c4ff8ba43bdc3d995772b127a037f0e8b5fd56bc26686")
    for key in ("air", "reserve", "supply"):
        sides = [*SIDES,"MT"] if key == "air" else SIDES
        require(set(labels[key]) == set(sides) and all(
            len(labels[key][s]) == len(set(labels[key][s])) == len(final[s][key])
            for s in sides), "BA_LABELS")
    return first,final,labels,*shared


def inventory():
    pages = _sources()
    events, subjects, faces, starts = ledger()
    oa, contexts, mentions = map(index, ("oa","contexts","mentions"))
    projection = muster.scan(subjects,faces,oa,events)
    joined = initial_roster.reconcile(projection,subjects,oa,events,contexts,mentions)
    rows = joined["rows"]
    ordered = sorted(rows, key=lambda k:contexts[k]["locator"])
    require(len({tuple(contexts[k]["locator"]) for k in ordered}) == len(ordered)
            and joined["approved"] is False and joined["summary"]["candidates"] == len(joined["people"])
            and all(not p["activated"] for p in joined["people"].values()), "BA_COMPLETE")
    findings = index("findings",13)
    decisions = index("register",13)
    selected = [decisions[f"SEP-{i}-1"] for i in range(105,108)]
    require(set(findings) == {f"H0{i}" for i in range(1,7)}
            and all(not f["released"] and f["strict"] == "UNRESOLVED" for f in findings.values())
            and [item["status"] for item in selected] == ["RETAIN_PROJECTED","HOLD","SPLIT"],
            "BA_NO_RELEASE")
    first, final, labels, context, surface = _readings()
    proof = dict(pages=pages, sources=digest(index("sources",13)), findings=digest(findings),
                 decisions=selected, joined=digest(joined), events=digest(events), subjects=digest(subjects),
                 faces=digest(faces), oa=digest(oa), contexts=digest(contexts), mentions=digest(mentions),
                 first=first, labels=labels, label_readings=1)
    review = initial.inventory(rows=rows, order=ordered, reading=final, context=context,
                               surface=surface, evidence=digest(proof))
    require(not review["activated"] and review["canonical"] is None, "BA_REVIEW")
    return joined, review, proof


def sample(joined, review):
    # Only borrow the sampled terrain, identifiers and developmental stand-ins.
    # Recheck the evidence against BA before constructing a new game and clock.
    windows, sites, _, _ = _windows()
    report, candidate = _verify_sites(windows, sites)
    c = _fragment(windows["60.22"], report, candidate, _tables()[0])["config"]
    c.pop("window")
    members = set()
    for entry in c["entries"]:
        uid = entry["id"]
        p = joined["people"][uid]
        rid, = p["rows"]
        site, = entry["sites"]
        line = review["first_line"][rid]
        side = p["side"]
        lot = c["trucks"][side][site]
        require(p["physical"] == c["pieces"][uid]["physical"]
                and c["catalog"][uid]["side"] == side == line["side"]
                and p["sites"] == line["sites"] == [site] and not line["blocked"]
                and review["surface"][site] == "LAND" and set(p["hold"]) <= {"TABLE_ONLY","ROW_EXCLUSION"}
                and rid not in p["exclusions"] and line["counts"] ==
                [lot.get(size,0) for size in ("light","medium","heavy")], "BA_SAMPLE")
        members.add((side,site))
    require(members == {(s,k) for s,lots in c["trucks"].items() for k in lots}, "BA_TRUCKS")
    return initial.opening(**c, initiative=review["special"]["initiative"], provenance=review["review"])


def run():
    joined, review, proof = inventory()
    start = sample(joined, review)
    records, runs = [proof, joined, review, start], []
    for seed, order in enumerate((SIDES, SIDES[::-1])):
        h = Session(initial,start,seed)
        for side in order:
            h.submit(side,h.version,side,"PLACE",["default"])
        end = initial.handoff(start,seed,h.record())
        require(end["source"] == review["review"] and end["clock"] == [1,1], "BA_RECEIPT")
        runs.append(end["units"])
        records.append([seed,h.record(),end])
    require(canonical(runs[0]) == canonical(runs[1]), "BA_EQUIVALENCE")
    a = review["assets"]
    return dict(**joined["summary"], corrections=_delta(proof["first"],a),
                surface=dict(Counter(review["surface"].values())), labels=proof["label_readings"],
                unmarked=sum(r["counts"] is None for r in review["first_line"].values()),
                reserve=sum(len(a[s]["reserve"]) for s in SIDES),
                supply=sum(len(a[s]["supply"]) for s in SIDES),
                air=sum(len(a[s]["air"]) for s in [*SIDES,"MT"]),
                facilities=sum(len(a[k]) for k in initial._LOCS), activated=0,
                sample=len(runs[0]), traces=len(runs), anchor=digest(records)), records


if __name__ == "__main__":
    print(json.dumps(run()[0],sort_keys=True))
