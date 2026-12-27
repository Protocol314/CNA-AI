"""DE. Invented groups, troop strengths and weapon codes."""
from copy import deepcopy
import unittest

from land import engine,detachments as m,hierarchy
from land.kernel import digest


def rules(**patch):
    return dict(de=[3,1,2,2],it=[2,1,1,1],active_it=1,guns=1,foreign=2,
                artillery_max=2,artillery_at=[[4,2],[7,3]],command_at=[3,2],command_max=4,free=2,
                attach=[1,3],detach=2,company_max=3,route_stack=12,bonus_limit=8,
                static_cpa=9,collapse=-15,idle_gain=4,vacate_gain=2,
                minimum=2,maximum=5,threshold=70,de_gt=6,it_gt=7,de_codes=["q","v"],
                cw_gt=8,cw_cpa=9,cw_attack=[2,3],cw_defense=3,cw_max=[2,3],
                cw_codes=["A","B"],block=2,cost=1)|patch


def piece(nation="DE",kind="infantry",**patch):
    return dict(side="CW" if nation=="CW" else "AX",nation=nation,at="x",spent="0",training=False,
                cohesion=0,cpa=12,kind=kind,level="battalion",stack=1,shell=False,
                assigned=None,attached=None)|patch


def hq(nation="DE",**patch):
    return piece(nation,"hq",**(dict(level="brigade",stack=2)|patch))


def supply(**patch):
    return dict(weapon="light",at="x",trained=True,captured=False,to="g",count=6)|patch


def base(**patch):
    return dict(proof=digest("camp"),clock=[8,1],side="AX",rules=rules(),sites={"x":[9,0,False]},
                units={"g":hq(),"u":piece(),"l":piece("IT","armor")},groups={"g":"DE"},
                retained=[],casualties=[],depleted={},policy="COMMON",rounding="COMMON",offers=[],
                stock={},equipped={},guns={"light":9,"other":10},targets={},coverage=True,
                registry={"east":["MAP",None,8,10],"west":["BOX",None,7,10]})|patch


def axis(**patch):
    v=base()
    v["units"]["u"]["attached"]="g"
    v.update(targets={"g":["q",True]},stock={"p":supply()},offers=[["ARM",["p",2]]])
    return v|patch


def allied(**patch):
    return base(side="CW",units={"u":piece("CW",assigned="parent"),"parent":hq("CW")},
                groups={},targets={"u":["A",9,2,3,False]},stock={"p":supply(to="u")},
                offers=[["ARM",["p",2]]],registry={"r":["MAP","parent",8,8]})|patch


def play(v):
    return engine.Engine(m.name,m.opening(v,expected=digest(v)),77)


def send(h,op="END",*args):
    h.submit(f"cmd{h.version}",h.version,h.state["plan"]["side"],op,list(args))


def release(h):
    checkpoint=h.checkpoint()
    return m.release(checkpoint,expected=digest(checkpoint))


def allowed(v,action=None):
    return (action or v["offers"][0]) in play(v).candidates(v["side"])


