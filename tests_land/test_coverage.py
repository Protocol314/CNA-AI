"""BF coverage separates index, observed software and acceptance."""
import unittest
from unittest.mock import patch
from copy import deepcopy

from harness import land_coverage as c


class Evidence(unittest.TestCase):
    def test_no_implicit_group_or_promotion(self):
        old = [dict(id="LAND-1.0",section=1,nodes=[],groups=[],strict="UNRESOLVED"),
               dict(id="LAND-2.1",section=2,nodes=["I"],groups=[{"stage":"example"}],strict="UNRESOLVED")]
        items = [{"samples":[dict(ids=["LAND-2.1"],test="sample",stage="A",strict="UNRESOLVED")]}]
        source = deepcopy(old)
        rows = c.matrix(old,items)
        self.assertEqual(old,source)
        self.assertEqual([x["status"] for x in rows],["NO_DIRECT_LINK","DEV_REFERENCE"])
        self.assertEqual([x["strict"] for x in rows],["UNRESOLVED"]*2)
        for bad in ("LAND-1.1","LAND-1"):
            altered = deepcopy(items)
            altered[0]["samples"][0]["ids"].append(bad)
            with self.assertRaises(ValueError):
                c.matrix(old,altered)
        items[0]["samples"][0]["strict"] = "VERIFIED"
        with self.assertRaises(ValueError):
            c.matrix(old,items)

    def test_stress_uses_real_authority_and_independent_reader(self):
        first = c.stress(3)
        self.assertEqual(first,c.stress(3))
        self.assertEqual(first["stages"],4)
        self.assertEqual(first["rejected"],4*first["commands"])
        self.assertGreater(first["draws"],0)
        self.assertEqual(first["status"],"RUNNING")

    def test_disagreement_is_never_counted_as_replayed(self):
        with patch.object(c.replay_stage,"review",return_value={"final":"different"}):
            with self.assertRaises(ValueError):
                c.stress(2)

    def test_external_anchor_and_every_row_required(self):
        import tempfile
        from pathlib import Path
        from land.kernel import digest
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"sample.jsonl"
            p.write_bytes(b'[1,2]\n[3,4]\n')
            key = digest([[1,2],[3,4]])
            self.assertEqual(c.verify_log(p,key),[[1,2],[3,4]])
            for data in (b'[1,2]\n',b'[3,4]\n[1,2]\n',b'[1,2]\n[3,4]\n[3,4]\n',b'[]\n'):
                p.write_bytes(data)
                with self.assertRaises(ValueError):
                    c.verify_log(p,key)

class Population(unittest.TestCase):
    def test_long_trials_use_the_continuous_domain(self):
        c.classify("BE","BD/campaign-v1",dict(status="TERMINAL",stages=333,
                   at=[111,3],terminal={"reason":"NORMAL","strict":False}))
        for sample in (dict(status="RUNNING",stages=2),dict(status="SHORT_COMPLETE",stages=333),
                       dict(status="TERMINAL",stages=332,at=[111,2],
                            terminal={"reason":"NORMAL","strict":False})):
            with self.subTest(sample=sample),self.assertRaises(ValueError):
                c.classify("BE","BD/campaign-v1",sample)
        with self.assertRaises(ValueError):
            c.classify("BE","BC/linked-os-v1",dict(status="OS_COMPLETE"))
