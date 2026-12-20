"""AL. Resolve an entire set of sealed fronts before publishing any result.

The host supplies mutually compatible plan menus after barrage and retreat.
The output is a set of combat findings for subsequent losses and movement,
never independent permission to spend the same reserve on several fronts.
"""
from collections import Counter
from itertools import product
from . import encounter as battle, fronts, gunnery
from .kernel import SIDES, canonical, integer, token, require

name = "AL/theater-v1"


def _partition(s, attack, defense):
    units, active = s["units"], s["active"]
    rows = s["plans"][active][attack] + s["plans"][battle.foe(active)][defense]
    groups = fronts.partition(units, active, s["edges"], rows)
    require(groups, "AL_NO_TARGET")
    result = {}
    for target, part in sorted(groups.items()):
        batch = {k: units[k] for k in part}
        require(any(v["side"] != active and not v["arrived"] for v in batch.values()),
                "UNRESOLVED_AL_ARRIVALS")
        # Gun missions and pins were already resolved when the menu was built.
        duel = battle.opening(batch, active, s["tables"])
        duel.update(phase="ASSIGN", pinned=sorted(k for k in part if units[k]["pinned"]),
                    assignments={k:shares[:2] for k, shares in part.items()})
        result[target] = duel
    return result


def opening(units, active, edges, plans, tables):
    s = dict(units=units, active=active, edges=edges, plans=plans, tables=tables,
             phase="SEAL", selections={}, order=[], fronts={}, reports={}, losses={}, reason="")
    require(active in SIDES and set(plans) == set(SIDES), "AL_SIDE")
    for side in SIDES:
        require(type(plans[side]) is dict and 0 < len(plans[side]) <= 12, "AL_BOUND")
        for k, rows in plans[side].items():
            require(token(k) and type(rows) is list and all(
                type(r) is list and len(r) == 4 and token(r[0]) and r[0] in units
                and units[r[0]]["side"] == side for r in rows), "AL_ORDER")
    # Reject incompatible host menus before either side can infer an enemy selection.
    for a, d in product(plans[active], plans[battle.foe(active)]):
        _partition(s, a, d)
    return s


def validate_initial(s):
    require(canonical(s) == canonical(opening(**{k:s[k] for k in
            ("units", "active", "edges", "plans", "tables")})), "AL_USE_REPLAY")


def validate(s):
    require(s["phase"] in ("SEAL", "ABSORB", "BLOCKED", "DONE"), "AL_PHASE")
    require((s["phase"] == "DONE") == bool(s["reports"]), "AL_COMMIT")
    for k, n in s["losses"].items():
        require(integer(n) and n <= s["units"][k]["steps"], "AL_DOUBLE_LOSS")


def choices(s, actor):
    if s["phase"] == "SEAL" and actor not in s["selections"]:
        for k in sorted(s["plans"][actor]):
            yield "SEAL", [k]
    if s["phase"] == "ABSORB":
        for dst, f in sorted(s["fronts"].items()):
            if actor in f["claims"]:
                continue
            for claim in gunnery.allocate(f["damage"][actor], battle._pool(f, actor)):
                yield "ABSORB", [dst, claim]
            break


def observe(s, actor):
    pending = {k:f["damage"][actor] for k, f in s["fronts"].items()
               if s["phase"] == "ABSORB" and actor not in f["claims"]}
    return dict(phase=s["phase"], selection=s["selections"].get(actor), pending=pending,
                results={k:r["result"] for k, r in s["reports"].items()}, reason=s["reason"])


def classify(f):
    """Keep assignment, effective strength, surviving TOE and vacancy distinct."""
    a = f["active"]
    d = battle.foe(a)
    points, claims = f["points"], f["claims"]
    exposed = {a:{}, d:{}}
    defenders, surviving = [], []
    committed = Counter()
    for k, u in f["units"].items():
        if u["role"] == "rear":
            continue
        side = u["side"]
        n = f["assignments"].get(k, [0, 0])[1]
        committed[side] += n
        if side == a:
            due = n - claims[a].get("1"+k, 0)
        else:
            due = u["steps"] - sum(claims[d].get(str(i)+k, 0) for i in range(3))
            defenders.append(k)
            if due:
                surviving.append(k)
        if due:
            exposed[side][k] = due
    report = dict(points=points, exposed=exposed, dp=0, recheck=False,
                  result=dict(loss_a=0, loss_d=0, capt_a=False, capt_d=False,
                              engaged=False, retreat=0))
    if not points[a]:
        return report | dict(case="ATTACK_LOST" if committed[a] else "NO_ATTACK", recheck=True)
    if points[d]:
        require(f.get("phase") == "DONE", "AL_NEED_CRT")
        return report | dict(case="ASSAULT", result=f["result"], differential=f["differential"])
    if defenders and not surviving:
        return report | dict(case="VACANT", recheck=True)
    require(surviving, "UNRESOLVED_AL_NO_DEFENDER")
    require(not all(k in f["pinned"] for k in surviving), "UNRESOLVED_AL_PINNED")
    require(not all(f["units"][k]["arrived"] for k in surviving), "UNRESOLVED_AL_ARRIVALS")
    require(not committed[d], "UNRESOLVED_AL_DEFENSE_LOST")
    require(any(f["units"][k]["close"] and not f["units"][k]["arrived"]
                and k not in f["pinned"] for k in surviving), "UNRESOLVED_AL_ZERO_RATING")
    table = f["tables"]["close"]
    require(integer(table.get("no_defense_retreat"), 1) and integer(table.get("no_defense_dp"), 1),
            "UNRESOLVED_AL_NO_DEFENSE")
    report["result"]["retreat"] = table["no_defense_retreat"]
    return report | dict(case="NO_DEFENSE", dp=table["no_defense_dp"])


def _settle(s, roll):
    reports, lost = {}, Counter()
    for dst in s["order"]:
        f = s["fronts"][dst]
        try:
            battle._finish(f, roll)
        except ValueError as exc:
            if str(exc) != "UNRESOLVED_AK_EMPTY_CLOSE":
                raise
        reports[dst] = classify(f)
        for losses in f["losses"].values():
            lost.update(losses)
    s.update(reports=reports, losses=dict(lost), phase="DONE")


def apply(s, actor, op, args, roll):
    try:
        if op == "SEAL":
            p = s["selections"]
            p[actor] = args[0]
            if len(p) == 2:
                fronts_now = _partition(s, p[s["active"]], p[battle.foe(s["active"])])
                for front in fronts_now.values():
                    battle._exchange(front, roll)
                # The order of first close commitments is part of the sealed
                # attacking plan. Do not derive it from map names or hash order.
                attack = s["plans"][s["active"]][p[s["active"]]]
                order = list(dict.fromkeys(dst for _, dst, _, n in attack if n))
                require(set(order) == set(fronts_now), "AL_TARGETS")
                s.update(fronts=fronts_now, phase="ABSORB", order=order)
        else:
            dst, claim = args
            s["fronts"][dst]["claims"][actor] = claim
            if all(len(f["claims"]) == 2 for f in s["fronts"].values()):
                _settle(s, roll)
    except ValueError as exc:
        if not str(exc).startswith("UNRESOLVED"):
            raise
        s.update(phase="BLOCKED", reason=str(exc), fronts={}, losses={}, reports={})
