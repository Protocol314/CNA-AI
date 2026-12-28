"""Independent evidence for H's two holds. No new combat or erratum is applied."""
from collections import Counter
from fractions import Fraction
from itertools import product
import json

import audit_e
import check_h
import custody
from custody import check, digest, pinned
import split_h


HALF = "UNRESOLVED_COHESION_ROUNDING"
ERRATUM = "SEP-033-1"
REPORT = custody.ROOT / "harness/p2/h-2026-12-16/result.json"
REPORT_HASH = "dbb28ba61240aca1b402d9b2b06743d01c20602aa4e41c0ce3c87c9fd8f3666c"
LINK_HASH = "19e3e4fc529a4427380864a4a2106e11f4c7c07cfe370e4d773e8d3776d89bb9"
REGISTER_HASH = "d4560b0ff1c0f3b3010047084e4294d3fd64da1095968086f1d38408fc894ce7"


def _trials():
    """Authenticate the separate split receipt, which is outside the H manifest."""
    folder = custody.LOCAL / "p2-h/sweep-001"
    files = sorted(folder.glob("split-*.jsonl"))
    check([p.name for p in files] == [f"split-{i:03}.jsonl" for i in (1, 2, 3)], "HALF_RECEIPT")
    trials = []
    for path in files:
        custody.safe(path)
        check(0 < path.stat().st_size <= 65536, "HALF_SIZE")
        trials.extend(json.loads(line) for line in path.read_bytes().splitlines())
    expected = json.loads(pinned(REPORT, REPORT_HASH))["sweep"]["split_digest"]
    check(digest(trials) == expected, "HALF_DIGEST")
    return trials


def _sensitivity(second, seed, stops, mean):
    """Compare the two adjacent table readings only. Never resolve target two."""
    lo = mean.numerator // mean.denominator
    levels = [lo, lo + 1]

    def changes(pair):
        return check_h._adjust(second, lo, pair) != check_h._adjust(second, lo + 1, pair)

    changed_pairs = sum(changes(pair) for pair in product(range(1, 7), repeat=2))
    changed = 0
    # All paths with the same second target share one fixed roll stream.
    for target, swap in (("x", True), ("y", False)):
        stream = int(digest(["P2-H", seed, target])[:15], 16)
        probe = audit_e.Audit(dict(seed=stream, initial=dict(index=0)), second["result"])
        probe.rolls = []
        if changes(probe.draw("MORALE_AX")):
            changed += sum(order == swap for _, order in stops)
    return dict(neighbors=levels, same=len(stops) - changed, changed=changed,
                ordered_pairs=36, changed_pairs=changed_pairs)


def _first(second, raw, roster, h, main, support):
    """The first defender follows the longest available path on an empty corridor."""
    shares = {"a": main, "b" if h == "x" else "c": 12}
    if support:
        shares["s"] = support
    result = check_h.calculate(second, raw["seed"], h, roster, shares, [], "", {})
    steps = result["result"]["retreat"]
    if steps:
        path = ["join", "z", "end"][:steps]
        result = check_h.calculate(second, raw["seed"], h, roster, shares, path, "", {})
    gain = raw["movement"]["vacate_gain"] if steps else 0
    return {k: gain - result["penalty"][k] if k in shares else 0 for k in ("a", "s")}


def _half(p, trials):
    expected = [[[a, x, y], reverse] for a in range(1, 12) for x in range(13)
                for y in range(13 - x) for reverse in (False, True)]
    check(digest([r[:2] for r in trials]) == digest(expected), "HALF_DOMAIN")
    shared = custody.unique(p.parent["episodes"])["shared"]
    raw = shared["raw"]
    units = raw["initial"]["segment"]["units"]
    strength = {v["key"]: v["toe"] for v in raw["traits"]}
    roster = {v["key"]: dict(side=v["side"], size=v["size"], at=v["at"], stack=v["stack"],
                             cohesion=v["account"]["cohesion"], toe=strength[v["key"]],
                             maximum=strength[v["key"]]) for v in units}
    check(raw["seed"] == 17 and roster["a"]["stack"] == roster["s"]["stack"]
          and all(roster[k]["cohesion"] == 0 and strength[k] == 12 for k in "asbc")
          and not shared["reverse"] and shared["plan"] is None, "HALF_FIXTURE")
    cache, stops, means, first = {}, [], set(), Counter()
    for plan, reverse, status in trials:
        a, x, y = plan
        h, main, support, next_support = ("y", 12 - a, y, x) if reverse else ("x", a, x, y)
        key = (h, main, support)
        if key not in cache:
            cache[key] = _first(p.second, raw, roster, *key)
        levels = cache[key]
        mean = Fraction(sum(levels.values()), 2) if next_support else Fraction(levels["a"])
        tie = mean.denominator == 2
        check(tie == (status == HALF), "HALF_MISMATCH")
        if tie:
            first[h] += 1
            stops.append([plan, reverse])
            means.add(mean)
    check(first == {"x": 36, "y": 96} and means == {Fraction(-3, 2)}, "HALF_COUNT")
    sensitivity = _sensitivity(p.second, raw["seed"], stops, means.pop())
    return dict(id="half", case="6.27", status="UNRESOLVED", checked=len(trials),
                blocked=len(stops), first=dict(first), sweep_digest=digest(trials),
                stop_digest=digest(stops), sensitivity=sensitivity)


def _pins(p):
    def record(path, fingerprint):
        rows = [json.loads(line) for line in pinned(path, fingerprint).splitlines()]
        return custody.unique(rows)[ERRATUM]

    link = record(custody.LOCAL / "p2-a/review-001/links-001.jsonl", LINK_HASH)
    prior = record(custody.directory(13) / "register-001.jsonl", REGISTER_HASH)
    check(digest(custody.unique(p.archive["links"])[ERRATUM]) == digest(link)
          and prior["applied"] is link["applied_private"] is link["project_effect"] is False
          and link["match"] == "MISSING" and link["locator"] == "§15.56"
          and link["status"] == prior["status"] == "SPLIT"
          and link["strict"] == prior["strict"] == "UNRESOLVED", "ERRATUM_SCOPE")
    stops = custody.unique(p.parent["stops"])
    check(stops.keys() == {"pin_x", "pin_y"}, "PIN_COUNT")
    for name, key, other, other_hex in (("pin_x", "b", "c", "y"), ("pin_y", "c", "b", "x")):
        row = stops[name]
        raw, events = row["raw"], row["assignment"]
        state = events[-1]["state"]
        check(raw["id"] == name and raw["seed"] == 10 and row["case"] == "15.29"
              and row["erratum"] == ERRATUM and row["status"] == "UNRESOLVED"
              and row["node"] == state["cursor"]["node"] == "III.G.3.f"
              and state["pinned"] == [key] and state["hold"] == "NO_DEFENSE_HANDOFF"
              and [key, "", "WITHHOLD", 12] in state["assignments"]
              and [other, other_hex, "CLOSE", 12] in state["assignments"]
              and not state["settled"], "PIN_SCOPE")
        check(split_h.audit(raw, events, p.second["combat"]) == row["tip"], "PIN_AUDIT")
    return dict(id="pinned", case="15.29", status="UNRESOLVED", checked=len(stops),
                blocked=len(stops), erratum=ERRATUM, locator="15.56", applied=False,
                evidence=digest([link, prior, sorted(r["tip"] for r in stops.values())]))


def verify(p):
    """Verify both holds on the authenticated H parent without mutating it."""
    report = json.loads(pinned(REPORT, REPORT_HASH))
    check(digest(p.parent) == report["content"], "H_CONTENT")
    return [_half(p, _trials()), _pins(p)]
