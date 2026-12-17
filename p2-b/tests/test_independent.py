"""Synthetic movement ledgers, independent of the source tables and engine."""
import importlib.util
from copy import deepcopy
from pathlib import Path
import unittest


spec = importlib.util.spec_from_file_location(
    "audit_accounts", Path(__file__).resolve().parents[1] / "independent.py"
)
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)
check_accounts = audit.check_accounts

RULES = dict(bonus_limit=7, collapse=-9, idle_gain=4, nonmotor_max=6,
             voluntary_factor="7/4", detach=2)


def unit(**changes):
    base = dict(cpa=4, spent="0", cohesion=-3, voluntary="0", breakdown="0",
                training=False, at="p", side="AX", motor=True)
    return base | changes


def step(origin="p", to="q", cp="1/2", bp="3/4", uid="u"):
    return dict(unit=uid, cp=cp, bp=bp, origin=origin, to=to)


def event(start, end, costs=(), action="MOVE", closed=False, lost=()):
    return dict(before_units=start, after_units=end, costs=list(costs), action=action,
                actor="AX", closed=closed, lost=list(lost))


def move():
    return event({"u": unit()}, {"u": unit(at="q", spent="1/2", voluntary="1/2",
                                          breakdown="3/4")}, [step()])


class IndependentTests(unittest.TestCase):
    def reject(self, *events):
        with self.assertRaises(ValueError):
            check_accounts(list(events), RULES)

    def test_chain_and_read_only(self):
        first = move()
        before = first["after_units"]
        end = {"u": unit(at="r", spent="6", voluntary="1/2",
                         breakdown="7/4", cohesion=-5)}
        second = event(deepcopy(before), end, [step("q", "s", "7/2", "1"),
                                               step("s", "r", "2", "0")], "REACT")
        chain = [first, second]
        snapshot = deepcopy(chain)
        self.assertIsNone(check_accounts(chain, RULES))
        self.assertEqual(chain, snapshot)
        self.reject(second, first)
        second["costs"][1]["origin"] = "x"
        self.reject(first, second)

    def test_already_over_limit(self):
        start = {"u": unit(spent="7", voluntary="1", cohesion=-6)}
        end = {"u": unit(at="q", spent="10", voluntary="4", cohesion=-9)}
        e = event(start, end, [step(cp="3", bp="0")])
        check_accounts([e], RULES)
        end["u"]["cohesion"] -= 3
        self.reject(e)

    def test_collapse_mid_path(self):
        start = {"u": unit(spent="4", cohesion=-8)}
        end = {"u": unit(at="r", spent="6", cohesion=-10)}
        self.reject(event(start, end, [step(cp="1", bp="0"),
                                       step("q", "r", "1", "0")], "REACT"))

    def test_account_tampering(self):
        for key, value in dict(cpa=5, cohesion=-2, spent="1", voluntary="0",
                               at="z", breakdown="0", side="CW", motor=False,
                               training=True).items():
            with self.subTest(key=key):
                e = move()
                e["after_units"]["u"][key] = value
                self.reject(e)
                idle = unit(spent="2", voluntary="1", breakdown="3")
                self.reject(event({"v": idle}, {"v": idle | {key: value}}, action="PASS"))

    def test_invalid_journal(self):
        for change in (dict(costs=[]), dict(costs=[step(), step()]),
                       dict(actor="CW"), dict(action="AUTO"), dict(closed=0),
                       dict(lost=["absent"]), dict(after_units={})):
            self.reject(move() | change)
        for cp in ("2/4", "0.5", "-1", "1/0", "x", False, None):
            self.reject(move() | dict(costs=[step(cp=cp)]))
        e = move()
        e["after_units"]["u"]["spent"] = "2/4"
        self.reject(e)
        with self.assertRaises(ValueError):
            check_accounts([move()], RULES | {"idle_gain": True})

    def test_voluntary_limit(self):
        for n in (7, 8):
            start = {"u": unit(motor=False)}
            end = {"u": unit(motor=False, at="q", spent=str(n), voluntary=str(n),
                             cohesion=-3-(n-4))}
            e = event(start, end, [step(cp=str(n), bp="0")])
            if n == 7:
                check_accounts([e], RULES)
            else:
                self.reject(e)

    def test_stage_close(self):
        start = {"u": unit(spent="2", voluntary="1", breakdown="5/3"), "v": unit(side="CW"),
                 "w": unit(training=True), "x": unit(cohesion=2),
                 "y": unit(cohesion=-8)}
        end = deepcopy(start)
        end["u"].update(spent="0", voluntary="0", breakdown="0")
        end["v"]["cohesion"] = 0
        end["y"]["cohesion"] = -4
        e = event(start, end, action="DONE", closed=True)
        check_accounts([e], RULES)
        self.reject(e | dict(closed=False))
        for field in ("spent", "voluntary", "breakdown"):
            bad = deepcopy(e)
            bad["after_units"]["u"][field] = "1"
            self.reject(bad)
        for uid in end:
            bad = deepcopy(e)
            bad["after_units"][uid]["cohesion"] -= 1
            self.reject(bad)

    def test_losses(self):
        e = move()
        e["before_units"]["v"] = unit(side="CW", cohesion=-9)
        e["lost"] = ["v"]
        check_accounts([e], RULES)
        self.reject(e | dict(lost=[]))
        self.reject(e | dict(lost=["v", "v"]))
        e["after_units"]["v"] = unit(side="CW", cohesion=-9)
        self.reject(e)

    def test_fractional_excess_is_blocked(self):
        start = {"u": unit(spent="4")}
        end = {"u": unit(at="r", spent="5", cohesion=-4)}
        self.reject(event(start, end, [step(bp="0"), step("q", "r", bp="0")], "REACT"))

    def test_chain_across_sides_and_new_stage(self):
        first = move()
        for snapshot in ("before_units", "after_units"):
            first[snapshot]["v"] = unit(side="CW", cohesion=-7)
        halfway = first["after_units"]
        other = event(deepcopy(halfway), deepcopy(halfway), action="DONE")
        end = {"u": unit(at="q"), "v": unit(side="CW")}
        close = event(deepcopy(halfway), end, action="AUTO", closed=True)
        again = event(deepcopy(end), {"u": unit(at="q"), "v": unit(
            side="CW", at="q", spent="1/2", voluntary="1/2", breakdown="3/4")},
            [step(uid="v")]) | {"actor": "CW"}
        check_accounts([first, other, close, again], RULES)
        close["before_units"]["u"]["breakdown"] = "5"
        check_accounts([close], RULES)
        self.reject(first, other, close)

    def test_empty_history(self):
        self.reject()

    def test_nonmotor_restrictions(self):
        start = {"u": unit(motor=False)}
        end = {"u": unit(motor=False, at="q", spent="1/2")}
        self.reject(event(start, end, [step(bp="0")], "REACT"))
        end["u"]["voluntary"] = "1/2"
        check_accounts([event(start, end, [step(bp="0")])], RULES)
        end["u"]["breakdown"] = "3/4"
        self.reject(event(start, end, [step()]))
        self.reject(event(end, end, action="PASS"))

    def detach(self):
        start = {"u": unit(spent="4", voluntary="1", breakdown="1/4"),
                 "p": unit(spent="3", voluntary="3", motor=False)}
        end = {"u": unit(spent="9", cohesion=-8, voluntary="1", at="r", breakdown="1"),
               "p": unit(spent="5", voluntary="3", motor=False, cohesion=-4)}
        charges = [step(cp="2"), step("q", "r", cp="1", bp="0")]
        return event(start, end, charges, "REACT") | {
            "detachment": {"unit": "u", "parent": "p", "cp": "2"}}

    def test_detach_charges_both_before_route(self):
        e = self.detach()
        original = deepcopy(e)
        check_accounts([e], RULES)
        self.assertEqual(e, original)
        self.reject(e | {"detachment": None})
        for uid in ("u", "p"):
            for field in ("spent", "voluntary", "cohesion", "breakdown"):
                with self.subTest(uid=uid, field=field):
                    bad = deepcopy(e)
                    bad["after_units"][uid][field] = 0 if field == "cohesion" else "1/4"
                    self.reject(bad)
        e["before_units"]["u"]["cohesion"] = -7
        e["costs"].pop()
        e["after_units"]["u"].update(cohesion=-11, at="q", spent="8")
        self.reject(e)

    def test_detach_rate_and_parent_eligibility(self):
        e = self.detach()
        check_accounts([e], RULES | {"detach": "2"})
        for rate in (False, "4/2", 3, 2.0, None):
            with self.assertRaises(ValueError):
                check_accounts([e], RULES | {"detach": rate})
        with self.assertRaises(ValueError):
            check_accounts([e], {k: v for k, v in RULES.items() if k != "detach"})
        e["before_units"]["p"]["cohesion"] = -9
        e["after_units"]["p"]["cohesion"] = -10
        self.reject(e)
        e["before_units"]["p"] = unit(cpa=0)
        e["after_units"]["p"] = unit(cpa=0, spent="2", cohesion=-5)
        self.reject(e)

    def test_detach_fractional_excess_before_integral_final_balance(self):
        e = self.detach()
        e["before_units"]["u"]["spent"] = "7/2"
        e["costs"][0]["cp"] = "5/2"
        with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
            check_accounts([e], RULES)

    def test_detach_conditions(self):
        e = self.detach()
        for change in (dict(cp="3"), dict(cp="4/2"), dict(cp=2), dict(unit="p"),
                       dict(parent="u"), dict(parent="absent")):
            self.reject(e | {"detachment": e["detachment"] | change})
        for change in (dict(side="CW"), dict(at="r"), dict(cpa=0)):
            bad = deepcopy(e)
            for key in ("before_units", "after_units"):
                bad[key]["p"].update(change)
            self.reject(bad)
        self.reject(move() | {"detachment": e["detachment"]})
        check_accounts([move() | {"detachment": None}], RULES)

    def test_spurious_detach(self):
        e = move()
        e["action"] = "REACT"
        e["after_units"]["u"]["voluntary"] = "0"
        check_accounts([e], RULES)
        self.reject(e | {"detachment": {}})
        self.reject(e | {"detachment": self.detach()["detachment"]})

    def test_no_movement_allowance(self):
        for action in ("MOVE", "REACT"):
            start = {"u": unit(cpa=0)}
            end = {"u": unit(cpa=0, at="q", cohesion=-4, spent="1",
                             voluntary="1" if action == "MOVE" else "0")}
            self.reject(event(start, end, [step(cp="1", bp="0")], action))

    def rail(self, **changes):
        start = {"u": unit(side="CW", cohesion=0) | changes,
                 "v": unit(side="CW", cohesion=1), "w": unit(cohesion=1)}
        end = deepcopy(start)
        for uid in ("u", "v"):
            end[uid]["at"] = "r"
        return event(start, end, action="RAIL") | {
            "actor": "CW", "args": {"units": ["u", "v"], "path": ["q", "r"]}}

    def test_rail_stage_boundary(self):
        e = self.rail()
        arrived = e["after_units"]
        back = event(arrived, e["before_units"], action="RAIL") | {
            "actor": "CW", "args": {"units": ["v", "u"], "path": ["q", "p"]}}
        close = event(arrived, deepcopy(arrived), action="DONE", closed=True)
        check_accounts([e, close, back], RULES)
        self.reject(e, back)

    def test_rail_invalid(self):
        e = self.rail()
        for changes in (dict(spent="1/2"), dict(cohesion=-1), dict(side="AX"),
                        dict(training=True, cohesion=-9), dict(training=True),dict(cpa=0)):
            self.reject(self.rail(**changes))
        for changes in (dict(actor="AX"), dict(closed=True), dict(costs=[step()]),
                        dict(after_units=e["before_units"])):
            self.reject(e | changes)
        for changes in (dict(units=[]), dict(units=["u", "u", "v"]),
                        dict(units=["u"]), dict(path=[]), dict(path=["q"])):
            self.reject(e | dict(args=e["args"] | changes))
        for uid, changes in (("u", dict(spent="1")), ("v", dict(cohesion=0)),
                             ("w", dict(at="r"))):
            bad = deepcopy(e)
            bad["after_units"][uid].update(changes)
            self.reject(bad)

