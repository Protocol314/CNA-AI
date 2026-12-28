"""Reconstruct P2-I's unresolved owner choices without changing the P2-I seal.

The two synthetic rosters per claim are counterexamples, not recovered
orders of battle. The brigade's combat TOE is the sum of its three child
battalions. A surviving HQ is solely the cadre in these examples.
"""
from collections import Counter
from itertools import product
import json
from types import SimpleNamespace

import custody
from custody import check, digest, pinned


REPORT = custody.ROOT / "harness/p2/i-2026-12-16/result.json"
REPORT_HASH = "8e17e1d24b2d510ce9c6964fa22f6ded4d036f4fce79c569029f591747cf561b"
SWEEP = custody.LOCAL / "p2-i/sweep-001"
OLD_HOLD = "UNRESOLVED_BRIGADE_SHELL"
STATUS = "UNRESOLVED_BRIGADE_COMPOSITION"


def _receipts(doc):
    report = json.loads(pinned(REPORT, REPORT_HASH))
    check(digest(doc) == report["content"], "CLAIM_PARENT")
    sweep = report["sweep"]

    def records(prefix, parts):
        paths = sorted(SWEEP.glob(prefix + "-*.jsonl"))
        check([f.name for f in paths] == [f"{prefix}-{n:03}.jsonl" for n in range(1, parts+1)],
              "CLAIM_FILES")
        out = []
        for path in paths:
            custody.safe(path)
            check(0 < path.stat().st_size <= 65536, "CLAIM_SIZE")
            out.extend(json.loads(line) for line in path.read_bytes().splitlines())
        check(digest(out) == sweep[prefix + "_digest"], "CLAIM_DIGEST")
        return out

    choices = records("choices", 4)
    holds = records("holds", 1)
    check(len(choices) == sweep["paths"] == 1718
          and len({tuple(r[:2]) for r in choices}) == sweep["routes"] == 122
          and sum(r[-1] for r in holds if r[1] != "route") == sweep["held_claims"] == 12
          and sum(r[-1] for r in holds if r[1] == "route") == sweep["held_routes"] == 19,
          "CLAIM_POPULATION")
    return digest([[r[:4] for r in choices], holds])


def _witnesses(key, remaining):
    import org_j
    # All children survive. For four remaining points even the maxima can
    # stay identical. For three points the unknown maxima also matter.
    check(remaining in (3, 4), "CLAIM_REMAINDER")
    adequate = ([4,4,2], [2,1,1]) if remaining == 4 else ([2,2,6], [1,1,1])
    depleted = ([4,4,2], [1,1,remaining-2])
    hq = org_j.Counter(key, "CW", "x", 1, 1, slots=3)
    examples = []
    for maxima, survivors in (adequate, depleted):
        children = tuple(org_j.Counter(key+str(i), "CW", "x", m, n, key, key)
                         for i, (m,n) in enumerate(zip(maxima, survivors, strict=True)))
        state = org_j.setup((hq, *children))
        examples.append(dict(maxima=maxima, survivors=survivors, shell=org_j.shell(state, key)))
    check(examples[0]["shell"] is False and examples[1]["shell"] is True, "CLAIM_AMBIGUITY")
    return examples


def review(p):
    """Subtract surviving allocations from all admissible pre-size allocations."""
    import allocate_i
    import battle_i
    import prepare_i

    expected = _receipts(p.parent)
    choices, holds, rows = [], [], []
    for episode in p.parent["episodes"]:
        name, battle = episode["id"], episode["battle"]
        start = prepare_i.fixture(p, name)
        units = battle_i.roster(start)
        plans, refused = battle_i.routes(p, start, units, battle)
        holds.extend([name, "route", digest(plan), why, 1] for plan, why in refused.items())
        for index, plan in enumerate(plans):
            offers, counts = battle_i.choices(p, units, battle, plan)
            choices.extend([name, index, a, d] for a in range(len(offers["AX"]))
                           for d in range(len(offers["CW"])))
            for side, count in counts.items():
                candidates = allocate_i.options(*battle_i._args(p, units, battle, side, plan))
                excluded = set(candidates).difference(offers[side])
                check(len(excluded) == count == len(candidates)-len(offers[side]), "CLAIM_COUNT")
                if not excluded:
                    continue
                check(side == "CW" and index == 0 and all(not path for _, path in plan),
                      "CLAIM_SCOPE")
                holds.append([name, side, index, OLD_HOLD, count])
                for claim in sorted(excluded):
                    depleted = [(k, units[k]["toe"]-loss) for k, loss, _ in claim
                                if 2*(units[k]["toe"]-loss) < units[k]["maximum"]]
                    check(len(depleted) == 1 and units[depleted[0][0]]["maximum"] == 10,
                          "CLAIM_UNIT")
                    k, left = depleted[0]
                    rows.append(dict(name=name, side=side, plan_index=index, claims=list(map(list, claim)),
                                     key=k, remaining=left, status=STATUS, witnesses=_witnesses(k, left)))
    check(len(rows) == 12 and digest([choices, holds]) == expected, "CLAIM_SWEEP")
    return rows


