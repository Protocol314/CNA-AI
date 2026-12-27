"""CZ. A one-ship detachment branches only from a verified assignment window."""
from copy import deepcopy
import unittest

from land import engine,landing as m
from land.kernel import digest
from tests_land.test_naval import act as ship_order,scene as ships,start as fleet,turn
from tests_land.test_commando import route


def parent(os=4,*,early=False,raid=False,**kw):
    h = fleet(ships(**kw))
    for i in range(1,os):
        turn(h,raid and i==os-2)
    if not early:
        ship_order(h,"WAIT")
    return h.checkpoint()


def job(kind="LAY",**kw):
    v = route()
    return dict(proof=digest("fixture"),kind=kind,effect="COMMON",site="bay",motor=False,
                home_since=1,terrain=2 if kind=="LAY" else 0,mp=17,cpa=v["rules"]["base"],
                forced=False,loss=0,toe=4,maximum=5,reserve=5,trained=0,
                mission={k:v[k] for k in ("dates","previous","stages","air")} if kind=="SAS" else None,
                rules=v["rules"]|dict(sea_block=8))|kw


def start(v=None,cp=None):
    cp,v = cp or parent(),v or job()
    return m.from_fleet(cp,v,expected=digest([cp,v]))


def act(h,op,*args):
    h.submit("l"+str(h.version),h.version,"AX" if op=="HIT" else "CW",op,list(args))


def struck(n=5):
    return parent(hits=[dict(ship="a",at="bay",damage=n,stage=4,kind="air")])


