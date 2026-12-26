import unittest

from land import availability as av
from land.kernel import digest
from tests_land.test_service import ok, row, unit


def sample():
    roster = dict(a=unit("a"),b=unit("b","a"),c=unit("c","a",first=6),
                  d=unit("d"),e=unit("e","d"),hq=unit("hq"),f=unit("f",hold=True))
    v = dict(units=roster,events=[
        row("hq_out",2,"hq",checks=ok("hq")),
        row("first",3,"d",checks=ok("d","e")),
        row("return",5,"d",prior=["first"]),
        row("inside",7,"group",exclude=["d"],checks=ok("a","b","c")),
        row("outside",9,"d",checks=ok("d","e"))],proof="3"*64)
    return dict(book=v,changes=[dict(leader="a",event="inside",at=[7,3]),
                                dict(leader="d",event="outside",at=[8,1])])


def compare(q=None):
    q = sample() if q is None else q
    return av.compare(q,expected=digest(q))


class Availability(unittest.TestCase):
    def test_later_obligations_include_empty_and_simultaneous_scopes(self):
        for e in (row("extra",7,"a") | {"at":[7,2]},row("extra",7,"a") | {"at":[7,3]},
                  row("extra",8,"d",prior=["first"]),row("extra",10,"d")):
            v = sample()
            events = v["book"]["events"]
            events.append(e)
            events.sort(key=lambda q:q["at"])
            with self.subTest(e=e),self.assertRaisesRegex(ValueError,"CK_INTERSECTION"):
                compare(v)
        v = sample()
        v["book"]["events"].append(row("different",10,"hq"))
        self.assertEqual(compare(v)["hq"].at([10,1]),"AWAY")

    def test_before_during_and_after(self):
        out = compare()
        self.assertEqual(out["c"].at([5,3]),"BEFORE")
        self.assertEqual(out["c"].at([6,1]),"PRESENT")
        self.assertEqual(out["c"].at([7,1],"SCHEDULE"),"AWAY")
        self.assertEqual(out["c"].at([7,1],"NOTE"),"PRESENT")
        self.assertEqual(out["c"].at([7,2]),"UNRESOLVED")
        self.assertEqual(out["c"].at([7,3]),"AWAY")

    def test_excluded_brigade_keeps_its_own_cycle(self):
        out = compare()
        for k in ("d","e"):
            self.assertEqual(out[k].at([3,1]),"AWAY")
            self.assertEqual(out[k].at([5,1]),"PRESENT")
            self.assertEqual(out[k].at([7,3]),"PRESENT")
            self.assertEqual(out[k].at([8,1],"NOTE"),"AWAY")
            self.assertEqual(out[k].at([8,1],"SCHEDULE"),"PRESENT")
            self.assertEqual(out[k].at([8,3]),"UNRESOLVED")
            self.assertEqual(out[k].at([9,1]),"AWAY")

    def test_no_hq_resurrection_or_alias_approval(self):
        out = compare()
        for at in ([2,1],[5,1],[7,1],[7,3],[9,1],[111,3]):
            self.assertEqual(out["hq"].at(at),"AWAY")
            self.assertEqual(out["f"].at(at),"HELD")
        self.assertEqual(out["hq"].schedule,out["hq"].note)

    def test_failed_previous_and_missed_final_deadline(self):
        q = sample()
        q["book"]["events"][1]["checks"]["e"] = [False,4,4]
        del q["book"]["events"][-1]["checks"]["e"]
        out = compare(q)
        for at in ([3,1],[5,1],[8,2]):
            self.assertEqual(out["e"].at(at),"LOST")
        q = sample()
        q["book"]["events"][-1]["checks"]["e"] = [True,2,4]
        self.assertEqual(compare(q)["e"].at([8,2],"NOTE"),"UNRESOLVED")

    def test_never_invent_return_or_second_departure(self):
        q = sample()
        q["book"]["events"].append(row("unexpected",10,"d",prior=["outside"]))
        with self.assertRaises(ValueError):
            compare(q)
        for stamp in ([3,2],[4,3],[5,1],[9,1],[1,4]):
            q = sample()
            q["changes"][1]["at"] = stamp
            with self.subTest(date=stamp),self.assertRaises(ValueError):
                compare(q)

    def test_query_dates_modes_and_fingerprint(self):
        v = sample()
        original = digest(v)
        out = compare(v)
        self.assertEqual(digest(v),original)
        for stamp in ([0,1],[1,0],[1,True],[112,1],None):
            with self.assertRaises(ValueError):
                out["b"].at(stamp)
        with self.assertRaises(ValueError):
            out["b"].at([1,1],"FASTEST")
        v["changes"][0]["at"] = [7,2]
        with self.assertRaises(ValueError):
            av.compare(v,expected=original)

    def test_reject_incomplete_and_unrelated_claims(self):
        for change in (dict(leader="d"),dict(leader="b"),dict(event="return"),
                       dict(event="missing"),dict(leader="a",event="outside"),dict(leader="hq")):
            q = sample()
            q["changes"][0].update(change)
            with self.subTest(change=change),self.assertRaises(ValueError):
                compare(q)
        q = sample()
        q["changes"].append(q["changes"][0])
        with self.assertRaises(ValueError):
            compare(q)

    def test_no_optional_month_resolution_by_guessing(self):
        week = [[99,12,4]]+[[100,1,i] for i in range(1,5)]+[[100,2,1]]
        self.assertEqual(av.month(week,[100,1]),([2,1],[5,3]))
        for calendar in (week[:4],week[:3]+week[2:],week[:2]+week[3:]):
            with self.assertRaises(ValueError):
                av.month(calendar,[100,1])
        with self.assertRaises(ValueError):
            av.month(week,[100,2])

    def test_members_absent_when_brigade_was_first_called(self):
        q = sample()
        q["book"]["units"]["e"]["first"] = [4,2]
        del q["book"]["events"][1]["checks"]["e"]
        out = compare(q)
        self.assertEqual(out["e"].at([4,1]),"BEFORE")
        self.assertEqual(out["e"].at([4,2]),"PRESENT")
        self.assertEqual(out["d"].at([4,2]),"AWAY")
        self.assertEqual(out["e"].at([5,1]),"PRESENT")

    def test_source_map_can_be_reviewed_without_a_date_change(self):
        q = sample()
        q["changes"] = []
        out = compare(q)
        self.assertTrue(all(t.schedule == t.note for t in out.values()))
        self.assertEqual(out["e"].at([8,1]),"PRESENT")
        self.assertEqual(out["e"].at([9,1]),"AWAY")