class GroupTests(unittest.TestCase):
    def test_form_then_add_foreign(self):
        v=base(offers=[["JOIN",["u","g"]],["JOIN",["l","g"]]])
        v["units"]["origin"]=hq()
        v["units"]["u"]["assigned"]="origin"
        h=play(v)
        self.assertEqual(h.candidates("AX"),[v["offers"][0],["END",[]]])
        send(h,"JOIN","u","g")
        send(h,"JOIN","l","g")
        send(h)
        q=release(h)
        self.assertEqual(q["active"],["g"])
        self.assertEqual(q["units"]["u"]["assigned"],"origin")
        self.assertEqual(q["units"]["u"]["attached"],"g")
        self.assertEqual([q["units"][k]["spent"] for k in ("g","u","l")],["6","3","3"])
        partial=hierarchy.snapshot(v["units"],q["history"],[8,1,1,1])
        self.assertEqual(partial["u"]["attached"],"g")
        self.assertIsNone(partial["l"]["attached"])
        self.assertFalse(q["strict"] or q["ranked"])

    def test_direct_change_only_detachment_price(self):
        v=base(offers=[["SHIFT",["u","g"]]])
        v["units"]["home"]=hq()
        v["units"]["u"].update(assigned="home",attached="home")
        h=play(v)
        send(h,"SHIFT","u","g")
        send(h)
        a=release(h)
        self.assertEqual([a["units"][k]["spent"] for k in ("home","u","g")],["2","2","0"])
        self.assertEqual(a["units"]["u"]["assigned"],"home")
        self.assertEqual(a["history"][0]["before"],"home")
        self.assertEqual(a["history"][0]["after"],"g")

    def test_last_german_detached_returns_all(self):
        v=axis(offers=[["ARM",["p",2]],["LEAVE",["u"]]])
        v["units"]["l"]["attached"]="g"
        h=play(v)
        send(h,"ARM","p",2)
        self.assertEqual(h.state["units"]["g"]["cpa"],9)
        send(h,"LEAVE","u")
        send(h)
        q=release(h)
        self.assertEqual(q["active"],[])
        self.assertFalse(q["equipped"])
        self.assertEqual(q["returned"],[dict(source="g",at="x",weapon="light",count=2)])
        self.assertEqual(q["stock"]["p"]["count"],4)
        self.assertIsNone(q["units"]["l"]["attached"])
        self.assertEqual(q["units"]["l"]["spent"],"0")
        self.assertEqual(q["units"]["g"]["cpa"],12)

    def test_last_lost_in_combat_is_different(self):
        v=axis(casualties=["u"])
        v["units"]["l"]["attached"]="g"
        h=play(v)
        send(h,"ARM","p",2)
        send(h)
        q=release(h)
        self.assertEqual(q["retained"],["g"])
        self.assertEqual(q["units"]["l"]["attached"],"g")
        self.assertNotIn("u",q["units"])
        self.assertEqual(q["equipped"]["g"],["light",2])
        self.assertFalse(q["returned"])

    def test_global_foreign_and_no_transfer_to_empty(self):
        v=base(groups={"g":"DE","h":"DE"},offers=[["JOIN",["b","h"]]])
        v["units"].update(h=hq(),a=piece("IT","other",attached="h"),
                          b=piece("IT","other"),d=piece(attached="h"))
        v["units"]["u"]["attached"]="g"
        v["units"]["l"]["attached"]="g"
        self.assertFalse(allowed(v))
        v["units"]["l"]["attached"]=None
        self.assertTrue(allowed(v))
        v["units"]["a"]["attached"]=None
        v["units"]["d"]["attached"]=None
        self.assertFalse(allowed(v))

    def test_national_and_armor_limits(self):
        v=base(offers=[["JOIN",["l","g"]]])
        v["units"]["u"].update(attached="g",kind="armor")
        self.assertFalse(allowed(v))
        v["units"]["u"].update(kind="infantry")
        v["units"]["l"]["kind"]="infantry"
        v["units"]["x"]=piece(attached="g")
        self.assertFalse(allowed(v))
        v["units"]["x"]["kind"]="machine"
        self.assertTrue(allowed(v))
        v["units"]["y"]=piece(kind="other",attached="g")
        self.assertFalse(allowed(v))

    def test_italian_slots_and_two_free_companies(self):
        v=base(groups={"g":"IT","h":"IT"},offers=[["JOIN",["l","h"]]])
        v["units"].update(g=hq("IT"),h=hq("IT"),a=piece("IT",attached="g"))
        self.assertFalse(allowed(v))
        v["units"]["a"]["attached"]=None
        self.assertTrue(allowed(v))
        v["units"].update(a=piece("IT",attached="h",level="company",stack=0),
                          b=piece("IT","other",attached="h"))
        v["units"]["l"].update(level="company",stack=0)
        h=play(v)
        send(h,"JOIN","l","h")
        self.assertEqual(h.state["reason"],"UNRESOLVED_DE_COMPANIES")
        self.assertFalse(h.state["history"])
        v["policy"]="TEXT"
        self.assertFalse(allowed(v))
        v["policy"]="CHART"
        self.assertTrue(allowed(v))

    def test_artillery_exception_and_effective_date(self):
        v=base(offers=[["JOIN",["z","g"]]])
        v["units"].update(u=piece(kind="gun",attached="g"),z=piece(kind="gun"))
        self.assertFalse(allowed(v))
        v["groups"]["g"]="A1"
        v["clock"]=[4,1]
        with self.assertRaises(ValueError):
            play(v)
        v["clock"]=[4,2]
        self.assertTrue(allowed(v))
        v["units"]["y"]=piece(kind="gun",attached="g")
        self.assertFalse(allowed(v))
        v["groups"]["h"]="A1"
        v["units"]["h"]=hq()
        with self.assertRaises(ValueError):
            play(v)

    def test_overcapacity_after_automatic_release(self):
        v=base(sites={"x":[2,0,False]},offers=[["LEAVE",["u"]]])
        v["units"].update(y=piece("IT",attached="g"))
        for k in ("u","l"):
            v["units"][k]["attached"]="g"
        self.assertFalse(allowed(v))
        v["sites"]["x"][0]=3
        self.assertTrue(allowed(v))

    def test_distinct_artillery_command(self):
        v=base(groups={"g":"COMMAND"},clock=[3,2],offers=[["JOIN",["l","g"]]])
        v["units"].update({f"d{k}":piece(kind="gun",attached="g") for k in range(3)})
        self.assertFalse(allowed(v))
        v["units"]["l"]["kind"]="gun"
        self.assertTrue(allowed(v))
        v["units"]["u"].update(kind="gun",attached="g")
        self.assertFalse(allowed(v))
        v["clock"]=[3,1]
        with self.assertRaises(ValueError):
            play(v)

    def test_inactive_headquarters_cannot_receive_guns(self):
        v=axis()
        v["units"]["u"]["attached"]=None
        self.assertFalse(allowed(v))
        v["offers"].append(["JOIN",["u","g"]])
        h=play(v)
        send(h,"JOIN","u","g")
        self.assertIn(["ARM",["p",2]],h.candidates("AX"))

    def test_shell_changes_do_not_create_capacity(self):
        v=axis(offers=[["LEAVE",["u"]],["JOIN",["l","g"]]])
        v["units"]["l"]["attached"]="g"
        h=play(v)
        send(h,"LEAVE","u")
        self.assertEqual(h.candidates("AX"),[["END",[]]])

    def test_cross_site_and_blocked_participant(self):
        v=base(offers=[["JOIN",["u","g"]]],sites={"x":[8,0,False],"y":[4,0,True]})
        for patch in (dict(at="y"),dict(training=True),dict(cohesion=-15),
                      dict(spent="12",cohesion=-13)):
            w=deepcopy(v)
            w["units"]["u"].update(patch)
            self.assertFalse(allowed(w))
        v["units"]["u"].update(cpa=1)
        h=play(v)
        send(h,"JOIN","u","g")
        self.assertEqual(h.state["units"]["u"]["cohesion"],-2)

    def test_shell_company_cannot_bypass_number_limits(self):
        v=base(offers=[["JOIN",["c","g"]]])
        v["units"].update(u=piece(attached="g"),a=piece(kind="gun",attached="g"),
                          z=piece(kind="other",attached="g"),
                          c=piece(level="company",shell=True))
        h=play(v)
        send(h,"JOIN","c","g")
        self.assertEqual(h.state["reason"],"UNRESOLVED_DE_COMPANIES")

    def test_battle_group_cannot_become_a_division_assignment(self):
        v=base()
        v["units"]["superior"]=hq(level="division")
        v["units"]["g"]["assigned"]="superior"
        with self.assertRaises(ValueError):
            play(v)

    def test_recipe_exhaustion_and_secret_offers(self):
        v=axis()
        h=play(v)
        first=h.record()
        for actor,op,args in (("CW","ARM",["p",2]),("AX","ARM",["p",4]),
                              ("AX","JOIN",["l","g"]),("AX","ARM",["p",True])):
            with self.assertRaises(ValueError):
                h.submit("trial",0,actor,op,args)
            self.assertEqual(h.record(),first)
        self.assertFalse({"stock","units","groups","offers","registry","targets","policy","plan"}
                         &h.observe("CW").keys())
        send(h,"ARM","p",2)
        with self.assertRaises(ValueError):
            send(h,"ARM","p",2)
        self.assertEqual(h.record()["cursor"],0)