class LandingTests(unittest.TestCase):
    def test_continuation_preserves_raid_random_stream(self):
        p = parent(raid=True)
        reference = engine.restore(p,expected=digest(p))
        ship_order(reference,"ASSIGN","a","bay")
        ship_order(reference,"RECALL")
        child = start(cp=p)
        act(child,"EMBARK","a")
        self.assertEqual(reference.state,child.state["navy"])
        self.assertEqual(reference.record()["events"][-1]["draws"],child.record()["events"][0]["draws"])
        self.assertEqual(reference.record()["cursor"],child.record()["cursor"])
        with self.assertRaises(ValueError):
            engine.Engine(m.name,child.checkpoint()["start"],p["seed"]+1)

    def test_prior_draws_are_never_reused(self):
        h = fleet(ships(raid=[0]*4),seed=0)
        turn(h,True)
        turn(h)
        turn(h)
        ship_order(h,"WAIT")
        p = h.checkpoint()
        child = start(job("SAS"),p)
        act(child,"EMBARK","a")
        act(child,"RAID")
        self.assertEqual(child.record()["events"][-1]["draws"][0]["index"],h.record()["cursor"])
        cp = child.checkpoint()
        self.assertEqual(engine.restore(cp,expected=digest(cp)).record(),child.record())

    def test_enemy_rounding_is_not_revealed_by_landing_status(self):
        a = job("SAS")
        a["mission"]["air"] = {"unit":{"type":1}}
        h,g = start(a),start(job("SAS"))
        for game in (h,g):
            act(game,"EMBARK","a")
            act(game,"RAID")
        self.assertNotEqual(h.state["phase"],g.state["phase"])
        for side in ("CW","AX"):
            self.assertEqual(h.observe(side),g.observe(side))
            self.assertEqual(h.candidates(side),g.candidates(side))

    def test_release_retains_escort_and_discards_dead_supply(self):
        for loss in (0,4):
            v = job("SAS",loss=loss)
            v["mission"]["stages"][0].update(escort="patrol",after=7)
            h = start(v)
            act(h,"EMBARK","a")
            act(h,"RAID")
            cp = h.checkpoint()
            receipt = m.release(cp,expected=digest(cp))
            self.assertEqual(receipt["hidden"],not loss)
            self.assertEqual(receipt["escort"],None if loss else "patrol")
            self.assertEqual(receipt["supplied"],[] if loss else [4,5])
            self.assertEqual(receipt["spent"],16)
        h = start(job(loss=4))
        act(h,"EMBARK","a")
        self.assertEqual(h.state["supplied"],[])

    def test_verified_assignment_and_exact_home_turn(self):
        h = start()
        self.assertEqual(h.candidates("CW"),[["EMBARK",[k]] for k in "abc"]+[["CANCEL",[]]])
        self.assertEqual(start(job(home_since=2)).candidates("CW"),[["CANCEL",[]]])
        self.assertEqual(start(cp=parent(3)).candidates("CW"),[["CANCEL",[]]])
        self.assertEqual(start(job(home_since=1),parent(5)).candidates("CW"),h.candidates("CW"))

    def test_no_mismatched_or_partial_parent(self):
        p = parent()
        with self.assertRaises(ValueError):
            m.from_fleet(p,job(),expected=digest(p))
        with self.assertRaises(ValueError):
            start(cp=parent(early=True))
        h = engine.restore(p,expected=digest(p))
        ship_order(h,"ASSIGN","c","HOME")
        with self.assertRaises(ValueError):
            start(cp=h.checkpoint())
        p["record"]["events"][-1]["actor"] = "CW"
        with self.assertRaises(ValueError):
            start(cp=p)

    def test_trucks_and_unavailable_locations(self):
        self.assertEqual(start(job(motor=True)).candidates("CW"),[["CANCEL",[]]])
        h = start(job(site="far"))
        self.assertEqual(h.candidates("CW"),[["CANCEL",[]]])
        cfg = ships()["sea"]
        cfg["bay"]["coastal"] = False
        self.assertEqual(start(cp=parent(sea=cfg)).candidates("CW"),[["CANCEL",[]]])

    def test_distant_motor_and_failed_embark_are_atomic(self):
        h = start(job(cpa=5))
        self.assertEqual(h.observe("CW")["held"],"UNRESOLVED_CZ_EXCESS")
        with self.assertRaises(ValueError):
            act(h,"EMBARK","a")
        self.assertEqual(h.version,0)
        act(h,"CANCEL")
        self.assertEqual(h.state["phase"],"CANCELLED")
        self.assertEqual(h.state["navy"]["phase"],"ASSIGN")

    def test_no_ship_on_remote_duty(self):
        h = fleet(ships(),remote=["b"])
        for _ in range(3):
            turn(h)
        ship_order(h,"WAIT")
        g = start(cp=h.checkpoint())
        self.assertNotIn(["EMBARK",["b"]],g.candidates("CW"))
        self.assertIn(["EMBARK",["a"]],g.candidates("CW"))

    def test_lay_fraction_is_not_substituted(self):
        cfg = ships()["sea"]
        cfg["bay"]["distance"] = 17
        h = start(cp=parent(sea=cfg))
        self.assertEqual(h.observe("CW")["held"],"UNRESOLVED_AU_LAY_SEA_ROUNDING")
        self.assertEqual(h.candidates("CW"),[["CANCEL",[]]])

    def test_no_exposure_leaks_until_the_ship_is_assigned(self):
        aboard,lost = start(),start(cp=struck())
        for side in ("AX","CW"):
            self.assertEqual(aboard.candidates(side),lost.candidates(side))
            self.assertEqual(aboard.observe(side),lost.observe(side))
        act(lost,"EMBARK","a")
        self.assertEqual(lost.state["navy"]["board"]["ships"]["a"]["gun"],0)
        self.assertEqual(lost.state["phase"],"UNRESOLVED")
        self.assertEqual(lost.state["held"],"UNRESOLVED_CZ_ADDENDUM")
        self.assertIsNone(lost.state["toe"])
        self.assertEqual(lost.candidates("CW"),[])

    def test_addendum_and_loss_before_landing(self):
        for kind in ("SAS","LAY"):
            h = start(job(kind,effect="ADDENDUM"),struck())
            act(h,"EMBARK","a")
            self.assertEqual(h.state["phase"],"SUNK")
            self.assertEqual(h.state["toe"],0)
            self.assertEqual(h.state["spent"],0)
            self.assertIsNone(h.state["raid"])
            self.assertEqual(h.record()["cursor"],0)

    def test_charge_by_hex_plus_terrain_and_supply_duration(self):
        h = start(cp=struck(1))
        act(h,"EMBARK","a")
        self.assertEqual(h.state["spent"],6)
        self.assertEqual(h.state["supplied"],[4,5])
        self.assertEqual(h.state["phase"],"SHORE")
        self.assertEqual(h.state["navy"]["board"]["ships"]["a"]["gun"],4)
        act(h,"STAY")
        self.assertEqual(h.state["phase"],"LANDED")
        self.assertEqual(h.state["sortie"]["at"],"bay")
        self.assertEqual(h.candidates("CW"),[])

    def test_retreat_immediate_return_no_earned_rest_or_extra_debt(self):
        for forced in (False,True):
            h = start(job(forced=forced))
            act(h,"EMBARK","b")
            self.assertEqual(["STAY",[]] in h.candidates("CW"),not forced)
            act(h,"RETURN")
            self.assertEqual(h.state["phase"],"HOME")
            self.assertEqual(h.state["retreated"],forced)
            u = h.state["sortie"]
            self.assertEqual([u[k] for k in ("at","sea","debt","progress")],["HOME",0,2,0])
            self.assertEqual(h.state["spent"],6)
            self.assertEqual(h.state["supplied"],[])

    def test_lay_reserves_only_after_return(self):
        h = start(job(trained=4,loss=2))
        act(h,"EMBARK","a")
        self.assertNotIn(["REFIT",[1]],h.candidates("CW"))
        act(h,"RETURN")
        self.assertEqual(h.candidates("CW"),[["REFIT",[0]],["REFIT",[1]],["REFIT",[2]]])
        act(h,"REFIT",2)
        self.assertEqual((h.state["toe"],h.state["reserve"]),(4,1))
        self.assertEqual(h.state["phase"],"HOME")

    def test_no_return_if_ground_detachment_destroyed(self):
        h = start(job(loss=4,trained=15))
        act(h,"EMBARK","a")
        self.assertEqual(h.state["phase"],"LOST")
        self.assertEqual(h.state["sortie"]["at"],"bay")
        self.assertEqual(h.candidates("CW"),[])

    def test_salvage_not_available_for_expired_training(self):
        h = start(job(trained=3,loss=2))
        act(h,"EMBARK","a")
        act(h,"RETURN")
        self.assertEqual(h.candidates("CW"),[])
        self.assertEqual((h.state["toe"],h.state["reserve"]),(2,5))

    def test_sas_is_routed_once_by_ship_points_rounded_up(self):
        h = start(job("SAS"),parent(1))
        act(h,"EMBARK","a")
        self.assertEqual(h.state["phase"],"RAID")
        self.assertEqual(h.state["spent"],6)
        self.assertEqual(h.state["supplied"],[1,2])
        self.assertEqual(h.candidates("CW"),[["PASS",[]],["RAID",[]]])
        act(h,"RAID")
        self.assertEqual(h.state["spent"],9)
        self.assertEqual(h.state["raid"]["last"],0)
        self.assertEqual(h.record()["cursor"],1)
        self.assertEqual(h.state["phase"],"LANDED")
        self.assertEqual(h.candidates("CW"),[])

    def test_no_resupply_or_charge_a_second_time_on_pass(self):
        h = start(job("SAS",mp=8))
        act(h,"EMBARK","b")
        self.assertEqual(h.state["spent"],2)
        act(h,"PASS")
        self.assertEqual(h.state["spent"],2)
        self.assertEqual(h.record()["cursor"],0)

    def test_raid_and_landing_compete_for_port_not_same_target(self):
        cp = parent(raid=True)
        h = start(cp=cp)
        act(h,"EMBARK","a")
        while h.state["phase"]=="LOSS":
            self.assertNotIn(["HIT",["a"]],h.candidates("AX"))
            act(h,"HIT",h.candidates("AX")[0][1][0])
        self.assertEqual(h.state["phase"],"SHORE")
        self.assertEqual(h.state["navy"]["strike"]["os"],4)

    def test_no_choice_leak_for_disputed_raid(self):
        p = parent(raid=True,timing="COMMON",delay=[2,3],end=7)
        h = start(cp=p)
        self.assertEqual(h.candidates("CW"),start(cp=parent()).candidates("CW"))
        act(h,"EMBARK","c")
        self.assertEqual(h.state["phase"],"UNRESOLVED")
        self.assertEqual(h.state["held"],"UNRESOLVED_CY_DELAY")
        self.assertEqual(h.record()["cursor"],0)

    def test_recorded_landing_cannot_resume_twice(self):
        h = start(job("SAS"))
        act(h,"EMBARK","a")
        cp = h.checkpoint()
        other = engine.restore(cp,expected=digest(cp))
        for game in (h,other):
            act(game,"RAID")
        self.assertEqual(h.record(),other.record())
        with self.assertRaises(ValueError):
            engine.Engine(m.name,h.state,1)
        altered = deepcopy(cp)
        altered["record"]["events"][0]["args"][0] = "b"
        with self.assertRaises(ValueError):
            engine.restore(altered,expected=digest(altered))

    def test_release_uses_returned_position_without_erasing_exposure(self):
        h = start(job(forced=True),struck(2))
        act(h,"EMBARK","a")
        cp = h.checkpoint()
        with self.assertRaisesRegex(ValueError,"CZ_PENDING"):
            m.release(cp,expected=digest(cp))
        act(h,"RETURN")
        cp = h.checkpoint()
        ticket = m.release(cp,expected=digest(cp))
        self.assertEqual(ticket["board"]["orders"]["a"],"HOME")
        self.assertEqual(ticket["board"]["ships"]["a"]["gun"],3)
        self.assertEqual(ticket["board"]["ships"]["a"]["debt"],2)
        self.assertTrue(ticket["retreated"])
        self.assertEqual(h.state["navy"]["board"]["orders"]["a"],"bay")
        with self.assertRaises(ValueError):
            m.release(cp,expected=digest("unknown"))

    def test_disputed_sas_raid_cannot_report_a_clean_landing(self):
        v = job("SAS")
        v["mission"]["air"] = {"unit":{"type":1}}
        h = start(v)
        act(h,"EMBARK","a")
        act(h,"RAID")
        self.assertEqual(h.state["phase"],"UNRESOLVED")
        cp = h.checkpoint()
        with self.assertRaisesRegex(ValueError,"CZ_PENDING"):
            m.release(cp,expected=digest(cp))

    def test_capacity_and_state_provenance(self):
        h = start()
        act(h,"EMBARK","a")
        for changes in (dict(spent=0),dict(supplied=[]),dict(toe=0),dict(carrier="b")):
            with self.assertRaises(ValueError):
                m.validate(h.state|changes)

    def test_invalid_combinations(self):
        p = parent()
        for v in (job(loss=5),job(effect="UNKNOWN"),job(home_since=6),job(terrain=-1),
                  job("SAS",mission=None),job("SAS",terrain=1),job("SAS",forced=True),
                  job("SAS",mission=job("SAS")["mission"]|dict(stages=route(2)["stages"])),job("LAY",mission=route())):
            with self.assertRaises(ValueError):
                start(v,p)
