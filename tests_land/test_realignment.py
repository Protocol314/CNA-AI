from copy import deepcopy
import unittest

from land import engine, realignment as c
from land.kernel import digest
from tests_land.test_garrison import data
from tests_land.test_organization import roster


def report(v,at=(3,2,0),mode="UNIT"):
    return c.audit(v,list(at),policy=mode,expected=digest(v))


def prep(v=None,*,policy="UNIT",alter=None):
    v = v or data()
    people = {k:dict(cpa=9,spent="0",cohesion=0,training=False)
              for k in [v["base"],*v["units"]]}
    if alter:
        alter(people)
    return dict(post=v,policy=policy,rules=roster()["rules"],people=people)


def tryout(q,removed=("d",)):
    return c.rehearse(q,list(removed),expected=digest(q))


def retire(v,at=(5,1,1),cause="DISBAND",lost=()):
    return c.exit_post(v,list(at),cause=cause,lost=list(lost),expected=digest(v))


class Realignment(unittest.TestCase):
    def test_missing_rates_fail_before_trial(self):
        for rules in (None,{},{"attach":[1,2]},{"detach":1}):
            with self.subTest(rules=rules),self.assertRaises(ValueError):
                tryout(prep() | {"rules":rules})

    def test_outside_parents_are_preserved(self):
        v = data()
        v["units"]["c"]["assigned"] = "another"
        v["units"]["a"]["attached"] = "host"
        r = tryout(prep(v),["c"])["post"]
        self.assertEqual(r["units"]["c"]["assigned"],"another")
        for t in (retire(v),retire(v,(4,2,1),"ELIMINATED")):
            self.assertEqual(t["survivors"]["a"]["attached"],"host")
            self.assertEqual(t["survivors"]["c"]["assigned"],"another")

    def test_formation_changes_before_table_date(self):
        v = data()
        for os in (2,3):
            for window in (0,1):
                t = (3,os,window)
                self.assertEqual(report(v,t)["result"],"EXCESS")
                self.assertEqual(report(v,t,"TABLE")["result"],"WITHIN")
                self.assertEqual(report(v,t,"AGREE")["result"],"UNRESOLVED")
        for mode in ("TABLE","UNIT","AGREE"):
            self.assertEqual(report(v,(3,1,1),mode)["result"],"WITHIN")
            self.assertEqual(report(v,(4,1,0),mode)["result"],"EXCESS")
            self.assertEqual(report(v,(5,1,1),mode)["result"],"INACTIVE")

    def test_minimum_covers_both_class_and_total(self):
        v = data()
        v["units"]["f"].update(attached="base",kind="recce")
        out = report(v)
        self.assertEqual(out["minimum"],2)
        self.assertEqual(out["must"],{"recce":1,"infantry":1})
        self.assertEqual(report(v,mode="AGREE")["minimum"],None)
        with self.assertRaises(ValueError):
            tryout(prep(v),["c","d"])
        self.assertEqual(tryout(prep(v),["c","f"])["after"]["minimum"],0)

    def test_earlier_limit_can_bind_different_class(self):
        v = data()
        for k in "cd":
            v["units"][k]["kind"] = "gun"
        self.assertEqual(report(v,mode="TABLE")["minimum"],1)
        self.assertEqual(report(v)["minimum"],0)
        with self.assertRaises(ValueError):
            tryout(prep(v),[])

    def test_no_extra_cost_for_assigned_slots_in_capacity(self):
        v = data()
        for k in "ab":
            v["units"][k]["attached"] = "base"
        self.assertEqual(report(v)["minimum"],1)
        self.assertEqual(tryout(prep(v))["after"]["extras"],["c","e"])
        with self.assertRaises(ValueError):
            tryout(prep(v),["a"])

    def test_org_prices_both_participants_and_replays(self):
        q = prep()
        original = deepcopy(q)
        record = tryout(q)
        self.assertEqual(q,original)
        bundle = record["bundle"]
        u = engine.restore(bundle,expected=digest(bundle)).state
        self.assertEqual(u["clock"][:2],[3,1])
        self.assertIsNone(u["units"]["d"]["attached"])
        self.assertEqual([u["units"][k]["spent"] for k in ("base","d","c")],["2","2","0"])
        self.assertTrue(u["done"])
        self.assertEqual(tryout(prep(policy="TABLE"))["bundle"]["start"]["clock"][:2],[3,3])

    def test_no_change_needed_and_no_cost_forgery(self):
        v = data()
        v["units"]["d"]["attached"] = None
        r = tryout(prep(v),[])
        self.assertEqual(len(r["bundle"]["record"]["events"]),1)
        for bad in ([],["b"],["d","d"],["f"],["missing"]):
            with self.assertRaises(ValueError):
                tryout(prep(),bad)
        for k in ("d","base"):
            with self.assertRaises(ValueError):
                tryout(prep(alter=lambda x:x[k].update(training=True)))
        with self.assertRaises(ValueError):
            tryout(prep(alter=lambda x:x["d"].update(attached=None)))

    def test_dissolution_has_no_invented_independent_or_real_cost(self):
        v = data()
        v["units"]["a"]["attached"] = "base"
        r = retire(v)
        self.assertEqual(r["held"],["a","b"])
        self.assertEqual(r["detached"],["a","c","d","e"])
        self.assertFalse(r["independent"])
        self.assertNotIn("base",r["survivors"])
        self.assertEqual(len(r["events"]),6)
        self.assertFalse(r["approved"])

    def test_destroyed_hq_releases_only_surviving_assigned(self):
        v = data()
        v["units"]["a"]["attached"] = "base"
        r = retire(v,(3,1,1),"ELIMINATED",["a","c"])
        self.assertEqual(r["independent"],["b"])
        self.assertFalse(r["held"])
        self.assertEqual(set(r["survivors"]),set("bdef"))

    def test_no_phantom_elimination_or_stale_attachment(self):
        v = data()
        for stamp,cause,lost in (((5,1,0),"DISBAND",[]),((5,2,0),"ELIMINATED",[]),
                                 ((5,1,1),"ELIMINATED",[]),((5,1,1),"UNKNOWN",[]),
                                 ((5,1,1),"DISBAND",["a"]),((4,2,1),"ELIMINATED",["b","b"])):
            with self.assertRaises(ValueError):
                retire(v,stamp,cause,lost)

    def test_unauthenticated_projection_does_not_create_orders(self):
        q = prep()
        pin = digest(q)
        q["rules"]["detach"] += 1
        with self.assertRaises(ValueError):
            c.rehearse(q,["d"],expected=pin)
        with self.assertRaises(ValueError):
            tryout(prep(policy="AGREE"))
        with self.assertRaises(ValueError):
            report(data(),mode="BEST")
