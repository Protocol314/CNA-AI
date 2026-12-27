"""Invented map, three-faced dice and artificial strengths and stocks."""
from copy import deepcopy
import unittest

from land import engine, secondary, works
from tests_land.test_works import worksite, post
from land.kernel import digest
from tests_land.test_infrastructure import proposal


def rules():
    return dict(faces=3,divisor=5,normal=2,top=3,repair=[0,2,3,4],
                printed=[[1,2],[3,4,5,6],[7,8],[]],tail=[2,7],step=2,
                upper={"fort":[32,23,12,0],"road":[31,22,13,0],"rail":[31,21,0,0]})


def asset(owner="CW",**kw):
    return dict(owner=owner,fort=2,original=2,city=False,prior=0,road="intact",rail="intact",
                workshop="NONE",damaged=False,disabled=False)|kw


def gun(at="a",side="AX",**kw):
    return dict(at=at,side=side,forward=True,italian=False,steps=10,rating=5,price=2,stock=30)|kw


def group(kind="fort",target="t",**fire):
    return dict(kind=kind,target=target,fire=fire or {"g":7})


def situation():
    return dict(proof=digest("verified"),stamp=[2,1],rules=rules(),edition="PROPOSAL",cap="COMMON",
                sites={"t":asset(),"s":asset("AX")},guns={"g":gun(),"h":gun("b"),"d":gun("c","CW")},
                adjacent={"a":["t"],"b":["t"],"c":["s"]},
                plans={"AX":{"one":[group()]},"CW":{"counter":[group("road","s",d=7)]}})


def session(v,seed=3):
    return engine.Engine(secondary.name,secondary.opening(v,expected=digest(v)),seed)


def send(h,side,plan=None):
    h.submit("s"+str(h.version),h.version,side,"SEAL" if plan else "PASS",[plan] if plan else [])


def run(v):
    h = session(v)
    send(h,"AX","one")
    send(h,"CW")
    return h


def transfer(h,site):
    item = dict(shot=h.checkpoint(),site=site)
    return secondary.handoff(item,expected=digest(item))


