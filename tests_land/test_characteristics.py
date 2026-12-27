"""DN. Artificial national tables, with role-dependent marks and quotas."""
from copy import deepcopy
import unittest

from land import characteristics as m, arrival_strength as dm
from land.kernel import digest
from tests_land.test_arrival_strength import row,source


def entry(code="a",cpa="13",maximum="9",*,rating="- - - - - 2/5",slots="-",role="INB"):
    return [role,code,cpa,*rating.split(),maximum,slots]


def table(*rows,nation="IT"):
    data={nation:list(rows)}
    return dict(readers=[digest("first"),digest("second")],first=data,second=deepcopy(data))


def check(v):
    return m.catalog(v,expected=digest(v))


def read(r,nation="IT"):
    return check(table(r,nation=nation))["index"][nation][r[1].rstrip("*")]


def align(v,r,*rows,nation="IT",other=None):
    side = "CW" if nation=="CW" else "AX"
    for u in v["units"].values():
        u["side"]=side
    t = check(table(r,*rows,nation=nation))
    reviewed = dm.review(v,expected=digest(v))
    d = dict(catalog=t,source=v,report=reviewed,nations={k:nation for k in reviewed["units"]},
             alternatives=other or {})
    return m.assess(d,expected=digest(d))


class Characteristics(unittest.TestCase):
    def test_two_editions_same_rate_not_same_footnote(self):
        a = read(entry(cpa="22†",role="HQ",maximum="1",slots="TK1"),"DE")
        b = read(entry(cpa="22**",role="HQ",maximum="1",slots="TK1"),"DE")
        self.assertEqual(m.pace(a,b,[13])["outcomes"],[13,22])
        self.assertIsNone(m.pace(a,b,[13])["common"])
        self.assertEqual(m.pace(a,b,[22])["common"],22)
        self.assertEqual(m.pace(b,b,[13])["common"],22)
        self.assertEqual(m.pace(a,a,[13])["outcomes"],[13,22])

    def test_edition_cannot_change_unrelated_fields(self):
        a = read(entry(cpa="19"))
        self.assertEqual(m.pace(a,a,[20,12])["common"],12)
        for b in (read(entry(cpa="18")),read(entry(code="z",cpa="19")),a|dict(fixed=True)):
            with self.assertRaises(ValueError):
                m.pace(a,b,[12])
        for weights in ([True],[-1],None):
            with self.assertRaises(ValueError):
                m.pace(a,a,weights)

    def test_null_zero_and_reserve(self):
        r = read(entry(rating="- 0 (4) 3 - 0/(2)"))
        self.assertEqual(r["ratings"],dict(air=None,barrage=0,anti=4,vulnerability=3,
                                           armor=None,attack=0,defense=2))
        self.assertEqual(r["conditional"],["anti","defense"])

    def test_fixed_cpa_does_not_imply_motors(self):
        r = read(entry(cpa="7*"))
        self.assertTrue(r["fixed"])
        self.assertFalse(r["motor"])
        self.assertEqual(r["cpa"],7)

    def test_different_sides_different_marks(self):
        for kind,ok,wrong in (("IT","9*","9**"),("DE","9**","9*"),("CW","9*","9†")):
            self.assertTrue(read(entry(cpa=ok),kind)["fixed"])
            with self.assertRaises(ValueError):
                read(entry(cpa=wrong),kind)

    def test_historical_transport_and_conditional_protection(self):
        r = read(entry(cpa="13+‡",rating="- - 1 - 4 2/3"),"DE")
        self.assertTrue(r["halftrack"])
        self.assertTrue(r["motor"])
        self.assertFalse(r["fixed"])

    def test_hq_capacity_parentheses(self):
        r = read(entry(cpa="18†",maximum="(2)",slots="TK2",role="HQ"),"DE")
        self.assertEqual(r["maximum"],2)
        self.assertTrue(r["reserve_weapons"])
        self.assertFalse(r["fixed"])
        self.assertTrue(r["ambiguous"])

    def test_hq_amendment_marker_and_no_toe(self):
        r = read(entry(code="y*",maximum="-",rating="- - - - - -",role="HQ"),"DE")
        self.assertTrue(r["augmentation"])
        self.assertIsNone(r["maximum"])
        with self.assertRaises(ValueError):
            read(entry(code="y*",role="HQ"),"IT")

    def test_marker_does_not_become_a_value(self):
        r = read(entry(rating="- - - - - *"),"DE")
        self.assertIsNone(r["ratings"]["attack"])
        self.assertIsNone(r["ratings"]["defense"])
        self.assertTrue(r["ambiguous"])

    def test_unrecognized_inputs(self):
        for raw in (entry(cpa=True),entry(cpa="10++"),entry(code="A"),entry(role="?"),
                    entry(maximum="0"),entry(rating="- - 2 - # 1/1"),entry(maximum="01"),
                    entry(rating="- - - 2 1 /1"),entry(rating="- 1.5 - - - 1/2")):
            with self.assertRaises(ValueError):
                read(raw)

    def test_fixed_guns_have_separate_aa_quota(self):
        r = read(entry(cpa="0",maximum="4AA",slots="FX0+AA4",role="ARC"))
        self.assertIsNone(r["maximum"])
        self.assertEqual(r["cpa"],0)
        self.assertTrue(r["emplaced"])
        self.assertEqual(r["slots"],{"AA":4})

    def test_slots_without_strength_creation(self):
        r = read(entry(maximum="4+2",slots="AR4+EX2",role="ARB"))
        self.assertEqual(r["maximum"],6)
        self.assertEqual(r["slots"],{"AR":4,"EX":2})
        self.assertFalse(r["emplaced"])
        self.assertFalse(r["foreign_cap"])

    def test_additional_special_weapon(self):
        r = read(entry(slots="PA1"),"DE")
        self.assertEqual(r["slots"],{"PA":1})
        self.assertEqual(r["maximum"],9)

    def test_lot_limits_must_reconcile(self):
        for r in (entry(slots="AR2+AR7"),entry(slots="XX9"),entry(slots="AR4+EX4"),
                  entry(maximum="2+3"),entry(maximum="4AA",slots="AA4"),
                  entry(maximum="4AA",slots="FX0+AA3"),entry(slots="PA0"),
                  entry(maximum="2†",slots="AT2")):
            with self.assertRaises(ValueError):
                read(r)

    def test_sources_are_scoped_to_nation(self):
        v = table(entry())
        for k in ("first","second"):
            v[k]["CW"]=[entry(maximum="2")]
        index = check(v)["index"]
        self.assertEqual(index["IT"]["a"]["maximum"],9)
        self.assertEqual(index["CW"]["a"]["maximum"],2)

    def test_no_incomplete_consensus(self):
        for mutate in (lambda v:v["second"]["IT"].clear(),lambda v:v["second"]["IT"][0].pop(),
                       lambda v:v["first"]["IT"][0].__setitem__(4,"2"),
                       lambda v:v["readers"].__setitem__(1,v["readers"][0])):
            v = table(entry())
            mutate(v)
            with self.assertRaises(ValueError):
                check(v)
        with self.assertRaises(ValueError):
            check(table(entry(),entry()))

    def test_readers_must_not_share_rows(self):
        for same in (True,False):
            v = table(entry())
            if same:
                v["second"] = v["first"].copy()
            else:
                v["second"]["IT"][0] = v["first"]["IT"][0]
            with self.assertRaises(ValueError):
                check(v)

    def test_manifest_and_no_alias(self):
        v = table(entry())
        report = check(v)
        v["first"]["IT"][0].clear()
        self.assertEqual(report["index"]["IT"]["a"]["maximum"],9)
        with self.assertRaises(ValueError):
            m.catalog(v,expected=report["proof"])

    def test_normal_explicit_and_excess(self):
        v = source(row(),row("11xMG"),row("U3"))
        r = align(v,entry())
        self.assertEqual([r["units"][str(i)]["toe"] for i in range(1,4)],[9,11,3])
        self.assertEqual(r["units"]["2"]["comparison"]["excess"],2)
        self.assertEqual(r["units"]["3"]["comparison"]["room"],6)
        self.assertFalse(r["activated"])
        self.assertEqual(r["strict"],"UNRESOLVED")

    def test_zero_allocation_is_not_a_replacement(self):
        u = align(source(row()),entry(maximum="-",rating="- - - - - -",role="HQ"))["units"]["1"]
        self.assertIsNone(u["toe"])
        self.assertIsNone(u["comparison"])
        self.assertIn("NO_CEILING",u["issues"])

    def test_pending_weapon_slots_are_not_certified_by_total(self):
        u = align(source(row("6xB")),entry(maximum="4+2",role="ARB",
                  slots="AR4+EX2"))["units"]["1"]
        self.assertEqual(u["comparison"]["toe"],6)
        self.assertEqual(u["slot_audit"],"PENDING")

    def test_conditional_ceiling_does_not_clip_the_printed_arrival(self):
        t = entry(role="TKB",maximum="6†",slots="TK6")
        u = align(source(row("7xM")),t,nation="CW")["units"]["1"]
        self.assertEqual(u["toe"],7)
        self.assertIsNone(u["comparison"])
        self.assertIn("COMPOSITION",u["issues"])

    def test_explicit_but_static_emplacement(self):
        t = entry(cpa="0",maximum="4AA",slots="FX0+AA4",role="ARC")
        u = align(source(row("5xMG+4xLA")),t)["units"]["1"]
        self.assertEqual(u["toe"],9)
        self.assertIn("EMPLACED",u["issues"])
        self.assertIsNone(u["comparison"])

    def test_no_numeric_code_normalization(self):
        r = align(source(row("2xA",code="99"),row("N",code="yy")),
                  entry("99",maximum="6"),other={"IT":{"yy":"99"}})
        a,b = r["units"].values()
        self.assertIn("CODE",a["issues"])
        self.assertEqual(a["candidate"],"99")
        self.assertEqual(b["candidate"],"99")
        self.assertIsNone(b["toe"])
        self.assertIn("ALTERNATIVE",b["issues"])

    def test_conflicts_and_labels_are_local(self):
        v = source(row("U9"),row(),row(code="z"))
        v["by_face"]["f2"]["reading"]["code"]="b"
        a,b,c = align(v,entry())["units"].values()
        self.assertIn("LABEL",a["issues"])
        self.assertEqual(a["toe"],9)
        self.assertIn("CONFLICT",b["issues"])
        self.assertIn("NO_CODE",c["issues"])

    def test_no_overriding_an_exact_match(self):
        with self.assertRaises(ValueError):
            align(source(row()),entry(),entry("b"),other={"IT":{"a":"b"}})

    def test_cannot_replace_an_unknown_or_reroute_to_another_nation(self):
        v = source(row())
        d = dict(catalog=check(table(entry())),source=v,report=dm.review(v,expected=digest(v)),
                 nations={"1":"IT"},alternatives={})
        for change in (dict(nations={"1":"CW"}),dict(nations={}),dict(alternatives={"IT":{"z":"y"}})):
            with self.assertRaises(ValueError):
                m.assess(d|change,expected=digest(d|change))
        d["report"]["units"]["1"]["code"]="y"
        with self.assertRaises(ValueError):
            m.assess(d,expected=digest(d))

    def test_reread_every_source_even_when_code_is_missing(self):
        v = source(row("2xA",code="z"),row())
        v["units"]["1"]["aliases"]=["ref"]
        d = dict(catalog=check(table(entry())),source=v,report=dm.review(v,expected=digest(v)),
                 nations={"1":"IT","2":"IT"},alternatives={})
        for mutate in (lambda r:r["by_row"].pop("ref"),lambda r:r["by_face"].update(x="2"),
                       lambda r:r["disputed"].update(x=[]),lambda r:r.update(activated=None),
                       lambda r:r["units"].pop("2"),lambda r:r["units"]["1"].update(toe=98)):
            changed = deepcopy(d)
            mutate(changed["report"])
            item = changed["report"]["units"]["1"]
            item.pop("receipt")
            item["receipt"]=digest(item)
            changed["nations"] = dict.fromkeys(changed["report"]["units"],"IT")
            with self.assertRaises(ValueError):
                m.assess(changed,expected=digest(changed))
