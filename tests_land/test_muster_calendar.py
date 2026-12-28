"""EF. Closed partition of campaign pieces, with non-arrivals and alternate names."""
from copy import deepcopy
import unittest

from land import muster_calendar as m
from land.kernel import digest


def record(k,n=2,side="CW"):
    return dict(side=side,faces=["face/"+k],stamp=[n,1] if n else None)


def batch(kind,actor,units,n=2,side="CW"):
    return dict(kind=kind,actor=actor,members=list(units),at=[n,1],side=side)


def data():
    rows={k:record(k) for k in "bcdefghjklmnop"}
    rows["p"]["faces"].append("second")
    rows["a"]=record("a",1)
    rows["i"]=record("i",1,"AX")
    rows["n"]["stamp"]=None
    orders=dict(begin=batch("START",None,"a",1),first=batch("NAMED","b","bcd"),
                division=batch("PARENT","root","ef"),quantity=batch("SET",None,"gh"),
                one=batch("LOCAL","j","j"),special=batch("NAMED","p","p"))
    return dict(proof=digest("fixture"),rows=rows,tables={"root":"CW"},orders=orders,
                held=dict(k="LATER",l="IDENTITY"),
                change={"m":"a","n":"b"},refit=["o"],outside=["i"],
                secondary={"old":["division","e",[2,1]]})


def resolve(v,policy="AGREE"):
    return m.resolve(v,expected=digest(v),policy=policy)


