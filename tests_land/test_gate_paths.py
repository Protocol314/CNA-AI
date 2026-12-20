"""BG. Additional synthetic graph probes, separate from the sealed BF population."""
import unittest

from harness import land_probes
from land import engine, initial, short_orders
from tests_land.test_initial import config,submit
from tests_land.test_short_orders import inputs,pulse


class HostScope(unittest.TestCase):
    def test_occupancy_hold_preserved(self):
        h = engine.Engine(initial.name,initial.opening(**config()),0)
        self.assertEqual(h.disposition().outcome,"SETUP")
        for side in ("AX","CW"):
            submit(h,side,"one")
        self.assertEqual(h.disposition().outcome,"BLOCKED")
        self.assertFalse(h.disposition().ranked)

    def test_noncombat_short_clock_does_not_disappear(self):
        h = engine.Engine(short_orders.name,short_orders.opening(**inputs()),0)
        self.assertEqual(h.disposition().outcome,"RUNNING")
        for _ in range(h.state["window"]["length"]):
            pulse(h)
        self.assertEqual(h.disposition().outcome,"DONE")
        self.assertFalse(h.disposition().strict or h.disposition().ranked)


class Probes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = {k:land_probes.probe(k) for k in land_probes.CASES}

    def test_only_four_fixed_cases(self):
        self.assertEqual(set(self.results),{"alternate","react","pass","again"})
        for key in ("unknown","",True,[]):
            with self.assertRaises(ValueError):
                land_probes.probe(key)

    def test_each_is_one_partial_turn(self):
        for r in self.results.values():
            self.assertEqual(r["clock"],dict(stages=1,portions=2,turns=0,at=[1,2],status="RUNNING"))
            self.assertFalse(r["disposition"]["ranked"] or r["disposition"]["strict"])
            self.assertEqual(r["path"][-2:],["OS2","NEXT"])
            self.assertEqual(r["receipt"]["commands"],len(r["bundle"]["record"]["events"]))

    def test_contact_stops_and_response_actor(self):
        for key in ("react","pass"):
            r = self.results[key]
            order = "REACT" if key == "react" else "PASS"
            i = r["path"].index("CONTACT")
            self.assertEqual(r["path"][i+1],order)
            responses = [e["actor"] for e in r["bundle"]["record"]["events"] if e["action"]==order]
            self.assertEqual(responses,["CW"])

    def test_repeat_is_not_a_second_portion(self):
        r = self.results["again"]
        self.assertEqual(r["path"].count("AGAIN"),1)
        self.assertEqual(r["path"].count("SWAP"),1)
        self.assertEqual(r["path"].count("ASSAULT"),1)
        self.assertEqual(r["clock"]["portions"],2)

    def test_alternate_holder_is_not_a_relabelled_campaign(self):
        r = self.results["alternate"]
        self.assertEqual(r["path"][0],"PRESET_CW")
        self.assertEqual(r["bundle"]["record"]["events"][0]["actor"],"CW")
        self.assertEqual(r["disposition"]["scope"],"CAMPAIGN_SAMPLE")
