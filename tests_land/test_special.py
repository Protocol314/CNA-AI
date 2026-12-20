"""Synthetic clocks, prices and dice for the special-counter checks."""
import unittest

from land.special import deploy, escort, reembark, replenish, rommel, rommel_raid, sas_raid


class SpecialTests(unittest.TestCase):
    def setUp(self):
        self.rules = dict(faces=8, absent_sum=14, absent_initiative=7, morale_bonus=2,
                          cpa_bonus=9, sea_block=13, sea_cost=7, air_cost=4,
                          supply_duration=8, raid_gap=9, raid_cost=7, escort_cpa=42,
                          replacement_cost=4, training_period=7, campaign_limit=5,
                          scenario_limit=2, rommel_cost=6)

    def test_turn_presence_and_separate_bonuses(self):
        conditions = dict(stacked=True, combat=True, entire=True)
        away = rommel([6,8], self.rules, **conditions)
        self.assertEqual(away, dict(present=False, initiative=7, morale=0, cpa=0,
                                    react=False, retreat_zoc=False))
        here = rommel([6,7], self.rules, **conditions)
        self.assertEqual(here, dict(present=True, initiative=None, morale=2, cpa=9,
                                    react=True, retreat_zoc=True))
        contact = rommel([6,7], self.rules, stacked=True, combat=True, lrdg=True)
        self.assertEqual((contact["morale"], contact["cpa"], contact["react"]), (2,0,False))
        self.assertFalse(rommel([], self.rules, available=False)["present"])

    def test_raid_limit_and_final_points(self):
        ctx = dict(campaign=True, present=True, colocated=True, remaining=6)
        self.assertEqual(rommel_raid("LRDG", 4, self.rules, **ctx),
                         dict(cost=6, attempts=5, eliminated=True))
        for patch in [dict(campaign=False),dict(present=False),dict(colocated=False),
                      dict(remaining=5)]:
            with self.assertRaises(ValueError):
                rommel_raid("LRDG", 4, self.rules, **(ctx | patch))
        with self.assertRaises(ValueError):
            rommel_raid("SAS", 0, self.rules, **ctx)

    def test_layforce_requires_staging_and_no_trucks(self):
        args = dict(coastal=True, ready=True, home=True, terrain=4)
        self.assertEqual(deploy("LAY", "sea", 26, self.rules, **args),
                         dict(cost=18, supplied=8))
        for patch in [dict(home=False), dict(coastal=False), dict(ready=False), dict(motor=True)]:
            with self.assertRaises(ValueError):
                deploy("LAY", "sea", 26, self.rules, **(args | patch))
        with self.assertRaisesRegex(ValueError, "UNRESOLVED"):
            deploy("LAY", "sea", 27, self.rules, **args)
        with self.assertRaises(ValueError):
            deploy("LAY", "air", 0, self.rules)
        self.assertEqual(reembark(ship_here=True, coastal=True, forced=True),
                         dict(return_home=True, retreat_satisfied=True))
        with self.assertRaises(ValueError):
            reembark(ship_here=False, coastal=True, forced=False)

    def test_sas_transport_and_raid_windows(self):
        self.assertEqual(deploy("SAS","sea",27,self.rules,coastal=True), dict(cost=21,supplied=8))
        self.assertEqual(deploy("SAS","air",0,self.rules), dict(cost=4,supplied=8))
        self.assertEqual(deploy("SAS","land",0,self.rules,motor=True,terrain=6),
                         dict(cost=6,supplied=0))
        with self.assertRaises(ValueError):
            deploy("SAS","air",0,self.rules,motor=True)
        clear = dict(facility=True, guarded=False, used_month=False, elapsed=None)
        for gap in [None,9,11]:
            self.assertEqual(sas_raid(self.rules, **(clear | dict(elapsed=gap))), 7)
        for patch in [dict(facility=False), dict(guarded=True), dict(used_month=True),
                      dict(elapsed=8), dict(segment=False)]:
            with self.assertRaises(ValueError):
                sas_raid(self.rules, **(clear | patch))

    def test_escort_and_training(self):
        args = dict(joined=False, escorted=True, returned=False, hidden=True)
        self.assertEqual(escort(self.rules, **args), dict(hidden=True, cpa=42))
        self.assertFalse(escort(self.rules, **(args | dict(returned=True)))["hidden"])
        with self.assertRaises(ValueError):
            escort(self.rules, **(args | dict(escorted=False)))
        ctx = dict(lost=3, available=8, trained=7)
        self.assertEqual(replenish("SAS", 2, self.rules, **ctx), 8)
        self.assertEqual(replenish("LAY", 2, self.rules, home=True, **ctx), 8)
        for patch in [dict(lost=1),dict(available=7),dict(trained=6),dict(eliminated=True)]:
            with self.assertRaises(ValueError):
                replenish("SAS", 2, self.rules, **(ctx | patch))
        with self.assertRaises(ValueError):
            replenish("LAY", 2, self.rules, **ctx)

    def test_strict_fields(self):
        for dice in [[True,4], [0,8], [8,9], [4], (6,8)]:
            with self.assertRaises(ValueError):
                rommel(dice, self.rules)
        with self.assertRaises(ValueError):
            deploy("SAS", "sea", 10, self.rules | dict(sea_block=False), coastal=True)
        with self.assertRaises(ValueError):
            rommel([4,4], self.rules, entire=True)
