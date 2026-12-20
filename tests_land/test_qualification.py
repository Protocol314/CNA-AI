"""BG. A completed fixture cannot certify its own campaign or record."""
import unittest
from dataclasses import FrozenInstanceError

from land import campaign, engine, rail, replay_audit, replay_outcome, scenarios, short_game
from land.kernel import Session, digest
from land.qualification import abstract, category
from tests_land.test_campaign import setup, stage
from tests_land.test_rail import start, book
from tests_land.test_short_game import setup as short
from tests_land.test_victory import config, unit, stock, judge


class Scope(unittest.TestCase):
    def test_all_known_domains_have_distinct_scopes(self):
        from collections import Counter
        self.assertEqual(set(engine.packages()),replay_audit.DOMAINS)
        self.assertEqual(Counter(map(category,engine.packages())),
                         dict(COMPONENT=24,SHORT_CLOCK=1,SHORT_SETUP=1,SETUP=1,
                              OPERATION=1,RETURN=1,CAMPAIGN_SAMPLE=1,SHORT=1))
        for value in (None,True,[], "campaign","BD/campaign-v2","BG/FULL-STRICT"):
            with self.assertRaises(ValueError):
                category(value)

    def test_variant_selection_does_not_run_or_mix_modules(self):
        self.assertEqual({k:abstract(k) for k in scenarios.MODES},
                         dict(LAND=(32,),LAND_AIR=(47,),LAND_LOGISTICS=(58,),COMBINED=()))
        for value in (0,[],None,"FULL-STRICT","32","COMBINED "):
            with self.assertRaises(ValueError):
                abstract(value)

    def test_abstract_deployment_and_combined_scenario(self):
        from land import deployment
        for mode in scenarios.MODES:
            fixture = short(mode=mode)
            h = engine.Engine(deployment.name,fixture["setup"],7)
            info = h.disposition()
            self.assertEqual((info.scope,info.variants),("SHORT_SETUP",abstract(mode)))
            self.assertFalse(info.ranked or info.strict)
            if mode != "COMBINED":
                with self.assertRaisesRegex(ValueError,"BE_SEPARATION"):
                    short_game.opening(**fixture)

    def test_unassessed_short_end_is_separate(self):
        h = engine.Engine(short_game.name,short_game.opening(**short()),3)
        self.assertTrue(h.integrated)
        for _ in range(4):
            stage(h)
        result = h.disposition()
        self.assertEqual((result.scope,result.outcome,result.variants),("SHORT","UNRESOLVED",()))
        self.assertFalse(result.ranked or result.strict)
        self.assertEqual(result.access,"UNRESTRICTED")

    def test_disposition_does_not_change_a_running_game(self):
        h = engine.Engine(campaign.name,campaign.opening(**setup()),3)
        stage(h)
        frozen = h.checkpoint()
        result = h.disposition()
        self.assertEqual((result.scope,result.outcome),("CAMPAIGN_SAMPLE","RUNNING"))
        with self.assertRaises(FrozenInstanceError):
            result.ranked = True
        self.assertEqual(h.checkpoint(),frozen)
        other = engine.restore(frozen,expected=digest(frozen))
        self.assertEqual(result,other.disposition())
        self.assertNotIn("disposition",h.observe("AX"))

    def test_zero_command_terminal_excluded(self):
        c = setup(ax="f",cw="a")
        c["spec"]["outcome"]["config"]["rules"]["first"] = 1
        h = engine.Engine(campaign.name,campaign.opening(**c),7)
        self.assertEqual((h.version,h.disposition().outcome),(0,"AUTOMATIC"))
        self.assertFalse(h.disposition().ranked or h.disposition().strict)
        self.assertFalse(h.candidates("AX") or h.candidates("CW"))

    def test_profile_and_added_fields_fail_closed(self):
        s = start()
        for name in ("strict","ranked","abstract","status","profile","record"):
            with self.assertRaises(ValueError):
                engine.Engine(rail.name,s | {name:True},3)
        for value in ("FULL-STRICT","DEV-SHORT",[],True,None):
            with self.assertRaises(ValueError):
                engine.Engine(rail.name,s,1,profile=value)

    def test_done_or_traveled_rail_requires_a_replay(self):
        s = start()
        with self.assertRaises(ValueError):
            engine.Engine(rail.name,s | {"done":True},3)
        h = Session(rail,s)
        book(h,"a","c")
        with self.assertRaises(ValueError):
            engine.Engine(rail.name,h.state,3)
        h = engine.Engine(rail.name,s,1)
        book(h,"a","c")
        bundle = h.checkpoint()
        self.assertEqual(engine.restore(bundle,expected=digest(bundle)).disposition().scope,"COMPONENT")

    def test_component_never_inherits_terminal_or_score(self):
        from land.qualification import assess
        for k in engine.packages():
            if category(k) == "COMPONENT":
                review = assess(k,dict(status="TERMINAL",ranked=True,strict=True,profile="FULL-STRICT"))
                self.assertEqual(review.outcome,"ISOLATED")
                self.assertFalse(review.ranked or review.strict)

    def test_relabelled_replay_with_recomputed_hash(self):
        h = engine.Engine(campaign.name,campaign.opening(**setup()),7)
        bundle = h.checkpoint()
        for patch in (dict(strict=True),dict(profile="FULL-STRICT"),dict(domain=short_game.name)):
            forged = bundle | patch
            with self.assertRaises(ValueError):
                engine.restore(forged,expected=digest(forged))


class FinalBoundary(unittest.TestCase):
    def test_automatic_on_last_stage_precedes_normal(self):
        for pieces,held,winner in (({},False,"CW"),({k:unit(k) for k in "abc"},True,"AX")):
            c = config()
            for log in (None,stock()):
                value = judge(c,pieces,[111,3],held,True,log)
                self.assertEqual((value["reason"],value["winner"]),("AUTOMATIC",winner))
                self.assertIsNone(value["tally"])
                self.assertEqual(value,replay_outcome.decision(c,pieces,[111,3],held,True,log)[1])

    def test_end_tie_and_unresolved_simultaneous(self):
        c,log = config(),stock()
        value = judge(c,{"u":unit("a")},[111,3],False,True,log)
        self.assertEqual((value["reason"],value["level"]),("NORMAL","DRAW"))
        self.assertFalse(value["strict"])
        both = {k:unit(k,kind="support") for k in "abc"}
        for check in (judge,replay_outcome.decision):
            with self.assertRaisesRegex(ValueError,"UNRESOLVED_BB_SIMULTANEOUS"):
                check(c,both,[111,3],True,True,log)

class Admission(unittest.TestCase):
    def test_raw_session_cannot_restart_completed_rail(self):
        with self.assertRaises(ValueError):
            Session(rail,start() | {"done":True})

    def test_forged_outcome_is_not_echoed(self):
        from land.qualification import assess
        for k in ("BC/vehicle-return-v1","BD/campaign-v1","BC/linked-os-v1"):
            with self.assertRaises(ValueError):
                assess(k,dict(profile="DEV-CAMPAIGN",status="FULL-STRICT"))