class SecondaryTest(unittest.TestCase):
    def test_columns_and_ordered_dice(self):
        r = rules()
        self.assertEqual(secondary.columns(r,3),dict(printed=[1],proposal=1))
        self.assertEqual(secondary.columns(r,6),dict(printed=[1],proposal=2))
        self.assertEqual(secondary.columns(r,100),dict(printed=[2],proposal=3))
        self.assertFalse(secondary.hit(r,"road",2,[1,3]))
        self.assertTrue(secondary.hit(r,"road",2,[3,1]))
        self.assertTrue(secondary.hit(r,"rail",2,[1,1]))

    def test_open_tail_never_masks_earlier_overlap(self):
        r = rules()
        r["tail"] = [2,1]
        self.assertEqual(secondary.columns(r,1)["printed"],[0,2])
        self.assertEqual(secondary.columns(r,7)["printed"],[2])

    def test_malformed_roll_or_band(self):
        for arg in (("road",-1,[1,1]),("road",True,[1,1]),("port",1,[2,2]),("rail",1,[0,1]),
                    ("fort",1,[1,4]),("fort",1,[3,True])):
            with self.assertRaises(ValueError):
                secondary.hit(rules(),*arg)
        for patch in (dict(top=1),dict(step=True),dict(repair=[0,1]),dict(faces=10),
                      dict(printed=[[]]),dict(tail=[8,0]),dict(upper=rules()["upper"]|{"fort":[30]*4})):
            with self.assertRaises(ValueError):
                session(situation()|{"rules":rules()|patch})

    def test_same_column_only_by_default(self):
        v = situation()
        v["edition"] = "COMMON"
        h = session(v)
        self.assertEqual(h.candidates("AX"),[["PASS",[]]])
        self.assertEqual(h.observe("AX")["disputed"],["one"])
        self.assertEqual(h.observe("CW")["disputed"],["counter"])
        old = h.record()
        with self.assertRaisesRegex(ValueError,"ILLEGAL_ORDER"):
            send(h,"AX","one")
        self.assertEqual(old,h.record())
        v["plans"]["AX"]["one"][0]["fire"]["g"] = 3
        self.assertIn(["SEAL",["one"]],session(v).candidates("AX"))

    def test_simultaneous_plans_stocks_and_replay(self):
        v = situation()
        h = session(v)
        other = h.observe("CW")
        send(h,"AX","one")
        self.assertEqual(h.observe("CW"),other|{"version":1})
        self.assertEqual(h.candidates("AX"),[])
        self.assertEqual(h.record()["cursor"],0)
        self.assertEqual(h.state["stock"]["g"],30)
        send(h,"CW","counter")
        self.assertEqual(h.state["stock"],dict(g=16,h=30,d=16))
        self.assertEqual(h.state["sites"]["t"]["fort"],1)
        self.assertEqual(h.state["sites"]["s"]["road"],"damaged")
        self.assertEqual(h.state["phase"],"DONE")
        self.assertEqual(len(h.state["rolls"]),2)
        self.assertFalse(h.disposition().strict)
        cp = h.checkpoint()
        self.assertEqual(engine.restore(cp,expected=digest(cp)).state,h.state)
        self.assertEqual(v,situation())

    def test_submission_order_and_shot_order_independent(self):
        v = situation()
        v["plans"]["AX"]["one"].append(group("rail",h=7))
        first = session(v)
        send(first,"AX","one")
        send(first,"CW","counter")
        v["plans"]["AX"]["one"].reverse()
        second = session(v)
        send(second,"CW","counter")
        send(second,"AX","one")
        for field in ("sites","rolls","stock"):
            self.assertEqual(first.state[field],second.state[field])

    def test_pass_never_fires_or_charges(self):
        v = situation()
        h = session(v)
        send(h,"CW")
        send(h,"AX")
        self.assertEqual(h.state["sites"],v["sites"])
        self.assertEqual(h.record()["cursor"],0)
        self.assertEqual(h.candidates("CW"),[])

    def test_forward_combine_and_split(self):
        v = situation()
        v["plans"]["AX"]["one"] = [group(g=3,h=4),group("rail",g=7)]
        h = run(v)
        self.assertEqual(h.state["stock"],dict(g=10,h=22,d=30))
        self.assertEqual(h.state["sites"]["t"]["rail"],"damaged")
        self.assertEqual(h.state["sites"]["t"]["fort"],1)
        self.assertEqual(len(h.state["rolls"]),2)

    def test_back_gun_cannot_combine_or_split(self):
        for plans in ([group(g=1,h=4)],[group(g=3),group("rail",g=3)]):
            v = situation()
            v["guns"]["g"]["forward"] = False
            v["plans"]["AX"]["one"] = plans
            with self.assertRaisesRegex(ValueError,"CR_BACK"):
                session(v)

    def test_italian_coordination_only_same_origin(self):
        v = situation()
        v["guns"]["g"]["italian"] = True
        v["plans"]["AX"]["one"] = [group(g=3,h=4)]
        with self.assertRaisesRegex(ValueError,"CR_ITALIAN"):
            session(v)
        v["guns"]["h"]["at"] = "a"
        del v["adjacent"]["b"]
        self.assertEqual(run(v).state["sites"]["t"]["fort"],1)

    def test_duplicate_target_from_origin_is_rejected(self):
        v = situation()
        v["plans"]["AX"]["one"] = [group(g=3),group(g=4)]
        with self.assertRaisesRegex(ValueError,"CR_REPEAT"):
            session(v)

    def test_stock_and_step_checks_are_per_gun(self):
        for patch in (dict(stock=13),dict(steps=6),dict(side="CW"),dict(at="c"),dict(steps=True)):
            v = situation()
            v["guns"]["g"].update(patch)
            with self.assertRaises(ValueError):
                session(v)

    def test_partial_power_disagreement_is_held(self):
        v = situation()
        v["guns"]["g"]["rating"] = 3
        self.assertEqual(session(v).candidates("AX"),[["PASS",[]]])

    def test_road_and_rail_require_operable_segments(self):
        for kind in ("road","rail"):
            for value in ("gap","damaged","none"):
                v = situation()
                v["sites"]["t"][kind] = value
                v["plans"]["AX"]["one"] = [group(kind)]
                with self.assertRaises(ValueError):
                    session(v)

    def test_ineligible_targets_and_distant_fire(self):
        for kind in ("port","store","air","workshop","unit"):
            v = situation()
            v["plans"]["AX"]["one"] = [group(kind)]
            with self.assertRaises(ValueError):
                session(v)
        for key in ("s","absent"):
            v = situation()
            v["plans"]["AX"]["one"] = [group(target=key)]
            with self.assertRaises(ValueError):
                session(v)

    def test_holding_damage_never_partially_updates_map(self):
        v = situation()
        v["plans"]["AX"]["one"].append(group(h=7))
        h = session(v)
        send(h,"AX","one")
        send(h,"CW","counter")
        self.assertEqual(h.state["phase"],"HELD")
        self.assertEqual(h.state["sites"],v["sites"])
        self.assertEqual(len(h.state["rolls"]),3)
        self.assertEqual(h.state["stock"]["g"],30)
        self.assertEqual(h.candidates("CW"),[])
        with self.assertRaises(ValueError):
            secondary.after(h.state,"t")
        cp = h.checkpoint()
        self.assertEqual(engine.restore(cp,expected=digest(cp)).record(),h.record())

    def test_prior_level_reductions_and_cap(self):
        for cap,left in (("STAGE",1),("EACH",0)):
            v = situation()
            v["cap"] = cap
            v["plans"]["AX"]["one"].append(group(h=7))
            self.assertEqual(run(v).state["sites"]["t"]["fort"],left)
        v = situation()
        v["sites"]["t"].update(fort=1,prior=1)
        self.assertEqual(run(v).state["phase"],"HELD")
        self.assertEqual(run(v|{"cap":"STAGE"}).state["sites"]["t"]["fort"],1)
        self.assertEqual(run(v|{"cap":"EACH"}).state["sites"]["t"]["fort"],0)

    def test_last_level_cannot_go_negative(self):
        v = situation()
        v["sites"]["t"].update(fort=1)
        v["plans"]["AX"]["one"].append(group(h=7))
        h = run(v)
        self.assertEqual(h.state["phase"],"DONE")
        self.assertEqual(h.state["sites"]["t"]["fort"],0)
        self.assertEqual(h.state["sites"]["t"]["prior"],1)
        v["sites"]["t"]["fort"] = 0
        with self.assertRaises(ValueError):
            run(v)

    def test_city_workshop_penalty_uses_cumulative_damage(self):
        v = situation()
        for n,penalty in ((3,2),(2,3),(1,4)):
            v["sites"]["t"] = asset(fort=n,original=3,city=True,workshop="MAJOR",damaged=n<3)
            s = run(v).state
            status = secondary.after(s,"t")
            self.assertEqual(status["modifier"],penalty)
            self.assertTrue(s["sites"]["t"]["damaged"])
            self.assertFalse(s["sites"]["t"]["disabled"])
            self.assertFalse(status["approved"])

    def test_temporary_neutralization_is_only_for_this_stage(self):
        v = situation()
        v["sites"]["t"].update(workshop="TEMP")
        v["plans"]["AX"]["one"] = [group("workshop")]
        h = run(v)
        self.assertEqual(secondary.after(h.state,"t")["blocked_at"],[2,1])
        self.assertFalse(h.state["sites"]["t"]["damaged"])
        self.assertEqual(h.state["sites"]["t"]["fort"],2)
        v["sites"]["t"].update(city=True)
        with self.assertRaises(ValueError):
            run(v)

    def test_city_restore_does_not_imply_workshop_restore(self):
        v = situation()
        v["sites"]["t"].update(workshop="TEMP",city=True,damaged=True)
        h = session(v)
        send(h,"AX")
        send(h,"CW")
        self.assertEqual(secondary.after(h.state,"t")["repair"],"UNRESOLVED")

    def test_route_damage_can_be_handed_to_works_only_at_matching_site(self):
        v = situation()
        v["plans"]["AX"]["one"] = [group("road")]
        h = run(v)
        self.assertEqual(secondary.after(h.state,"t")["road"],"track")
        site = proposal()["setup"]["sites"]["a"]|dict(at="t",road="intact",rail="intact",
                    control="CW",fort=2,fort_original=2)
        new = transfer(h,site)
        self.assertEqual((new["road"],new["rail"]),("damaged","intact"))
        self.assertEqual(site["road"],"intact")
        for patch in (dict(at="stale"),dict(road="damaged"),dict(control="AX"),dict(terrain="city"),
                      dict(fort=1),dict(rail="none"),dict(facility=True)):
            with self.assertRaises(ValueError):
                transfer(h,site|patch)

    def test_work_authority_cannot_move_to_another_tile_or_skip_a_window(self):
        v = situation()
        v["sites"]["t"].update(city=True,workshop="MAJOR")
        status = run(v)
        base = proposal()["setup"]["sites"]["a"]|dict(at="t",road="intact",rail="intact",
            terrain="city",control="CW",fort=2,fort_original=2,facility=True,facility_major=True)
        tile = transfer(status,base)
        self.assertFalse(tile["city_restored"])
        setup = worksite()
        setup.update(sites={"t":tile},date=[2,2],jobs={"repair":dict(at="t",kind="fort",crew=["a","i"])})
        for w in setup["workers"].values():
            w["at"] = "t"
        h = engine.Engine(works.name,setup,0)
        def proof():
            return dict(shot=status.checkpoint(),site=base,receipt=h.checkpoint())
        def submit(v):
            return secondary.rebuilt(v,expected=digest(v))
        with self.assertRaises(ValueError):
            submit(proof())
        for command in ("START","CONTINUE"):
            post(h,command,"repair")
            post(h,"CLOSE")
            post(h,"OPEN")
        stamp,rebuilt = submit(proof())
        self.assertEqual(stamp,[3,1])
        self.assertTrue(rebuilt["city_restored"])
        self.assertTrue(rebuilt["facility_damaged"])
        self.assertEqual(rebuilt["fort"],2)
        self.assertEqual(rebuilt["stores"],base["stores"]-5)
        earlier = deepcopy(v)
        earlier["stamp"] = [1,3]
        with self.assertRaises(ValueError):
            submit(proof()|{"shot":run(earlier).checkpoint()})
        with self.assertRaises(ValueError):
            submit(proof()|{"site":base|{"fuel":1}})

    def test_no_unverified_site_metadata_crosses_handoff(self):
        h = run(situation())
        site = proposal()["setup"]["sites"]["a"]|dict(at="t",road="intact",rail="intact",
                    control="CW",fort=2,fort_original=2)
        for patch in (dict(stores=False),dict(ammo=-1),dict(mine="hidden"),dict(terrain="sea"),
                      dict(occupied="AX"),dict(city_restored=True),dict(railhead=True)):
            with self.assertRaises(ValueError):
                transfer(h,site|patch)

    def test_mutually_exclusive_origins(self):
        v = situation()
        v["guns"]["d"]["at"] = "a"
        v["adjacent"] = {"a":["t","s"],"b":["t"]}
        with self.assertRaisesRegex(ValueError,"CR_ORIGINS"):
            session(v)

    def test_prior_wall_damage_cannot_be_ignored_during_road_barrage(self):
        v = situation()
        v["sites"]["t"].update(city=True,fort=1,workshop="MAJOR",damaged=True)
        v["plans"]["AX"]["one"] = [group("road")]
        base = proposal()["setup"]["sites"]["a"]|dict(at="t",road="intact",rail="intact",
            terrain="city",control="CW",fort=1,fort_original=2,facility=True,facility_major=True,
            facility_damaged=True,city_restored=True)
        with self.assertRaisesRegex(ValueError,"CR_STALE"):
            transfer(run(v),base)

    def test_duplicate_targets_require_distinct_origins(self):
        v = situation()
        v["guns"]["h"]["at"] = "a"
        del v["adjacent"]["b"]
        v["plans"]["AX"]["one"] = [group(g=2),group(h=2)]
        with self.assertRaisesRegex(ValueError,"CR_REPEAT"):
            session(v)

    def test_forged_site_outcome_rejected_even_if_report_hash_is_rebuilt(self):
        v = situation()
        v["plans"]["AX"]["one"] = [group(g=1)]
        h = run(v)
        src = h.checkpoint()
        site = proposal()["setup"]["sites"]["a"]|dict(at="t",road="intact",rail="intact",
                    control="CW",fort=2,fort_original=2)
        item = dict(shot=src,site=site)
        base = digest(item)
        self.assertEqual(secondary.handoff(item,expected=base)["fort"],2)
        wrong = h.state
        wrong["rolls"][0][-2:] = [[3,3],True]
        wrong["sites"]["t"].update(fort=1,prior=1)
        src["record"]["state"] = digest(wrong)
        with self.assertRaisesRegex(ValueError,"CR_TRANSFER"):
            secondary.handoff(item,expected=base)
        with self.assertRaisesRegex(ValueError,"REPLAY"):
            secondary.handoff(item,expected=digest(item))
        item["shot"] = wrong
        with self.assertRaises(ValueError):
            secondary.handoff(item,expected=digest(item))

    def test_held_or_changed_start_rejected(self):
        v = situation()
        start = secondary.opening(v,expected=digest(v))
        start["stock"]["g"] += 1
        with self.assertRaisesRegex(ValueError,"CR_RESULT"):
            engine.Engine(secondary.name,start,1)
        old = digest(v)
        v["cap"] = "EACH"
        with self.assertRaisesRegex(ValueError,"CR_MANIFEST"):
            secondary.opening(v,expected=old)

    def test_no_enemy_stock_or_mission_through_views(self):
        v = situation()
        w = deepcopy(v)
        w["guns"]["d"]["stock"] += 50
        w["plans"]["CW"]["counter"][0]["kind"] = "rail"
        h,j = session(v),session(w)
        send(h,"CW","counter")
        send(j,"CW")
        self.assertEqual(h.observe("AX"),j.observe("AX"))
        self.assertEqual(h.candidates("AX"),j.candidates("AX"))

    def test_inconsistent_workshops_or_untrusted_fields(self):
        for patch in (dict(prior=1),dict(damaged=True),dict(disabled=True),dict(workshop="MAJOR"),
                      dict(fort=True),dict(original=3),dict(covert="do not reveal")):
            v = situation()
            v["sites"]["t"].update(patch)
            with self.assertRaises(ValueError):
                session(v)
