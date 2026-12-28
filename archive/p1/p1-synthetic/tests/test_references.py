"""Contract tests for the synthetic reference index."""

from copy import deepcopy
import unittest

from cna_data.references import ReferenceIndex, validate_references


def event(at, kind, entity, cell):
    return {"at": at, "event": kind, "entity": entity, "cell": cell}


class ReferenceTests(unittest.TestCase):
    def setUp(self):
        self.geo = {
            "cells": [
                {"id": "WEST.A", "neighbors": ["WEST.GATE"]},
                {"id": "EAST.B", "neighbors": ["EAST.GATE"]},
            ],
            "aliases": [
                {"alias": "WEST.GATE", "target": "EAST.B"},
                {"alias": "EAST.GATE", "target": "WEST.A"},
            ],
        }
        self.roster = {
            "entities": [{"id": "LEAF", "parent": "ROOT"}, {"id": "ROOT", "parent": None}],
            "timeline": [
                event(0, "INITIAL", "LEAF", "WEST.A"),
                event(1, "ARRIVE", "ROOT", "EAST.GATE"),
                event(2, "WITHDRAW", "LEAF", None),
                event(3, "RETURN", "LEAF", "WEST.GATE"),
                event(4, "WITHDRAW", "ROOT", None),
            ],
        }

    def validate(self):
        return validate_references(self.geo, self.roster)

    def reject_values(self, record, field, values):
        before = record[field]
        for i, value in enumerate(values):
            with self.subTest(field=field, case=i):
                record[field] = value
                with self.assertRaises(ValueError):
                    self.validate()
        record[field] = before

    def test_canonical_snapshot(self):
        original = deepcopy((self.geo, self.roster))
        index = self.validate()
        self.assertIsInstance(index, ReferenceIndex)
        self.assertEqual((self.geo, self.roster), original)
        self.geo["cells"][0]["neighbors"].clear()
        self.geo["aliases"].clear()
        self.roster["timeline"].clear()
        self.assertEqual(index.neighbors, {"WEST.A": {"EAST.B"}, "EAST.B": {"WEST.A"}})
        self.assertIsInstance(index.neighbors["WEST.A"], frozenset)
        self.assertEqual(index.active, {"LEAF": "EAST.B"})
        self.assertEqual(index.canonical("WEST.GATE"), "EAST.B")
        self.assertEqual(index.canonical("WEST.A"), "WEST.A")
        for mapping in (index.neighbors, index.aliases, index.active):
            with self.assertRaises(TypeError):
                mapping["NEW"] = "WEST.A"
        with self.assertRaises(AttributeError):
            index.active = {}

    def test_lookup_rejects_unknown_and_malformed_without_echo(self):
        index = self.validate()
        for key in ("EAST.UNKNOWN", "UNKNOWN\n", [], None, False):
            with self.assertRaises(ValueError) as caught:
                index.canonical(key)
            self.assertNotIn("UNKNOWN", str(caught.exception))

    def test_schema_closed_at_every_record(self):
        for record in (self.geo, self.roster, self.geo["cells"][0], self.geo["aliases"][0],
                       self.roster["entities"][0], self.roster["timeline"][0]):
            record["unexpected"] = 1
            with self.assertRaises(ValueError):
                self.validate()
            del record["unexpected"]
            for key in list(record):
                value = record.pop(key)
                with self.assertRaises(ValueError):
                    self.validate()
                record[key] = value

    def test_array_shape_and_limits(self):
        for record, key in ((self.geo, "cells"), (self.geo, "aliases"),
                            (self.roster, "entities"), (self.roster, "timeline"),
                            (self.geo["cells"][0], "neighbors")):
            self.reject_values(record, key, (None, {}, (), "X", [None], [False] * 4097))
        self.reject_values(self.roster, "entities", [[]])
        self.reject_values(self.roster, "timeline", [[]])

    def test_bounds_on_otherwise_valid_chains(self):
        for size in (1024, 1025):
            self.roster["entities"] = [
                {"id": f"N{i}", "parent": f"N{i+1}" if i+1 < size else None}
                for i in range(size)
            ]
            self.roster["timeline"] = [
                event(0, "INITIAL", f"N{i}", "EAST.B") for i in range(size)
            ]
            if size == 1024:
                self.assertEqual(len(self.validate().active), size)
                self.roster["entities"][-1]["parent"] = "N0"
            with self.assertRaises(ValueError):
                self.validate()

    def test_degree_bound_on_symmetric_graph(self):
        self.geo["aliases"] = []
        self.roster["timeline"] = [event(0, "INITIAL", key, "WEST.A") for key in ("LEAF", "ROOT")]
        for degree in (64, 65):
            spokes = [f"EAST.N{i}" for i in range(degree)]
            self.geo["cells"] = [{"id": "WEST.A", "neighbors": spokes}]
            self.geo["cells"].extend({"id": s, "neighbors": ["WEST.A"]} for s in spokes)
            if degree == 64:
                self.assertEqual(len(self.validate().neighbors["WEST.A"]), degree)
            else:
                with self.assertRaises(ValueError):
                    self.validate()

    def test_alias_collision_cycles_and_unknown_targets(self):
        first, second = self.geo["aliases"]
        self.reject_values(first, "target", ["EAST.MISSING", first["alias"], second["alias"], []])
        self.reject_values(first, "alias", ["WEST.A", second["alias"]])
        first["target"], second["target"] = second["alias"], first["alias"]
        with self.assertRaises(ValueError):
            self.validate()

    def test_normalized_edges(self):
        first, second = self.geo["cells"]
        self.reject_values(first, "neighbors", [
            [], ["EAST.NO"], ["EAST.B", "WEST.GATE"], ["EAST.B", "EAST.B"],
            ["EAST.B", "EAST.GATE"], ["EAST.B", "WEST.A"], [[]],
        ])
        self.reject_values(first, "id", [second["id"], None])

    def test_two_regions_and_crossing_required(self):
        self.geo["aliases"] = []
        self.geo["cells"] = [{"id": "WEST.A", "neighbors": ["WEST.B"]},
                             {"id": "WEST.B", "neighbors": ["WEST.A"]}]
        self.roster["timeline"] = [event(0, "INITIAL", key, "WEST.A") for key in ("ROOT", "LEAF")]
        with self.assertRaises(ValueError):
            self.validate()
        self.geo["cells"].append({"id": "EAST.B", "neighbors": []})
        with self.assertRaises(ValueError):
            self.validate()

    def test_identifier_grammar_on_unreferenced_alias(self):
        self.geo["aliases"].append({"alias": "WEST.A" + "_9" * 7 + "0", "target": "WEST.A"})
        self.validate()
        self.reject_values(self.geo["aliases"][-1], "alias", [
            "WEST." + "A" * 17, "WEST.1", "EAST._", "WEST.a", "WEST.Ä",
            "SOUTH.A", "WEST.AA\n", "WEST.X/Y", None, 1, [],
        ])

    def test_entity_identifiers_checked_independently(self):
        for key in ("A" * 17, "1A", "A.", "a", "A\n", [], False, None):
            self.roster["entities"] = [{"id": key, "parent": None}]
            self.roster["timeline"] = [event(0, "INITIAL", key, "WEST.A")]
            with self.assertRaises(ValueError):
                self.validate()

    def test_parent_graph(self):
        leaf, root = self.roster["entities"]
        self.reject_values(root, "parent", ["LEAF", "ROOT", "UNKNOWN", False, []])
        self.reject_values(self.roster, "entities", [[leaf, root, dict(root)]])

    def test_initial_shared_cell_and_parent_structure_only(self):
        self.roster["timeline"] = [event(0, "INITIAL", key, "WEST.A") for key in ("LEAF", "ROOT")]
        self.assertEqual(self.validate().active, {"LEAF": "WEST.A", "ROOT": "WEST.A"})

    def test_event_fields(self):
        initial, arrival, withdrawal, returned, final = self.roster["timeline"]
        for row in (initial, arrival, withdrawal, returned):
            self.reject_values(row, "entity", ["MISSING", [], True])
            self.reject_values(row, "event", ["UNKNOWN", [], None, True])
            self.reject_values(row, "cell", ["WEST.NO", [], False])
        for row in (initial, arrival, returned):
            self.reject_values(row, "cell", [None])
        self.reject_values(withdrawal, "cell", ["WEST.A"])
        self.reject_values(initial, "at", [1, False, 0.0])
        self.reject_values(arrival, "at", [0, -1, True, "1", 1.0, 3])
        self.reject_values(final, "at", [10**30])

    def test_event_order_and_lifecycle(self):
        first, arrival, withdrawal, returned, final = self.roster["timeline"]
        self.reject_values(self.roster, "timeline", [
            [first], [arrival], [first, first, arrival], [first, arrival, arrival],
            [first, arrival, withdrawal, withdrawal], [first, arrival, returned],
            [first, arrival, withdrawal, event(3, "ARRIVE", "LEAF", "WEST.A")],
            [first, arrival, withdrawal, returned, returned],
            [first, event(1, "WITHDRAW", "ROOT", None), arrival],
            [first, event(1, "RETURN", "ROOT", "WEST.A"), arrival],
            [first, arrival, final, withdrawal],
        ])

    def test_withdrawal_time_and_late_first_appearance(self):
        self.roster["timeline"] = [
            event(1, "ARRIVE", "ROOT", "WEST.A"),
            event(1, "ARRIVE", "LEAF", "EAST.B"),
            event(1_000_000, "WITHDRAW", "ROOT", None),
            event(1_000_000, "RETURN", "ROOT", "EAST.B"),
        ]
        self.assertEqual(self.validate().active, {"ROOT": "EAST.B", "LEAF": "EAST.B"})
        self.reject_values(self.roster["timeline"][-1], "at", [1_000_001])
        self.roster["timeline"] = [
            event(0, "INITIAL", "ROOT", "WEST.A"),
            event(0, "WITHDRAW", "ROOT", None),
            event(1, "ARRIVE", "LEAF", "EAST.B"),
        ]
        with self.assertRaises(ValueError):
            self.validate()
