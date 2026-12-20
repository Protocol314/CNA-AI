"""Synthetic shifts and strength bands."""
import unittest

from land.defenses import effects, reduce


def cell(owner=None, **patch):
    return dict(fort=0, mine=owner is not None, mine_owner=owner, decoy=False,
                city=False, known=True) | patch


class DefenseTest(unittest.TestCase):
    def setUp(self):
        self.rules = dict(engineer=4, mine=5, pin_level=7, fort_limit=6, target_anti=True,
                          fort={"4":dict(close=-8, anti=-5, barrage=-6),
                                "7":dict(close=-9, anti=-7, barrage=-8)})

    def score(self, target, *origins, engineer=False):
        return effects(target, list(origins) or [cell()], "AX", self.rules, engineer=engineer)

    def test_fort_engineer_and_armor(self):
        self.assertEqual(self.score(cell(fort=4), engineer=True),
                         dict(close=-4, anti=-5, barrage=-6, ignore_pin=False))
        self.assertEqual(self.score(cell(fort=4, armor=True))["barrage"], 0)
        self.assertEqual(self.score(cell(), engineer=True)["close"], 0)
        self.assertEqual(self.score(cell(fort=7, city=True, armor=True), engineer=True),
                         dict(close=-9, anti=-7, barrage=-8, ignore_pin=True))
        self.assertFalse(self.score(cell(city=True))["ignore_pin"])

    def test_mine_once(self):
        expected = dict(close=-5, anti=-5, barrage=0, ignore_pin=False)
        self.assertEqual(self.score(cell("CW")), expected)
        self.assertEqual(self.score(cell(), cell("CW")), expected)
        self.assertEqual(self.score(cell("CW"), cell("CW"), cell()), expected)
        self.assertEqual(self.score(cell("CW"), cell("CW"), cell("CW")), expected)
        self.assertEqual(self.score(cell("AX")), self.score(cell()))
        self.assertEqual(self.score(cell("CW", decoy=True)), self.score(cell()))
        self.assertEqual(self.score(cell("CW", fort=4), cell("CW"), engineer=True),
                         dict(close=-9, anti=-10, barrage=-6, ignore_pin=False))

    def test_mixed_and_disputed_table(self):
        with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
            self.score(cell(), cell("CW"), cell())
        self.rules["unknown_close"] = [4]
        with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
            self.score(cell(fort=4))
        self.assertEqual(self.score(cell(fort=7, city=True))["close"], -9)

    def test_target_alone_requires_a_reading(self):
        del self.rules["target_anti"]
        for origins in ([cell()], [cell(), cell("CW")]):
            with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
                self.score(cell("CW"), *origins)
        self.assertEqual(self.score(cell("CW"), cell("CW"))["anti"], -5)
        g = cell("CW")
        del g["known"]
        with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
            self.score(g, cell("CW"))

    def test_bad_and_unread(self):
        for target in [cell(fort=True), cell(fort=7), cell(fort=2), cell(mine=True),
                       cell(decoy=True), cell("CW", known=False), cell(armor=0)]:
            with self.assertRaises(ValueError):
                self.score(target)
        with self.assertRaises(ValueError):
            self.score(cell(at="t"), cell(at="p"), cell(at="p"))
        self.rules["mine"] = True
        with self.assertRaises(ValueError):
            self.score(cell())

    def test_damage_sources(self):
        target = cell(fort=7, city=True)
        for k in ("air", "barrage"):
            self.assertEqual(reduce(target, k, 7), cell(city=True))
            self.assertEqual(reduce(target, k, 2)["fort"], 5)
        self.assertEqual(target["fort"], 7)
        for k,n in [("anti", 2), ("close", 2), ("air", True), ("barrage", 8)]:
            with self.assertRaises(ValueError):
                reduce(target, k, n)