class AugmentationTests(unittest.TestCase):
    def test_italian_last_loss_ends_in_explicit_hold(self):
        for loss in (True,False):
            v=axis(groups={"g":"IT"},units={"g":hq("IT"),"u":piece("IT",attached="g")},
                   casualties=["u"] if loss else [],offers=[["ARM",["p",2]],["LEAVE",["u"]]])
            h=play(v)
            send(h,"ARM","p",2)
            send(h) if loss else send(h,"LEAVE","u")
            self.assertEqual(h.state["reason"],"UNRESOLVED_DE_ITALIAN_EXIT")
            self.assertEqual(h.state["equipped"],{"g":["light",2]})
            self.assertEqual(h.state["units"]["u"]["attached"],"g")
            self.assertFalse(h.candidates("AX"))
            self.assertEqual(engine.restore(h.checkpoint(),expected=digest(h.checkpoint())).state,h.state)

    def test_carry_base_allowance_across_windows(self):
        h=play(axis(stock={"p":supply(count=2)}))
        send(h,"ARM","p",2)
        send(h)
        q=release(h)
        self.assertFalse(q["stock"])
        self.assertEqual(q["units"]["g"]["cpa"],9)
        v=axis(units=q["units"],stock=q["stock"],equipped=q["equipped"],offers=[["LEAVE",["u"]]])
        t=play(v)
        send(t,"LEAVE","u")
        send(t)
        self.assertEqual(release(t)["units"]["g"]["cpa"],12)
        v.update(depleted={"g":2})
        self.assertEqual(play(v).state["units"]["g"]["cpa"],12)

    def test_unspent_stock_loses_dead_destination(self):
        h=play(allied(casualties=["u"]))
        send(h,"ARM","p",2)
        send(h)
        q=release(h)
        self.assertEqual(q["pending"],{"p":supply(count=4,to=None)})
        self.assertFalse(q["stock"] or q["targets"])
        self.assertEqual(q["reassign"],{"p":"u"})

    def test_inactivity_precedes_disputed_terms(self):
        for patch in (dict(coverage=False),dict(clock=[1,1]),dict(offers=[["ARM",["p",3]]])):
            for change in (dict(training=True),dict(cohesion=-15)):
                v=axis(**patch)
                v["units"]["g"].update(change)
                self.assertFalse(allowed(v))
                v=allied(**patch)
                v["units"]["parent"].update(change)
                v["units"]["u"]["attached"]="parent"
                self.assertFalse(allowed(v))

    def test_rejected_duplicate_types_and_illegal_initial_census(self):
        for args in (dict(groups={"g":"A1"},clock=[3,2]),dict(registry={"r":["MAP","l",1,1]}),
                     dict(equipped={"g":["missing",1]}),dict(offers=[["LEAVE",["g"]]]),
                     dict(units={"g":hq(),"u":piece("CW",attached="g")}),dict(casualties=["u"]*2)):
            with self.assertRaises(ValueError):
                play(axis(**args))

    def test_complete_census_and_permission_both_required(self):
        v=axis(coverage=False)
        v["registry"]["west"][2]=0
        self.assertFalse(allowed(v))
        v=allied(coverage=False)
        v["registry"]["r"][2]=6
        self.assertFalse(allowed(v))

    def test_arm_does_not_retroactively_overdraw(self):
        v=axis()
        v["units"]["g"]["spent"]="10"
        h=play(v)
        send(h,"ARM","p",2)
        self.assertEqual(h.state["reason"],"UNRESOLVED_DE_CPA")
        self.assertEqual(h.state["units"]["g"]["cpa"],12)
        self.assertEqual(h.state["stock"],v["stock"])

    def test_eliminated_armed_battalion_debits_stock_once(self):
        h=play(allied(casualties=["u"]))
        send(h,"ARM","p",2)
        send(h)
        packet=release(h)
        self.assertNotIn("u",packet["units"])
        self.assertEqual(packet["losses"],{"u":["light",2]})
        self.assertFalse(packet["equipped"])
        self.assertEqual(packet["pending"]["p"]["count"],4)
        self.assertFalse(packet["returned"])

    def test_axis_individual_threshold_includes_boxes(self):
        for n in range(11):
            for site in ("MAP","BOX"):
                v=axis(registry={"one":[site,None,n,10],"extra":["MAP",None,100,100]})
                self.assertEqual(allowed(v),n>=7)
        h=play(axis(coverage=False))
        send(h,"ARM","p",2)
        self.assertEqual(h.state["reason"],"UNRESOLVED_DE_COVERAGE")
        self.assertFalse(h.state["equipped"])

    def test_axis_code_and_early_date(self):
        for patch in (dict(clock=[5,3]),dict(targets={"g":["X",True]})):
            for profile in ("TEXT","COMMON","CHART"):
                v=axis(policy=profile,**patch)
                if profile=="CHART":
                    self.assertFalse(allowed(v))
                    continue
                h=play(v)
                send(h,"ARM","p",2)
                self.assertEqual(h.state["phase"],"UNRESOLVED" if profile=="COMMON" else "ORG")
                self.assertEqual(h.state["stock"]["p"]["count"],6 if profile=="COMMON" else 4)
        self.assertTrue(allowed(axis(clock=[6,1])))
        self.assertFalse(allowed(axis(targets={"g":["q",False]})))

    def test_single_type_and_remaining_stock(self):
        v=axis(offers=[["ARM",["p",n]] for n in (1,2,4)]+[["ARM",["b",2]]])
        v["stock"]["b"]=supply(weapon="other")
        h=play(v)
        self.assertNotIn(["ARM",["p",1]],h.candidates("AX"))
        send(h,"ARM","p",2)
        self.assertIn(["ARM",["p",1]],h.candidates("AX"))
        self.assertNotIn(["ARM",["p",4]],h.candidates("AX"))
        self.assertNotIn(["ARM",["b",2]],h.candidates("AX"))
        self.assertEqual(h.state["units"]["g"]["spent"],"1")
        self.assertEqual(h.state["units"]["g"]["cpa"],9)

    def test_new_type_only_after_complete_loss(self):
        for lost in (1,2,3):
            v=axis(equipped={"g":["light",3]},depleted={"g":lost},
                   stock={"p":supply(weapon="other")})
            h=play(v)
            if lost==3:
                self.assertEqual(h.state["units"]["g"]["cpa"],12)
                send(h,"ARM","p",2)
            else:
                self.assertEqual(h.candidates("AX"),[["END",[]]])
            send(h)
            q=release(h)
            self.assertEqual(q["depleted"],{"g":["light",lost]})
            self.assertEqual(q["equipped"]["g"],["other",2] if lost==3 else ["light",3-lost])
            self.assertEqual(q["units"]["g"]["cpa"],10 if lost==3 else 9)
        for lost in (-1,0,True,4):
            with self.assertRaises(ValueError):
                play(axis(equipped={"g":["light",3]},depleted={"g":lost}))

    def test_axis_capture_and_no_untrained_equipment(self):
        for patch in (dict(captured=True),dict(trained=False),dict(count=1),dict(at="y")):
            v=axis(stock={"p":supply(**patch)})
            self.assertFalse(allowed(v))

    def test_odd_cost_has_explicit_profiles(self):
        for policy,expected in (("COMMON",None),("EXACT","3/2"),("UP","2"),("DOWN","1")):
            h=play(axis(offers=[["ARM",["p",3]]],rounding=policy))
            send(h,"ARM","p",3)
            if expected is None:
                self.assertEqual(h.state["reason"],"UNRESOLVED_DE_PRICE")
                self.assertEqual(h.state["stock"]["p"]["count"],6)
            else:
                self.assertEqual(h.state["units"]["g"]["spent"],expected)
                self.assertEqual(h.state["stock"]["p"]["count"],3)

    def test_italian_timing_uses_own_table(self):
        v=axis(clock=[6,2],groups={},targets={"g":["i",True]})
        v["units"]["g"]=hq("IT")
        v["units"]["u"]["attached"]=None
        h=play(v)
        send(h,"ARM","p",2)
        self.assertEqual(h.state["reason"],"UNRESOLVED_DE_AUTHORITY")
        v["clock"]=[7,1]
        h=play(v)
        send(h,"ARM","p",2)
        send(h)
        self.assertEqual(release(h)["equipped"],{"g":["light",2]})

    def test_british_date_parent_and_mobility(self):
        self.assertFalse(allowed(allied(clock=[7,3])))
        for parent,steps,ok in ((None,2,True),("parent",8,True),("parent",7,False)):
            v=allied(registry={"at":["MAP",parent,steps,8]})
            self.assertEqual(allowed(v),ok)
        for motor in (False,True):
            v=allied(targets={"u":["B",9,3,3,motor]},offers=[["ARM",["p",3]]],rounding="UP")
            v["units"]["u"]["cpa"]=23
            self.assertEqual(allowed(v),motor)
            if motor:
                h=play(v)
                send(h,"ARM","p",3)
                self.assertEqual(h.state["units"]["u"]["cpa"],23)
                self.assertEqual(h.state["units"]["u"]["spent"],"2")

    def test_assigned_lineage_not_temporary_attachment(self):
        v=allied(registry={"at":["MAP","division",7,8]})
        v["units"].update(division=hq("CW",level="division"),temp=hq("CW"))
        v["units"]["parent"]["assigned"]="division"
        v["units"]["u"]["attached"]="temp"
        self.assertFalse(allowed(v))
        v["registry"]["at"][1]="temp"
        h=play(v)
        send(h,"ARM","p",2)
        self.assertEqual(h.state["units"]["u"]["spent"],"1")
        self.assertEqual(h.state["units"]["temp"]["spent"],"1")
        self.assertEqual(h.state["units"]["parent"]["spent"],"0")

    def test_cw_footnote_mismatch_and_shell(self):
        for policy in ("COMMON","TEXT","CHART"):
            v=allied(policy=policy,targets={"u":["A",9,1,1,False]})
            v["units"]["u"]["shell"]=True
            self.assertEqual(allowed(v),policy!="TEXT")
            if policy!="TEXT":
                h=play(v)
                send(h,"ARM","p",2)
                self.assertEqual(h.state["reason"],"UNRESOLVED_DE_AUTHORITY" if policy=="COMMON" else "")
                self.assertTrue(h.state["units"]["u"]["shell"])

    def test_unsealed_roster_or_mutation(self):
        for patch in (dict(policy="YES"),dict(clock=[1,False]),dict(coverage=1),
                      dict(registry={"p":["MAP",None,True,2]}),dict(retained=["g"]),
                      dict(targets={"g":["b",1]}),dict(stock={"p":supply(count=True)}),
                      dict(offers=[["ARM",["p",True]]]),dict(offers=[["ARM",["p",1]]]*2),
                      dict(casualties=["g"]),dict(equipped={"g":["other",8]}),
                      dict(units={"g":hq(training="n")}),dict(extra=0),dict(proof="fake")):
            with self.assertRaises(ValueError,msg=str(patch)):
                play(axis(**patch))
        h=play(axis())
        send(h,"ARM","p",2)
        with self.assertRaises(ValueError):
            release(h)
        send(h)
        c=h.checkpoint()
        self.assertEqual(engine.restore(c,expected=digest(c)).state,h.state)
        for field,value in (("equipped",{}),("stock",{}),("phase","ORG"),("ledger",[])):
            with self.assertRaises(ValueError):
                m.validate(h.state|{field:value})
        with self.assertRaises(ValueError):
            engine.Engine(m.name,h.state,11)
        for field in ("events","tip","cursor","state"):
            cp=deepcopy(c)
            cp["record"][field]=False
            with self.assertRaises(ValueError):
                m.release(cp,expected=digest(cp))
        self.assertFalse(h.disposition().ranked)
