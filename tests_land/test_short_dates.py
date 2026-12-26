"""CB. Synthetic week track and equal-seed closing receipts."""
from copy import deepcopy
import unittest

from land import short_dates as dates
from land.kernel import digest


def fixture():
    weeks = [[2030+i//48,1+(i//4)%12,1+i%4] for i in range(11)]
    return dict(weeks=weeks,start=[3,1],duration=1,first=[[3,3],[11,1]],
                final=weeks[9]+[3],track=[[3,1],[3,3],[11,1]],holder="AX?",
                campaign=[11,3],later="NORMAL")


def resolve(v=None):
    v = fixture() if v is None else v
    return dates.reconcile(v,expected=digest(v))


def pair(roll=False):
    w = [dates.choose(resolve(),"63.92",policy=k,roll=roll) for k in ("TEXT","CALENDAR")]
    receipt = []
    for b in w:
        start = b["start"]
        evidence = []
        for i in range(b["length"]):
            stamp = [start[0]+i//3,i%3+1]
            evidence.append(dict(at=stamp,holder="CW" if roll else "AX",first="CW",
                                 effects=digest(["state",i]),commands=digest(["commands",i]),
                                 draws=digest(["draws",i])))
        receipt.append(dict(window=b,seed=13,origin=digest("opening"),
                            close=evidence,reason="UNRESOLVED_BE_INVENTORY"))
    return receipt


def check(p,a,b):
    return dates.boundary(p,a,b,expected=digest([p["seal"],a,b]))


class Deadlines(unittest.TestCase):
    def test_duration_and_track_support_one_of_two_printed_dates(self):
        p = resolve()
        self.assertEqual(p["unsupported"],[[11,1]])
        self.assertEqual(p["short"],[3,3])
        self.assertEqual(p["long"],{"TEXT":[10,3],"CALENDAR":[11,1]})
        self.assertFalse(p["strict"])
        w = dates.choose(p,"63.91",roll=False)
        self.assertEqual((w["length"],w["select"],w["ends"]),(3,"CALENDAR",fixture()["first"]))
        self.assertFalse(w["strict"] or w["ranked"])

    def test_reject_incomplete_or_noncoincident_calendar(self):
        for k,v in (("duration",True),("first",[[3,3],[3,3]]),("start",[3,2]),
                    ("track",[[3,1],[4,3],[11,1]]),("final",[2030,12,4,3]),
                    ("campaign",[11,1]),("later","ROLL"),("holder","AX")):
            f = fixture()
            f[k] = v
            with self.subTest(key=k),self.assertRaises(ValueError):
                resolve(f)

    def test_reject_duplicate_missing_or_reversed_weeks(self):
        for i,row in ((2,[2030,1,4]),(5,[2030,1,2]),(6,[2030,2,True]),
                      (4,[2030,0,2]),(8,[2030,3,0])):
            f = fixture()
            f["weeks"][i] = row
            with self.assertRaises(ValueError):
                resolve(f)

    def test_track_crosses_year_non_civil_four_week_months(self):
        v = fixture()
        v["weeks"] = [[2030+(i+40)//48,1+((i+40)//4)%12,1+i%4] for i in range(11)]
        v["final"] = [2031,1,2,3]
        self.assertEqual(resolve(v)["long"]["TEXT"],[10,3])

    def test_conflict_never_defaults_to_later_endpoint(self):
        p = resolve()
        with self.assertRaisesRegex(ValueError,"UNRESOLVED_CB_END"):
            dates.choose(p,"63.92",roll=False)
        for case,choice in (("63.91","TEXT"),("63.92","BOTH"),("64.2","CALENDAR")):
            with self.assertRaises(ValueError):
                dates.choose(p,case,policy=choice,roll=True)

    def test_one_extra_operation_does_not_add_the_whole_final_turn(self):
        p = resolve()
        for roll in (True,False):
            a,b = pair(roll)
            x = check(p,a,b)
            self.assertEqual(x["extra"],[[11,1]])
            self.assertEqual(x["tail"],digest(b["close"][-1:]))
            self.assertEqual(x["shared"],24)
            self.assertEqual(x["status"],"UNRESOLVED")
            self.assertFalse(x["strict"])

    def test_equal_data_has_one_end_but_keeps_provenance(self):
        v = fixture()
        v["final"] = v["weeks"][-1]+[1]
        p = resolve(v)
        x = dates.choose(p,"63.92",roll=True)
        self.assertEqual(x["stop"],[11,1])
        self.assertEqual(x["select"],"")
        self.assertFalse(x["conflict"])

    def test_no_changing_source_hash_or_derived_window(self):
        v = fixture()
        with self.assertRaises(ValueError):
            dates.reconcile(v,expected=digest({}))
        p = resolve(v)
        p["long"]["TEXT"] = p["long"]["CALENDAR"]
        with self.assertRaises(ValueError):
            dates.choose(p,"63.92",roll=True)
        p = resolve(v)
        p["long"]["TEXT"] = [3,3]
        p["seal"] = digest({k:x for k,x in p.items() if k!="seal"})
        with self.assertRaises(ValueError):
            dates.choose(p,"63.92",roll=True)

    def test_incomplete_or_different_execution_invalidates_pair(self):
        a,b = pair()
        for key in ("origin","seed","window","reason","missing","extra","stop","rolled"):
            v = deepcopy(b)
            if key == "origin":
                v[key] = digest("other")
            if key == "seed":
                v[key] += 1
            if key == "window":
                v[key]["stop"] = [11,3]
            if key == "reason":
                v[key] = ""
            if key == "missing":
                v["close"].pop(1)
            if key == "extra":
                v["close"].append(v["close"][-1])
            if key == "stop":
                v["close"][-1]["at"] = [11,2]
            if key == "rolled":
                v["window"] = pair(True)[1]["window"]
            with self.subTest(key=key),self.assertRaises(ValueError):
                check(resolve(),a,v)
        with self.assertRaises(ValueError):
            check(resolve(),b,a)

    def test_full_prefix_is_compared_even_when_final_carry_matches(self):
        for k in ("commands","effects","draws","holder","first","at"):
            a,b = pair()
            b["close"][1][k] = dict(holder="CW",first="AX",at=[3,3]).get(k,digest(""))
            with self.subTest(key=k),self.assertRaises(ValueError):
                check(resolve(),a,b)

    def test_first_week_holder_and_initiative_carry_cannot_be_forged(self):
        for i in (0,1,5):
            a,b = pair()
            for r in (a,b):
                r["close"][i]["holder"] = "CW"
            with self.assertRaises(ValueError):
                check(resolve(),a,b)

    def test_pair_pin_includes_the_unshared_tail_and_common_winner(self):
        p = resolve()
        a,b = pair(True)
        pin = digest([p["seal"],a,b])
        for k in ("draws","effects","commands","first","holder"):
            v = deepcopy(b)
            v["close"][-1][k] = dict(holder="AX",first="AX").get(k,digest(""))
            with self.subTest(key=k),self.assertRaisesRegex(ValueError,"CB_WITNESS"):
                dates.boundary(p,a,v,expected=pin)
        for r in (a,b):
            for x in r["close"][3:6]:
                x["holder"] = "AX"
        with self.assertRaisesRegex(ValueError,"CB_WITNESS"):
            dates.boundary(p,a,b,expected=pin)

    def test_event_boundaries_and_initial_allocations_are_observable(self):
        acts = [dict(id="a",version=0,actor="AX",action="PLACE",args=["left"],draws=[1]),
                dict(id="b",version=1,actor="CW",action="PLACE",args=["right"],draws=[])]
        first = dates.commands(acts)
        acts[0]["draws"],acts[1]["draws"] = [],[1]
        second = dates.commands(acts)
        self.assertEqual(first[0],second[0])
        self.assertNotEqual(first[1],second[1])
        acts[0]["args"][0] = "alternative"
        self.assertNotEqual(dates.commands(acts)[0],first[0])