def _secondary():
    """Load the authenticated independent readings only."""
    import bridge
    import chain_f
    import readings_e

    def read(module, name):
        return json.loads(pinned(module.LOCAL/(name+".json"), module.PINS[name]))

    result = read(readings_e, "reading-B")
    result["overrun"] = read(readings_e, "overrun-B")
    return dict(result=result, combat=read(bridge, "second"), morale=read(chain_f, "morale-B"))


def _omitted(p, units, battle, plan, allowed):
    """Independently enumerate all defender partitions in an all-stay plan."""
    import audit_i

    check(all(not path for _, path in plan), "CLAIM_STAND")
    totals, captures, minimum, _ = audit_i._totals(p.second["result"], units, battle, plan)
    keys = sorted(k for k, _ in plan)
    check(not minimum and all(units[k]["maximum"] == units[k]["toe"] == battle["shares"][k] == 10
                              for k in keys), "CLAIM_DEFENSE")
    loss, taken = totals["CW"], captures.get("CW", 0)
    partitions = set()
    for ns in product(range(min(10, loss)+1), repeat=len(keys)):
        if sum(ns) != loss:
            continue
        for cs in product(*(range(min(n, taken)+1) for n in ns)):
            if sum(cs) == taken:
                partitions.add(tuple((k,n,c) for k,n,c in zip(keys, ns, cs) if n))
    check(allowed <= partitions, "CLAIM_ALLOWED")
    return sorted(partitions-allowed)


def _check_examples(examples, remaining):
    """Three-slot §9.26–27 test using counts only, independently of org_j."""
    check(type(examples) is list and len(examples) == 2, "CLAIM_WITNESS")
    for example, expected in zip(examples, (False, True), strict=True):
        check(type(example) is dict and example.keys() == {"maxima", "survivors", "shell"},
              "CLAIM_EXAMPLE")
        caps, left = example["maxima"], example["survivors"]
        check(type(caps) is type(left) is list and len(caps) == len(left) == 3
              and all(type(m) is type(n) is int and 0 < n <= m for m,n in zip(caps,left))
              and sum(caps) == 10 and sum(left) == remaining, "CLAIM_POOL")
        qualifying = sum(n >= (m+1)//2 for m,n in zip(caps, left))
        check(example["shell"] is expected and (qualifying < 2) == expected, "CLAIM_SHELL")


def audit(doc, rows):
    """Recheck the I seal and secondary partitions. Never execute the J organization model."""
    import audit_i
    import check_route_i

    expected = _receipts(doc)
    check(type(rows) is list and len(rows) == 12, "CLAIM_ROWS")
    choices, holds, claims = [], [], []
    p = SimpleNamespace(second=_secondary())
    for episode in doc["episodes"]:
        name, raw = episode["id"], episode["raw"]
        p.dp = SimpleNamespace(movement=raw["movement"])
        units, battle, reason = audit_i.recalculate(p, raw, episode["assignment"][-1]["state"])
        check(not reason, "CLAIM_RESULT")
        plans, refused = audit_i.routes(p, units, battle)
        if refused:
            all_plans = check_route_i.plans(units, tuple(battle["origins"]),
                                            battle["result"]["retreat"], p.dp.movement)
            holds.extend([name, "route", digest(plan), "UNRESOLVED_REFUSAL_SCOPE", 1]
                         for plan in all_plans if plan not in plans)
        for index, plan in enumerate(plans):
            options, excluded, _ = audit_i.choices(p, units, battle, plan)
            choices.extend([name, index, a, d] for a in range(len(options["AX"]))
                           for d in range(len(options["CW"])))
            check(not excluded["AX"], "CLAIM_ATTACKER")
            if not excluded["CW"]:
                continue
            missing = _omitted(p, units, battle, plan, options["CW"])
            check(len(missing) == excluded["CW"], "CLAIM_DIFFERENCE")
            holds.append([name, "CW", index, OLD_HOLD, len(missing)])
            for allocation in missing:
                lost = [(k,n) for k,n,_ in allocation if n > 5]
                check(len(lost) == 1 and lost[0][1] in (6,7), "CLAIM_WEIGHT")
                k, n = lost[0]
                claims.append(dict(name=name, side="CW", plan_index=index, key=k, remaining=10-n,
                                   claims=list(map(list, allocation)), status=STATUS))
    check(digest([choices, holds]) == expected and len(claims) == len(rows), "CLAIM_RECEIPT")
    for actual, claim in zip(rows, claims, strict=True):
        check(type(actual) is dict and "witnesses" in actual
              and type(actual.get("claims")) is list and all(type(r) is list for r in actual["claims"])
              and digest({k:v for k,v in actual.items() if k != "witnesses"}) == digest(claim),
              "CLAIM_IDENTITY")
        _check_examples(actual["witnesses"], claim["remaining"])
    check(Counter(r["remaining"] for r in claims) == {3:2, 4:10}, "CLAIM_SURVIVORS")
    return digest(rows)
