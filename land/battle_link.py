"""BC. Host-only bridge for one pre-cleared pair of independent line battalions.

The host verifies the map, adjacency, isolation, supply, activity eligibility and
equal effective morale. Defense for ground movement is separate from the close
rating. A repeated encounter must preserve each counter's original maximum.
The caller supplies the engine dice and posts both accounts atomically.
"""
import builtins
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import runpy
from types import SimpleNamespace

from . import accounts, encounter
from .kernel import SIDES, canonical, integer, require, token


def _legacy(file, pin, **bindings):
    """Bind the flat imports in pinned earlier phases without changing sys.path."""
    path = Path(__file__).resolve().parents[1] / "archive/p2" / file
    require(sha256(path.read_bytes()).hexdigest() == pin, "BC_SOURCE")

    def lookup(name, *args, **kwargs):
        if name in bindings:
            return bindings[name]
        return builtins.__import__(name, *args, **kwargs)

    initial = {"__builtins__": dict(vars(builtins), __import__=lookup)}
    return SimpleNamespace(**runpy.run_path(str(path), init_globals=initial))


_points = SimpleNamespace(**accounts._points)
_terrain = _legacy("p2-b/terrain.py",
                   "40e0a3b4ab331b3eba6d904d070055d4337d573bf62a5aa555cdeec71d5ccfaf")
_board = _legacy("p2-b/board.py",
                 "15df7e3246f18999360c42b9bf9b2fe8998948c59c70c9f9ebfc829f7ceda095",
                 points=_points, terrain=_terrain)
_costs = _legacy("p2-d/costs.py",
                 "f3b4a986d1190921701bb618e2e4c13842f6b89f342a13385f2672366ea39020",
                 board=_board, points=_points)
_damage = _legacy("p2-e/damage.py",
                  "9b403c4c99faff58fe606875fa1a9d4b5457c9080ebda3b4178b10e7c1f19bfb",
                  board=_board, points=_points, costs=_costs, terrain=_terrain,
                  clash=SimpleNamespace(**encounter.clash))


def _line(u, stat):
    require(type(u) is dict and token(u.get("at")) and token(u.get("physical"))
            and u.get("side") in SIDES and u.get("kind") == "line"
            and u.get("size") == "battalion" and u.get("combat") is True
            and u.get("motor") is False and type(u.get("on_route")) is bool
            and u.get("parent") == "" and u.get("assigned", "") is None
            and u.get("over") is False and u.get("trucks") == {}
            and integer(u.get("stack")) and u["stack"] == 1, "UNRESOLVED_BC_PROFILE")
    require(type(stat) is dict and integer(stat.get("toe"), 1)
            and integer(stat.get("defense")) and integer(stat.get("close"), 1)
            and "ready" in stat, "BC_STAT")
    supply = stat["ready"]
    require(supply is None or type(supply) is list and len(supply) == 4
            and all(integer(n) for n in supply), "BC_SUPPLIES")
    maximum = stat.get("maximum", stat["toe"])
    require(integer(maximum, stat["toe"]) and maximum <= 2 * stat["toe"],
            "UNRESOLVED_BC_SIZE")
    return dict(origin=u["at"], side=u["side"], role="line", arrived=False, steps=stat["toe"],
                maximum=maximum, close=stat["close"], anti=0, armor=0, gun=0)


def duel(attacker, defender, placed, stats, tables):
    """Build an ordinary encounter opening, with the original TOE ceiling retained."""
    require(token(attacker) and token(defender) and attacker != defender
            and all(type(d) is dict for d in (placed, stats, tables))
            and {attacker, defender} <= placed.keys() & stats.keys(), "BC_PARTICIPANTS")
    units = {k: _line(placed[k], stats[k]) for k in (attacker, defender)}
    origins = {u["origin"] for u in units.values()}
    require(len(origins) == 2 and {u["side"] for u in units.values()} == set(SIDES)
            and placed[attacker]["physical"] != placed[defender]["physical"], "BC_PAIR")
    if any("morale" in stats[k] for k in units):
        require(all(type(stats[k].get("morale")) is int for k in units)
                and stats[attacker]["morale"] == stats[defender]["morale"],
                "UNRESOLVED_BC_MORALE")
    for k, u in placed.items():
        if k not in units:
            require(type(u) is dict and token(u.get("at")) and u["at"] not in origins
                    and u.get("parent") not in units and u.get("assigned") not in units,
                    "UNRESOLVED_BC_ISOLATION")
    return encounter.opening(units, units[attacker]["side"], deepcopy(tables))


