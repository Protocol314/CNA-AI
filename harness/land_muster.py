"""AX. Reconcile the private identity catalogue without activating any roster.

The current attachment, locations and limits for the boundary probes below
are artificial. The identities, dates and evidence links are authenticated.
"""
from collections import Counter
from itertools import product
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from land_calendar import ledger
from land_catalog import index, rows
from land_mixed import _read
from land import eligibility as e, muster
from land.kernel import digest, require
from tests_land.test_eligibility import unit


def _settings():
    return _read("p2-ax/reading-r", "feea0d322d744fdf85ff528b544c342f62987c1b8d47dcc69346860f0e455061")


def _transitions(settings, subjects, view):
    ex = rows("exceptions")
    require(all(v["source"] == "OA-2" and v["at"] == view[v["subject"]]["at"]
                and subjects[v["parent"]]["scope"] == "SPECIAL" for v in ex), "AX_PAIR")
    p = ex[0]["parent"]
    roster = {p:unit("brigade", hq=True)}
    for i, row in enumerate(ex):
        roster[row["subject"]] = unit("battalion", assigned=p, attached=p if i else None)
    roster["guest"] = unit("battalion", attached=p)
    caps = {k:dict(slots={}, extra={}, total=0) for k in roster}
    limits = [caps | {p:dict(slots={"battalion":2}, extra={"battalion":n}, total=n)}
              for n in (1,0)]
    probes = []
    for stamp in settings["moments"]:
        final = stamp == settings["moments"][-1]
        live = roster if not final else {k:dict(u, assigned=None, attached=None)
                                         for k,u in roster.items() if k != p}
        for hypothesis in (None, "BEFORE", "AFTER"):
            try:
                result = e.capacity(live, *limits, stamp, settings["boundary"], ex,
                                    assumption=hypothesis)
            except ValueError as err:
                result = str(err)
                require(result in ("UNRESOLVED_H03_CONTINUITY", "UNRESOLVED_H03_TRANSITION",
                                   "UNRESOLVED_H03_OVERRIDE", "AO_EXTRA"), "AX_TRANSITION")
                require((result == "UNRESOLVED_H03_CONTINUITY") == final, "AX_REMOVAL")
            else:
                require(not result["approved"] and result["period"] == "BEFORE"
                        and result["counts"][p]["extra"] == ["guest"], "AX_EXTRA")
            probes.append([stamp,hypothesis,result])
    return probes


def _combat(settings, view):
    pair = settings["pair"]
    require(len(pair) == 2 and all(view[k]["physical"] == v and view[k]["side"] == "AX"
            for k,v in pair.items()), "AX_SPECIAL_IDS")
    records = []
    for key, attached, hq, shell, dev in product([*pair,"ordinary"], (False,True),
                                                (False,True,None), (False,True), (False,True)):
        roster = dict(d=unit("division","AX"))
        roster[key] = unit("brigade", "AX", assigned="d", attached="d" if attached else None,
                           hq=hq, shell=shell, special=pair.get(key,"unverified"))
        try:
            result = e.qualify(roster, "d", exception=pair, assumption="D20" if dev else None)
        except ValueError as err:
            result = str(err)
            require(attached and result.startswith("UNRESOLVED_H06"), "AX_SCOPE")
        else:
            require(not result["approved"] and result["brigades"] == ([key] if attached else [])
                    and (not attached or (dev and key in pair and hq is False and not shell)),
                    "AX_EXPANSION")
        records.append([key,attached,hq,shell,dev,result])
    return records


def _references(subjects, faces, events, view, settings):
    pending = {k:v for k,v in index("mentions").items() if v["status"] == "AMBIGUOUS"}
    scoped = set()
    for group in rows("scopes"):
        require(not group["applied"] and not group["selected"] and not scoped.intersection(
                group["mentions"]) and all(k in pending and pending[k]["row"] == group["row"]
                and pending[k]["subject"] is None for k in group["mentions"]), "AX_PENDING")
        require(set(group["reference_members"]) <= subjects.keys(), "AX_REFERENCE")
        scoped.update(group["mentions"])
    ambiguous = {f["subject"] for f in faces.values() if f["status"] == "POSSIBLE"}
    require(all("IDENTITY" in view[k]["hold"] for k in ambiguous)
            and all(pending[k]["candidate"] in ambiguous for k in pending.keys()-scoped),
            "AX_IDENTITY")
    explicit = settings["n"]
    note = subjects[explicit]["entity_review"]
    require(explicit in ambiguous and note["basis"] == "MISPRINT_FOOTNOTE"
            and note["position"] == settings["position"] == faces[note["face"]]["position"]
            and note["at"] == note["observed_schedule"] == view[explicit]["at"]
            and note["face"] == view[explicit]["physical"] and not note["applied"]
            and subjects[explicit]["key"].endswith(settings["name"])
            and settings["correction"] in note["reader_note"], "AX_FOOTNOTE")
    ids = {x["id"] for x in events}
    for relation in rows("relations"):
        require(not relation["create_event"] and relation["independent_return"] is None
                and set(relation["events"]) <= ids, "AX_RELATION")
    correction = muster.footnote(view, faces, note, settings["correction"], settings["name"])
    require(not correction["approved"] and correction["scope"] == "SPELLING_ONLY", "AX_NOTE")
    return dict(scoped=len(scoped), named=len(pending)-len(scoped), possible=len(ambiguous),
                explicit_notes=1, correction_digest=digest(correction))


def run():
    events, subjects, faces, starts = ledger()
    settings = _settings()
    view = muster.scan(subjects, faces, index("oa"), events)
    gates = index("findings", 13)
    require(not any(gates[k]["released"] for k in ("H02","H03","H06")), "AX_GATE")
    require(set(starts) == {k for k,v in view.items() if v["direct"]}
            and not any(v["activated"] for v in view.values()), "AX_DIRECT")
    links = _references(subjects, faces, events, view, settings)
    transitions, combat = _transitions(settings, subjects, view), _combat(settings, view)
    timeline, seen = [], set()
    for gt, os in product(range(1,112), range(1,4)):
        keys = muster.first(view, [gt,os])
        require(not seen.intersection(keys), "AX_DUPLICATE")
        timeline.append([[gt, os], keys])
        seen.update(keys)
    require(seen == {k for k,v in view.items() if v["at"] is not None}, "AX_COVERAGE")
    initial = timeline[0][1]
    counts = Counter(view[k]["side"] for k in initial)
    returns = [x for x in events if x["kind"] == "return"]
    records = [view, timeline, returns, transitions, combat, links]
    return dict(identities=len(view), dated=len(seen), initial=dict(counts),
                initial_supported=len(muster.first(view,[1,1],supported_only=True)),
                overlapping=sum(bool(view[k]["direct"] and view[k]["groups"]) for k in initial),
                held=sum(bool(v["hold"]) for v in view.values()),
                returns=len(returns), direct_returns=sum(x["review"] == "DIRECT" for x in returns),
                periods=len(transitions), combat=len(combat), approvals=0,
                **links, anchor=digest(records)), records


if __name__ == "__main__":
    print(json.dumps(run()[0], sort_keys=True))
