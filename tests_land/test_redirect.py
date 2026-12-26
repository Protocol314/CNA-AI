"""CF. Separate the phasing shot at an empty armor pool from hidden armor."""
import unittest

from land import engine,redirect as cf
from land.kernel import digest
from tests_land.test_assault_balance import setup,terms,run,count
from tests_land.test_encounter import send
from tests_land.test_fallback import reload


def unarmored(anti=19,reply=0,hit=0):
    v = setup(hit)
    del v["units"]["CWt"]
    v["units"]["CWi"].update(anti=reply,steps=3,close=3)
    v["units"]["AXt"]["anti"] = anti
    return v


def make(v=None,mode="ACTUAL",share=None,seed=4):
    if v is None:
        v = unarmored()
    ratio = [1,2] if share is None else share
    rates = terms()
    return engine.Engine(cf.name,cf.opening(v,rules=rates,mode=mode,ratio=ratio,
                         proof=digest([rates,ratio])),seed)


def finish(h,n=0,prefer="1AXt"):
    send(h,"AX","TRANSFER",n)
    menu = h.candidates("AX")
    if menu:
        k,args = max(menu,key=lambda row:row[1][0].get(prefer,0))
        send(h,"AX",k,*args)
    return h


class Redirect(unittest.TestCase):
    def test_different_point_scales_leave_participants_unchanged(self):
        for mode,cap,bonus in (("ACTUAL",1,8),("RAW",9,9)):
            h = run(make(mode=mode))
            self.assertEqual(h.state["phase"],"REDIRECT")
            self.assertEqual(h.candidates("AX"),[["TRANSFER",[j]] for j in range(cap+1)])
            self.assertFalse(h.candidates("CW"))
            self.assertEqual(count(h),0)
            finish(h,cap)
            r = h.state["report"]
            self.assertEqual(r["diff"]["raw_a"],12+bonus)
            self.assertEqual(r["remaining"],{"AX":4,"CW":2})
            self.assertEqual(r["survivors"]["AX"]["AXt"],3)
            self.assertEqual(h.state["raw_bonus"],bonus)
            self.assertEqual(count(h),4)
            self.assertFalse(h.candidates("AX"))
            self.assertEqual(h.state,reload(h).state)
            self.assertFalse(h.disposition().strict)

    def test_actor_can_decline_and_cannot_transfer_twice(self):
        h = run(make())
        finish(h,0)
        self.assertEqual(h.state["raw_bonus"],0)
        self.assertEqual(h.state["report"]["diff"]["raw_a"],12)
        self.assertEqual(h.state["report"]["charges"]["AXt"],6)
        old = h.checkpoint()
        with self.assertRaises(ValueError):
            send(h,"AX","TRANSFER",0)
        self.assertEqual(h.checkpoint(),old)

    def test_half_of_odd_actual_total_rounds_down(self):
        for raw,cap in ((3,0),(4,0),(11,0),(12,1),(20,1),(27,1),(28,2)):
            h = run(make(unarmored(raw)))
            self.assertEqual(h.state["offer"]["cap"],cap)
            self.assertEqual(h.candidates("AX")[-1],["TRANSFER",[cap]])

    def test_hidden_armor_does_not_allow_redirection(self):
        v = setup(0)
        h = run(make(v),{"CWt":[0,0]})
        self.assertEqual(h.state["front"]["battle"]["no_exposure"],["AX"])
        self.assertFalse(h.state["offer"])
        self.assertEqual(h.state["phase"],"DONE")
        self.assertEqual(count(h),4)
        self.assertEqual(h.state,reload(h).state)

    def test_other_target_and_mutual_absence_are_outside_scope(self):
        v = unarmored(reply=3)
        v["units"]["AXt"].update(role="line",armor=0)
        h = run(make(v),{"CWi":[1,2]})
        self.assertEqual(h.state["reason"],"UNRESOLVED_CF_BOTH")
        self.assertEqual(count(h),0)
        h = run(make(v),{"AXt":[0,2],"CWi":[1,2]})
        self.assertEqual(h.state["reason"],"UNRESOLVED_CF_BOTH")
        self.assertEqual(h.version,0)
        self.assertEqual(h.observe("AX")["reason"],"UNRESOLVED_CF_SCOPE")
        self.assertFalse(h.candidates("CW"))

    def test_reply_outside_profile_precedes_both_allocations_and_all_rolls(self):
        v = setup(1)
        v["units"]["AXt"].update(armor=0,role="line")
        h = run(make(v))
        self.assertEqual(h.state["reason"],"UNRESOLVED_CF_OTHER_TARGET")
        self.assertEqual(h.observe("AX")["reason"],"UNRESOLVED_CF_SCOPE")
        self.assertEqual(h.record()["cursor"],0)
        self.assertFalse(h.state["front"]["battle"]["assignments"])
        self.assertEqual(h.state,reload(h).state)

    def test_ambiguous_mutual_option_does_not_reveal_a_defense_order(self):
        v = unarmored(reply=4)
        v["units"]["AXt"].update(armor=0,role="line")
        a,b = [run(make(v),{"CWi":[n,2]}) for n in range(2)]
        self.assertEqual(a.checkpoint(),b.checkpoint())
        self.assertFalse(a.candidates("AX"))
        self.assertFalse(b.candidates("CW"))
        self.assertEqual(a.observe("AX"),b.observe("AX"))

    def test_compare_requires_an_explicit_model(self):
        h = run(make(mode="AGREED"))
        self.assertEqual(h.state["reason"],"UNRESOLVED_CF_SCALE")
        self.assertFalse(h.candidates("AX"))
        self.assertEqual(count(h),0)
        self.assertEqual(h.state,reload(h).state)
        with self.assertRaises(ValueError):
            make(mode="STRICT")

    def test_undeclared_order_and_illegal_transfer_are_atomic(self):
        h = make()
        old = h.checkpoint()
        with self.assertRaises(ValueError):
            send(h,"AX","TRANSFER",0)
        self.assertEqual(h.checkpoint(),old)
        run(h)
        for who,n in (("CW",1),("AX",True),("AX",-1),("AX",2)):
            old = h.checkpoint()
            with self.assertRaises(ValueError):
                send(h,who,"TRANSFER",n)
            self.assertEqual(h.checkpoint(),old)

    def test_no_change_to_sealed_enemy_assignments(self):
        h = run(make(unarmored(reply=4,hit=1)),{"CWi":[1,2]})
        self.assertNotIn("offer",h.observe("CW"))
        self.assertNotIn("CWi",str(h.observe("AX")))
        send(h,"AX","TRANSFER",1)
        self.assertNotIn("transfer",h.observe("CW"))
        self.assertNotIn("AXt",str(h.observe("CW")))
        self.assertEqual(h.observe("AX")["damage"],1)
        self.assertEqual(count(h),2)
        self.assertEqual(h.state,reload(h).state)
        self.assertFalse(h.candidates("CW"))

    def test_shooting_share_lost_protects_uncertain_conversion(self):
        h = run(make(unarmored(reply=4,hit=1)),{"CWi":[1,2]})
        finish(h,1,"0AXt")
        self.assertEqual(h.state["reason"],"UNRESOLVED_CF_TRANSFER_LOSS")
        self.assertEqual(h.state["losses"]["AX"],{"AXt":1})
        self.assertEqual(count(h),2)
        self.assertEqual(h.state,reload(h).state)

    def test_reply_kills_close_share_first(self):
        h = run(make(unarmored(reply=4,hit=1)),{"CWi":[1,2]})
        finish(h,1)
        r = h.state["report"]
        self.assertEqual(r["diff"]["raw_a"],16)
        self.assertEqual(r["remaining"]["AX"],3)
        self.assertEqual(r["wrecks"]["AXt"]["close"],1)
        self.assertEqual(count(h),6)
        self.assertEqual(h.state,reload(h).state)

    def test_transfer_does_not_resurrect_attack(self):
        h = run(make(unarmored(reply=6,hit=2)),{"AXi":[0,0],"CWi":[1,2]})
        finish(h,1)
        self.assertEqual(h.state["phase"],"RECHECK")
        self.assertEqual(h.state["report"]["case"],"ATTACK_LOST")
        self.assertFalse(h.state["report"]["diff"])
        self.assertEqual(count(h),2)
        self.assertEqual(h.state,reload(h).state)

    def test_unassigned_attack_cannot_be_manufactured(self):
        h = run(make(),{"AXt":[3,0],"AXi":[0,0]})
        finish(h,1)
        self.assertEqual(h.state["report"]["case"],"NO_ATTACK")
        self.assertEqual(h.state["phase"],"RECHECK")
        self.assertEqual(count(h),0)

    def test_combine_origins_before_rounding(self):
        v = unarmored(6)
        v["units"]["AXi"].update(anti=6,origin="flank")
        h = run(make(v),{"AXi":[1,1]})
        self.assertEqual(h.state["offer"]["raw"],12)
        self.assertEqual(h.state["offer"]["cap"],1)
        finish(h,1)
        self.assertEqual(h.state["report"]["diff"]["raw_a"],18)
        self.assertEqual(h.state["report"]["charges"]["AXi"],6)
        self.assertEqual(h.state,reload(h).state)

    def test_different_active_role_keeps_the_choice(self):
        v = unarmored() | dict(active="CW")
        for u in v["units"].values():
            u["side"] = "CW" if u["side"] == "AX" else "AX"
        h = run(make(v))
        self.assertFalse(h.candidates("AX"))
        send(h,"CW","TRANSFER",1)
        send(h,"CW","ABSORB",h.candidates("CW")[0][1][0])
        self.assertEqual(h.state["report"]["diff"]["raw_a"],20)
        self.assertEqual(h.state,reload(h).state)

    def test_shape_denominator_and_source_hash(self):
        for ratio in ([],[True,2],[1,0],[2,1],[1,1],[1,2,3],[3,4],[1,3]):
            with self.assertRaises(ValueError):
                make(share=ratio)
        with self.assertRaises(ValueError):
            cf.opening(unarmored(),rules=terms(),mode="RAW",ratio=[1,2],proof="fake")

    def test_infeasible_menu_is_blocked_before_exposure(self):
        h = run(make(unarmored(3000),mode="RAW"))
        self.assertEqual(h.state["reason"],"UNRESOLVED_CF_WINDOW")
        self.assertFalse(h.candidates("AX"))
        self.assertEqual(count(h),0)

    def test_order_and_damage_integrity(self):
        h = finish(run(make()),1)
        for k,new in (("raw_bonus",0),("extra",[]),("orders",[]),("report",{}),
                      ("transfer",None),("reply_damage",True),("mode","RAW")):
            with self.subTest(k=k),self.assertRaises(ValueError):
                cf.validate(h.state | {k:new})
        with self.assertRaises(ValueError):
            engine.Engine(cf.name,h.state,4)
