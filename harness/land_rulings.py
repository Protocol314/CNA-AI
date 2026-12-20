"""AY. Local-only catalog, edition and table rechecks. Export aggregate counts."""
from collections import Counter
from itertools import product
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from land_catalog import LOCAL, ROOT, _raw, index, rows
from land_mixed import _read
import land_fronts
import land_morale
from land import amendments, rulings
from land.kernel import digest, require


def _lines(key, pin):
    return list(map(json.loads, _raw(LOCAL / (key + ".jsonl"), pin).splitlines()))


def inventory():
    prior = _lines("p1-r10/review-010/register-001",
                   "30c3fdddb04e8cb3916ef06b91f5750da3b0693e6e5ca34a576f08ca81fd7694")
    active = rows("register", 13)
    result = amendments.audit(rows("register"), rows("rulings"), rows("fields"),
                              rows("proposals"), active, rows("dispositions", 13),
                              prior=prior,
                              anchor="d00f2df6812c81d1cfc7961f80d38b823bec43c9c3aad3d6413c1eefd3846878")
    finding = index("findings", 13)["H05"]
    expected = finding["observed"]
    require(finding["released"] is False and result["strict"] == finding["strict"] and
            all(result[k] == expected[k] for k in ("applied_fields", "applied_links",
                "preserved_fields", "other", "proposals", "references", "unapproved")),
            "AY_H05")
    unmet = sorted([r["id"], e["target"]] for r in rows("rulings")
                   for e in r["dependencies"] if e["required"] and not e["applied"])
    require(unmet == expected["unmet_dependencies"], "AY_REQUIRED")
    links = _lines("p2-a/review-001/links-001",
                   "19e3e4fc529a4427380864a4a2106e11f4c7c07cfe370e4d773e8d3776d89bb9")
    keys = sorted(x["id"] for x in links)
    require(digest(keys) == "b3e94939feabd3a31d47fd2bdb5f9ad8e030b4a752957aa2f9536a0d45c7204d",
            "AY_LAND_KEYS")
    return result, rulings.links(links, active, keys)


def inputs():
    pin = "aab3fb95c73b7f031887e0fa35a7721a3d939e34fdd8c18e17e4c024e2a7b803"
    a, b = [_read("p2-ay/reader-"+k, pin) for k in ("a", "b")]
    rules = _read("p2-ay/context-a", "f929cf50ed8cfd364927d4f00ae65cbaddb7e94b57be07ec6b21ec01f43edd54")
    old = land_morale.readings()[0]
    return rulings.join(old, a, b, rules), rules, a, len(old.keys() & a.keys())


def _parent(key, module):
    old = json.loads((ROOT / ("harness/land-results/"+key+".json")).read_bytes())["local"]
    stats, records = module.run()
    require(stats == old and digest(records) == old["anchor"], "AY_PARENT")
    return stats, records


def run():
    catalog, land = inventory()
    close, combinations = _parent("AL", land_fronts)
    previous, prior = _parent("AM", land_morale)
    gaps = _lines("p2-ac/review-001/gaps-001",
                  "adef2a737796b6e279f6d12a40f493132f43f7644747feabf6a4ea46b009f48f")
    table, rules, reading, overlap = inputs()
    n = rules["faces"]
    missing = Counter((k, tuple(y)) for k, x, y, v in combinations[:close["pairs"]] if v is None)
    require(set(missing.values()) == {n*n} and len(missing) == close["cells"] == gaps[0]["blocked"]
            and all(x["status"] == "UNRESOLVED" for x in gaps), "AY_CLOSE")
    counts = rulings.scan(table, rules)
    old_holes = [[int(row), x*10+y] for row, x, y, kind, v in prior if kind == "UNRESOLVED"]
    require(counts["gaps"] == old_holes and len(old_holes) == previous["missing"]
            == gaps[1]["blocked"] and counts["explicit"] == previous["explicit"]+n*n,
            "AY_MORALE")
    command = _read("p2-au/command-a", "6dd485c92ded1fafd8af1ddb5b6d2ff33823d7bd290a3cbba352dab60611c73e")
    presence = [[x,y] for x,y in product(range(1,n+1), repeat=2)
                if x+y != command["absent_sum"]][0]
    ctx = dict(available=True, stacked=True, dice=presence, rules=command)
    cases = []
    for row, rolls in sorted(reading.items()):
        for code, shift in rolls:
            base = rules["max_morale"]
            trial = rulings.adjust(table, camp="AX", base=base, cohesion=int(row),
                                   dice=list(divmod(code, 10)), rules=rules, command=ctx, preview=True)
            require(trial["shift"] == shift and trial["rating"] == base + command["morale_bonus"]
                    and not trial["surrender"] and trial["preview"], "AY_CAP")
            cases.append([row, code, trial])
    for row, code in counts["gaps"]:
        try:
            rulings.adjust(table, camp="CW", base=0, cohesion=row,
                           dice=list(divmod(code, 10)), rules=rules)
        except ValueError as exc:
            require(str(exc) == "UNRESOLVED_MORALE_GAP", "AY_GAP_CODE")
        else:
            raise ValueError("AY_GAP_RELEASE")
    trials, exceptions = [], 0
    for level in range(rules["low_row"], rules["high_row"]+1):
        for x, y in product(range(1,n+1), repeat=2):
            if [level, 10*x+y] in old_holes:
                continue
            args = dict(camp="CW", cohesion=level, dice=[x,y],
                        rules=rules | dict(defending=True, enemy=1, own=2))
            basic = rulings.adjust(table, base=0, **args)
            positive = rulings.adjust(table, base=1, **args)
            forced = basic["surrender"] and level <= rules["forced_row"]
            require(positive["surrender"] == forced, "AY_FORCED")
            if basic["surrender"] and not forced:
                require(positive["shift"] == rules["fallback"], "AY_EXCEPTION")
                exceptions += 1
            trials.append([level, x, y, basic, positive])
    require(sum(row[3]["surrender"] for row in trials) == counts["explicit"], "AY_EXPLICIT")
    records = [catalog, land, close, previous, counts, gaps] + cases + trials
    return dict(catalog=catalog, land=land, positive=len(cases), overlap=overlap*n*n,
                checked=counts["checked"], numeric=counts["numeric"], explicit=counts["explicit"],
                missing=len(old_holes), close_missing=len(missing), denied=close["gaps"],
                exceptions=exceptions, dual_checked=len(trials),
                anchor=digest(records)), records


if __name__ == "__main__":
    print(json.dumps(run()[0], sort_keys=True))
