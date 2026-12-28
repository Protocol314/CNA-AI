import unittest

import inputs


def rowset(reader):
    rows = []
    for key, (source, page, _) in inputs.SPEC.items():
        if source == "maps":
            value = [key[1:], "CLOSED", "LAND"]
        elif key in ("CW1", "CW2"):
            value = [key, "1/60"]
        else:
            value = {"TRANSITION": ["2", "1", "3/80"], "E71": ["XX", "YY"],
                     "E74": ["ABSENT", "DOWN"], "E75": ["70.1", "70.2", "2"]}[key]
        rows.append(dict(id=key, source_id=source, pdf_page=page, sha256="0"*64, value=value))
    return {"reader": reader, "rows": rows}


class Readings(unittest.TestCase):
    def setUp(self):
        self.a, self.b = rowset("A"), rowset("B")
        self.pins = {source: "0"*64 for source, _, _ in inputs.SPEC.values()}

    def merge(self):
        return inputs.compare(self.a, self.b, self.pins)

    def test_order_does_not_matter(self):
        result = self.merge()
        self.b["rows"].reverse()
        self.assertEqual(result, self.merge())
        self.assertEqual(len(result[0]), 13)
        self.assertFalse(result[1])

    def test_disagreement_and_shared_unknown(self):
        self.b["rows"][0]["value"][1] = "OPEN"
        for batch in (self.a, self.b):
            batch["rows"][1]["value"][2] = "?"
        good, held = self.merge()
        self.assertEqual(len(good), 11)
        self.assertEqual(set(held.values()), {"DISAGREE", "UNREADABLE"})
        self.assertFalse(set(held) & good.keys())

    def test_missing_duplicate_or_same_reviewer(self):
        for which in ("missing", "duplicate", "reader", "unauthorized"):
            self.b = rowset("B")
            if which == "missing":
                self.b["rows"].pop()
            elif which == "duplicate":
                self.b["rows"][0] = self.b["rows"][1]
            elif which == "reader":
                self.b["reader"] = "A"
            else:
                self.b["approved"] = True
            with self.subTest(which=which), self.assertRaises(ValueError):
                self.merge()

    def test_mismatched_or_mistyped_location(self):
        for field, bad in (("sha256", "f"*64), ("source_id", "ia-original"),
                           ("pdf_page", True), ("pdf_page", 99), ("value", ["BAD"]),
                           ("value", ["?", "CLOSED", "X"]), ("value", [1, 2, 3]),
                           ("value", ["9"*401, "OPEN", "SEA"])):
            self.b = rowset("B")
            self.b["rows"][0][field] = bad
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.merge()

    def test_normalization_and_preconditions(self):
        self.assertEqual(inputs.oa_date("3/90"), (90, 3))
        for wrong in ["0/1", "9/1", "2/112", "4/3", "1/0", "1/01", "3/20/1", None]:
            with self.assertRaises(ValueError):
                inputs.oa_date(wrong)
        row = dict(source="a"*64, locator="x", before="XX", after="YY", count=2)
        self.assertEqual(inputs.check_candidate(row, "a"*64, "x", ["XX", "XX"]), "CANDIDATE")
        for values in (["XX"], ["XX", "YY"], ["YY", "YY"], ["XX", "XX", "XX"]):
            with self.assertRaises(ValueError):
                inputs.check_candidate(row, "a"*64, "x", values)
        with self.assertRaises(ValueError):
            inputs.check_candidate(row, "f"*64, "x", ["XX", "XX"])
        with self.assertRaises(ValueError):
            inputs.check_candidate(row, "a"*64, "other", ["XX", "XX"])
