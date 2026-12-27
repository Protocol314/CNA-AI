"""DB. Fictional construction and patrol orders, plus CF combat fixtures."""
from copy import deepcopy
import unittest

from land import decoys as m,engine
from land.kernel import digest
from tests_land.test_patrol import fixture
from tests_land.test_redirect import unarmored,make
from tests_land.test_assault_balance import setup,run


def scout(body=None,**changes):
    if body is None:
        body = fixture()
    return dict(kind="SCOUT",body=body,proof=digest("cards"),at="b",crew={"hidden":"CW"},
                price=6,limit=2,prior={},stock=8,room=1,tag="screen",edition="COMMON",
                claims=[["Cobalt",3],["Blue",7]],extras={})|changes


def fight(v=None,mode="ACTUAL",**changes):
    return scout(body=make(v,mode=mode).state,kind="FIGHT",at="oCW",crew={"CWi":"CW"},**changes)


def start(v=None,seed=4):
    v = scout() if v is None else v
    return engine.Engine(m.name,m.opening(v,expected=digest(v)),seed)


def cmd(h,side,op,*args):
    h.submit("intel"+str(h.version),h.version,side,op,list(args))


def build(h,label="Cobalt",number=3):
    cmd(h,"CW","BUILD","hidden" if h.state["plan"]["kind"]=="SCOUT" else "CWi",label,number)


def launch(h,k="scout",n=1):
    cmd(h,"AX","PATROL","b",{k:n})


def claim(h,k="screen",n=3):
    cmd(h,"CW","REPORT",k,n)


def end(h):
    cp=h.checkpoint()
    return m.release(cp,expected=digest(cp))


def volley(v=None,mode="ACTUAL",plan=None,screen=True,seed=4):
    h = start(fight(v,mode),seed)
    if screen:
        build(h)
    else:
        cmd(h,"CW","PASS")
    run(h,plan)
    return h


def absorb(h):
    op,args=h.candidates("AX")[0]
    cmd(h,"AX",op,*args)