def _actors(s):
    encounter.validate_initial(s)
    units = s["units"]
    require(len(units) == 2 and len({u["origin"] for u in units.values()}) == 2
            and all(u["role"] == "line" and not (u["arrived"] or u["anti"])
                    and u["close"] and integer(u.get("maximum"), u["steps"])
                    and u["maximum"] <= 2 * u["steps"] for u in units.values()),
            "UNRESOLVED_BC_PROFILE")
    return sorted(units, key=lambda k: units[k]["side"] != s["active"])


def _fight(s, actors, roll, commands):
    for op in ("ASSIGN", "ABSORB"):
        for key in actors:
            u = s["units"][key]
            side = u["side"]
            args = [key, 0, u["steps"]] if op == "ASSIGN" else [{}]
            require((op, args) in encounter.choices(s, side), "UNRESOLVED_BC_COMMAND")
            commands.append([side, op, deepcopy(args)])
            encounter.apply(s, side, op, args, roll)
            encounter.validate(s)
            if s["phase"] == "BLOCKED":
                raise ValueError(s["reason"])
    require(s["phase"] == "DONE", "UNRESOLVED_BC_PHASE")


def remaining(maximum, before, due):
    """§9.26. The BC link accepts only unattached, full-size battalions."""
    require(integer(maximum,1) and integer(before,1) and before <= maximum <= 2*before
            and integer(due) and due <= before,"BC_CONSERVATION")
    after = before-due
    require(after > 0,"UNRESOLVED_BC_ELIMINATED")
    require(after >= (maximum+1)//2,"UNRESOLVED_BC_SIZE")
    return after


def _project(s, actors, *, steps=None):
    result, diff, table = s["result"], s["differential"], s["tables"]["close"]
    if steps is None:
        require(not result["retreat"], "UNRESOLVED_BC_RETREAT")
        steps = 0
    require(integer(steps) and steps <= result["retreat"], "BT_DISTANCE")
    require(not result["capt_a"] and not result["capt_d"], "UNRESOLVED_BC_CAPTIVES")
    require(type(diff["final"]) is int, "UNRESOLVED_BC_DEFENSE_COST")
    require(integer(table.get("overrun_start"), 1) and table["overrun_start"] <= len(table["columns"])
            and integer(table.get("refused_percent")) and table["refused_percent"] <= 100
            and integer(table.get("dp"), 1) and integer(table.get("dp_percent"), 1)
            and table["dp_percent"] <= 100, "UNRESOLVED_BC_LOSS_TABLE")

    # P2-E names the acting side AX. Map the roles locally for its percentage
    # calculation. Only allocated TOE, never the weighted raw points, is at risk.
    roles = dict(zip(SIDES, actors, strict=True))
    committed = {r: s["units"][key]["steps"] for r, key in roles.items()}
    ledger = dict(units={r: dict(side=r) for r in roles}, result=result,
                  differential=diff, capture_dice={}, steps=steps,
                  assignments=[[r, "target", "CLOSE", committed[r]] for r in roles])
    due = {r: _damage.owed(ledger, r, table)[0] for r in roles}
    losses, penalties = {}, {}
    for role, key in roles.items():
        left = remaining(s["units"][key]["maximum"],committed[role],due[role])
        losses[key] = committed[role]-left
        penalties[key] = encounter.clash["dp"](due[role], committed[role], table)
    return losses, penalties


def projection(s, actors, commands, *, steps=None):
    losses, penalties = _project(s, actors, steps=steps)
    report = dict(phase="DONE", commands=commands, attacker=actors[0], defender=actors[1],
                  active=s["active"], points=s["points"], result=s["result"],
                  differential=s["differential"], penalty=penalties)
    canonical(report)
    return dict(report=report, losses=losses, engaged=s["result"]["engaged"], reason="")


def resolve(battle, roll):
    """Apply legal full-close commands on a private copy. Keep dice in the host."""
    s, commands = deepcopy(battle), []
    try:
        actors = _actors(s)
        _fight(s, actors, roll, commands)
        return projection(s, actors, commands)
    except ValueError as exc:
        if not str(exc).startswith("UNRESOLVED_"):
            raise
        report = dict(phase="BLOCKED", commands=commands, reason=str(exc))
        return dict(report=report, losses={}, engaged=False, reason=str(exc))


def charges(report, rates):
    """Quote a completed duel for one atomic AJ posting. Never charge here."""
    require(type(report) is dict and report.get("phase") == "DONE"
            and report.get("active") in SIDES and token(report.get("attacker"))
            and token(report.get("defender")) and report["attacker"] != report["defender"]
            and type(report.get("differential")) is dict
            and type(report["differential"].get("final")) is int, "BC_REPORT")
    active = report["active"]
    # P2-D snapshots require short tokens. The role aliases preserve the only
    # two occupied hexes and have no authority over actual accounts or terrain.
    roles = {"origin": report["attacker"], "target": report["defender"]}
    board = _board.Segment((_board.Unit("origin", active, "origin", _points.Account(0)),
                            _board.Unit("target", encounter.foe(active), "target", _points.Account(0))))
    fact = _costs.Fact("ASSAULT", "origin", "target", report["differential"]["final"])
    quoted = _costs.quote(board, active, (fact,), rates)
    require(len(quoted) == 2 and all(integer(q.cp) for q in quoted), "UNRESOLVED_BC_CHARGE")
    return {roles[q.unit]: q.cp for q in quoted}

def validate_tables(config):
    """Fail before the first command if a required close or charge field is missing."""
    _costs._check_rates(config["rates"])
    bundle = config["tables"]
    require(type(bundle) is dict and set(bundle) == {"barrage","anti","close"}, "BC_TABLES")
    table = bundle["close"]
    require(type(table) is dict and all(integer(table.get(k),1) for k in (
        "divisor","ratio","shift","dp","dp_percent","overrun_start"))
        and table["ratio"] > 1 and table["dp_percent"] <= 100
        and integer(table.get("refused_percent")) and table["refused_percent"] <= 100
        and all(type(table.get(k)) is list for k in ("columns","sizes","prisoners","loss","gaps"))
        and 2 <= len(table["prisoners"]) <= 9 and table["overrun_start"] <= len(table["columns"])
        and all(integer(n) and n <= 100 for n in table["loss"])
        and type(table.get("correction")) is dict and
        {"column","printed","corrected","id"} <= set(table["correction"]), "BC_CLOSE_TABLE")
    require(all(type(gap) is list and len(gap) == 4 and gap[1] in ("attack","defend")
                and integer(gap[2]) and integer(gap[3],gap[2]) for gap in table["gaps"]), "BC_GAPS")
    for row in table["columns"]:
        require(type(row) is dict and {"lo","hi","attack","defend","engage","capt_a","capt_d",
                "retreat"} <= set(row) and type(row["retreat"]) is list and len(row["retreat"]) == 3
                and all(type(group) is list and all(integer(n,2) for n in group)
                        for group in (row["engage"],row["capt_a"],row["capt_d"],*row["retreat"])),
                "BC_COLUMN")
        for role in ("attack","defend"):
            encounter.clash["_caps"](row[role],table)
    encounter.clash["_bands"](table["columns"])
    f = len(table["prisoners"])
    def pair(n):
        return integer(n) and 1 <= n//10 <= f and 1 <= n%10 <= f
    correction = table["correction"]
    require(all(integer(n) and n <= 100 for n in table["prisoners"])
            and token(correction["id"]) and type(correction["column"]) is int
            and pair(correction["printed"]) and pair(correction["corrected"])
            and correction["printed"] < correction["corrected"], "BC_CORRECTION")
    columns = {r["lo"] for r in table["columns"]}
    require(all(type(lo) is int and lo in columns and pair(a) and pair(b)
                for lo,_,a,b in table["gaps"]), "BC_UNKNOWN_COLUMN")
