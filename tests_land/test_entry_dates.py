"""EA. Synthetic observations in the two printed clock conventions."""
from copy import deepcopy
import unittest

from land import entry_dates as m
from land.kernel import digest


def trial(printed=[4,2],at=[3,3]):
    sheet=["paper",1,1,1]
    schedule=["track",1,1,2]
    item=dict(face="red",side="CW",locator=sheet,printed=printed,prior=at,
              parent="p",exchange=None,errata=[])
    event=dict(side="CW",actor="x",kind="arrive",locator=schedule,ordinal=1,at=at)
    scan={"x":[sheet,printed,schedule,1,at,"DIRECT"]}
    return dict(index={"x":deepcopy(item)},events={"a":deepcopy(event)},
                first=deepcopy(scan),second=deepcopy(scan),
                readers=[digest("a"),digest("b")],proof=digest("roster"))


def result(v):
    return m.resolve(v,expected=digest(v))


def row(v):
    return result(v)["entries"]["x"]


def copies(v,ix,value):
    for key in ("first","second"):
        v[key]["x"][ix]=deepcopy(value)


class Dates(unittest.TestCase):
    def test_paper_order(self):
        self.assertEqual(m.read("3/111",sheet=True),[111,3])
        self.assertEqual(m.read("111/3",sheet=False),[111,3])
        self.assertEqual(m.read("1/2",sheet=True),[2,1])
        self.assertEqual(m.read("1/2",sheet=False),[1,2])

    def test_invalid_clock(self):
        for x in (None,True,0,"D","03/5","-1/6","0/1","2/112","3 /3","１/1","2//3","4/1"):
            with self.subTest(x=x),self.assertRaises(ValueError):
                m.read(x,sheet=True)
        with self.assertRaises(ValueError):
            m.read("1/2",sheet=1)

    def test_direct(self):
        v=trial()
        r=result(v)
        self.assertEqual(r["named"],{"a":"x"})
        self.assertFalse(r["activated"])
        self.assertEqual(r["strict"],"UNRESOLVED")
        self.assertEqual(r["pending"],[])
        self.assertEqual(row(v)["at"],[3,3])
        self.assertEqual(row(v)["shift"],-2)
        self.assertEqual(row(v)["different"],[[3,3],[4,1]])

    def test_later(self):
        self.assertEqual(row(trial([110,3],[111,3]))["different"],[[110,3],[111,1],[111,2]])
        self.assertEqual(row(trial([1,2],[1,3]))["shift"],1)
        self.assertEqual(row(trial([2,3],[2,3]))["shift"],0)

    def test_compare_against_boolean_timeline(self):
        clock=[[i,j] for i in range(1,112) for j in range(1,4)]
        for p in clock[1::27]:
            for e in clock[1::21]:
                x=row(trial(p,e))
                self.assertEqual(x["different"],[t for t in clock if (p<=t)!=(e<=t)])

    def test_readers_are_separate(self):
        v=trial()
        v["second"]["x"][2]=v["first"]["x"][2]
        with self.assertRaises(ValueError):
            result(v)
        v=trial()
        v["readers"]*=0
        with self.assertRaises(ValueError):
            result(v)

    def test_disagreement(self):
        v=trial()
        v["second"]["x"][4]=[3,1]
        self.assertEqual(row(v)["reason"],"READING")
        self.assertEqual(result(v)["named"],{})

    def test_two_same_readings_against_index(self):
        for i,b in enumerate((["other",1,1,1],[1,3],["book",1,1,2],2,[11,3],"PARENT")):
            v=trial()
            copies(v,i,b)
            self.assertIsNone(row(v)["at"])

    def test_wrong_scope(self):
        v=trial()
        v["events"]["a"]["actor"]="p"
        self.assertIsNone(row(v)["at"])
        copies(v,5,"PARENT")
        v["index"]["x"]["prior"]=None
        self.assertEqual(row(v)["reason"],"PARENT")
        self.assertFalse(result(v)["named"])

    def test_no_date_does_not_augment(self):
        v=trial()
        v["events"]={}
        v["index"]["x"].update(printed=None,prior=None,exchange="old")
        for i,x in enumerate([None,None,None,None,"EXCHANGE"],1):
            copies(v,i,x)
        self.assertEqual(row(v)["reason"],"EXCHANGE")
        self.assertIsNone(row(v)["at"])
        self.assertEqual(result(v)["named"],{})
        self.assertEqual(result(v)["pending"],["x"])
        v["index"]["x"]["exchange"]="x"
        with self.assertRaises(ValueError):
            result(v)

    def test_two_sources(self):
        v=trial()
        v["events"]["b"]=v["events"]["a"]|dict(ordinal=2)
        self.assertEqual(row(v)["reason"],"MULTIPLE")
        v["events"]["b"]["actor"]="p"
        self.assertEqual(row(v)["reason"],"MULTIPLE")

    def test_wrong_event(self):
        for args in (dict(kind="return"),dict(kind="initial"),dict(actor="z"),dict(side="AX"),
                     dict(ordinal=True),dict(at=[True,1]),dict(at=[1,1])):
            v=trial()
            v["events"]["a"].update(args)
            with self.subTest(args=args),self.assertRaises(ValueError):
                result(v)

    def test_duplicate_row_or_mention(self):
        v=trial()
        v["events"]["b"]=deepcopy(v["events"]["a"])
        with self.assertRaises(ValueError):
            result(v)
        v=trial()
        for key in ("index","first","second"):
            v[key]["y"]=deepcopy(v[key]["x"])
        for field,value in (("face","blue"),("locator",["else",2,1,1])):
            w=deepcopy(v)
            w["index"]["y"][field]=value
            with self.assertRaises(ValueError):
                result(w)

    def test_no_rule_overrides(self):
        v=trial()
        v["index"]["x"]["errata"]=["note"]
        self.assertEqual(row(v)["reason"],"ERRATA")

    def test_prior_must_match(self):
        v=trial()
        v["index"]["x"]["prior"]=[3,2]
        self.assertEqual(row(v)["reason"],"PRIOR")

    def test_clocks_do_not_alias(self):
        v=trial([3,3],[3,3])
        v["events"]["a"]["at"]=v["index"]["x"]["printed"]
        p=row(v)
        p["printed"][0]=23
        self.assertEqual(p["at"],[3,3])

    def test_readonly(self):
        v=trial()
        pin=digest(v)
        r=result(v)
        self.assertEqual(r.pop("seal"),digest(r))
        r["entries"]["x"]["at"][0]=111
        self.assertEqual(digest(v),pin)
        v["index"]["x"]["face"]="changed"
        with self.assertRaises(ValueError):
            m.resolve(v,expected=pin)
