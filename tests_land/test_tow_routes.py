"""Small directed graphs with invented tariffs and an exhaustive reference search."""
from copy import deepcopy
from itertools import permutations
import unittest

from land.tow_routes import contact, relocations, routes


MAP = [["west", "pass", 3], ["pass", "base", 2], ["west", "flat", 1],
       ["flat", "east", 1], ["east", "yard", 3], ["flat", "west", 1],
       ["base", "west", 1], ["west", "yard", 9], ["yard", "base", 3]]


class TowRoutes(unittest.TestCase):
    def test_partial_progress_on_tied_cheapest_routes(self):
        original = deepcopy(MAP)
        paths = routes(MAP, "west", ["base", "yard"], [], 5)
        self.assertEqual(paths, [["flat"], ["pass"], ["flat", "east"],
                                 ["pass", "base"], ["flat", "east", "yard"]])
        self.assertEqual(routes(MAP[::-1], "west", ["yard", "base"], [], 2),
                         [["flat"], ["flat", "east"]])
        paths[0].append("changed")
        self.assertEqual(MAP, original)

    def test_no_budget_or_no_legal_destination(self):
        self.assertEqual(routes(MAP, "west", ["yard"], [], 0), [])
        self.assertEqual(routes(MAP, "west", [], [], 13), [])
        self.assertEqual(routes(MAP, "west", ["base"], ["pass", "yard"], 13), [])
        self.assertEqual(routes(MAP, "west", ["west", "base"], [], 13), [])
        self.assertEqual(routes(MAP, "west", ["yard"], ["west"], 13), [])
        self.assertEqual(routes(MAP, "west", ["yard"], ["flat"], 13), [["yard"]])

    def test_adjacency_is_directional_and_needs_eligibility(self):
        self.assertTrue(contact(MAP, "pass", "west", True, False))
        self.assertFalse(contact(MAP, "west", "pass", True, False))
        self.assertFalse(contact(MAP, "pass", "west", False, False))
        self.assertFalse(contact(MAP, "pass", "west", True, True))
        self.assertFalse(contact(MAP, "west", "west", True, False))

    def test_free_relocation_is_measured_in_edges_and_never_reenters(self):
        self.assertEqual(relocations(MAP, "west", [], 0), [[]])
        self.assertEqual(relocations(MAP, "west", ["west", "pass"], 2),
                         [[], ["flat"], ["yard"], ["flat", "east"], ["yard", "base"]])
        for path in relocations(MAP, "west", [], 12):
            self.assertEqual(len(set(["west"] + path)), len(path) + 1)

    def test_reference_by_full_simple_path_enumeration(self):
        weights = {(a, b): cost for a, b, cost in MAP}
        vertices = {v for pair in weights for v in pair}
        for origin in sorted(vertices):
            for blocked in ([], ["pass"], ["base"], ["flat", "east"]):
                all_routes = []
                rest = sorted(vertices.difference(blocked + [origin]))
                if origin not in blocked:
                    for length in range(len(rest) + 1):
                        for seq in permutations(rest, length):
                            full = (origin,) + seq
                            if full[-1] not in {"base", "yard"}:
                                continue
                            edges = list(zip(full, seq))
                            if all(edge in weights for edge in edges):
                                all_routes.append((sum(weights[e] for e in edges), seq))
                for budget in (0, 1, 2, 3, 6, 10):
                    answer = set()
                    for cost, path in all_routes:
                        if cost != min(all_routes)[0]:
                            continue
                        paid = 0
                        for n, edge in enumerate(zip((origin,) + path, path), 1):
                            paid += weights[edge]
                            if paid <= budget:
                                answer.add(path[:n])
                    result = routes(MAP, origin, ["base", "yard"], blocked, budget)
                    self.assertEqual(result, [list(p) for p in sorted(answer, key=lambda p: (len(p), p))])

    def test_malformed_network_and_limits(self):
        for invalid in (None, (), [], [["west", "west", 1]], [["a", "b"]],
                        MAP + [["west", "pass", 8]], [["west", "yard", True]],
                        [["west", "yard", 0]], [["west", "yard", 0.5]], [["west", " ", 1]]):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                routes(invalid, "west", ["yard"], [], 6)
        for args in (("west", ["yard"], [], True), ("west", ["yard"], [], -1),
                     ("west", "yard", [], 1), ("west", ["yard", "yard"], [], 1),
                     ("west", ["yard"], ["pass", "pass"], 2), ("unknown", [], [], 0)):
            with self.assertRaises(ValueError):
                routes(MAP, *args)
        with self.assertRaises(ValueError):
            contact(MAP, "pass", "west", 1, False)
        with self.assertRaises(ValueError):
            relocations(MAP, "west", [], False)

    def test_path_explosion_is_rejected_not_truncated(self):
        network = [[f"{i}{a}", f"{i+1}{b}", 1] for i in range(18)
                   for a in "xy" for b in "xy"]
        with self.assertRaises(ValueError):
            routes(network, "0x", ["18x"], [], 18)
        with self.assertRaises(ValueError):
            relocations(network, "0x", [], 18)
