import unittest
from land import muster as m


def bundle():
    def header(k, scope="TABLE"):
        return dict(id=k, side="CW", scope=scope)
    def individual(k, event, date, basis):
        return header(k, "ROW_REFERENCE") | dict(key=k, face_ids=["f"+k], oa_ids=["o"+k],
             entry=dict(id=k, side="CW", applied=False, at=date, start=event, face="f"+k,
                        oa="o"+k, review="INDEXED", basis=basis))
    def face(k, row):
        return dict(id="f"+k, subject=k, primary=True, status="AGREE", a=k, b=k,
                    position=[1, row, 1])
    def line(k):
        return dict(id="o"+k, table="g", key=k, side="CW", role="PRIMARY", subject=k,
                    at=[1,1], uncertain=False)
    def event(k, uid):
        return dict(id=k, side="CW", subject=uid, kind="initial", applied=False, at=[1,1],
                    row_exclusions=[], inherit_members=False)
    subjects = dict(g=header("g"), a=individual("a", "x", [1,1], "CORROBORATED"),
                    b=individual("b", None, [1,1], "OA_DEPLOYED"))
    return subjects, dict(fa=face("a",1), fb=face("b",2)), dict(oa=line("a"), ob=line("b")), [
        event("x","a"), event("y","g")]


class Muster(unittest.TestCase):
    def test_one_dated_misprint_does_not_release_original(self):
        s,f,o,e = bundle()
        f["fa"]["status"] = "POSSIBLE"
        v = m.scan(s,f,o,e)
        proof = dict(subject="a", face="fa", oa="oa", at=[1,1], observed_schedule=[1,1],
                     review="DOCUMENTED", basis="MISPRINT_FOOTNOTE", applied=False,
                     strict="UNRESOLVED", position=[1,1,1])
        result = m.footnote(v, f, proof, "original", "revised")
        self.assertFalse(result["approved"])
        self.assertEqual(result["subject"], "a")
        self.assertEqual(m.first(v, [1,1], supported_only=True), ["b"])
        for change in (dict(face="fb"), dict(subject="b"), dict(position=[2,1,1]),
                       dict(at=[1,2]), dict(applied=True), dict(basis="GUESS")):
            with self.assertRaises(ValueError):
                m.footnote(v, f, proof | change, "original", "revised")

    def test_invalid_reference_names_and_unknown_decisions(self):
        for key in ("a", None, ""):
            s,f,o,e = bundle()
            s["b"]["key"] = o["ob"]["key"] = key
            with self.assertRaises(ValueError):
                m.scan(s,f,o,e)
        for field in ("review", "basis"):
            s,f,o,e = bundle()
            s["b"]["entry"][field] = "invalid"
            with self.assertRaises(ValueError):
                m.scan(s,f,o,e)

    def test_aggregate_never_duplicates_direct_start(self):
        view = m.scan(*bundle())
        self.assertEqual(len(view), 2)
        self.assertEqual(view["a"]["direct"], "x")
        self.assertEqual(view["a"]["groups"], ["y"])
        self.assertFalse(view["a"]["activated"])
        self.assertEqual(m.first(view, [1,1]), ["a","b"])
        self.assertEqual(m.first(view, [2,1]), [])

    def test_row_scoped_exclusion_does_not_remove_direct(self):
        s,f,o,e = bundle()
        e[1]["row_exclusions"] = ["a"]
        data = m.scan(s,f,o,e)
        self.assertEqual(data["a"]["groups"], [])
        self.assertEqual(data["a"]["excluded"], ["y"])
        self.assertEqual(data["b"]["groups"], ["y"])
        self.assertEqual(m.first(data,[1,1]), ["a","b"])

    def test_position_ownership_date_and_source_order(self):
        for reason in ("coordinate", "alias_face", "side", "oa", "start", "drift", "duplicate"):
            s,f,o,e = bundle()
            if reason == "coordinate":
                f["fb"]["position"] = [1,1,1]
            elif reason == "alias_face":
                f["fb"]["primary"] = False
            elif reason == "side":
                o["oa"]["side"] = "AX"
            elif reason == "oa":
                s["a"]["entry"]["oa"] = "ob"
            elif reason == "start":
                s["b"]["entry"]["start"] = "x"
            elif reason == "drift":
                o["ob"]["at"] = [2,2]
            else:
                e.append(dict(e[0], id="z"))
            with self.subTest(reason=reason), self.assertRaises(ValueError):
                m.scan(s,f,o,e)

    def test_alias_alternate_and_unbound_line_are_not_people(self):
        s,f,o,e = bundle()
        f["alternate"] = dict(f["fb"], id="alternate", primary=False,
                              position=[2,1,1], status="SPECIAL_ALTERNATE", subject="g")
        o["copy"] = dict(o["ob"], id="copy", role="ALIAS", alias="b")
        s["b"]["oa_ids"].append("copy")
        o["empty"] = dict(o["ob"], id="empty", role="NO_SUBJECT", subject=None)
        self.assertEqual(len(m.scan(s,f,o,e)), 2)
        o["copy"]["alias"] = "a"
        with self.assertRaises(ValueError):
            m.scan(s,f,o,e)

    def test_held_and_missing_dates_are_not_activated(self):
        s,f,o,e = bundle()
        f["fa"]["status"] = "POSSIBLE"
        s["b"]["entry"].update(at=None, review="UNRESOLVED", basis="HQ_DATE_NOT_INFERRED")
        view = m.scan(s,f,o,e)
        self.assertIn("IDENTITY", view["a"]["hold"])
        self.assertIn("UNDATED", view["b"]["hold"])
        self.assertEqual(m.first(view, [1,1]), ["a"])
        self.assertEqual(m.first(view, [1,1], supported_only=True), [])
        self.assertEqual(view["b"]["groups"], [])

    def test_return_is_not_a_fresh_start(self):
        s,f,o,e = bundle()
        e.append(dict(e[0], id="back", kind="return", at=[8,1]))
        self.assertEqual(m.first(m.scan(s,f,o,e), [8,1]), [])
        with self.assertRaises(ValueError):
            m.first({}, [True, 3])
