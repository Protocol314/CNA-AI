import unittest
from land import portage as p
from land.kernel import Session, replay
from tests_land.test_encounter import send


def ledger(**options):
    port = dict(side="CW", open=True, level=7, max_level=7, incoming=6, outgoing=4,
                throughput=1900, shipped=0, space=11, remaining=8)
    ports = {key:port.copy() for key in "abcd"}
    unit = dict(side="CW", at="a", start="a", spent=0, cpa=9, load=2, stack=1)
    units = {key:dict(unit, at=v, start=v) for key, v in zip("uvwx", "aacb")}
    plans = dict(group=["a", "b", ["u", "v"]], one=["a", "b", ["u"]],
                 reverse=["b", "a", ["x"]], other=["c", "d", ["w"]])
    return p.opening(**(dict(units=units, ports=ports, plans=plans) | options))


def transfer(h, plan):
    send(h, "CW", "TRANSFER", plan)


class Portage(unittest.TestCase):
    def test_one_per_endpoint_simultaneous_budget_and_replay(self):
        s = ledger()
        h = Session(p, s)
        self.assertFalse(h.candidates("AX"))
        transfer(h, "group")
        self.assertNotIn(["TRANSFER", ["reverse"]], h.candidates("CW"))
        self.assertEqual(h.state["units"]["u"]["spent"], 9)
        self.assertEqual(h.state["ports"]["a"]["space"], 13)
        self.assertEqual(h.state["ports"]["b"]["space"], 9)
        self.assertEqual(h.state["ports"]["b"]["incoming"], 2)
        self.assertIn("b", h.state["holds"])
        transfer(h, "other")
        send(h, "CW", "END")
        self.assertEqual(replay(p, s, 0, h.record()).state, h.state)
        with self.assertRaises(ValueError):
            Session(p, h.state)

    def test_smaller_capacity_and_conditions(self):
        for key, change in [("b", dict(incoming=3)), ("b", dict(space=1)), ("a", dict(open=False)),
                            ("a", dict(outgoing=2)), ("a", dict(side="AX")), ("a", dict(level=3)),
                            ("a", dict(shipped=1)), ("b", dict(remaining=2)), ("b", dict(incoming=None))]:
            s = ledger()
            s["ports"][key].update(change)
            self.assertNotIn(["TRANSFER", ["group"]], Session(p, s).candidates("CW"))

    def test_early_cp_and_bombardment(self):
        for change in (dict(start="d"), dict(spent=1), dict(side="AX"), dict(bombarded=True)):
            s = ledger()
            s["units"]["u"].update(change)
            self.assertNotIn(["TRANSFER", ["one"]], Session(p, s).candidates("CW"))
        s = ledger()
        s["units"]["u"]["bombarded"] = True
        h = Session(p, ledger(units=s["units"], allow_bombarded=True))
        transfer(h, "one")
        self.assertEqual(h.state["units"]["u"]["at"], "b")

    def test_no_alias_or_repeated_debit(self):
        with self.assertRaises(ValueError):
            ledger(plans={"again":["a", "b", ["u", "u"]]})
        h = Session(p, ledger())
        transfer(h, "one")
        record = h.record()
        with self.assertRaises(ValueError):
            transfer(h, "reverse")
        self.assertEqual(h.record(), record)
