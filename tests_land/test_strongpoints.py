"""CQ. Fictional levels, shifts, counter identifiers and engagement types."""
from copy import deepcopy
import unittest

from land import strongpoints
from land.kernel import digest
from tests_land.test_encounter import tables


def ground(at,owner=None,**kw):
    return dict(at=at,fort=0,city=False,armor=False,known=True,
                mine=owner is not None,mine_owner=owner,decoy=False)|kw


def engagement(side="AX",level=2,city=False):
    r = dict(engineer=2,mine=3,pin_level=4,fort_limit=2,
             fort={"1":dict(barrage=-2,anti=-1,close=-3),
                   "2":dict(barrage=-4,anti=-3,close=-5),
                   "4":dict(barrage=-4,anti=-4,close=-7)},
             text_close={"2":-6},land={"clear":[0,0,0],"city":[0,0,0],"rough":[-3,-2,-2]},
             edges={"ridge":[0,-2,-2],"up":[0,-1,-3],"down":[0,-1,1],
                    "cliff_up":[0,None,-4],"cliff_down":[0,-3,2],"wadi":[0,0,-1]})
    return dict(proof=digest("sealed"),rules=r,active=side,
                target=ground("a",fort=level,city=city),origins=[ground("b")],
                assault={"unit":"b"},support={},profile="COMMON",combination="COMMON",
                land="city" if city else "clear",ways={})


def evaluate(v):
    return strongpoints.compare(v,expected=digest(v))


def helper(**kw):
    return dict(at="b",role="engineer",side="AX",pinned=False,attached="unit")|kw


