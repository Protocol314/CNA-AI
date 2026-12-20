"""Only registered rule modules can open or resume a host package."""
from copy import deepcopy
import unittest

from land import engine, initial, operations
from land.kernel import digest
from tests_land.test_operations import prepare, lead, close


class LandHost(unittest.TestCase):
    def test_integrated_and_isolated_are_disjoint(self):
        b = prepare()
        s = operations.opening(**b)
        self.assertIn(initial.name,engine.packages())
        with self.assertRaises(ValueError):
            engine.Engine("os",s,1)
        with self.assertRaises(ValueError):
            engine.Engine(operations.name,s,1,profile="FULL-STRICT")
        deployment = engine.Engine(initial.name,b["setup"],1)
        deployment.submit("s",0,"CW","PLACE",["start"])
        self.assertFalse(deployment.integrated)
        h = engine.Engine(operations.name,s,1)
        self.assertTrue(h.integrated)
        lead(h)
        frozen = h.checkpoint()
        mark = digest(frozen)
        copy = engine.restore(frozen,expected=mark)
        self.assertEqual(h.state,copy.state)
        close(copy,"AX")
        self.assertEqual(digest(frozen),mark)
        self.assertNotEqual(h.state,copy.state)
        close(h,"AX")
        self.assertEqual(copy.record(),h.record())
        self.assertEqual(copy.candidates("CW"),h.candidates("CW"))

    def test_manifest_and_event_tamper(self):
        h = engine.Engine(operations.name,operations.opening(**prepare()),123)
        lead(h)
        frozen = h.checkpoint()
        for change in (lambda s:s.update(domain=initial.name),lambda s:s.update(seed=3),
                       lambda s:s["record"]["events"][-1].update(actor="CW"),
                       lambda s:s["record"]["events"].pop(),lambda s:s.update(approved=True)):
            changed = deepcopy(frozen)
            change(changed)
            for expected in (digest(frozen),digest(changed)):
                with self.assertRaises(ValueError):
                    engine.restore(changed,expected=expected)

    def test_count_all_registered_domains_once(self):
        names = engine.packages()
        self.assertEqual(len(names),len(set(names)))
        self.assertGreaterEqual(len(names),28)
