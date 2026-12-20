from copy import deepcopy
import unittest
from land import borders as b
from tests_land.test_terrain import catalog


def row():
    return dict(id="CD53", slots=["C5333", "C5334", "D5301"], decision="ALIAS",
                placement=False, movement=False, merge=False, create_cell=False,
                hold="H01", strict="UNRESOLVED")


def pairs():
    return [["C5333", "C5334", "clear", "rough", "", ""],
            ["D5301", "D5302", "rough", "clear", "", ""]]


def project():
    return b.preview(row(), pairs(), pairs(), catalog())


def unit(at, stack):
    return dict(at=at, stack=stack, size="battalion", kind="infantry", side="AX",
                motor=False, on_route=False, combat=True, parent="")


class Border(unittest.TestCase):
    def test_resealed_label_swap_and_unverified_road(self):
        from land.kernel import digest
        x = project()
        x["labels"][2] = x["labels"][0]
        x["seal"] = digest({k:v for k,v in x.items() if k != "seal"})
        with self.assertRaises(ValueError):
            b.place(x, {}, 2, 2)
        linked = [item[:-1]+["road"] for item in pairs()]
        x = b.preview(row(), linked, linked, catalog())
        with self.assertRaises(ValueError):
            b.traverse(x, catalog(), "CW", True, "C5333", ways=["road", "road"])

    def test_reject_invalid_standard_labels(self):
        from land import atlas
        for label in ("A9999", "B0060", "A0100"):
            s = dict(cells={label:dict(sheet=label[0], number=label[1:], q=0, r=0,
                                      land="clear", limit=3)}, edges=[])
            with self.assertRaises(ValueError):
                atlas.build(s, s)

    def test_separate_maps_cannot_supply_two_limits(self):
        from land import atlas
        west, east = project()["pieces"]
        s = dict(cells=west["cells"] | east["cells"], edges=west["edges"]+east["edges"])
        with self.assertRaises(ValueError):
            atlas.build(s, s)

    def test_axial_proximity_cannot_link_far_printed_numbers(self):
        from land import atlas
        source = b.fragment(pairs()[0], catalog())
        source["cells"]["C1201"] = dict(source["cells"].pop("C5334"), number="1201")
        source["edges"] = [["C5333","C1201","",""], ["C1201","C5333","",""]]
        with self.assertRaises(ValueError):
            atlas.build(source, source)

    def test_projection_and_road_guard(self):
        x = project()
        self.assertEqual(b.traverse(x, catalog(), "CW", False, "C5333"), (6, 0))
        self.assertEqual(b.traverse(x, catalog(), "AX", True, "D5302"), (10, 14))
        with self.assertRaises(ValueError):
            b.traverse(x, catalog(), "CW", True, "D5301")
        with self.assertRaises(ValueError):
            b.traverse(x, catalog(), "CW", True, "D5302", ways=["", "road"])
        self.assertFalse(x["strict"])

    def test_two_labels_one_limit(self):
        roster = dict(a=unit("C5334", 7), b=unit("D5301", 4))
        x = project()
        self.assertEqual(b.place(x, roster, 10, 4)["C5334"]["stack"], 11)
        self.assertEqual(roster["b"]["at"], "D5301")
        roster["b"]["stack"] += 1
        with self.assertRaisesRegex(ValueError, "CAPACITY"):
            b.place(x, roster, 10, 4)
        roster["b"]["side"] = "CW"
        with self.assertRaisesRegex(ValueError, "ENEMY"):
            b.place(x, roster, 10, 4)

    def test_neither_geometry_nor_flags_grant_access(self):
        for decision in ("OPEN_PAIR", "OUTSIDE", "CANDIDATE", "PROVISIONAL_ADJACENCY",
                         "OBSCURED", "PAIR_ONLY", "CLOSED_PAIR", "COAST"):
            with self.assertRaises(ValueError):
                b.preview(dict(row(), decision=decision), pairs(), pairs(), catalog())
        for k in ("placement", "movement", "merge", "create_cell"):
            with self.assertRaises(ValueError):
                b.preview(row() | {k:True}, pairs(), pairs(), catalog())

    def test_disagreement_or_wrong_direction(self):
        for pos, val in [(0,"D5302"), (2,"clear"), (3,"?"), (4,"up")]:
            obs = pairs()
            obs[1][pos] = val
            for second in (obs, pairs()):
                with self.assertRaises(ValueError):
                    b.preview(row(), obs, second, catalog())
        bad = deepcopy(project())
        bad["strict"] = True
        with self.assertRaises(ValueError):
            b.place(bad, {}, 9, 3)

    def test_map_correction_is_not_direction(self):
        d = dict(target="B1010/B1110", scope="UNDIRECTED_EDGE", guard="NO_DIRECTION",
                 local_applied=True, propagate=False, strict_approved=False,
                 value="ESCARPMENT")
        key = b.held_edge(d)
        self.assertEqual(key, b.held_edge(dict(d, target="B1110/B1010")))
        for change in (dict(guard=""), dict(strict_approved=True), dict(target="B1010/B1010"),
                       dict(target="B0101/B6034")):
            with self.assertRaises(ValueError):
                b.held_edge(d | change)
