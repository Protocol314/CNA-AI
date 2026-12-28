"""EC. Checks of row-specific scope with shared times, secondary and omitted entries."""
from copy import deepcopy
import unittest

from land import subunit_arrivals as m
from land.kernel import digest
from tests_land.test_group_arrivals import unit


def sample():
    cards={k:unit(k,parent) for k,parent in
           (("a","book"),("b","a"),("c","a"),("d","book"),("e","d"))}
    row=dict(at=[2,1],side="AX",less=["b"],group=None,
             entries={"first":["a","ALL"],"next":["d","ALL"],"other":["z","OTHER"]})
    return dict(proof=digest("p"),tables={"book":"AX"},cards=cards,rows={"r":row},sets={})


def separate(v,uid,stamp,side="AX"):
    v["cards"][uid]["printed"]=stamp
    v["rows"]["r2"]=dict(at=stamp,side=side,less=[],group=None,entries={"ind":[uid,"ONLY"]})


def counted():
    v=sample()
    v["tables"]["list"]="AX"
    for k in "fg":
        v["cards"][k]=unit(k,"list")
    v["rows"]["r"]["group"]="set"
    v["sets"]["set"]=dict(table="list",count=2,members=["f","g"],mentions=["p","q"],
                           readers=[digest(1),digest(2)],proof=digest("scope"),
                           source=["r","set","list","AX",[2,1],["f","g"],["p","q"]])
    return v


def resolve(v):
    return m.resolve(v,expected=digest(v))


