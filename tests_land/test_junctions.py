import unittest
from copy import deepcopy

from land import junctions as j
from tests_land.test_borders import row, unit
from tests_land.test_terrain import catalog


def source(n=53, kind=None):
    v = row()
    key = f"CD{n:02}"
    return dict(v, id=key, slots=[s[0]+key[2:]+s[3:] for s in v["slots"]],
                decision=kind or ("ALIAS" if n % 2 else "PROVISIONAL_ADJACENCY"))


def table():
    return dict(catalog(), route_stack=2, company_max=3, terrain=dict(
        catalog()["terrain"], rough=[4, 7, 8, 4], desert=[5, 6, 3, 6]))


def inspect(a="CRRE00", b=None, n=53, kind=None):
    return j.inspect(source(n, kind), a, a if b is None else b)


class Junctions(unittest.TestCase):
    def test_omitted_half_cannot_be_stopped_on_or_billed(self):
        x = inspect("C-R-0-", n=52)
        self.assertEqual(x.stops, ("C5233", "D5201"))
        self.assertEqual(j.cross(x, table(), "CW", True, "C5233"), (7, 8))
        self.assertEqual(j.cross(x, table(), "CW", True, "D5201"), (5, 7))
        with self.assertRaises(ValueError):
            j.stop(x, table(), {"u": unit("C5234", 1)})

    def test_open_rim_has_one_capacity(self):
        x = inspect(kind="OPEN_PAIR")
        self.assertEqual(x.stops, ("C5333", "C5334", "D5302"))
        self.assertEqual(j.cross(x, table(), "AX", True, "C5333"), (13, 11))
        self.assertEqual(j.cross(x, table(), "AX", True, "D5302"), (12, 15))
        u = {"a": unit("C5334", 3), "b": unit("D5301", 1)}
        copy = deepcopy(u)
        self.assertEqual(j.stop(x, table(), u)["C5334"]["stack"], 4)
        self.assertEqual(u, copy)
        u["b"]["stack"] = 2
        with self.assertRaisesRegex(ValueError, "CAPACITY"):
            j.stop(x, table(), u)

    def test_combined_enemy_and_parent_checks(self):
        x = inspect()
        u = {"a": unit("C5334", 3), "b": dict(unit("D5301", 3), side="CW")}
        with self.assertRaisesRegex(ValueError, "ENEMY"):
            j.stop(x, table(), u)
        u["b"].update(side="AX", parent="a")
        self.assertEqual(j.stop(x, table(), u)["C5334"]["stack"], 3)
        u["b"]["at"] = "D5302"
        with self.assertRaises(ValueError):
            j.stop(x, table(), u)

    def test_special_does_not_erase_confirmed_stop(self):
        x = inspect("CRRE01")
        self.assertEqual(x.reason, "FEATURE")
        self.assertIn("C5334", j.stop(x, table(), {"u": unit("D5301", 2)}))
        for key in ("C5333", "D5302"):
            with self.assertRaisesRegex(ValueError, "FEATURE"):
                j.cross(x, table(), "AX", True, key)

    def test_no_unverified_passage_for_asymmetric_or_uncertain_data(self):
        for a, b in (("CRRE00","CRRE10"), ("CRRE00","CRRE?0"),
                     ("CRRE00","CRRC00"), ("C?RE00","C?RE00"),
                     ("CRCE00","CRCE00"), ("CXXE00","CXXE00")):
            with self.subTest(a=a, b=b), self.assertRaises(ValueError):
                j.cross(inspect(a,b), table(), "AX", False, "C5333")

    def test_coast_or_obscured_is_no_deployment(self):
        for tag in ("OUTSIDE", "COAST", "OPEN_SCAN", "OUTLINE_ONLY", "OBSCURED", "KEEP_SEPARATE"):
            x = inspect(kind=tag)
            self.assertFalse(x.stops)
            with self.assertRaises(ValueError):
                j.stop(x, table(), {"a": unit("C5333", 1)})

    def test_closure_and_number_evidence_are_required(self):
        v = source(kind="PAIR_ONLY")
        with self.assertRaises(ValueError):
            j.inspect(v, "CRRE00", "CRRE00")
        v["history"] = [dict(printed_pair=True, reader=["YCL", "YCL", "Y?L"],
                             id=v["id"], review="PAIR_ONLY", adjacent_labels="YY")]
        self.assertTrue(j.inspect(v, "CRRE00", "CRRE00").stops)
        v["history"][0]["reader"][1] = "Y?L"
        with self.assertRaises(ValueError):
            j.inspect(v, "CRRE00", "CRRE00")

    def test_never_accept_promotion_or_relabel(self):
        for diff in (dict(id="AC53"), dict(id="CD61"), dict(id="CD00"),
                     dict(strict=True), dict(movement=0), dict(placement=True), dict(merge=True),
                     dict(hold=""), dict(create_cell=True), dict(decision="PASS"),
                     dict(slots=source(55)["slots"])):
            with self.assertRaises(ValueError):
                j.inspect(source() | diff, "CRRE00", "CRRE00")

    def test_damaged_fingerprints_fail(self):
        for value in ("CRRE000", "CRrE00", "C-R-0-", "CRRE0-", None, True, "CRR!00"):
            with self.assertRaises(ValueError):
                inspect(value)
        for value in ("C-R-00", "CRRE00", "C-C-X1"):
            with self.assertRaises(ValueError):
                inspect(value, n=52)
        with self.assertRaises(ValueError):
            inspect("C-R-0-", n=52, kind="ALIAS")

    def test_no_discount_or_wrong_start(self):
        for s in ("C5334", "D5301", "C5233"):
            with self.assertRaises(ValueError):
                j.cross(inspect(), table(), "CW", True, s)
        with self.assertRaises(ValueError):
            j.stop(inspect(), table(), {"u": dict(unit("C5333", 1), on_route=True)})

    def test_salt_and_vehicle_legality_remain_directed(self):
        x = inspect("CSSE00")
        with self.assertRaisesRegex(ValueError, "ILLEGAL_SALT"):
            j.cross(x, table(), "AX", True, "C5333")
        self.assertEqual(j.cross(x, table(), "AX", False, "C5333"), (8, 0))

    def test_recheck_when_reused(self):
        import dataclasses
        with self.assertRaises(ValueError):
            j.cross(dataclasses.replace(inspect(), source="PAIR_ONLY"),
                    table(), "AX", False, "C5333")
        v = dataclasses.replace(inspect(), stops=("C5333","D5302"))
        with self.assertRaises(ValueError):
            j.cross(v, table(), "CW", True, "C5333")
        with self.assertRaises(ValueError):
            j.stop(v, table(), {"u": unit("D5302", 1)})


    def test_masked_approach_keeps_only_the_verified_stops(self):
        for typ in ("PAIR_ONLY","CLOSED_PAIR"):
            v = source(kind=typ)
            v["history"] = [dict(printed_pair=True, reader=["?CL","YCL","Y?L"], decision=typ,
                                 id=v["id"], review="PRINT_PAIR" if typ == "CLOSED_PAIR" else typ,
                                 adjacent_labels="?Y", cells=[
                    dict(slot=k, closure="C", surface="L", number="BOTH" if i else "MASKED")
                    for i,k in enumerate(v["slots"])])]
            x = j.inspect(v, "CRRE00", "CRRE00")
            self.assertEqual(x.stops, ("C5334", "D5302"))
            with self.assertRaises(ValueError):
                j.stop(x, table(), {"u":unit("C5333", 1)})
            with self.assertRaises(ValueError):
                j.cross(x, table(), "CW", False, "D5302")
            with self.assertRaisesRegex(ValueError, "CAPACITY"):
                j.stop(x, table(), {"u":unit("C5334", 3), "v":unit("D5301", 3)})

    def test_unbacked_closed_pair_or_hidden_middle_fails(self):
        v = source(kind="CLOSED_PAIR")
        with self.assertRaises(ValueError):
            j.inspect(v, "CRRE00", "CRRE00")
        v["history"] = [dict(id=v["id"], decision="CLOSED_PAIR", review="PRINT_PAIR", cells=[
            dict(slot=k, closure="C", surface="L", number="MASKED" if i else "BOTH")
            for i,k in enumerate(v["slots"])])]
        with self.assertRaises(ValueError):
            j.inspect(v, "CRRE00", "CRRE00")


    def test_changing_both_readings_after_review(self):
        from dataclasses import replace
        x = replace(inspect("CRRE01"), first="CRRE00", second="CRRE00", reason="")
        with self.assertRaises(ValueError):
            j.cross(x, table(), "CW", True, "C5333")

    def test_printed_pair_needs_both_readings_on_both_labels(self):
        v = source(kind="CLOSED_PAIR")
        for damaged in (1,2):
            v["history"] = [dict(id=v["id"], decision="CLOSED_PAIR", review="PRINT_PAIR",
                cells=[dict(slot=k, closure="C", surface="L",
                            number="CORROBORATED" if i == damaged else "BOTH")
                       for i,k in enumerate(v["slots"])])]
            with self.assertRaises(ValueError):
                j.inspect(v, "CRRE00", "CRRE00")