class ProtectionTests(unittest.TestCase):
    def test_isolate_close_dispute(self):
        v = engagement()
        s = evaluate(v)
        self.assertEqual(s["shift"],dict(barrage=-4,anti=-3,close=None))
        self.assertFalse(s["ignore_pin"])
        self.assertFalse(s["approved"])
        self.assertEqual(evaluate(v|{"profile":"TEXT"})["shift"]["close"],-6)
        self.assertEqual(evaluate(v|{"profile":"CHART"})["shift"]["close"],-5)

    def test_only_city_armor_receives_barrage_protection(self):
        v = engagement()
        v["target"].update(armor=True)
        self.assertEqual(evaluate(v)["shift"]["barrage"],0)
        v["target"].update(city=True)
        v["land"] = "city"
        self.assertEqual(evaluate(v)["shift"]["barrage"],-4)

    def test_pin_is_effective_below_top_level(self):
        v = engagement(level=4,city=True)
        self.assertTrue(evaluate(v)["ignore_pin"])
        v["target"].update(fort=2)
        self.assertFalse(evaluate(v)["ignore_pin"])
        v["target"].update(fort=0)
        self.assertEqual(evaluate(v)["shift"],dict(barrage=0,anti=0,close=0))

    def test_no_fort_larger_than_limit_or_missing_row(self):
        for v in (engagement(level=4),engagement(level=5,city=True),engagement(level=3,city=True)):
            with self.assertRaises(ValueError):
                evaluate(v)

    def test_attached_worker_offers_one_optional_shift(self):
        v = engagement(level=1)
        v["support"] = {"e":helper(),"f":helper(role="hq_engineer")}
        s = evaluate(v)
        self.assertEqual(s["shift"]["close"],-3)
        self.assertEqual(s["assisted"],-1)
        self.assertEqual(s["eligible"],["e","f"])
        self.assertEqual(s["shift"]["anti"],-1)

    def test_works_crew_or_pinned_or_unattached(self):
        for changes in (dict(role="company"),dict(role="road"),dict(role="rail"),dict(role="hq"),
                        dict(pinned=True),dict(attached=None)):
            v = engagement(level=1)
            v["support"]["e"] = helper(**changes)
            self.assertIsNone(evaluate(v)["assisted"])

    def test_no_support_for_unfortified_or_major_city(self):
        for city,level in ((False,0),(True,1),(True,4)):
            v = engagement(level=level,city=city)
            v["support"]["e"] = helper()
            self.assertIsNone(evaluate(v)["assisted"])

    def test_no_forged_support(self):
        for label,worker in (("unit",helper()),("e",helper(side="CW")),
                             ("e",helper(attached="ghost")),("e",helper(at="c")),
                             ("e",helper(pinned=0))):
            v = engagement(level=1)
            v["support"][label] = worker
            with self.assertRaises(ValueError):
                evaluate(v)

    def test_target_only_disagreement_independent_of_close(self):
        v = engagement(level=1)
        v["target"] = ground("a","CW",fort=1)
        self.assertEqual(evaluate(v)["shift"],dict(barrage=-2,anti=None,close=-6))
        self.assertEqual(evaluate(v|{"profile":"TEXT"})["shift"]["anti"],-1)
        self.assertEqual(evaluate(v|{"profile":"CHART","combination":"EXTRA"})["shift"]["anti"],-4)

    def test_mine_not_counted_twice_and_barrage_never_affected(self):
        for side,foe in (("AX","CW"),("CW","AX")):
            v = engagement(side,1)
            v["origins"] = [ground("b",foe),ground("c",foe)]
            v["assault"]["other"] = "c"
            self.assertIsNone(evaluate(v)["shift"]["anti"])
            v["combination"] = "EXTRA"
            one = evaluate(v)
            v["target"] = ground("a",foe,fort=1)
            self.assertEqual(one["shift"],evaluate(v)["shift"])
            self.assertEqual(one["shift"],dict(barrage=-2,anti=-4,close=-6))

    def test_only_friendly_or_known_dummy(self):
        v = engagement(level=1)
        v["origins"] = [ground("b","AX")]
        v["target"] = ground("a","CW",decoy=True,fort=1)
        self.assertEqual(evaluate(v)["shift"],dict(barrage=-2,anti=-1,close=-3))

    def test_mixed_origins_and_sufficient_target(self):
        v = engagement(level=1)
        v["origins"] = [ground("b","CW"),ground("c")]
        v["assault"]["other"] = "c"
        self.assertEqual(evaluate(v)["shift"],dict(barrage=-2,anti=None,close=None))
        v["target"] = ground("a","CW",fort=1)
        self.assertEqual(evaluate(v)["shift"],dict(barrage=-2,anti=None,close=-6))
        self.assertEqual(evaluate(v|{"profile":"CHART","combination":"EXTRA"})["shift"]["anti"],-4)

    def test_hidden_truth_never_changes_publicly_decidable_effects(self):
        v = engagement(level=1)
        for where in ("origin","target"):
            a = deepcopy(v)
            if where=="origin":
                a["origins"] = [ground("b","CW",known=False)]
                field = a["origins"][0]
            else:
                a["target"] = field = ground("a","CW",known=False,fort=1)
            real = evaluate(a)
            field["decoy"] = True
            dummy = evaluate(a)
            self.assertEqual(real,dummy)
            self.assertEqual(real["shift"],dict(barrage=-2,anti=None,close=None))

    def test_already_covered_unknown_target_has_no_marginal_effect(self):
        v = engagement(level=1)
        v["target"] = ground("a","CW",known=False,fort=1)
        v["origins"] = [ground("b","CW")]
        self.assertEqual(evaluate(v|{"combination":"EXTRA"})["shift"],dict(barrage=-2,anti=-4,close=-6))

    def test_overlapping_or_unrepresented_origins(self):
        v = engagement(level=1)
        for way in ([ground("a")],[ground("b"),ground("b")],[ground("b"),ground("c")],[]):
            with self.assertRaises(ValueError):
                evaluate(v|{"origins":way})

    def test_bad_values_and_altered_manifest(self):
        v = engagement(level=1)
        old = digest(v)
        v["target"]["armor"] = True
        with self.assertRaisesRegex(ValueError,"CQ_MANIFEST"):
            strongpoints.compare(v,expected=old)
        for k,value in (("mine",True),("pin_level",False),("engineer",-1),("text_close",{"1":True})):
            with self.assertRaises(ValueError):
                evaluate(v|{"rules":v["rules"]|{k:value}})

    def test_protection_choice_vs_cumulative(self):
        v = engagement(level=1)
        v["land"] = "rough"
        s = evaluate(v)
        self.assertEqual(s["shift"],dict(barrage=-3,anti=-2,close=-5))
        v["target"]["armor"] = True
        self.assertEqual(evaluate(v)["shift"]["barrage"],-3)
        v["origins"] = [ground("b","CW")]
        self.assertEqual(evaluate(v|{"combination":"BEST"})["shift"]["anti"],-3)
        self.assertEqual(evaluate(v|{"combination":"EXTRA"})["shift"]["anti"],-5)

    def test_ridge_blocks_fire_until_crossed(self):
        v = engagement(level=1)
        v["land"] = "rough"
        v["ways"] = {"b":[["ridge"],""]}
        s = evaluate(v)
        self.assertEqual(s["fire"],"FORBIDDEN")
        self.assertEqual(s["shift"],dict(barrage=-3,anti=None,close=-7))
        v["ways"]["b"][1] = "road"
        self.assertEqual(evaluate(v)["shift"],dict(barrage=-3,anti=-4,close=-7))

    def test_cliff_down_needs_track_and_up_never_permits_anti(self):
        v = engagement(level=0)
        for feature,way,want in (("cliff_down","road",None),("cliff_down","track",-3),
                                 ("cliff_up","track",None),("down","",None),
                                 ("down","road",-1),("ridge","rail",None)):
            v["ways"] = {"b":[[feature],way]}
            self.assertEqual(evaluate(v)["shift"]["anti"],want)

    def test_distinct_assault_origins_compatible_and_conflicting(self):
        v = engagement(level=1)
        v["origins"].append(ground("c"))
        v["assault"]["other"] = "c"
        v["ways"] = {"b":[["ridge"],"road"],"c":[["ridge"],"road"]}
        self.assertEqual(evaluate(v)["shift"],dict(barrage=-2,anti=-3,close=-5))
        v["ways"]["c"] = [["up"],""]
        self.assertEqual(evaluate(v)["fire"],"SPLIT")
        self.assertIsNone(evaluate(v)["shift"]["close"])
        v["ways"]["b"] = [["down"],"road"]
        self.assertEqual(evaluate(v)["shift"],dict(barrage=-2,anti=-2,close=-5))

    def test_two_features_on_one_edge(self):
        v = engagement(level=0)
        v["ways"] = {"b":[["wadi","up"],""]}
        self.assertEqual(evaluate(v)["shift"],dict(barrage=0,anti=-1,close=-4))
        for invalid in ({"c":[["ridge"],""]},{"b":[["ridge","ridge"],""]},
                        {"b":[["up","down"],"track"]},{"b":[["wrong"],"road"]}):
            with self.assertRaises(ValueError):
                evaluate(v|{"ways":invalid})