class Rows(unittest.TestCase):
    def test_one_owner(self):
        r=resolve(sample())
        self.assertEqual(r["less"],{"b":"first"})
        self.assertEqual(r["by_event"],{"first":["a","c"],"next":["d","e"]})
        self.assertEqual(r["outside"],{"other":"z"})
        self.assertEqual(r["pending"],["b"])
        self.assertEqual(r["entries"]["b"]["excluded"],["first"])
        self.assertFalse(r["activated"])
        self.assertEqual(r["strict"],"UNRESOLVED")

    def test_separate_order(self):
        for stamp in ([1,2],[2,1],[3,2]):
            v=sample()
            separate(v,"b",stamp)
            r=resolve(v)
            self.assertEqual(r["entries"]["b"]["at"],stamp)
            self.assertEqual(r["entries"]["b"]["event"],"ind")
            self.assertEqual(r["pending"],[])

    def test_other_child(self):
        v=sample()
        v["rows"]["r"]["less"]=["e"]
        self.assertEqual(resolve(v)["less"],{"e":"next"})
        self.assertEqual(resolve(v)["pending"],["e"])

    def test_multiple_exclusions(self):
        v=sample()
        v["rows"]["r"]["less"]=["b","e"]
        self.assertEqual(resolve(v)["pending"],["b","e"])

    def test_ambiguous_owner(self):
        v=sample()
        v["cards"]["d"]["parent"]="a"
        v["rows"]["r"]["less"]=["e"]
        with self.assertRaises(ValueError):
            resolve(v)

    def test_unlinked(self):
        for less in (["a"],["book"],["unknown"],["b","b"],[1],{}):
            v=sample()
            v["rows"]["r"]["less"]=less
            with self.subTest(less=less),self.assertRaises(ValueError):
                resolve(v)

    def test_only_does_not_carry_members(self):
        v=sample()
        v["rows"]["r"]["entries"]["first"][1]="ONLY"
        with self.assertRaises(ValueError):
            resolve(v)
        v["rows"]["r"]["less"]=[]
        self.assertEqual(resolve(v)["pending"],["b","c"])

    def test_other_actor_never_in_scope(self):
        for name in ("c","a","book"):
            v=sample()
            v["rows"]["r"]["entries"]["other"][0]=name
            with self.assertRaises(ValueError):
                resolve(v)

    def test_repeated(self):
        for key,pair in (("ind",["z","OTHER"]),("first",["b","ONLY"]),
                         ("ind",["a","ALL"])):
            v=sample()
            separate(v,"b",[2,1])
            v["rows"]["r2"]["entries"]={key:pair}
            with self.assertRaises(ValueError):
                resolve(v)

    def test_missing_actor(self):
        v=sample()
        v["rows"]["r"]["entries"]["next"][0]="z"
        with self.assertRaises(ValueError):
            resolve(v)

    def test_wrong_date(self):
        v=sample()
        v["rows"]["r"]["at"]=[3,1]
        with self.assertRaises(ValueError):
            resolve(v)

    def test_wrong_side(self):
        v=sample()
        v["rows"]["r"]["side"]="CW"
        with self.assertRaises(ValueError):
            resolve(v)

    def test_different_member_states(self):
        v=sample()
        v["cards"]["c"]["printed"]=[3,2]
        v["cards"]["e"]["hold"]="IDENTITY"
        r=resolve(v)
        self.assertEqual(r["pending"],["b","c","e"])
        self.assertEqual(r["entries"]["c"]["reason"],"LATER")
        self.assertEqual(r["entries"]["e"]["reason"],"IDENTITY")

    def test_schedule_as_one_set(self):
        r=resolve(counted())
        self.assertEqual(r["by_event"]["set"],["f","g"])
        self.assertEqual(r["sets"],["set"])
        for k in "fg":
            self.assertEqual(r["entries"][k]["event"],"set")
            self.assertEqual(r["entries"][k]["basis"],"GROUP")
        self.assertNotIn("p",r["by_event"])
        self.assertNotIn("q",r["by_event"])

    def test_unordered_selection(self):
        v=counted()
        r=resolve(v)
        v["sets"]["set"]["members"].reverse()
        v["sets"]["set"]["mentions"].reverse()
        w=resolve(v)
        self.assertEqual(r["entries"],w["entries"])
        self.assertEqual(r["by_event"],w["by_event"])
        self.assertNotEqual(r["proof"],w["proof"])

    def test_no_subset(self):
        for args in (dict(count=1),dict(count=True),dict(count=3),dict(members=["f","f"]),
                     dict(members=["f","b"]),dict(mentions=["p","p"]),dict(mentions=[]),
                     dict(readers=[digest(1)]*2),dict(table="book"),dict(proof="x")):
            v=counted()
            v["sets"]["set"].update(args)
            with self.subTest(args=args),self.assertRaises(ValueError):
                resolve(v)

    def test_no_hidden_date(self):
        for args in (dict(printed=[2,2]),dict(side="CW"),dict(hold="IDENTITY"),
                     dict(parent="g")):
            v=counted()
            v["cards"]["f"].update(args)
            with self.subTest(args=args),self.assertRaises(ValueError):
                resolve(v)

    def test_scope_cannot_follow_a_different_row(self):
        v=counted()
        v["rows"]["new"]=v["rows"].pop("r")
        with self.assertRaises(ValueError):
            resolve(v)
        v=counted()
        v["sets"]["set"]["mentions"][1]="sibling"
        with self.assertRaises(ValueError):
            resolve(v)

    def test_other_cannot_take_physical_identity(self):
        v=sample()
        v["rows"]["r"]["entries"]["other"][0]=v["cards"]["a"]["face"]
        with self.assertRaisesRegex(ValueError,"EC_OUTSIDE"):
            resolve(v)

    def test_unnamed_markers_are_spent_once(self):
        for key in ("first","other","ind","set"):
            v=counted()
            if key=="ind":
                separate(v,"b",[3,1])
            if key=="set":
                g=v["sets"][key]
                g["mentions"][0]="set"
                g["source"][-1]=sorted(g["mentions"])
            else:
                row=v["rows"]["r2" if key=="ind" else "r"]["entries"]
                row["p"]=row.pop(key)
            with self.subTest(key=key),self.assertRaisesRegex(ValueError,"EC_QUANTITY"):
                resolve(v)

    def test_no_direct_copy(self):
        v=counted()
        separate(v,"f",[2,1])
        with self.assertRaises(ValueError):
            resolve(v)

    def test_orphan_table(self):
        v=counted()
        v["rows"]["r"]["group"]=None
        with self.assertRaises(ValueError):
            resolve(v)
        v["rows"]["r"]["group"]="missing"
        with self.assertRaises(ValueError):
            resolve(v)

    def test_wrong_schema(self):
        for args in (dict(less=""),dict(at=[True,1]),dict(entries={"e":[5]}),
                     dict(group={}),dict(assigned=True)):
            v=sample()
            v["rows"]["r"].update(args)
            with self.subTest(args=args),self.assertRaises(ValueError):
                resolve(v)

    def test_pin_and_copies(self):
        v=counted()
        before=deepcopy(v)
        r=resolve(v)
        self.assertEqual(r.pop("seal"),digest(r))
        r["entries"]["g"]["at"][1]=2
        self.assertEqual(r["entries"]["f"]["at"],[2,1])
        self.assertEqual(v,before)
        v["cards"]["a"]["face"]="retired"
        with self.assertRaises(ValueError):
            m.resolve(v,expected=digest(before))
