import unittest
from land import raiders as r
from land.kernel import Session, replay
from tests_land.test_encounter import send


def rates():
    return dict(cost=3, allowance=22, spot=5, search=2, fatal=5, fraction=4,
                delay=3, ammo=2, fuel=3, limits=dict(pipe=2, field=4, planes=3, dump=2, convoy=3))


def raid(*, depot=None, target=None, **options):
    home = dict(ammo=2, fuel=3, water=True)
    field = dict(field=2, planes=16, occupied=True)
    cfg = dict(side="CW", at="a", turn=9, rules=rates(),
               sites={"a":home if depot is None else depot, "b":{"zoc":True},
                      "c":field if target is None else target, "d":{}},
               legs=[["a", "b", 1], ["a", "c", 2], ["a", "d", 3], ["c", "a", 2],
                     ["d", "a", 2], ["b", "d", 3]])
    return r.opening(**(cfg | options))


def do(h, order, *keys):
    send(h, "CW", order, *keys)


class Raiders(unittest.TestCase):
    def test_formation_and_cooldown(self):
        donor = dict(side="AX", nation="IT", kind="armored_recon", maximum=True, steps=2)
        with self.assertRaises(ValueError):
            r.form(donor, rates(), turn=9, lost=6, active=0, cap=1)
        donor["nation"] = "DE"
        self.assertEqual(r.form(donor, rates(), turn=9, lost=6, active=0, cap=1)["steps"], 1)
        self.assertEqual(donor["steps"], 2)
        for k in (dict(lost=7), dict(active=1), dict(lost=12)):
            with self.assertRaises(ValueError):
                r.form(donor, rates(), **(dict(turn=9, lost=6, active=0, cap=1) | k))

    def test_supply_and_hidden_step(self):
        h = Session(r, raid())
        self.assertEqual(h.observe("AX")["at"], "a")
        self.assertEqual(h.candidates("AX"), [])
        self.assertNotIn(["MOVE", ["d"]], h.candidates("CW"))
        do(h, "DRAW")
        do(h, "MOVE", "d")
        self.assertNotIn("at", h.observe("AX"))
        self.assertFalse(h.candidates("AX"))
        do(h, "MOVE", "a")
        self.assertEqual(h.state["sites"]["a"]["fuel"], 0)
        self.assertNotIn(["DRAW", []], h.candidates("CW"))
        do(h, "END")
        self.assertTrue(h.state["alive"])

    def test_dehydration_only_at_week_end(self):
        for final in (False, True):
            h = Session(r, raid(depot={}, final=final))
            do(h, "END")
            self.assertEqual(h.state["alive"], not final)

    def test_water_without_food_or_fuel_and_enemy_search(self):
        h = Session(r, raid(depot=dict(water=True)))
        self.assertNotIn(["MOVE", ["d"]], h.candidates("CW"))
        do(h, "END")
        self.assertTrue(h.state["alive"])
        self.assertFalse(h.state["supplied"])
        h = Session(r, raid(supplied=True))
        do(h, "MOVE", "b")
        self.assertEqual(h.observe("AX")["notices"], 1)
        self.assertEqual(r.spot(rates(), 1, enemy_entry=True, available=4, tried=False),
                         dict(spotted=False, remaining="2"))
        for data in [dict(available=4, tried=True), dict(available=1, tried=False)]:
            with self.assertRaises(ValueError):
                r.spot(rates(), 1, enemy_entry=True, **data)

    def test_spotting_uses_engine_not_opponent(self):
        results = set()
        for seed in range(30):
            s = raid(supplied=True)
            h = Session(r, s, seed)
            do(h, "MOVE", "b")
            results.add(h.state["alive"])
            self.assertEqual(h.state["alive"], "at" not in h.observe("AX"))
            self.assertEqual(replay(r, s, seed, h.record()).state, h.state)
        self.assertEqual(results, {False, True})

    def test_air_targets_independent_dice_and_cost(self):
        for seed in range(12):
            s = raid(supplied=True)
            h = Session(r, s, seed)
            self.assertNotIn(["MOVE", ["c"]], h.candidates("CW"))
            do(h, "RAID", "c", "both")
            self.assertEqual(h.state["spent"], "8")
            self.assertEqual(h.observe("AX")["at"], "c")
            d1, d2 = h.state["rolls"]
            field = h.state["sites"]["c"]
            self.assertEqual(field["field"], 2 - int(d1 <= 4))
            self.assertEqual(field["planes"], 16 - 4 * int(d2 <= 3))
            self.assertEqual(h.state["alive"], d2 != 5)
            self.assertEqual(replay(r, s, seed, h.record()).state, h.state)
            self.assertNotIn(["MOVE", ["a"]], h.candidates("CW"))  # re-hiding disputed

    def test_guards_city_redaction_and_rounding(self):
        for k in ("guards", "major"):
            h = Session(r, raid(target=dict(field=2, planes=5, **{k:2 if k == "guards" else True}),
                                supplied=True))
            self.assertFalse(any(op == "RAID" for op, _ in h.candidates("CW")))
        outcomes = set()
        for seed in range(25):
            h = Session(r, raid(target=dict(dump=5, guards=7), supplied=True), seed)
            do(h, "RAID", "c", "dump")
            outcomes.add(h.state["hold"])
        self.assertIn("UNRESOLVED_AU_GUARD_TIE", outcomes)
        self.assertIn("UNRESOLVED_AU_FRACTION", outcomes)

    def test_supply_target_and_trucks(self):
        real = Session(r, raid(target=dict(dump=16), supplied=True))
        fake = Session(r, raid(target=dict(dump=16, dummy=True), supplied=True))
        self.assertEqual(real.observe("CW"), fake.observe("CW"))
        self.assertEqual(real.candidates("CW"), fake.candidates("CW"))
        do(fake, "RAID", "c", "dump")
        self.assertEqual(fake.state["sites"]["c"]["dump"], 16)
        self.assertTrue(fake.observe("CW")["dummy"])
        h = Session(r, raid(target=dict(convoy=3, replacements=3), supplied=True))
        do(h, "RAID", "c", "convoy")
        self.assertFalse(h.state["alive"])
        self.assertFalse(h.state["rolls"])

    def test_no_reuse_or_budget_bypass(self):
        s = raid(supplied=True)
        s["rules"]["allowance"] = 6
        h = Session(r, s)
        self.assertNotIn(["RAID", ["c", "both"]], h.candidates("CW"))
        do(h, "RAID", "c", "field")
        with self.assertRaises(ValueError):
            Session(r, h.state)
        self.assertFalse(h.candidates("CW"))
        with self.assertRaises(ValueError):
            raid(legs=[["a", "c", 0]])

    def test_hidden_continuation_and_unoccupied_pipe(self):
        with self.assertRaises(ValueError):
            raid(turn=112)
        h = Session(r, raid(target={"pipe":1}, supplied=True, hidden=True))
        self.assertNotIn("at", h.observe("AX"))
        self.assertIn(["RAID", ["c", "pipe"]], h.candidates("CW"))
        do(h, "MOVE", "c")
        self.assertEqual(h.state["sites"]["c"]["pipe"], 1)
