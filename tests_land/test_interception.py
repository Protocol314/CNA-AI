"""CT. Fictional raiders, transports and rates."""
from copy import deepcopy
import unittest

from land import engine, interception as m
from land.kernel import digest


def example(kind="convoy",*,policy="COMMON",intercept=False):
    rates = dict(faces=5,fatal=5,allowance=20,dump=2,pipe=3,truck=2,cost=4,divisor=7,
                 extra=3,reach=2,modifier=1,second=4)
    v = dict(proof=digest("route"),side="CW",date=[3,2],unit="R",origin="o",at="d",prior=[],
             rules=rates,major=False,spent=3,approach=2,exit=["e",3] if intercept else None,
             policy=policy,fee="COMMON",kind=kind,mode="truck" if intercept else "move")
    if kind=="convoy":
        v["target"] = dict(key="conv",escort=False,remaining=7,
            trucks={"id1":["light","fuel",1],"id2":["heavy","fuel",4],"id3":["heavy","water",3]})
    elif kind=="pipe":
        v["target"] = dict(rail=True,guards=[])
    else:
        v["target"] = dict(guards=[],identity="real",stock=21)
    return v


def start(v,seed=3):
    return engine.Engine(m.name,m.opening(v,expected=digest(v)),seed)


def order(h,op,*args,who="CW"):
    h.submit(str(h.version),h.version,who,op,list(args))


def run(v,*rolls):
    s = m.opening(v,expected=digest(v))
    pool = list(rolls)
    def draw(n):
        value = pool.pop(0)
        assert 1<=value<=n
        return value
    m.apply(s,v["side"],"STRIKE",[],draw)
    assert not pool
    m.validate(s)
    return s


def mixed(k="infantry",policy="COMMON"):
    v = example(policy=policy)
    v["target"]["trucks"]["id2"] = ["heavy",k,2]
    return v


