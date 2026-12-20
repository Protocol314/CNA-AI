"""Check the transition from A-prefixed work packages to B-prefixed ones."""
import unittest
from harness import land_check


class StageIndex(unittest.TestCase):
    def test_sequence_and_bounds(self):
        self.assertEqual([land_check.code(i) for i in (0, 22, 23, 29)], ["AD","AZ","BA","BG"])
        for bad in (True, -1, 1.0, 673):
            with self.assertRaises(ValueError):
                land_check.code(bad)

    def test_reassessment_and_upper_boundary(self):
        self.assertEqual([land_check.code(i) for i in (30,48,49,672)],["BH","BZ","CA","ZZ"])
        sequence = [land_check.code(i) for i in range(673)]
        self.assertEqual(sequence,sorted(set(sequence)))