class Census(unittest.TestCase):
    def test_population(self):
        r=resolve(data())
        self.assertEqual(len(r["faces"]),17)
        self.assertEqual(len(r["units"]),12)
        self.assertEqual(r["units"]["p"]["faces"],["face/p","second"])
        self.assertEqual(r["pending"],["j","k","l"])
        self.assertEqual(r["successors"],{"a":"m","b":"n"})
        self.assertEqual(r["units"]["e"]["reference"],"old")
        self.assertEqual(r["units"]["e"]["event"],"division")
        self.assertFalse(r["activated"])
        self.assertEqual(r["strict"],"UNRESOLVED")
        self.assertEqual(r.pop("seal"),digest(r))

    def test_each_day_once(self):
        r=resolve(data())
        self.assertEqual(len(r["daily"]),333)
        self.assertEqual(r["daily"][0],["a"])
        self.assertEqual(r["daily"][3],list("bcdefghp"))
        self.assertEqual(sum(map(len,r["daily"])),9)
        self.assertEqual(r["units"]["a"]["basis"],"START")
        self.assertEqual(r["units"]["b"]["basis"],"NAMED")
        self.assertEqual(r["units"]["c"]["basis"],"MEMBER")

    def test_local_hypothesis(self):
        a=resolve(data())
        b=resolve(data(),"LOCAL")
        self.assertIsNone(a["units"]["j"]["at"])
        self.assertEqual(b["units"]["j"]["at"],[2,1])
        self.assertEqual(b["pending"],["k","l"])
        self.assertEqual(b["daily"][3],list("bcdefghjp"))
        self.assertNotEqual(a["seal"],b["seal"])

    def test_last_entry(self):
        v=data()
        for obj,key in ((v["orders"]["special"],"at"),(v["rows"]["p"],"stamp")):
            obj[key]=[111,3]
        self.assertEqual(resolve(v)["daily"][-1],["p"])

    def test_missing(self):
        for key in ("one","special","first","quantity"):
            v=data()
            del v["orders"][key]
            with self.assertRaises(ValueError):
                resolve(v)

    def test_physical_collision(self):
        for faces in (["face/f"],["face/m"],["second"],["q","q"],[],["x","y","z"]):
            v=data()
            v["rows"]["e"]["faces"]=faces
            with self.assertRaises(ValueError):
                resolve(v)

    def test_member_twice(self):
        for key in "abhikmopz":
            v=data()
            v["orders"]["quantity"]["members"].append(key)
            with self.subTest(key=key),self.assertRaises(ValueError):
                resolve(v)

    def test_two_orders(self):
        v=data()
        v["orders"]["copy"]=batch("NAMED","d","d")
        with self.assertRaises(ValueError):
            resolve(v)

    def test_first_date_and_side(self):
        for fields in (dict(side="AX"),dict(stamp=[3,1]),dict(stamp=None),
                       dict(stamp=[2,True]),dict(side="BOTH")):
            v=data()
            v["rows"]["c"].update(fields)
            with self.assertRaises(ValueError):
                resolve(v)

    def test_begin_always_open(self):
        v=data()
        v["orders"]["begin"]["at"]=[2,1]
        v["rows"]["a"]["stamp"]=[2,1]
        with self.assertRaises(ValueError):
            resolve(v)
        v=data()
        v["orders"]["begin"].update(actor="a",kind="NAMED")
        with self.assertRaises(ValueError):
            resolve(v)

    def test_parent_set_and_owner(self):
        for key,fields in (("division",dict(actor="h")),("quantity",dict(actor="group")),
                           ("first",dict(actor="e")),("first",dict(kind="LOCAL")),
                           ("begin",dict(actor="a")),("one",dict(kind="SET",actor=None)),
                           ("special",dict(kind="PARENT",actor="new"))):
            v=data()
            v["orders"][key].update(fields)
            with self.subTest(key=key),self.assertRaises(ValueError):
                resolve(v)

    def test_swaps_conserve_headcount(self):
        for changes in ({"m":"k","n":"a"},{"m":"a","n":"m"},{"m":"a","n":"a"},
                        {"m":"f","n":"a"},{"m":"p","n":"a"},{"m":"x","n":"a"}):
            v=data()
            v["change"]=changes
            with self.assertRaises(ValueError):
                resolve(v)

    def test_markers_are_not_entries(self):
        for k in ("m","o","k"):
            v=data()
            v["orders"]["add"]=batch("NAMED",k,[k])
            with self.assertRaises(ValueError):
                resolve(v)
        v=data()
        v["orders"]["add"]=batch("START",None,["i"],1,"AX")
        with self.assertRaises(ValueError):
            resolve(v)

    def test_frozen_holds(self):
        for reason in ("GUESSED","LOCAL",False,None):
            v=data()
            v["held"]["k"]=reason
            with self.assertRaises(ValueError):
                resolve(v)
        v=data()
        v["outside"]=["k"]
        with self.assertRaises(ValueError):
            resolve(v)

    def test_bad_reference(self):
        for closure in (["unknown","e",[2,1]],["first","b",[2,1]],["division","g",[2,1]],
                        ["division","e",[3,1]],["division","e",[2,True]],None):
            v=data()
            v["secondary"]["old"]=closure
            with self.assertRaises(ValueError):
                resolve(v)
        for key in ("old2","first"):
            v=data()
            v["secondary"][key]=v["secondary"]["old"].copy()
            with self.assertRaises(ValueError):
                resolve(v)

    def test_filters(self):
        for fields in (dict(activated=True),dict(rows=[]),dict(outside="i"),dict(proof=""),
                       dict(refit=["o","o"]),dict(secondary=1),dict(orders={})):
            v=data()
            v.update(fields)
            with self.assertRaises(ValueError):
                resolve(v)
        with self.assertRaises(ValueError):
            resolve(data(),"STRICT")

    def test_identifiers_do_not_double_as_evidence(self):
        for uid in ("a","face/p","second","old","quantity"):
            v=data()
            v["orders"]["division"]["actor"]=uid
            with self.subTest(uid=uid),self.assertRaises(ValueError):
                resolve(v)
        for uid in ("a","old","one","root"):
            v=data()
            v["rows"]["p"]["faces"][1]=uid
            with self.subTest(uid=uid),self.assertRaises(ValueError):
                resolve(v)

    def test_table_must_belong_to_the_side(self):
        for tables in ({"root":"AX"},{"root":"CW","ghost":"CW"},{}):
            v=data()
            v["tables"]=tables
            with self.assertRaises(ValueError):
                resolve(v)
        v=data()
        v["orders"]["division"]["actor"]="face/i"
        v["tables"]={"face/i":"CW"}
        with self.assertRaises(ValueError):
            resolve(v)

    def test_all_local_can_stay_pending(self):
        v=data()
        v.update(rows={"j":v["rows"]["j"]},orders={"one":v["orders"]["one"]},
                 tables={},secondary={},change={},held={},refit=[],outside=[])
        r=resolve(v)
        self.assertFalse(any(r["daily"]))
        self.assertEqual(r["pending"],["j"])

    def test_event_order(self):
        v=data()
        r=resolve(v)
        v["rows"]=dict(reversed(v["rows"].items()))
        v["orders"]=dict(reversed(v["orders"].items()))
        self.assertEqual(r,resolve(v))
        for item in v["orders"].values():
            item["members"].reverse()
        self.assertEqual(r["daily"],resolve(v)["daily"])

    def test_manifest_and_copy(self):
        v=data()
        before=deepcopy(v)
        r=resolve(v)
        r["units"]["p"]["faces"].pop()
        r["units"]["c"]["at"][0]=60
        self.assertEqual(v,before)
        self.assertEqual(r["units"]["b"]["at"],[2,1])
        v["rows"]["p"]["faces"][0]="fiction"
        with self.assertRaises(ValueError):
            m.resolve(v,expected=digest(before))
