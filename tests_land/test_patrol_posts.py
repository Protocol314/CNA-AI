"""CA. Fictitious dismounted parties and static guard duties."""
from copy import deepcopy
import unittest

from land import engine, patrol_posts as posts
from land.kernel import digest
from tests_land.test_field_campaign import begin, order, rest
from tests_land.test_fallback import reload
from tests_land.test_operations import send
from tests_land.test_sortie import approach


def fixture(*,policy="RETURN",first="AX",**settings):
    c = order(first,**settings)
    c["detention"] = dict(policy=policy,infantry=sorted(c["weapons"]),
                           limit=7,threshold=2,guard_cpa=9,group=3,cost=2,
                           stock=dict(AX=8,CW=8))
    return c


def start(c):
    return engine.Engine(posts.name,posts.opening(**c),0)


def pending(c=None,first="AX",n=2):
    c = fixture(survival=[0,1]) if c is None else c
    h = start(c)
    begin(h,first)
    approach(h,first)
    send(h,first,"PATROL","d",{"l":n})
    send(h,first,"LOSE","l")
    return h


class WatchTests(unittest.TestCase):
    def test_explicit_unknown_site_stops_with_paid_loss(self):
        h = pending(fixture(policy="EVIDENCE",survival=[0,1]))
        self.assertEqual(h.state["reason"],"UNRESOLVED_CA_LOCATION")
        self.assertEqual(h.state["losses"]["l"],1)
        self.assertFalse(h.state["watch"])
        self.assertEqual(h.state,reload(h).state)

    def test_captor_controls_duty_but_not_the_location(self):
        h = pending()
        self.assertFalse(h.candidates("AX"))
        self.assertEqual(h.candidates("CW"),[["DETAIL",["r"]]])
        self.assertNotIn("watch",h.observe("AX"))
        old = h.checkpoint()
        for who,args in (("AX",["r"]),("CW",["r","e"]),("CW",["l"])):
            with self.assertRaises(ValueError):
                send(h,who,"DETAIL",*args)
        self.assertEqual(old,h.checkpoint())
        send(h,"CW","DETAIL","r")
        s = h.state
        self.assertEqual(s["watch"]["r"]["at"],"d")
        self.assertEqual(s["stats"]["r"]["toe"],9)
        self.assertEqual(s["losses"],dict(l=1,r=0))
        self.assertEqual(s["turn"]["units"]["r"]["spent"],"0")
        self.assertEqual(s["interned"][0]["source"],"l")
        self.assertEqual(s["interned"][0]["captor"],"CW")
        self.assertNotIn("r",h.observe("AX")["positions"])
        self.assertEqual(h.observe("CW")["guarded"],{"d":1})
        self.assertEqual(h.state,reload(h).state)

    def test_only_surviving_unique_origin_gets_the_objective(self):
        h = start(fixture(objective=[0,1]))
        begin(h)
        approach(h,"AX")
        send(h,"AX","PATROL","d",{"l":2})
        send(h,"CW","LOSE","r")
        send(h,"AX","DETAIL","l")
        self.assertEqual(h.state["watch"]["l"]["at"],"c")
        self.assertEqual(h.state["losses"],dict(l=0,r=1))
        self.assertEqual(h.state["stats"]["l"]["toe"],9)
        self.assertEqual(h.state,reload(h).state)

    def test_both_sides_capture_and_only_charge_one_guard_each(self):
        h = pending(fixture(survival=[0,1],objective=[0,1]))
        send(h,"CW","LOSE","r")
        send(h,"CW","DETAIL","r")
        send(h,"AX","DETAIL","l")
        send(h,"AX","CLOSE_PATROL")
        send(h,"AX","HANDOFF")
        send(h,"CW","START")
        rest(h,"CW")
        s = h.state
        self.assertEqual(s["completed"],1)
        self.assertEqual(s["date"],[1,2])
        self.assertEqual(s["losses"],dict(l=1,r=1))
        self.assertEqual(len(s["interned"]),2)
        self.assertEqual([s["stats"][k]["toe"] for k in "lr"],[8,8])
        self.assertEqual(s["custody"],[])
        self.assertEqual(s,reload(h).state)
        self.assertFalse(h.disposition().strict)

    def test_one_local_guard_covers_repeated_capture(self):
        h = pending()
        send(h,"CW","DETAIL","r")
        send(h,"AX","PATROL","d",{"l":1})
        send(h,"AX","LOSE","l")
        self.assertEqual(h.candidates("CW"),[["SHARE",[]]])
        send(h,"CW","SHARE")
        self.assertEqual(h.observe("CW")["guarded"],{"d":2})
        self.assertEqual(h.state["stats"]["r"]["toe"],9)
        self.assertEqual(h.state["losses"],dict(l=2,r=0))
        self.assertFalse(h.state["camps"])
        self.assertEqual(h.state,reload(h).state)

    def test_local_limit_never_disposes_of_excess(self):
        c = fixture(survival=[0,1])
        c["detention"].update(limit=1,threshold=1)
        h = pending(c)
        send(h,"CW","DETAIL","r")
        send(h,"AX","PATROL","d",{"l":1})
        send(h,"AX","LOSE","l")
        self.assertEqual(h.state["reason"],"UNRESOLVED_CA_CAPACITY")
        self.assertEqual(len(h.state["interned"]),1)
        self.assertEqual(len(h.state["custody"]),2)
        self.assertEqual(h.state,reload(h).state)

    def test_multiple_living_origins_are_not_sorted_into_one_receiver(self):
        c = fixture(places="de",objective=[0,1])
        h = start(c)
        begin(h)
        rest(h,"AX")
        send(h,"CW","START")
        approach(h,"CW")
        send(h,"CW","PATROL","c",{"r":1,"s":1})
        send(h,"AX","LOSE","l")
        self.assertEqual(h.state["reason"],"UNRESOLVED_CA_LOCATION")
        self.assertFalse(h.state["interned"])

    def test_no_free_strength_or_detachment_from_a_last_point(self):
        c = fixture(survival=[0,1])
        c["config"]["spec"]["counters"]["r"]["toe"] = 1
        h = pending(c)
        self.assertEqual(h.state["reason"],"UNRESOLVED_CA_GUARD")
        self.assertEqual(h.state["stats"]["r"]["toe"],1)
        self.assertFalse(h.candidates("CW"))

    def test_development_scope_needs_confirmed_infantry(self):
        c = fixture(survival=[0,1])
        c["detention"]["infantry"] = ["r"]
        h = pending(c)
        self.assertEqual(h.state["reason"],"UNRESOLVED_CA_TYPE")
        self.assertFalse(h.state["watch"])
        self.assertEqual(h.state,reload(h).state)

    def test_unclassified_survivor_cannot_transfer_to_another_donor(self):
        c = fixture(places="dd",objective=[0,1])
        c["detention"]["infantry"] = ["l","s"]
        h = start(c)
        begin(h)
        rest(h,"AX")
        send(h,"CW","START")
        approach(h,"CW")
        send(h,"CW","PATROL","c",{"r":1})
        send(h,"AX","LOSE","l")
        self.assertEqual(h.state["reason"],"UNRESOLVED_CA_TYPE")
        self.assertEqual(h.state["losses"]["l"],1)
        self.assertFalse(h.state["watch"])
        self.assertEqual(h.state,reload(h).state)

    def test_both_initiative_orders_and_invalidated_receipts(self):
        h = pending(fixture(first="CW",survival=[0,1]),"CW")
        send(h,"AX","DETAIL","r")
        cp = deepcopy(h.checkpoint())
        cp["start"]["detention"]["guard_cpa"] += 1
        with self.assertRaises(ValueError):
            engine.restore(cp,expected=digest(cp))
        with self.assertRaises(ValueError):
            engine.Engine(posts.name,h.state,0)
        self.assertEqual(h.state,reload(h).state)

    def test_next_operations_start_pays_once_never_retroactively(self):
        from tests_land.test_field_campaign import both
        h = pending()
        send(h,"CW","DETAIL","r")
        send(h,"AX","CLOSE_PATROL")
        send(h,"AX","HANDOFF")
        send(h,"CW","START")
        rest(h,"CW")
        self.assertEqual(h.state["subsistence"],dict(AX=8,CW=8))
        for i in range(3):
            both(h)
            self.assertEqual(h.state["subsistence"],dict(AX=8,CW=6-i*2))
            self.assertEqual(len(h.state["interned"]),1)
            self.assertEqual(h.state["stats"]["r"]["toe"],9)
        self.assertEqual(h.state,reload(h).state)

    def test_shortage_blocks_new_commands_without_fabricated_deaths(self):
        c = fixture(survival=[0,1])
        c["detention"]["stock"]["CW"] = 1
        h = pending(c)
        send(h,"CW","DETAIL","r")
        send(h,"AX","CLOSE_PATROL")
        send(h,"AX","HANDOFF")
        send(h,"CW","START")
        rest(h,"CW")
        send(h,"AX","FIRST","AX")
        send(h,"AX","DETERMINE")
        self.assertEqual(h.state["reason"],"UNRESOLVED_CA_STORES")
        self.assertEqual(h.state["subsistence"]["CW"],1)
        self.assertEqual(h.state["node"],"III.C.1")
        self.assertEqual(h.state["via"],["ACK","ONE"])
        self.assertFalse(h.candidates("AX") or h.candidates("CW"))
        self.assertEqual(h.state["losses"]["l"],1)
        self.assertEqual(h.state,reload(h).state)

    def test_exactly_over_threshold_opens_one_marker(self):
        c = fixture(survival=[0,1])
        c["detention"].update(limit=2,threshold=1)
        h = pending(c)
        send(h,"CW","DETAIL","r")
        self.assertEqual(h.state["camps"],[])
        send(h,"AX","PATROL","d",{"l":1})
        send(h,"AX","LOSE","l")
        send(h,"CW","SHARE")
        self.assertEqual(h.state["camps"],["d"])
        self.assertEqual(h.state["stats"]["r"]["toe"],9)
        self.assertEqual(h.state,reload(h).state)

    def test_reject_duplicate_type_and_unsigned_terms(self):
        for key,value in (("policy","GUESS"),("limit",1),("cost",True),("group",0),
                          ("infantry",["l","l"]),("infantry",["ghost"]),
                          ("stock",{"AX":1}),("stock",dict(AX=1,CW=-1))):
            c = fixture()
            c["detention"][key] = value
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):
                start(c)

    def test_posted_side_cannot_reopen_combat_or_movement(self):
        h = pending()
        send(h,"CW","DETAIL","r")
        send(h,"AX","CLOSE_PATROL")
        send(h,"AX","HANDOFF")
        send(h,"CW","START")
        self.assertTrue(h.candidates("CW"))
        self.assertFalse(any(op in ("ATTACK","MARCH","HOLD","AGAIN","COMMIT")
                             for op,_ in h.candidates("CW")))
        old = h.checkpoint()
        with self.assertRaises(ValueError):
            send(h,"CW","ATTACK","r","c")
        self.assertEqual(old,h.checkpoint())

    def test_recompute_past_lots_and_the_price_by_site(self):
        from tests_land.test_field_campaign import both
        h = pending()
        send(h,"CW","DETAIL","r")
        send(h,"AX","CLOSE_PATROL")
        send(h,"AX","HANDOFF")
        send(h,"CW","START")
        rest(h,"CW")
        both(h)
        begin(h)
        for key in ("date","lots","price","mode","missing"):
            s = deepcopy(h.state)
            if key == "date":
                s["interned"][0]["date"] = [1,2]
            elif key == "lots":
                s["meals"][0]["lots"] = 0
            elif key == "price":
                s["meals"][0]["debits"]["CW"] += 1
                s["subsistence"]["CW"] -= 1
            elif key == "mode":
                s["interned"][0]["mode"] = "SHARE"
            else:
                s["meals"].pop()
                s["subsistence"]["CW"] += 2
            with self.subTest(check=key),self.assertRaises(ValueError):
                posts.validate(s)

    def test_watch_is_confined_to_the_enrolled_ledger(self):
        from tests_land.test_field_campaign import field,start as legacy
        s = legacy().state
        s.update(watch={"l":{}})
        s["stats"]["l"]["toe"] -= 1
        with self.assertRaises(ValueError):
            field.validate(s)
        h = pending()
        send(h,"CW","DETAIL","r")
        for key,value in (("count",True),("spent","8"),("cohesion",999)):
            s = deepcopy(h.state)
            s["watch"]["r"][key] = value
            with self.subTest(key=key),self.assertRaises(ValueError):
                posts.validate(s)