def shot(v,kind="anti",**kw):
    t = tables(hit=4,pin=True)[kind]
    if kind=="anti":
        t["rows"][0][2] = [0,4]
    data = dict(engagement=v,kind=kind,table=t,dice=[3,4],power=7)|kw
    return strongpoints.resolve(data,expected=digest(data))


def assault(**kw):
    return dict(attacker=7,defender=7,a_size="battalion",d_size="battalion",
                morale=0,helped=False)|kw


class ResolutionTests(unittest.TestCase):
    def test_whole_shift_and_dice(self):
        v = engagement(level=0)
        self.assertEqual(shot(v)["outcome"],4)
        self.assertEqual(shot(v,"barrage")["outcome"],"PIN")
        v["target"]["fort"] = 2
        self.assertEqual(shot(v)["outcome"],0)
        self.assertEqual(shot(v,"barrage")["outcome"],"NONE")
        with self.assertRaisesRegex(ValueError,"UNRESOLVED_CQ"):
            shot(v,"close",power=assault(),dice=[3,4,5,6])

    def test_morale_and_terrain_cancel_before_clipping(self):
        v = engagement(level=1)
        dice = [1,2,5,4]
        r = shot(v,"close",power=assault(morale=3),dice=dice)
        self.assertEqual((r["column"],r["shift"],r["dice"]),(1,-3,dice))
        self.assertEqual(r["outcome"]["loss_d"],20)
        self.assertEqual(shot(v,"close",power=assault(morale=2),dice=dice)["column"],0)

    def test_cannot_claim_absent_support_or_ask_for_new_dice(self):
        v = engagement(level=1)
        with self.assertRaisesRegex(ValueError,"UNRESOLVED_CQ"):
            shot(v,"close",power=assault(helped=True),dice=[3]*4)
        v["support"]["h"] = helper()
        self.assertEqual(shot(v,"close",power=assault(helped=True),dice=[3]*4)["shift"],-1)
        with self.assertRaises(ValueError):
            shot(v,"close",power=assault(),dice=[3,4])

    def test_scope_of_immunity(self):
        v = engagement(level=4,city=True)
        t = tables(pin=True)["barrage"]
        t["columns"] = [[i,i,[[11,66,"PIN"]]] for i in range(1,6)]
        self.assertEqual(shot(v,"barrage",table=t,power=35)["outcome"],"NONE")
        v["target"]["fort"] = 2
        self.assertEqual(shot(v,"barrage",table=t,power=35)["outcome"],"PIN")
        v["target"]["armor"] = True
        with self.assertRaisesRegex(ValueError,"UNRESOLVED_CQ"):
            shot(v,"barrage",table=t,power=35)

    def test_prohibited_or_differing_side_cannot_fire(self):
        v = engagement(level=0)
        v["ways"] = {"b":[["ridge"],""]}
        with self.assertRaisesRegex(ValueError,"UNRESOLVED_CQ"):
            shot(v)

    def test_no_automatic_correction_of_overlapping_cell(self):
        v = engagement(level=0)
        t = tables()["close"]
        t["correction"] = dict(column=0,printed=11,corrected=12,id="SEP-034-1")
        with self.assertRaisesRegex(ValueError,"UNRESOLVED_CRT_OVERLAP"):
            shot(v,"close",power=assault(),table=t,dice=[3,4,1,1])

    def test_private_correction_needs_the_separate_certificate(self):
        v = engagement(level=0)
        data = dict(engagement=v,kind="close",table=tables()["close"],
                    dice=[3,4,1,1],power=assault())
        with self.assertRaisesRegex(ValueError,"CQ_CORRECTION"):
            strongpoints.resolve(data,expected=digest(data),authority=digest({}))
        data["certificate"] = {}
        with self.assertRaisesRegex(ValueError,"CQ_CORRECTION"):
            strongpoints.resolve(data,expected=digest(data))
        with self.assertRaisesRegex(ValueError,"CG_CERTIFICATE"):
            strongpoints.resolve(data,expected=digest(data),authority=digest({}))

    def test_close_strength_and_morale_must_be_typed(self):
        v = engagement(level=0)
        for p in (assault(attacker=False),assault(morale=True),assault(d_size=0),
                  assault(helped=0),assault(defender=0)):
            with self.assertRaises(ValueError):
                shot(v,"close",power=p,dice=[3]*4)

    def test_invalid_retreat_or_capture_sum_never_reaches_results(self):
        v = engagement(level=0)
        for row in (dict(retreat=[]),dict(retreat=[[],[],[],[11]]),dict(retreat=[[11],[11],[]]),
                    dict(capt_a={}),dict(capt_d=[0,999]),dict(capt_a=[6,6]),dict(engage=[None])):
            t = tables()["close"]
            t["columns"][1].update(row)
            with self.subTest(row=row),self.assertRaises(ValueError):
                shot(v,"close",power=assault(),table=t,dice=[3,4,5,6])

    def test_gap_bounds_and_offsets_are_verified_first(self):
        for gaps in ([[0,"defend",999,0]],[[False,"attack",11,21]],[[9,"defend",11,12]],
                     [[0,"defend",11,22],[0,"defend",22,32]]):
            t = tables()["close"]
            t["gaps"] = gaps
            with self.subTest(gaps=gaps),self.assertRaises(ValueError):
                shot(engagement(level=0),"close",power=assault(),table=t,dice=[3,4,5,6])

    def test_unused_invalid_dice_bands_are_not_allowed(self):
        for kind in ("anti","barrage"):
            t = tables()[kind]
            if kind=="anti":
                t["rows"] = [[11,44,[2,2]],[45,66,[3,-1]]]
            else:
                t["columns"][0][2] = [[11,44,"NONE"],[46,66,"PIN"]]
            with self.subTest(kind=kind),self.assertRaises(ValueError):
                shot(engagement(level=0),kind,table=t)

    def test_unknown_or_forged_input(self):
        v = engagement(level=0)
        for patch in (dict(power=True),dict(dice=[1,7]),dict(dice=[4,5,6]),dict(override=True)):
            with self.assertRaises(ValueError):
                shot(v,**patch)
