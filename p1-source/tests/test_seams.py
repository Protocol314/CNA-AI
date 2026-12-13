"""Synthetic tests of same-row geometry and conservative seam identity."""
import unittest

from seams import build_seams


def land(*keys):
    return {key: (key[1:], "CLOSED", "LAND") for key in keys}


class SeamTests(unittest.TestCase):
    def test_all_boundaries_without_overlap_sample(self):
        for left, right in zip("ABCD", "BCDE"):
            a, b = left + "0733", right + "0701"
            graph = build_seams(land(a, b))
            self.assertEqual(graph.neighbors, {a: {b}, b: {a}})
            self.assertFalse(graph.aliases or graph.candidates or graph.blocked)

    def test_merge_only_confirmed_overlap(self):
        for left, right in zip("ABCD", "BCDE"):
            a, b = left + "0833", left + "0834"
            c, d = right + "0801", right + "0802"
            graph = build_seams(land(a, b, c, d))
            self.assertEqual(graph, build_seams(land(d, c, b, a)))
            self.assertEqual(graph.neighbors, {a: {b}, b: {a, d}, d: {b}})
            self.assertEqual(graph.aliases, {c: b})
            self.assertEqual(graph.canonical(c), graph.canonical(b))
            self.assertFalse(graph.blocked or graph.candidates)

    def test_no_wrap_gap_or_diagonals(self):
        graph = build_seams(land("A0101", "A0103", "A0202", "B0133", "C0201", "E9934"))
        self.assertEqual(len(graph.neighbors), 6)
        self.assertFalse(any(graph.neighbors.values()))
        self.assertFalse(graph.aliases)

    def test_unsampled_01_cannot_extend_34_to_02(self):
        graph = build_seams(land("B9933", "B9934", "C9902"))
        self.assertEqual(graph.neighbors["B9934"], {"B9933"})
        self.assertFalse(graph.neighbors["C9902"])

    def test_open_west_cannot_create_a_reverse_candidate(self):
        cells = land("C1533", "D1501", "D1502")
        cells["C1534"] = ("1534", "OPEN", "LAND")
        graph = build_seams(cells)
        self.assertEqual(graph.blocked, {"C1534", "D1501"})
        self.assertFalse(graph.aliases or graph.candidates or any(graph.neighbors.values()))

    def test_half_printed_candidate_cannot_be_resolved(self):
        cells = land("A0933", "A0934", "B0902")
        cells["B0901"] = ("0901", "OPEN", "LAND")
        graph = build_seams(cells)
        self.assertEqual(graph.candidates, {"B0901": "A0934"})
        self.assertEqual(graph.blocked, {"B0901"})
        self.assertEqual(graph.neighbors, {"A0933": {"A0934"}, "A0934": {"A0933"}, "B0902": set()})
        self.assertFalse(graph.aliases)
        with self.assertRaises(ValueError):
            graph.canonical("B0901")

    def test_no_candidate_for_missing_label_or_conflict(self):
        for label, closure, surface in (
            ("NONE", "OPEN", "LAND"), ("NONE", "CLOSED", "LAND"),
            ("1001", "OPEN", "LAND"), ("0901", "OPEN", "SEA"),
            ("0901", "CLOSED", "UNKNOWN"), ("0901", "CLOSED", "MIXED"),
        ):
            cells = land("A0933", "A0934", "B0902")
            cells["B0901"] = label, closure, surface
            graph = build_seams(cells)
            self.assertIn("B0901", graph.blocked)
            self.assertFalse(graph.candidates or graph.aliases)
            self.assertFalse(graph.neighbors["B0902"])
            with self.assertRaises(ValueError):
                graph.canonical("B0901")

    def test_missing_half_does_not_connect_sea(self):
        cells = land("B1133", "C1102")
        cells["B1134"] = ("NONE", "OPEN", "UNKNOWN")
        cells["C1101"] = ("1101", "CLOSED", "SEA")
        graph = build_seams(cells)
        self.assertEqual(graph.blocked, {"B1134"})
        self.assertEqual(graph.canonical("C1101"), "C1101")
        self.assertFalse(graph.aliases or graph.candidates or any(graph.neighbors.values()))

    def test_inconsistent_closed_overlap_blocks_land(self):
        cells = land("D1233", "D1234", "E1202")
        cells["E1201"] = ("1201", "CLOSED", "SEA")
        graph = build_seams(cells)
        self.assertFalse(graph.aliases or graph.candidates or any(graph.neighbors.values()))
        self.assertIn("D1234", graph.blocked)

    def test_bad_labels_are_quarantined_not_repaired(self):
        for label in ("1303", "NONE"):
            cells = land("C1301", "C1303")
            cells["C1302"] = label, "CLOSED", "LAND"
            graph = build_seams(cells)
            self.assertEqual(graph.blocked, {"C1302"})
            self.assertEqual(graph.neighbors, {"C1301": set(), "C1303": set()})

    def test_closed_uncertain_seam_blocks_both_sides(self):
        for west, east in [("LAND", "SEA"), ("SEA", "LAND"), ("SEA", "SEA"), ("MIXED", "SEA")]:
            graph = build_seams({"A0734": ("0734", "CLOSED", west),
                                 "B0701": ("0701", "CLOSED", east)})
            self.assertEqual(graph.blocked, {"A0734", "B0701"})
            self.assertFalse(graph.neighbors)

    def test_format_and_count(self):
        for invalid in ([], None, {}, dict.fromkeys(range(5 * 99 * 34 + 1))):
            with self.assertRaises(ValueError):
                build_seams(invalid)
        for key in ("A0001", "A9900", "F0101", "a0101", "A0135", "A０１０１", "A0101\n", 1):
            with self.assertRaises(ValueError):
                build_seams({key: ("0101", "CLOSED", "LAND")})
        for record in (
            ["0101", "CLOSED", "LAND"], (), (None, "CLOSED", "LAND"),
            ("0101", "CLOSED", "LAND", True), ("0101", "PARTIAL", "LAND"),
            ("0101", "CLOSED", None), ("0101", "CLOSED", []),
            ("０１０１", "OPEN", "SEA"), ("01010", "OPEN", "SEA"),
        ):
            with self.assertRaises(ValueError):
                build_seams({"A0101": record})

    def test_snapshot(self):
        cells = land("E9910", "E9911")
        graph = build_seams(cells)
        cells.clear()
        self.assertEqual(graph.canonical("E9911"), "E9911")
        self.assertIsInstance(graph.blocked, frozenset)
        self.assertIsInstance(graph.neighbors["E9910"], frozenset)
        for mapping in (graph.neighbors, graph.aliases, graph.candidates):
            with self.assertRaises(TypeError):
                mapping["E9910"] = None
        with self.assertRaises(AttributeError):
            graph.blocked = frozenset()
        for key in ("E9912", None, [], True):
            with self.assertRaises(ValueError):
                graph.canonical(key)

    def test_full_coordinate_space(self):
        cells = land(*(f"{sheet}{row:02}{col:02}"
                       for sheet in "ABCDE" for row in range(1, 100) for col in range(1, 35)))
        graph = build_seams(cells)
        self.assertEqual(len(graph.neighbors), 99 * (5 * 33 + 1))
        self.assertEqual(len(graph.aliases), 99 * 4)
        self.assertEqual(sum(map(len, graph.neighbors.values())), 2 * 99 * 5 * 33)
        for key, neighbors in graph.neighbors.items():
            for other in neighbors:
                self.assertIn(key, graph.neighbors[other])
                self.assertEqual(key[1:3], other[1:3])
                self.assertNotEqual(key, other)