class Interception(unittest.TestCase):
    def test_range_is_movement_cost(self):
        v = example(intercept=True)
        self.assertIn(["STRIKE",[]],start(v).candidates("CW"))
        v["approach"] = "5/2"
        self.assertEqual(start(v).candidates("CW"),[["PASS",[]]])
        v["mode"],v["exit"] = "move",None
        self.assertEqual(run(v,3)["spent"],"19/2")

    def test_each_pays_once_and_exit_is_optional(self):
        v = example(intercept=True)
        s = run(v,4)
        self.assertEqual((s["phase"],s["remaining"],s["spent"]),("EXIT",3,"9"))
        for op,paid,at in (("LEAVE","12","e"),("STAY","9","d")):
            x = deepcopy(s)
            m.apply(x,"CW",op,[],None)
            m.validate(x)
            self.assertEqual((x["phase"],x["spent"],x["at"]),("DONE",paid,at))

    def test_partial_charge_requires_variant(self):
        v = example(intercept=True)
        v["target"]["remaining"] = 1
        s = run(v)
        self.assertEqual((s["phase"],s["remaining"]),("UNRESOLVED",1))
        v["fee"] = "CAP"
        self.assertEqual(run(v,4)["remaining"],0)
        v["target"]["remaining"] = 0
        self.assertEqual(run(v,4)["remaining"],0)

    def test_ineligible_contact(self):
        for change in (dict(major=True),dict(spent=15),dict(prior=[["convoy","z","conv"]]),
                       dict(prior=[["convoy","d","other"]])):
            v = example()
            v.update(change)
            if v["prior"]:
                v["spent"] = 6
            self.assertEqual(start(v).candidates("CW"),[["PASS",[]]])
        v = example()
        v["target"]["escort"] = True
        self.assertEqual(start(v).candidates("CW"),[["PASS",[]]])

    def test_exit_spare_and_charge_limit(self):
        for cost,spent in ((4,3),(2,13)):
            v = example(intercept=True)
            v["spent"] = spent
            v["exit"] = ["away",cost]
            self.assertEqual(run(v,3)["phase"],"DONE")

    def test_guard_draws_not_reused_at_tie(self):
        v = example("dump")
        v["target"]["guards"] = [1,3]
        a = run(v,2,2)
        self.assertEqual(a["phase"],"UNRESOLVED")
        self.assertIsNone(a["notice"])
        v["policy"] = "TEXT"
        self.assertFalse(run(v,2,2)["alive"])
        v["policy"] = "CHART"
        self.assertEqual(run(v,2,2,1)["stock"],18)

    def test_no_fake_notice_if_killed_by_guards(self):
        v = example("dump")
        v["target"].update(guards=[8],identity="dummy",stock=0)
        for policy in ("TEXT","CHART","COMMON"):
            v["policy"] = policy
            s = run(v,1,2)
            self.assertIsNone(s["notice"])
            self.assertFalse(s["alive"])

    def test_successful_guarded_dummy_still_faces_loss(self):
        v = example("dump")
        v["target"].update(guards=[1],identity="dummy",stock=0)
        for k,reveal,status in (("TEXT","dummy","DONE"),("CHART",None,"DONE"),
                                ("COMMON",None,"UNRESOLVED")):
            v["policy"] = k
            s = run(v,1,1,5)
            self.assertEqual((s["alive"],s["notice"],s["phase"]),(False,reveal,status))
        v["policy"] = "COMMON"
        self.assertEqual(run(v,1,1,1)["notice"],"dummy")

    def test_unguarded_fatal_face_survives(self):
        s = run(example("dump"),5)
        self.assertEqual((s["alive"],s["stock"],s["notice"]),(True,21,"real"))

    def test_fraction_is_not_truncated(self):
        v = example("dump")
        v["target"]["stock"] = 20
        s = run(v,2)
        self.assertEqual((s["phase"],s["stock"]),("UNRESOLVED",20))

    def test_zero_defense_still_counts_as_guarded(self):
        v = example("dump")
        v["target"]["guards"] = [0]
        self.assertFalse(run(v,1,1,5)["alive"])

    def test_railway_unaffected(self):
        v = example("pipe")
        s = run(v,3)
        self.assertFalse(s["pipe"])
        self.assertTrue(s["rail"])
        v["prior"] = [["pipe","elsewhere",None]]
        v["spent"] = 6
        self.assertEqual(start(v).candidates("CW"),[["PASS",[]]])

    def test_pipe_forbidden_to_attack_guarded(self):
        v = example("pipe")
        v["target"]["guards"] = [0]
        self.assertEqual(start(v).candidates("CW"),[["PASS",[]]])

    def test_mixed_cargo_compares_on_identical_draw(self):
        outcomes = [(1,"CLASS"),(2,"UNRESOLVED"),(3,"DONE"),(4,"UNRESOLVED"),(5,"UNRESOLVED")]
        for d,phase in outcomes:
            self.assertEqual(run(mixed(),d)["phase"],phase)

    def test_mixed_secondary_roll_is_conditional(self):
        v = mixed(policy="CHART")
        self.assertTrue(run(v,5,3)["alive"])
        self.assertFalse(run(v,5,4)["alive"])
        self.assertTrue(run(v,4)["alive"])
        v = mixed("replacement",policy="CHART")
        self.assertTrue(run(v,5)["alive"])

    def test_modified_and_natural_high_are_separate(self):
        v = mixed(policy="TEXT")
        self.assertFalse(run(v,4)["alive"])
        self.assertEqual(run(v,5)["phase"],"UNRESOLVED")

    def test_all_infantry_preempts_roll(self):
        v = mixed()
        v["target"]["trucks"] = {"id":["light","infantry",1]}
        s = run(v)
        self.assertFalse(s["alive"])
        self.assertEqual(s["trucks"],v["target"]["trucks"])
        self.assertEqual(s["remaining"],7)
        v["target"]["trucks"]["id"][1] = "replacement"
        self.assertEqual(run(v)["phase"],"UNRESOLVED")
        v["policy"] = "CHART"
        self.assertTrue(run(v,5)["alive"])

    def test_class_then_blind_order_and_identical_menu(self):
        a,b = example(),mixed()
        s,u = run(a,1),run(b,1)
        self.assertEqual(list(m.choices(s,"CW")),[])
        self.assertEqual(sorted(x[1] for x in m.choices(u,"AX")),[["heavy"],["light"]])
        for x in (s,u):
            m.apply(x,"AX","SELECT",["heavy"],None)
        choices = list(m.choices(s,"CW"))
        self.assertEqual(choices,list(m.choices(u,"CW")))
        self.assertEqual(m.observe(s,"CW"),m.observe(u,"CW"))
        self.assertNotIn("id2",str(m.observe(s,"CW")))
        op,args = next((op,args) for op,args in choices if args[0]=="fuel")
        for x,key in ((s,"id2"),(u,"id3")):
            m.apply(x,"CW",op,args,None)
            m.validate(x)
            self.assertNotIn(key,x["trucks"])
            self.assertEqual(len(x["trucks"]),2)

    def test_avoid_replacement_in_selected_class(self):
        s = run(mixed(),1)
        m.apply(s,"AX","SELECT",["heavy"],None)
        m.apply(s,"CW",*next(m.choices(s,"CW")),None)
        self.assertNotIn("id3",s["trucks"])
        self.assertIn("id2",s["trucks"])

    def test_only_replacement_in_selected_class(self):
        v = mixed()
        del v["target"]["trucks"]["id3"]
        s = run(v,1)
        m.apply(s,"AX","SELECT",["heavy"],None)
        m.apply(s,"CW",*next(m.choices(s,"CW")),None)
        self.assertNotIn("id2",s["trucks"])

    def test_cross_side_commands_and_pass(self):
        v = example()
        v["side"] = "AX"
        h = start(v)
        self.assertEqual(h.observe("CW"),{"version":0})
        self.assertEqual(h.candidates("CW"),[])
        order(h,"PASS",who="AX")
        self.assertEqual(h.state["phase"],"DONE")
        self.assertEqual(h.state["spent"],"3")
        self.assertEqual(h.state["prior"],[])
        self.assertEqual(h.observe("CW"),{"version":1})

    def test_bad_source_and_hidden_facts(self):
        for change in (dict(approach=True),dict(approach=0),dict(major=1),dict(mode="battle"),
                       dict(exit=["o",1]),dict(spent=-1),dict(policy="override"),dict(date=[112,1]),
                       dict(prior=[["pipe","a",None],["pipe","b",None]]),dict(at="o")):
            v = example()
            v.update(change)
            with self.assertRaises(ValueError):
                start(v)
        v = example()
        v["target"]["trucks"]["id3"] = ["heavy","fuel",9]
        with self.assertRaises(ValueError):
            start(v)

    def test_prior_contacts_have_paid_cost(self):
        v = example()
        v.update(prior=[["dump","a",None],["convoy","b","b1"]],spent=6)
        with self.assertRaisesRegex(ValueError,"CT_HISTORY_COST"):
            start(v)
        v["spent"] = 8
        self.assertIn(["STRIKE",[]],start(v).candidates("CW"))

    def test_fractions_admitted_only_when_all_balances_fit(self):
        v = example(intercept=True)
        v.update(spent=f"1/{10**30+1}",approach=f"1/{10**30+3}")
        with self.assertRaisesRegex(ValueError,"CT_PRECISION"):
            start(v)
        v.update(spent="1/2",approach="1/4",exit=["e","1/8"])
        s = run(v,4)
        m.apply(s,"CW","LEAVE",[],None)
        m.validate(s)
        self.assertEqual(s["spent"],"39/8")

    def test_replay_only_and_atomicity(self):
        h = start(example("dump"))
        initial = h.record()
        for op,args in (("SELECT",["light"]),("STRIKE",[2]),("LEAVE",[])):
            with self.assertRaises(ValueError):
                order(h,op,*args)
            self.assertEqual(initial,h.record())
        order(h,"STRIKE")
        cp = h.checkpoint()
        self.assertEqual(engine.restore(cp,expected=digest(cp)).state,h.state)
        with self.assertRaises(ValueError):
            engine.Engine(m.name,h.state,3)
        cp["record"]["events"][0]["draws"][0]["raw"] ^= 1
        with self.assertRaises(ValueError):
            engine.restore(cp,expected=digest(cp))


    def _linked(self):
        from land import raiders
        from tests_land.test_raiders import raid
        v = example()
        v.update(origin="a",at="c",spent=0,date=[9,2])
        v["rules"].update(allowance=22,cost=3,divisor=4,faces=6,fatal=6,pipe=2,truck=3)
        # Use a synthetic table with its exceptional face at the top.
        from tests_land.test_raiders import rates
        table = rates() | {"fatal":6}
        initial = raid(rules=table,target={"convoy":3,"occupied":True},supplied=True)
        g = engine.Engine(raiders.name,initial,32)
        return g.checkpoint(),v

    def test_closed_link_from_au(self):
        cp,v = self._linked()
        h = m.from_approach(cp,v,expected=digest([cp,v]))
        self.assertEqual(h.state["spent"],"0")
        self.assertEqual(h.checkpoint()["seed"],cp["seed"])
        order(h,"STRIKE")
        self.assertEqual(h.state["spent"],"5")
        self.assertEqual(engine.restore(h.checkpoint(),expected=digest(h.checkpoint())).state,h.state)

    def test_parent_rail_marker_is_preserved(self):
        original,v = self._linked()
        v["kind"] = "pipe"
        for railway in (False,True):
            x = deepcopy(original["start"])
            x["sites"]["c"] = dict(pipe=1,rail=int(railway),occupied=True)
            cp = engine.Engine(original["domain"],x,12).checkpoint()
            v["target"] = dict(rail=not railway,guards=[])
            with self.assertRaisesRegex(ValueError,"CT_PARENT_RAIL"):
                m.from_approach(cp,v,expected=digest([cp,v]))
            v["target"]["rail"] = railway
            h = m.from_approach(cp,v,expected=digest([cp,v]))
            order(h,"STRIKE")
            self.assertIs(h.state["rail"],railway)

    def test_link_rejects_changed_contact_and_closed_window(self):
        cp,v = self._linked()
        for change in (dict(origin="other"),dict(spent=1),dict(approach=1),dict(major=True),
                       dict(target=mixed()["target"]),dict(date=[8,3]),dict(side="AX")):
            x = v | change
            with self.assertRaises(ValueError):
                m.from_approach(cp,x,expected=digest([cp,x]))
        g = engine.restore(cp,expected=digest(cp))
        order(g,"END")
        p = g.checkpoint()
        with self.assertRaises(ValueError):
            m.from_approach(p,v,expected=digest([p,v]))
        with self.assertRaises(ValueError):
            m.from_approach(cp,v,expected=digest(cp))