class Screens(unittest.TestCase):
    def test_supplemented_scouting_overflow_rejects_before_build(self):
        b=fixture()
        u=b["units"].pop("scout")|dict(kind="line",motor=True,steps=1)
        extras={str(i):"L6" for i in range(13)}
        b["units"].update({k:u.copy() for k in extras})
        b["rules"].update(source_limit=13,target_limit=13)
        b["cells"]["a"].update(ammo=26,fuel=52)
        b["tables"]["recon"]=[[0]*13 for _ in range(4)]
        with self.assertRaisesRegex(ValueError,"UNRESOLVED_AN_PLAN_LIMIT"):
            start(scout(b,edition="ERRATA",extras=extras))
        h=start(scout(b,edition="COMMON",extras=extras))
        cmd(h,"CW","PASS")
        self.assertEqual(h.candidates("AX"),[["END",[]]])

    def test_non_boolean_cannot_override_conversion(self):
        from land import redirect
        for flag in ("false",1,0,None):
            b=make().state
            old=deepcopy(b)
            op,args=next(redirect.choices(b,"AX"))
            with self.assertRaises(ValueError):
                redirect.apply(b,"AX",op,args,lambda n:1,screened=flag)
            self.assertEqual(b,old)

    def test_invalid_draw_fails_before_partial_payment(self):
        h=start()
        build(h)
        for value in (True,0,5,None):
            state=h.state
            with self.assertRaisesRegex(ValueError,"DB_ROLL"):
                m.apply(state,"AX","PATROL",["b",{"scout":1}],lambda n:value)
            self.assertEqual(state,h.state)

    def test_participation_checks_motor_status_before_visibility(self):
        for kind in ("motor","light"):
            b=fixture()
            b["units"]["scout"].update(kind=kind,motor=False)
            with self.assertRaises(ValueError):
                start(scout(b))
            b["units"]["scout"]["motor"]=True
            h=start(scout(b))
            build(h)
            self.assertGreater(len(h.candidates("AX")),1)

    def test_abandoned_screen_cannot_hide_or_obstruct_another_patrol(self):
        for kind in ("truck","hq","aa","engineer","beyond"):
            after=[]
            for screen in (True,False):
                b=fixture(recon=0,objective=[1,0])
                b["units"]["hidden"]["steps"]=1
                u=b["units"]["hidden"]
                if kind=="beyond":
                    b["cells"]["c"]=b["cells"]["b"].copy()
                    b["edges"].append(["b","c",["recon"]])
                    b["units"]["other"]=u|dict(at="c")
                else:
                    b["units"]["other"]=u|dict(kind=kind)
                h=start(scout(b))
                if screen:
                    build(h)
                else:
                    cmd(h,"CW","PASS")
                launch(h)
                cmd(h,"CW","LOSE","hidden")
                self.assertEqual(bool(h.state["markers"]),screen)
                after.append([h.observe("AX"),h.candidates("AX")])
            self.assertEqual(after[0],after[1],kind)
            self.assertTrue(any(op=="PATROL" for op,args in after[0][1]))

    def test_build_cost_stack_and_ownership(self):
        h=start()
        self.assertEqual(h.candidates("AX"),[])
        self.assertIn(["BUILD",["hidden","Cobalt",3]],h.candidates("CW"))
        build(h)
        self.assertEqual([h.state["stock"],h.state["room"]],[2,0])
        self.assertEqual(h.state["markers"],{"b":["CW","Cobalt",3]})
        u=h.state["body"]["units"]["screen"]
        self.assertTrue(u["battalion"] and u["motor"])
        self.assertEqual((u["kind"],u["cpa"]),("dummy",0))
        self.assertEqual(h.candidates("CW"),[])
        self.assertNotIn("markers",h.observe("AX"))
        cmd(h,"AX","END")
        self.assertEqual(end(h)["markers"],h.state["markers"])
        self.assertNotIn("screen",end(h)["units"])

    def test_same_counter_name_is_not_identity(self):
        h=start()
        build(h,"Blue",7)
        launch(h)
        claim(h,"screen",7)
        note,=h.observe("AX")["reports"]
        self.assertEqual(note,dict(at="b",designation="Blue",kind="armor",motor=True,estimate=7))
        self.assertIn("hidden",h.state["body"]["units"])

    def test_limits_and_single_site(self):
        prior={"elsewhere":["CW","Cobalt",2],"outside":["CW","Cobalt",3]}
        for patch in (dict(stock=5),dict(room=0),dict(prior=prior),
                      dict(prior={"b":["CW","Other",8]})):
            h=start(scout(**patch))
            self.assertEqual(h.candidates("CW"),[["PASS",[]]])
            cmd(h,"CW","PASS")
            self.assertEqual(h.state["stock"],patch.get("stock",8))
        h=start(scout(prior={"old":["CW","Other",3]},stock=6))
        build(h)
        self.assertEqual(h.state["stock"],0)
        self.assertEqual(len(h.state["markers"]),2)

    def test_mixed_forces_cannot_use_italian_builder(self):
        b=fixture(first="CW")
        b["active"]="CW"
        b["units"]["other"]=b["units"]["scout"]|dict(kind="line")
        h=start(scout(b,at="a",crew={"scout":"IT","other":"DE"}))
        self.assertEqual([a[0] for op,a in h.candidates("AX") if op=="BUILD"],["other","other"])
        with self.assertRaises(ValueError):
            cmd(h,"AX","BUILD","scout","Cobalt",3)
        cmd(h,"AX","BUILD","other","Cobalt",3)
        self.assertEqual(h.state["markers"]["a"][0],"DE")

    def test_previous_marker_or_pass_gives_same_public_construction(self):
        views=[]
        for older in (False,True):
            v=scout(prior={"b":["CW","Cobalt",3]} if older else {})
            h=start(v)
            views.append([h.observe("AX")])
            if older:
                cmd(h,"CW","PASS")
            else:
                build(h)
            views[-1].extend([h.observe("AX"),h.candidates("AX")])
        self.assertEqual(*views)

    def test_real_tank_and_screen_report_are_identical(self):
        views=[]
        for real in (False,True):
            v=scout()
            u=v["body"]["units"]
            if real:
                u["real"]=u["hidden"]|dict(motor=True,kind="armor",designation="Cobalt")
            h=start(v)
            if real:
                cmd(h,"CW","PASS")
            else:
                build(h)
            row=[h.observe("AX"),h.candidates("AX")]
            launch(h)
            row.append(h.observe("AX"))
            claim(h,"real" if real else "screen")
            row.extend([h.observe("AX"),h.candidates("AX")])
            views.append(row)
        self.assertEqual(*views)

    def test_owner_only_reports_selected_cover(self):
        h=start()
        build(h)
        launch(h)
        menu=h.candidates("CW")
        self.assertEqual([a[1] for op,a in menu if a[0]=="screen"],[3])
        self.assertEqual([a[1] for op,a in menu if a[0]=="hidden"],[2,3,4])
        with self.assertRaises(ValueError):
            claim(h,n=4)
        claim(h)
        self.assertEqual(h.observe("CW")["reports"],[])

    def test_exclusions_cover_duplicate_names(self):
        h=start(scout(fixture()|dict(excluded=["Blue"])))
        build(h,"Blue",7)
        launch(h)
        self.assertFalse(h.observe("AX")["reports"])
        self.assertFalse(h.candidates("CW"))

    def test_report_priority_preserved(self):
        b=fixture()
        for kind in ("engineer","hq","aa"):
            b["units"][kind]=b["units"]["hidden"]|dict(kind=kind,battalion=kind!="engineer")
        h=start(scout(b))
        build(h)
        launch(h)
        self.assertEqual({a[0] for op,a in h.candidates("CW")},{"screen","hidden"})

    def test_marker_never_takes_a_real_loss(self):
        b=fixture(objective=[0,1])
        b["units"]["hidden"]["steps"]=1
        h=start(scout(b))
        build(h)
        launch(h)
        claim(h)
        self.assertEqual(h.candidates("CW"),[["LOSE",["hidden"]]])
        cmd(h,"CW","LOSE","hidden")
        self.assertNotIn("hidden",h.state["body"]["units"])
        self.assertEqual(h.state["markers"],{"b":["CW","Cobalt",3]})
        self.assertEqual(h.candidates("AX"),[["END",[]]])
        cmd(h,"AX","END")
        self.assertEqual(end(h)["prisoners"],[dict(source="hidden",captor="AX",count=1)])

    def test_loss_of_entire_patrol_does_not_cancel_objective(self):
        h=start(scout(fixture(objective=[0,1],survival=[1,0])))
        build(h)
        launch(h)
        cmd(h,"AX","LOSE","scout")
        self.assertEqual(h.candidates("CW"),[["LOSE",["hidden"]]])
        cmd(h,"CW","LOSE","hidden")
        self.assertFalse(h.observe("AX")["reports"])
        cmd(h,"AX","END")
        self.assertFalse(end(h)["prisoners"])
        self.assertEqual(end(h)["units"]["hidden"]["steps"],2)

    def test_overloss_blocks_after_payment(self):
        h=start(scout(fixture(survival=[1,1])))
        build(h)
        launch(h)
        self.assertEqual(h.state["phase"],"BLOCKED")
        self.assertEqual(h.state["body"]["cells"]["a"]["ammo"],2)
        with self.assertRaises(ValueError):
            end(h)

    def test_reuse_of_same_personnel_with_remaining_supply(self):
        s=fixture(recon=0)
        s["units"]["scout"]["steps"]=1
        h=start(scout(s))
        build(h)
        launch(h)
        self.assertEqual(h.candidates("AX"),[["END",[]]])

    def test_corrected_only_types_require_explicit_selection(self):
        for kind in ("L6","MECH","PANZERGRENADIER"):
            for edition in ("BODY","COMMON","ERRATA"):
                b=fixture(recon=0)
                b["units"]["scout"].update(kind="line",motor=True)
                h=start(scout(b,edition=edition,extras={"scout":kind}))
                cmd(h,"CW","PASS")
                self.assertEqual(len(h.candidates("AX"))>1,edition=="ERRATA")
                if edition=="ERRATA":
                    launch(h)
                    self.assertEqual(h.state["sent"],{"scout":1})
        b=fixture()
        b["units"]["scout"].update(kind="line",motor=True)
        with self.assertRaises(ValueError):
            start(scout(b,extras={"scout":"STUART"}))

    def test_weather_fire_and_distance_still_apply(self):
        for key in ("bombed","storm","anti","close"):
            b=fixture()
            if key in b["rules"]:
                b["rules"][key]=True
            else:
                b["cells"]["b"][key]=True
            h=start(scout(b))
            build(h)
            self.assertEqual(h.candidates("AX"),[["END",[]]])

    def test_restricted_observation_copy(self):
        h=start()
        build(h)
        own=h.observe("CW")
        own["markers"].clear()
        self.assertTrue(h.state["markers"])
        launch(h)
        claim(h)
        own=h.observe("AX")
        own["reports"].clear()
        self.assertTrue(h.observe("AX")["reports"])
        self.assertFalse({"plan","proof","crew","stock","markers","room","claims"}&own.keys())

    def test_firing_on_screen_prevents_redirect(self):
        for mode in ("AGREED","ACTUAL","RAW"):
            h=volley(mode=mode)
            self.assertEqual(h.state["phase"],"RETURN_LOSS")
            self.assertEqual(h.state["body"]["transfer"],0)
            self.assertEqual(h.state["body"]["raw_bonus"],0)
            self.assertEqual(h.state["removed"],"UNARMORED")
            self.assertEqual(h.state["markers"],{})
            self.assertEqual(h.state["room"],1)
            self.assertEqual(h.state["stock"],2)
            with self.assertRaises(ValueError):
                cmd(h,"AX","TRANSFER",1)
            absorb(h)
            self.assertEqual(h.state["phase"],"DONE")
            self.assertEqual(end(h)["combat"]["diff"]["raw_a"],12)

    def test_no_dummy_preserves_owner_transfer_choice(self):
        h=volley(screen=False)
        self.assertEqual(h.state["phase"],"REDIRECT")
        self.assertIn(["TRANSFER",[1]],h.candidates("AX"))
        cmd(h,"AX","TRANSFER",1)
        absorb(h)
        self.assertEqual(h.state["body"]["raw_bonus"],8)
        self.assertEqual(end(h)["combat"]["diff"]["raw_a"],20)

    def test_zero_redirect_does_not_repeat_enemy_roll(self):
        for seed in (2,5):
            a,b=[volley(unarmored(reply=4),screen=x,seed=seed) for x in (True,False)]
            cmd(b,"AX","TRANSFER",0)
            for h in (a,b):
                absorb(h)
            self.assertEqual(end(a)["combat"],end(b)["combat"])
            self.assertEqual(*[[d for e in h.record()["events"] for d in e["draws"]] for h in (a,b)])

    def test_close_eliminates_screen_with_real_armor_intact(self):
        h=volley(setup(0))
        self.assertEqual(h.state["phase"],"DONE")
        self.assertEqual(h.state["removed"],"CLOSE")
        self.assertFalse(end(h)["markers"])
        self.assertIn("CWt",end(h)["combat"]["survivors"]["CW"])

    def test_lost_last_armor_precedes_close(self):
        h=volley(setup(3))
        self.assertEqual(h.state["removed"],"DEPLETED")
        self.assertNotIn("CWt",end(h)["combat"]["survivors"]["CW"])
        self.assertEqual(len(end(h)["combat"]["wrecks"]),2)

    def test_earlier_assault_allocation_does_not_mean_completion(self):
        h=volley(setup(1),plan={"AXt":[1,1],"AXi":[0,0]})
        if h.state["phase"]=="RECHECK":
            self.assertIsNone(h.state["removed"])
            self.assertTrue(end(h)["markers"])
        else:
            self.fail(h.state["phase"])

    def test_empty_active_fire_without_decoy(self):
        h=volley(setup(0),plan={"AXt":[0,3]})
        self.assertEqual(h.state["removed"],"CLOSE")
        self.assertFalse(h.state["body"]["report"]["shots"]["AX"])

    def test_replay_and_invalidation(self):
        h=start()
        build(h)
        launch(h)
        with self.assertRaises(ValueError):
            end(h)
        claim(h)
        cmd(h,"AX","END")
        cp=h.checkpoint()
        self.assertEqual(engine.restore(cp,expected=digest(cp)).state,h.state)
        self.assertFalse(h.disposition().strict)
        self.assertFalse(end(h)["strict"])
        for k,v in (("stock",4),("removed","CLOSE"),("room",4),("markers",{}),("sent",{}),
                    ("phase","REPORT"),("ledger",[])):
            with self.assertRaises(ValueError):
                m.validate(h.state|{k:v})
        for field in ("root","tip","cursor"):
            altered=deepcopy(cp)
            altered["record"][field]="bogus"
            with self.assertRaises(ValueError):
                m.release(altered,expected=digest(altered))
        with self.assertRaises(ValueError):
            engine.Engine(m.name,h.state,4)

    def test_malformed_claims_and_invented_tokens(self):
        for patch in (dict(proof="fake"),dict(at="a"),dict(stock=True),dict(limit=0),
                      dict(tag="scout"),dict(price=False),dict(edition="ALL"),
                      dict(crew={"hidden":"IT"}),dict(claims=[["C",True]]),
                      dict(claims=[["C",1],["C",1]]),dict(extras={"hidden":"MECH"}),
                      dict(prior={"b":["IT","x",3]}),dict(prior={"a":["CW","x",1]})):
            with self.assertRaises(ValueError,msg=str(patch)):
                start(scout(**patch))
        s=scout()
        with self.assertRaises(ValueError):
            m.opening(s,expected=digest("other"))

    def test_replay_only_nested_sessions_and_fixed_fixtures(self):
        s=scout()
        s["body"]["visited"]={"b":1}
        with self.assertRaises(ValueError):
            start(s)
        f=fight()
        f["body"]["extra"]=[1]
        with self.assertRaises(ValueError):
            start(f)
        h=start()
        build(h)
        prev=h.checkpoint()
        for side,op,a in (("CW","BUILD",["hidden","Blue",7]),("AX","END",["all"]),
                          ("AX","PATROL",["b",{"screen":1}])):
            with self.assertRaises(ValueError):
                cmd(h,side,op,*a)
        self.assertEqual(prev,h.checkpoint())
