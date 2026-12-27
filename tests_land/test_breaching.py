"""Artificial tariffs and formation sizes. No source table is embedded."""
from copy import deepcopy
import unittest

from land import breaching, engine
from land.kernel import digest
from tests_land.test_accounts import RULES, unit
from tests_land.test_terrain import catalog


def source(*, escort=True, dummy=False, pool="tank", mode="COMMON", side="CW"):
    rules = dict(catalog(),mine={"friendly":[1,3],"friendly_engineer":[0,0],
                 "enemy":[7,"CPA"],"enemy_engineer":[2,3]},mine_bp=[0,5],hit=3,
                 escort_total=[7,8],escort_extra=3,voluntary_factor="4/3",nonmotor_max=9)
    marker = dict(at="field",terrain="clear",mine=True,known=False,decoy=dummy,
                  mine_owner="AX" if side=="CW" else "CW")
    parties = {"x":dict(pool=pool,steps=2,role="line",limit="30",own="0"),
               "y":dict(pool="foot",steps=2,role="line",limit="30",own="0")}
    if escort:
        parties["e"] = dict(pool="foot" if pool=="foot" else "mounted",
                            steps=3,role="engineer",limit="30",own="0")
    return dict(proof=digest("edge"),side=side,marker=marker,origin="clear",
                rates=rules,dp=RULES.copy(),parties=parties,
                ledger={k:unit(side=side) for k in parties},
                waves=[{"one":["x","e"] if escort else ["x"]},{"two":["y"]}],
                price=mode,dummy_loss="COMMON",remove="PHASE")


def game(v,seed=0):
    start = breaching.opening(v,expected=digest(v))
    return engine.Engine(breaching.name,start,seed)


def order(h,op="ENTER",*args):
    h.submit("m"+str(h.version),h.version,h.state["source"]["side"],op,list(args))


