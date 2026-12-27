"""DM. Synthetic readings indexed by primary row and by counter."""
from copy import deepcopy
import unittest

from land import arrival_strength as m
from land.kernel import digest


def row(strength="N",code="a",basic=2,entry=None):
    return dict(code=code,basic=basic,entry=entry,strength=strength)


def entry(n):
    return dict(side="AX",oa="o"+str(n),physical="f"+str(n),locator=["sample",5,1,n],
                aliases=[],mode="SINGLE",proof=digest(n),at=[1,1],review=False,prior=[])


def source(*rows):
    v = dict(proof=digest("fixture"),readers=[digest("left"),digest("right")],
             units={},by_row={},by_face={})
    for n,r in enumerate(rows,1):
        k = str(n)
        u = entry(n)
        v["units"][k]=u
        for slot,idx in (("by_row","oa"),("by_face","physical")):
            v[slot][u[idx]]=dict(locator=u["locator"].copy(),reading=deepcopy(r))
    return v


def read(v):
    return m.review(v,expected=digest(v))


def unit(v):
    return read(v)["units"]["1"]


class Arrival(unittest.TestCase):
    def test_characteristics_required_for_normal(self):
        u = unit(source(row()))
        self.assertIsNone(u["toe"])
        self.assertEqual(u["kind"],"NORMAL")
        self.assertEqual(u["morale"],[2,2])
        self.assertEqual(u["lots"],[])

    def test_explicit_morale_can_be_zero_or_negative(self):
        for x in (0,-3,2):
            u = unit(source(row("U3",entry=x)))
            self.assertEqual(u["morale"],[2,x])
            self.assertEqual([u["toe"],u["kind"]],[3,"UNDER"])

    def test_oversize_not_clamped_and_room_is_not_negative(self):
        u = unit(source(row("O8")))
        self.assertEqual(m.compare(u,5),dict(toe=8,room=0,excess=3))
        self.assertEqual(u["kind"],"OVER")

    def test_normal_minimum_and_understrength(self):
        u = unit(source(row("N")))
        for n in range(1,13):
            self.assertEqual(m.compare(u,n),dict(toe=n,room=0,excess=0))
        self.assertEqual(m.compare(unit(source(row("U3"))),6),dict(toe=3,room=3,excess=0))

    def test_label_contradicting_table(self):
        for amount,limit in (("U3",3),("U3",2),("O3",3),("O3",4),("N",False)):
            with self.assertRaises(ValueError):
                m.compare(unit(source(row(amount))),limit)

    def test_mixed_guns_keep_count_and_restricted_part(self):
        u = unit(source(row("5(3)xA+7xB+1xC")))
        self.assertEqual(u["lots"],[["A",5,3],["B",7,None],["C",1,None]])
        self.assertEqual(u["toe"],13)
        self.assertEqual(m.compare(u,9),dict(toe=13,room=0,excess=4))

    def test_fractional_caliber_is_a_label(self):
        u = unit(source(row("7x1.5M+4x8/9")))
        self.assertEqual(u["lots"],[["1.5M",7,None],["8/9",4,None]])

    def test_zero_duplicate_and_impossible_lots(self):
        for x in ("","U0","00xF","O01","U02","1xA+1xA","3(4)xB","2(0)xX",
                  "5x..","1xA+","2xA/B/","2xA+N","-1xA","3xA x","2x0xA"):
            with self.subTest(value=x),self.assertRaises(ValueError):
                read(source(row(x)))

    def test_wrong_types(self):
        for r in (row(True),row(3),row(code=0),row(basic=True),row(entry=False),row()|dict(toe=1)):
            with self.assertRaises(ValueError):
                read(source(r))

    def test_blank_is_not_zero(self):
        u = unit(source(row("-",code="-")))
        self.assertEqual(u["issues"],["BLANK"])
        self.assertIsNone(u["toe"])
        with self.assertRaises(ValueError):
            m.compare(u,5)

    def test_case_variant_needs_a_decision(self):
        u = unit(source(row(code="H")))
        self.assertEqual(u["code"],"H")
        self.assertEqual(u["issues"],["CODE"])
        with self.assertRaises(ValueError):
            m.compare(u,6)

    def test_numeric_id_is_not_a_letter(self):
        u = unit(source(row("4xA",code="77")))
        self.assertEqual([u["code"],u["toe"],u["issues"]],["77",4,["CODE"]])
        with self.assertRaises(ValueError):
            m.compare(u,6)

    def test_no_comparison_from_fragment_or_altered_quantity(self):
        with self.assertRaises(ValueError):
            m.compare({"kind":"NORMAL","issues":[]},5)
        for change in (dict(toe=1),dict(kind="NORMAL"),dict(lots=[]),dict(code="y")):
            u = unit(source(row("2xA+3xB")))
            u.update(change)
            with self.assertRaises(ValueError):
                m.compare(u,10)

    def test_cannot_reuse_a_single_reading(self):
        v = source(row())
        v["by_face"]["f1"]=v["by_row"]["o1"]
        with self.assertRaises(ValueError):
            read(v)
        v = source(row())
        v["readers"][1]=v["readers"][0]
        with self.assertRaises(ValueError):
            read(v)

    def test_explicit_morale_equal_to_basic_remains_visible(self):
        u = unit(source(row(entry=2)))
        a = unit(source(row()))
        self.assertEqual(u["morale"],a["morale"])
        self.assertEqual(u["printing"]["entry"],2)
        self.assertIsNone(a["printing"]["entry"])

    def test_conflict_is_local(self):
        v = source(row("U3"),row("3xB"))
        v["by_face"]["f1"]["reading"]["strength"]="U4"
        r = read(v)
        self.assertEqual(r["units"]["1"]["issues"],["CONFLICT"])
        self.assertIsNone(r["units"]["1"]["toe"])
        self.assertEqual(r["units"]["2"]["toe"],3)
        self.assertEqual(r["disputed"],{"1":["strength"]})
        with self.assertRaises(ValueError):
            m.compare(r["units"]["1"],7)

    def test_both_readings_must_be_valid_even_if_in_conflict(self):
        v = source(row())
        v["by_face"]["f1"]["reading"]["entry"] = False
        with self.assertRaises(ValueError):
            read(v)

    def test_both_inputs_and_subjects_are_complete(self):
        for section in ("units","by_row","by_face"):
            for missing in (True,False):
                v = source(row(),row())
                if missing:
                    v[section].pop(next(iter(v[section])))
                else:
                    v[section]["a"] = deepcopy(next(iter(v[section].values())))
                with self.assertRaises(ValueError):
                    read(v)

    def test_join_must_be_bijective(self):
        for key in ("locator","physical","oa"):
            v = source(row(),row())
            v["units"]["1"][key] = v["units"]["2"][key]
            with self.assertRaises(ValueError):
                read(v)

    def test_row_swap_cannot_be_an_apparent_confirmation(self):
        v = source(row(),row())
        x = v["by_face"]
        x["f2"],x["f1"] = x["f1"],x["f2"]
        with self.assertRaises(ValueError):
            read(v)

    def test_additional_reference_does_not_make_a_second_counter(self):
        v = source(row("2xABC"),row())
        v["units"]["1"]["aliases"]=["ref"]
        r = read(v)
        self.assertEqual(r["by_row"],{"o1":"1","ref":"1","o2":"2"})
        self.assertEqual(r["by_face"],{"f1":"1","f2":"2"})
        self.assertEqual(len(r["units"]),2)
        for alias in ("ref","o1","o2"):
            v["units"]["2"]["aliases"]=[alias]
            with self.assertRaises(ValueError):
                read(v)

    def test_no_guessed_split(self):
        v = source(row("11xMG"))
        v["units"]["1"]["mode"]="SPLIT"
        u = unit(v)
        self.assertEqual([u["issues"],u["toe"]],[["SPLIT"],11])
        self.assertFalse(u["activated"])

    def test_opening_date_and_review_hold(self):
        v = source(row("U5"))
        v["units"]["1"].update(review=True,at=[2,2],prior=["CONTESTED"])
        u = unit(v)
        self.assertEqual(u["issues"],["DATE","REVIEW"])
        self.assertEqual(u["source"]["prior"],["CONTESTED"])
        self.assertEqual(u["toe"],5)
        self.assertFalse(u["activated"])

    def test_external_seal_and_no_alias(self):
        v = source(row())
        before = deepcopy(v)
        r = read(v)
        self.assertFalse(r["activated"])
        self.assertEqual(r["strict"],"UNRESOLVED")
        r["units"]["1"]["source"]["prior"].append("a")
        self.assertEqual(before,v)
        v["proof"] = digest("another")
        with self.assertRaises(ValueError):
            m.review(v,expected=digest(before))

    def test_no_release_or_wrong_clock(self):
        for change in (dict(review=1),dict(mode="AUTO"),dict(approved=True),dict(prior=["a","a"]),
                       dict(side="B"),dict(proof=""),dict(at=[1,True]),dict(at=[111,4])):
            v = source(row())
            v["units"]["1"].update(change)
            with self.assertRaises(ValueError):
                read(v)
