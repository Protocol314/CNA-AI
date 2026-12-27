"""DO. Fabricated weapons, two impressions and a sealed correction preview."""
from copy import deepcopy
import unittest

from land import weapon_profiles as m
from land.kernel import digest


def weapon(model="M",role="TK",row="17 3 - 8 - 6 2/4 3 2R",*,nation="CW",
           flags=(),axis=None,note=None):
    return dict(model=model,nation=nation,role=role,flags=list(flags),cw=row.split(),
                ax=(axis or row).split(),note=note)


def packet(*rows):
    return dict(first=list(rows),second=deepcopy(list(rows)),
                readers=[digest("a"),digest("b")])


def load(*rows):
    v=packet(*rows)
    return m.catalog(v,expected=digest(v))


def item(w):
    return load(w)["index"][w["nation"]][w["model"]]


def effective(w,gt=1,os=1):
    return m.at(item(w),gt,os)


class Weapons(unittest.TestCase):
    def test_independent_consensus(self):
        v = packet(weapon())
        v["second"][0]["cw"][1]="6"
        with self.assertRaisesRegex(ValueError,"DO_MANIFEST"):
            m.catalog(v,expected=digest(v))

    def test_same_reader_is_not_corroboration(self):
        for kind in ("readers","same"):
            v=packet(weapon())
            if kind=="same":
                v["second"]=v["first"]
            else:
                v["readers"][1]=v["readers"][0]
            with self.assertRaises(ValueError):
                m.catalog(v,expected=digest(v))

    def test_immutable_commitment(self):
        v=packet(weapon())
        pin=digest(v)
        v["first"][0]["model"]=v["second"][0]["model"]="N"
        with self.assertRaises(ValueError):
            m.catalog(v,expected=pin)

    def test_duplicate_or_empty(self):
        for rows in ([],[weapon(),weapon()]):
            with self.assertRaises(ValueError):
                load(*rows)

    def test_shared_label_national_key(self):
        t=load(weapon(),weapon(nation="DE"))
        self.assertEqual(set(t["index"]),{"CW","DE"})
        self.assertEqual(t["strict"],"UNRESOLVED")

    def test_conditional_numbers_and_zero(self):
        r=effective(weapon("A","HA","18 2 - (5) (4) - (3)/0 0 -"))
        self.assertEqual(r["conditional"],["anti","vulnerability","attack"])
        self.assertEqual([r[k] for k in ("bar","fuel")],[None,0])
        self.assertEqual([r["ratings"][k] for k in ("barrage","attack","defense")],[None,3,0])

    def test_dependent_on_carrier(self):
        r=effective(weapon("A","LA","0+ 2 - 5 2 - 0/(3) 1 -",nation="IT"))
        self.assertEqual(r["cpa"],0)
        self.assertTrue(r["carrier"])
        with self.assertRaises(ValueError):
            item(weapon("A","TK","0+ 2 - 5 2 - 0/(3) 1 -",nation="IT"))

    def test_bar_left_and_right(self):
        for mark,n in (("2L",-2),("0",0),("1R",1)):
            r=effective(weapon(row="17 3 - 8 - 6 2/4 3 "+mark))
            self.assertEqual(r["bar"],n)

    def test_german_tank_before_and_after(self):
        w=weapon(nation="DE")
        self.assertEqual([effective(w,*p)["bar"] for p in
                          ((1,1),(30,3),(31,1),(31,2),(111,3))],[1,1,2,2,2])

    def test_sp_is_not_tank(self):
        w=weapon(role="AR",nation="DE",flags=("SP",))
        self.assertEqual(effective(w)["bar"],2)

    def test_later_anti(self):
        for nation in ("IT","DE"):
            w=weapon("G","AR","18 - 1 7** 3 - 1/2 1 -",nation=nation)
            for p,n in (((62,3),0),((63,1),7),((111,3),7)):
                self.assertEqual(effective(w,*p)["ratings"]["anti"],n)
                self.assertEqual(effective(w,*p)["ratings"]["barrage"],1)

    def test_bad_clock(self):
        r=item(weapon())
        for x,y in ((True,1),(1,False),(0,1),(112,3),(1,4)):
            with self.assertRaises(ValueError):
                m.at(r,x,y)

    def test_flags(self):
        for flags,nation in ((("US",),"IT"),(("MINE","US"),"CW"),
                             (("LIFT",),"CW"),(("US","US"),"CW"),(("SP",),"CW")):
            with self.assertRaises(ValueError):
                item(weapon(flags=flags,nation=nation))
        self.assertEqual(effective(weapon(flags=("US",)))["flags"],["US"])

    def test_syntax(self):
        for x in ("17 3 - 8 - 6 2/4 3","- 3 - 8 - 6 2/4 3 2R",
                  "17 3 - 8 - 6 2/4 3 4K","17 3 - 8** - 6 2/4 3 0",
                  "17 3 - 8 - 6 2/4 -2 2R","17 3 - 8 - 2/4 3 4/5 6"):
            with self.assertRaises(ValueError):
                item(weapon(row=x))

    def test_editions_without_support(self):
        w=weapon(axis="17 3 - 8 - 7 2/4 3 2R")
        self.assertEqual(item(w)["difference"],[5])
        self.assertIsNone(effective(w))

    def test_one_edition_corroborates_other(self):
        w=weapon(axis="17 3 - 8 - - 2/4 3 2R",note=["ARMOR","-","6"])
        r=item(w)
        self.assertEqual(r["issue"],"CORROBORATED")
        self.assertEqual(r["printed"]["ax"][5],"-")
        self.assertEqual(effective(w)["ratings"]["armor"],6)
        self.assertFalse(r["applied"])

    def test_wrong_precondition_or_unrelated_mismatch(self):
        for axis in ("17 3 - 8 - 7 2/4 3 2R","17 3 - 8 - - 2/4 2 2R"):
            with self.assertRaises(ValueError):
                item(weapon(axis=axis,note=["ARMOR","-","6"]))

    def test_row_preview(self):
        w=weapon(nation="DE",row="19 2 - 5 8 2/5 6 1/4 7",
                 note=["ROW","19 2 - 5 - 8 2/5 6 0".split()])
        r=item(w)
        self.assertIsNone(effective(w))
        self.assertEqual(r["preview"]["ratings"]["defense"],5)
        self.assertEqual(r["printed"]["cw"][5],"2/5")
        self.assertFalse(r["applied"])

    def test_missing_leading_field_and_displacement(self):
        w=weapon("C","AT","- - 8 3 - 1/2 1 - ?",nation="DE",note=["CPA","-","17"])
        r=item(w)
        self.assertEqual(r["literal"][0],"17")
        self.assertEqual(r["literal"][-1],"?")
        self.assertEqual(r["preview"]["cpa"],17)
        self.assertEqual(r["preview"]["ratings"]["anti"],8)
        self.assertIsNone(r["preview"]["bar"])
        self.assertIsNone(effective(w))

    def test_refuse_to_displace_a_real_field(self):
        with self.assertRaises(ValueError):
            item(weapon("C","AT","- - 8 3 - 1/2 1 - 0",nation="DE",note=["CPA","-","17"]))

    def test_unreadable_pair_is_not_zero(self):
        w=weapon("X","AT","19 - - 7 2 - ? 1 -")
        r=item(w)
        self.assertEqual(r["issue"],"UNREADABLE")
        self.assertIsNone(effective(w))

    def test_tampering(self):
        r=item(weapon())
        r["printed"]["cw"][3]="4"
        with self.assertRaises(ValueError):
            m.at(r,1,1)

    def test_intra_reader_edition_alias(self):
        v=packet(weapon())
        pin=digest(v)
        for k in ("first","second"):
            v[k][0]["cw"]=v[k][0]["ax"]
        with self.assertRaises(ValueError):
            m.catalog(v,expected=pin)

    def test_unknowns_are_local(self):
        for a,b in (("?","-"),("-","?")):
            w=weapon(row=f"17 3 - ? {a} 7 2/4 3 2R",axis=f"17 3 - ? {b} 7 2/4 3 2R")
            t=load(w,weapon("G"))
            self.assertEqual(t["index"]["CW"]["M"]["issue"],"UNREADABLE")
            self.assertEqual(t["index"]["CW"]["G"]["issue"],"AGREE")

    def test_missing_only_vulnerability(self):
        w=weapon(row="17 3 - 8 - 7 2/4 3 2R",axis="17 3 - 8 ? 7 2/4 3 2R")
        self.assertEqual(item(w)["issue"],"PARTIAL")
        self.assertEqual(effective(w)["unknown"],["vulnerability"])
        self.assertEqual(effective(w)["ratings"]["armor"],7)

    def test_malformed_original_before_preview(self):
        for j in range(4,9):
            vals="19 2 - 5 8 2/5 6 1/4 7".split()
            vals[j]="JUNK"
            with self.assertRaises(ValueError):
                item(weapon(nation="DE",row=" ".join(vals),note=["ROW","19 2 - 5 - 8 2/5 6 0".split()]))

    def test_unparsed_fraction(self):
        w=weapon("X","AT","19 - - 7 2 - 3½2 1 -")
        self.assertEqual(item(w)["issue"],"UNREADABLE")
        self.assertIsNone(effective(w))