class BreachingTests(unittest.TestCase):
    def test_coinciding_vehicle_costs_use_actual_terrain(self):
        h = game(source())
        order(h,"ENTER","one")
        for key in ("x","e"):
            self.assertEqual(h.state["moved"][key],
                             dict(cp="8",bp="12",die=None,steps=2 if key=="x" else 3))
            self.assertEqual(h.state["ledger"][key]["spent"],"8")
        self.assertEqual(h.record()["cursor"],0)
        self.assertFalse(h.disposition().ranked)
        self.assertNotIn(["ENTER",["one"]],h.candidates("CW"))

    def test_inconsistent_foot_prices_are_separate(self):
        for policy,expected in (("CHART","5"),("MINE","6"),("ENGINEERS","7")):
            h = game(source(pool="foot",mode=policy))
            order(h,"ENTER","one")
            self.assertEqual(h.state["moved"]["x"]["cp"],expected)
        h = game(source(pool="foot"))
        self.assertEqual(h.observe("CW")["disputed"],["one"])
        self.assertNotIn(["ENTER",["one"]],h.candidates("CW"))

    def test_more_expensive_terrain_can_split_vehicle_prices(self):
        v = source()
        v["rates"]["terrain"]["clear"][1] = 6
        self.assertEqual(game(v).observe("CW")["disputed"],["one"])

    def test_unescorted_vehicle_charges_and_overrun(self):
        v = source(escort=False)
        v["ledger"]["x"].update(spent="2",transport=11)
        h = game(v)
        order(h,"ENTER","one")
        self.assertEqual(h.state["moved"]["x"]["cp"],"16")
        self.assertEqual(h.state["ledger"]["x"]["spent"],"18")
        self.assertEqual(h.state["ledger"]["x"]["cohesion"],-7)
        self.assertGreater(h.record()["cursor"],0)

    def test_foot_cannot_borrow_transport_allowance(self):
        v = source(escort=False,pool="foot")
        v["ledger"]["x"].update(spent="3",cpa=9,transport=30)
        v["parties"]["x"]["own"] = "2"
        with self.assertRaisesRegex(ValueError,"CP_UNIT"):
            game(v)
        v["ledger"]["x"]["transport"] = None
        h = game(v)
        order(h,"ENTER","one")
        self.assertEqual(h.state["ledger"]["x"]["cohesion"],-4)

    def test_entry_is_atomic_when_one_account_is_short(self):
        v = source()
        v["ledger"]["e"]["spent"] = "3"
        v["parties"]["e"]["limit"] = "10"
        h = game(v)
        before = h.record()
        with self.assertRaisesRegex(ValueError,"ILLEGAL_ORDER"):
            order(h,"ENTER","one")
        self.assertEqual(before,h.record())

    def test_unseen_dummy_and_real_give_identical_options(self):
        h,j = (game(source(dummy=d,escort=False)) for d in (True,False))
        self.assertEqual(h.observe("CW"),j.observe("CW"))
        self.assertEqual(h.candidates("CW"),j.candidates("CW"))
        self.assertTrue(h.observe("AX")["decoy"])
        self.assertNotIn("ledger",h.observe("AX"))
        order(h,"ENTER","one")
        self.assertEqual(h.state["phase"],"HELD")
        self.assertFalse(h.candidates("CW"))
        self.assertEqual(h.record()["cursor"],0)
        self.assertTrue(h.observe("CW")["decoy"])

    def test_dummy_exposed_without_rolling_and_replay(self):
        for policy,rolled in (("INERT",False),("EXPOSE",True)):
            v = source(dummy=True,escort=False)
            v["dummy_loss"] = policy
            h = game(v)
            order(h,"ENTER","one")
            self.assertEqual(bool(h.record()["cursor"]),rolled)
            self.assertEqual(h.state["phase"],"MOVE")
            cp = h.checkpoint()
            self.assertEqual(engine.restore(cp,expected=digest(cp)).state,h.state)

    def test_later_wave_cp_depends_on_removal_boundary(self):
        for mode,cost in (("SEGMENT","3"),("REVEAL","3"),("PHASE","10")):
            v = source(dummy=True)
            v["remove"] = mode
            h = game(v)
            order(h,"ENTER","one")
            self.assertEqual(h.state["ground"]["mine"],mode!="REVEAL")
            order(h,"CLOSE")
            order(h,"ENTER","two")
            self.assertEqual(h.state["moved"]["y"]["cp"],cost)
            order(h,"CLOSE")
            self.assertFalse(h.state["ground"]["mine"])
            self.assertEqual(h.state["phase"],"DONE")

    def test_unchosen_or_real_marker_is_not_removed(self):
        for dummy in (False,True):
            h = game(source(dummy=dummy))
            if not dummy:
                order(h,"ENTER","one")
            order(h,"CLOSE")
            order(h,"CLOSE")
            self.assertTrue(h.state["ground"]["mine"])

    def test_no_friendly_dummy_revelation_to_enemy(self):
        v = source(dummy=True)
        v["marker"]["mine_owner"] = "CW"
        h = game(v)
        order(h,"ENTER","one")
        self.assertEqual(h.state["moved"]["x"]["cp"],"5")
        self.assertNotIn("decoy",h.observe("AX"))
        self.assertEqual(h.record()["cursor"],0)

    def test_noneligible_escort_and_pooled_transport(self):
        for role in ("company","hq"):
            v = source(side="AX")
            v["parties"]["e"]["role"] = role
            with self.assertRaisesRegex(ValueError,"CP_UNIT"):
                game(v)
        v = source(escort=False,pool="trucks")
        v["parties"]["y"]["pool"] = "trucks"
        with self.assertRaisesRegex(ValueError,"CP_POOL"):
            game(v)

    def test_no_reuse_of_a_group_or_worker(self):
        v = source()
        v["waves"][1]["two"].append("e")
        with self.assertRaisesRegex(ValueError,"CP_GROUP"):
            game(v)
        v["waves"][1] = {"one":["y"]}
        with self.assertRaisesRegex(ValueError,"CP_GROUP"):
            game(v)

    def test_loss_one_per_pool_priced_once_both_sides(self):
        for side in ("CW","AX"):
            seen = set()
            for seed in range(18):
                v = source(side=side,pool="trucks",escort=False)
                v["parties"]["x"]["steps"] = 1
                h = game(v,seed)
                order(h,"ENTER","one")
                row = h.state["moved"]["x"]
                self.assertEqual(row["steps"],int(row["die"]<3))
                seen.add(row["steps"])
            self.assertEqual(seen,{0,1})

    def test_bad_rates_or_extra_authority(self):
        for key,val in (("escort_extra",False),("escort_total",[0,3]),("hit",7)):
            v = source()
            v["rates"][key]=val
            with self.assertRaisesRegex(ValueError,"CP_RATE"):
                game(v)
        v = source()
        v["ledger"]["x"]["secret"] = "not visible"
        with self.assertRaisesRegex(ValueError,"CP_LEDGER"):
            game(v)

    def test_no_reentry_after_forged_checkpoint(self):
        v = source()
        s = breaching.opening(v,expected=digest(v))
        forged = deepcopy(s)
        forged["ledger"]["x"]["cohesion"] = -9
        with self.assertRaisesRegex(ValueError,"CP_INITIAL"):
            engine.Engine(breaching.name,forged,0)
        v["remove"] = "SEGMENT"
        with self.assertRaisesRegex(ValueError,"CP_MANIFEST"):
            breaching.opening(v,expected=digest(s["source"]))

    def test_incapacitated_escort_cannot_authorize_others(self):
        v = source()
        v["ledger"]["e"]["cohesion"] = RULES["collapse"]
        h = game(v)
        self.assertEqual(h.candidates("CW"),[["CLOSE",[]]])

    def test_no_unverified_special_tank_or_truck_in_escort(self):
        for pool in ("trucks","tank"):
            v = source()
            v["parties"]["e"]["pool"] = pool
            with self.assertRaisesRegex(ValueError,"CP_UNIT"):
                game(v)

    def test_shared_removal_never_guesses_early_exit(self):
        v = source(dummy=True)
        v["remove"] = "COMMON"
        h = game(v)
        order(h,"ENTER","one")
        self.assertEqual(h.state["hold"],"UNRESOLVED_CP_REMOVAL")
        self.assertEqual(h.candidates("CW"),[])

    def test_friendly_hq_exemption_is_held(self):
        v = source()
        v["marker"]["mine_owner"] = "CW"
        v["parties"]["e"]["role"] = "hq"
        h = game(v)
        self.assertEqual(h.observe("CW")["disputed"],["one"])


def certified():
    v = source()
    return dict(proof=digest("sealed"),pair={"k":"piece","l":"second"},minimum=4,
                unit="k",face="piece",service="PRESENT",at=[3,1],
                marker=dict(v["marker"],known=True),
                visits=[["field",5,"0","0"],["field",4,"0","0"]],complete=True)


def check(v):
    return breaching.clearance(v,expected=digest(v))


class ClearanceTests(unittest.TestCase):
    def test_whole_stage_and_exact_threshold(self):
        v = certified()
        result = check(v)
        self.assertFalse(result["ground"]["mine"])
        self.assertTrue(v["marker"]["mine"])
        self.assertFalse(result["approved"])
        v["visits"][1][1] = 3
        self.assertEqual(check(v)["status"],"BELOW")

    def test_no_transfer_or_replacement_by_name(self):
        v = certified()
        for delta in ({"face":"second"},{"unit":"another"},{"pair":{"k":"piece","l":"piece"}}):
            with self.assertRaisesRegex(ValueError,"CP_CLEAR_ID"):
                check(v|delta)
        v["visits"][1][1] = 6
        with self.assertRaisesRegex(ValueError,"CP_CLEAR_INCREASE"):
            check(v)

    def test_left_and_returned_or_spent(self):
        v = certified()
        for observation,status in ((["away",4,"0","0"],"LEFT"),
                                   (["field",4,"1/2","0"],"MOVED"),
                                   (["field",4,"0","1"],"UNRESOLVED")):
            r = check(v|{"visits":[v["visits"][0],observation,v["visits"][1]]})
            self.assertEqual(r["status"],status)
            self.assertTrue(r["ground"]["mine"])

    def test_incomplete_or_unavailable(self):
        v = certified()
        for state in ("BEFORE","AWAY","LOST","HELD","UNRESOLVED"):
            self.assertEqual(check(v|{"service":state})["status"],"UNAVAILABLE")
        for d in ({"complete":False},{"at":[112,2]},{"visits":[]},
                  {"marker":dict(v["marker"],known=False)}):
            with self.assertRaises(ValueError):
                check(v|d)

    def test_voluntary_cap_counts_own_movement_only(self):
        v = source(escort=False,pool="foot")
        v["ledger"]["x"]["spent"] = "3"
        v["parties"]["x"]["own"] = "3"
        self.assertNotIn(["ENTER",["one"]],game(v).candidates("CW"))
        v["parties"]["x"]["own"] = "2"
        h = game(v)
        order(h,"ENTER","one")
        self.assertEqual(h.state["ledger"]["x"]["spent"],"13")
        self.assertEqual(h.state["ledger"]["x"]["cohesion"],-4)
        v["parties"]["x"]["own"] = "4"
        with self.assertRaisesRegex(ValueError,"CP_UNIT"):
            game(v)
