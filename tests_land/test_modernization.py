"""DF. Invented unit classes and supplies for one or more organization windows."""
from copy import deepcopy
import unittest
from land import modernization as m,engine
from land.kernel import digest


def rates(**patch):
    return dict(start=4,infantry=[7,1,2,2,2,1,1],new=[2,4],listed=[3,4],
                text={"IT":["i"],"DE":["x"],"CW":["k","l","m","n"]},
                chart={"IT":["i"],"DE":["d"],"CW":["k","l","m","n"]},
                inf_codes=["f"],uses={"DE":["a"],"IT":["b","c","r"],"CW":["z"]},
                classes={"IT":{"i":["scout",0,4,2,4]},
                         "DE":{"d":["scout",0,4,2,6],"e":["scout",1,4,2,6]},
                         "CW":{"k":["scout",0,3,2,6],"l":["scout",0,4,2,4],
                               "m":["scout",1,4,2,4],"n":["scout",0,1,2,4],
                               "f":["infantry",0,1,2,5],"g":["infantry",0,1,1,4],
                               "h":["infantry",0,1,2,4]}},
                costs=[1,2,1,1],recon="r",block=2,cost=1,bonus_limit=8,static_cpa=9,
                collapse=-15,idle_gain=4,vacate_gain=2)|patch


def unit(**patch):
    return dict(side="CW",nation="CW",kind="recce",level="battalion",at="x",assigned=None,
                attached=None,spent="0",training=False,cohesion=0,cpa=9,code="k",steps=4,
                changed=False,known=True,arrived=[1,1])|patch


def head(**patch):
    return unit(**(dict(kind="other_hq",level="brigade",code=None,steps=None)|patch))


def stock(**patch):
    return dict(nation="CW",to="u",at="x",model="z",count=6,trained=True,
                purpose="IMPROVE",spent="0")|patch


def plan(**patch):
    return dict(proof=digest("supply"),clock=[8,2],side="CW",rules=rates(),policy="COMMON",
                assault="COMMON",rounding="EXACT",units={"u":unit()},stock={"a":stock()},
                offers={"fit":["IMPROVE",[["a",1]]]})|patch


def foot(**patch):
    return plan(units={"u":unit(kind="infantry",code="f")},
                stock={"a":stock(model="infantry",trained=False)},
                offers={"fit":["IMPROVE",[["a",4]]]})|patch


def axis(country="IT",**patch):
    return plan(side="AX",units={"u":unit(side="AX",nation=country,code="i" if country=="IT" else "d")},
                stock={"a":stock(nation=country,model="b" if country=="IT" else "a")})|patch


def start(v):
    return engine.Engine(m.name,m.opening(v,expected=digest(v)),17)


def send(h,order="fit"):
    actor=h.state["plan"]["side"]
    return h.submit("action"+str(h.version),h.version,actor,"APPLY" if order else "END",
                    [order] if order else [])


def receipt(h):
    cp=h.checkpoint()
    return m.release(cp,expected=digest(cp))


def attempt(v):
    h=start(v)
    if ["APPLY",["fit"]] not in h.candidates(v["side"]):
        return "DENY"
    send(h)
    return h.state["reason"] or "ALLOW"


class ArmoredEquipment(unittest.TestCase):
    def test_one_step_missing_or_already_full(self):
        for before in range(1,7):
            h=start(plan(units={"u":unit(steps=before)}))
            send(h)
            send(h,None)
            q=receipt(h)
            self.assertEqual(q["ratings"]["u"],[2,4,2])
            self.assertEqual(q["units"]["u"]["steps"],min(6,before+1))
            self.assertEqual(q["stock"]["a"]["count"],5)
            self.assertEqual(q["receipts"][0]["gain"],int(before<6))
            self.assertFalse(q["strict"] or q["ranked"])

    def test_original_zero_and_no_second_upgrade(self):
        self.assertEqual(attempt(plan(units={"u":unit(code="m")})),"DENY")
        v=plan(units={"u":unit(code="l")})
        v["offers"]["repeat"]=deepcopy(v["offers"]["fit"])
        h=start(v)
        send(h)
        self.assertEqual(h.candidates("CW"),[["END",[]]])
        send(h,None)
        q=receipt(h)
        self.assertEqual(q["ratings"]["u"],[2,4,2])
        self.assertEqual(attempt(v|dict(units=q["units"],stock=q["stock"])),"DENY")

    def test_date_inclusive_and_arrival(self):
        for stamp,ok in (([3,3],False),([4,1],True),([111,3],True)):
            self.assertEqual(attempt(plan(clock=stamp))=="ALLOW",ok)
        with self.assertRaises(ValueError):
            start(plan(units={"u":unit(arrived=[8,3])}))

    def test_branch_conflict_not_permission_for_engineers(self):
        for p,expect in (("TEXT","DENY"),("CHART","ALLOW"),("COMMON","UNRESOLVED_DF_CODE")):
            v=axis("DE",policy=p)
            self.assertEqual(attempt(v),expect)
            v["units"]["u"].update(kind="other",code="x")
            self.assertEqual(attempt(v),"DENY")

    def test_unlisted_offensive_value(self):
        for p,result in (("COMMON","UNRESOLVED_DF_ATTACK"),("ALL_ZERO","ALLOW"),("LISTED","DENY")):
            self.assertEqual(attempt(plan(assault=p,units={"u":unit(code="n")})),result)

    def test_infantry_division_or_special_brigade(self):
        for role,rank in (("infantry_division","division"),("exception","brigade")):
            units={"u":unit(assigned="p"),"p":head(kind=role,level=rank)}
            self.assertEqual(attempt(plan(units=units)),"DENY")
            units["u"].update(assigned=None,attached="p")
            self.assertEqual(attempt(plan(units=units)),"ALLOW")

    def test_parent_chain_and_unknown(self):
        units={"u":unit(assigned="b"),"b":head(assigned="d"),
               "d":head(kind="infantry_division",level="division")}
        self.assertEqual(attempt(plan(units=units)),"DENY")
        units["d"].update(kind="other_hq",known=False)
        self.assertEqual(attempt(plan(units=units)),"UNRESOLVED_DF_LINEAGE")
        self.assertEqual(attempt(plan(units={"u":unit(known=False)})),"UNRESOLVED_DF_IDENTITY")

    def test_national_models_and_local_stock(self):
        for model in ("b","c","z","a","infantry"):
            self.assertEqual(attempt(axis(stock={"a":stock(nation="IT",model=model)})),
                             "ALLOW" if model in ("b","c") else "DENY")
        for patch in (dict(at="other"),dict(trained=False),dict(spent="10"),dict(nation="DE"),
                      dict(purpose="RESTORE"),dict(model="r")):
            self.assertEqual(attempt(plan(stock={"a":stock(**patch)})),"DENY")

    def test_recon_point_conversion_per_subtype(self):
        for kind in ("recce","car"):
            for n in (1,2,3):
                v=axis(stock={"a":stock(nation="IT",model="r")},
                       offers={"fit":["IMPROVE",[["a",n]]]})
                v["units"]["u"]["kind"]=kind
                self.assertEqual(attempt(v)=="ALLOW",n==(1 if kind=="recce" else 2))

    def test_charge_immediate_attachment_only(self):
        v=plan(units={"u":unit(assigned="orig",attached="b",cpa=2,spent="1"),
                      "b":head(attached="d"),"d":head(level="division"),"orig":head()})
        h=start(v)
        send(h)
        self.assertEqual([h.state["units"][k]["spent"] for k in ("u","b","d","orig")],
                         ["3/2","1/2","0","0"])
        for k in ("u","b"):
            w=deepcopy(v)
            w["units"][k]["training"]=True
            self.assertEqual(attempt(w),"DENY")

    def test_fractional_penalty_holds_the_whole_batch(self):
        for k in ("u","p"):
            v=plan(units={"u":unit(attached="p"),"p":head()})
            v["units"][k].update(cpa=1,spent="1")
            h=start(v)
            send(h)
            self.assertEqual(h.state["reason"],"UNRESOLVED_FRACTIONAL_DP")
            self.assertEqual(h.state["units"],v["units"])
            self.assertEqual(h.state["stock"],v["stock"])
            h=start(v|dict(rounding="UP"))
            send(h)
            self.assertEqual(h.state["units"][k]["cohesion"],-1)

    def test_rounding_must_be_explicit(self):
        for r,p in (("EXACT","1/2"),("UP","1"),("DOWN","0"),("COMMON",None)):
            h=start(plan(rounding=r))
            send(h)
            if p is None:
                self.assertEqual(h.state["reason"],"UNRESOLVED_DF_PRICE")
                self.assertEqual(h.state["stock"]["a"]["count"],6)
                self.assertFalse(h.candidates("CW"))
            else:
                self.assertEqual(h.state["units"]["u"]["spent"],p)


class FootEquipment(unittest.TestCase):
    def test_simultaneous_all_current_strength_and_no_gain(self):
        for steps in range(1,6):
            v=foot(units={"u":unit(kind="infantry",code="f",steps=steps)})
            for n in range(1,7):
                v["offers"]["fit"][1][0][1]=n
                self.assertEqual(attempt(v)=="ALLOW",n==steps)
            v["offers"]["fit"][1][0][1]=steps
            h=start(v)
            send(h)
            self.assertEqual(h.state["ratings"]["u"],[0,2,2])
            self.assertEqual(h.state["units"]["u"]["steps"],steps)

    def test_upgrade_earliest_and_codes(self):
        self.assertEqual(attempt(foot(clock=[6,3])),"DENY")
        self.assertEqual(attempt(foot(clock=[7,1])),"ALLOW")
        for p,expect in (("COMMON","UNRESOLVED_DF_CODE"),("TEXT","ALLOW"),("CHART","DENY")):
            v=foot(policy=p)
            v["units"]["u"]["code"]="h"
            self.assertEqual(attempt(v),expect)
            v["units"]["u"]["code"]="g"
            self.assertEqual(attempt(v),"DENY")

    def test_split_delivery_spends_both_or_neither(self):
        v=foot(stock={"a":stock(model="infantry",count=2,trained=False),
                      "b":stock(model="infantry",count=2)},
               offers={"fit":["IMPROVE",[["a",2],["b",2]]]})
        h=start(v)
        send(h)
        send(h,None)
        self.assertEqual(receipt(h)["stock"],{})
        for patch in (dict(at="y"),dict(count=1),dict(purpose="RESTORE"),dict(model="z")):
            w=deepcopy(v)
            w["stock"]["b"].update(patch)
            self.assertEqual(attempt(w),"DENY")

    def test_ordinary_delivery_after_upgrade(self):
        v=foot()
        v["stock"]["r"]=stock(model="infantry",count=1,purpose="RESTORE")
        v["offers"]["fill"]=["RESTORE",[["r",1]]]
        h=start(v)
        self.assertNotIn(["APPLY",["fill"]],h.candidates("CW"))
        send(h)
        send(h,"fill")
        send(h,None)
        q=receipt(h)
        self.assertEqual([q["units"]["u"][k] for k in ("steps","spent","changed")],[5,"5/2",True])
        self.assertNotIn("r",q["stock"])
        self.assertEqual(q["stock"]["a"]["count"],2)
        self.assertEqual([x["gain"] for x in q["receipts"]],[0,1])

    def test_followup_requires_trained_general_points_and_room(self):
        for trained,n,ok in ((False,1,False),(True,1,True),(True,2,False)):
            v=foot(stock={"a":stock(model="infantry",trained=trained,purpose="RESTORE")},
                   offers={"fit":["RESTORE",[["a",n]]]})
            v["units"]["u"]["changed"]=True
            self.assertEqual(attempt(v)=="ALLOW",ok)
        v["stock"]["a"]["purpose"]="IMPROVE"
        self.assertEqual(attempt(v),"DENY")

    def test_no_mixing_of_beneficiaries(self):
        v=foot(stock={"a":stock(model="infantry"),"b":stock(to="j",model="infantry")},
               offers={"fit":["IMPROVE",[["a",2],["b",2]]]})
        v["units"]["j"]=unit(kind="infantry",code="f")
        self.assertEqual(attempt(v),"DENY")

    def test_nonunit_conversion_cost(self):
        v=foot(rules=rates(infantry=[7,1,2,2,2,2,3]))
        v["units"]["u"]["steps"]=2
        v["offers"]["fill"]=["RESTORE",[["r",3]]]
        v["stock"]["r"]=stock(model="infantry",count=3,purpose="RESTORE")
        h=start(v)
        send(h)
        send(h,"fill")
        send(h,None)
        self.assertEqual(receipt(h)["units"]["u"]["steps"],3)


class Protocol(unittest.TestCase):
    def test_illegal_requests_are_atomic(self):
        h=start(plan())
        before=h.record()
        for actor,op,args in (("AX","APPLY",["fit"]),("CW","APPLY",["bogus"]),
                              ("CW","APPLY",[1]),("CW","END",["fit"])):
            with self.assertRaises(ValueError):
                h.submit("invalid",0,actor,op,args)
            self.assertEqual(h.record(),before)
        self.assertFalse(h.candidates("AX"))
        self.assertFalse({"units","stock","offers","ratings"}&h.observe("AX").keys())
        old=h.observe("CW")
        old["units"].clear()
        self.assertEqual(h.record(),before)
        send(h)
        with self.assertRaises(ValueError):
            send(h)

    def test_misspelt_conversion_code_cannot_lower_cost(self):
        for code in ("infantry","unknown","z"):
            v=axis(rules=rates(recon=code),stock={"a":stock(nation="IT",model="r")})
            v["units"]["u"]["kind"]="car"
            with self.assertRaises(ValueError):
                start(v)

    def test_bad_input(self):
        for patch in (dict(clock=[3,True]),dict(assault="ALL"),dict(proof="x"),dict(extra=1),
                      dict(units={"u":unit(steps=True)}),dict(units={"u":unit(code="f")}),
                      dict(units={"u":unit(changed=True,code="m")}),
                      dict(rules=rates(block=False)),dict(stock={"a":stock(count=0)}),
                      dict(offers={"x":["IMPROVE",[["a",True]]]}),
                      dict(offers={"x":["IMPROVE",[["a",1],["a",1]]]}),
                      dict(offers={"x":["IMPROVE",[["a",1],["j",1]]]})):
            with self.assertRaises(ValueError,msg=str(patch)):
                start(plan(**patch))

    def test_checkpoint_and_mutation(self):
        h=start(plan())
        send(h)
        with self.assertRaises(ValueError):
            receipt(h)
        send(h,None)
        cp=h.checkpoint()
        self.assertEqual(engine.restore(cp,expected=digest(cp)).record(),h.record())
        self.assertEqual(h.record()["cursor"],0)
        for k in ("stock","ratings","units","receipts","ledger"):
            with self.assertRaises(ValueError):
                m.validate(h.state|{k:None})
        with self.assertRaises(ValueError):
            engine.Engine(m.name,h.state,17)
        for k in ("events","tip","state"):
            bad=deepcopy(cp)
            bad["record"][k]=None
            with self.assertRaises(ValueError):
                m.release(bad,expected=digest(bad))

    def test_no_mutation_on_unresolved(self):
        h=start(axis("DE"))
        before=h.state
        send(h)
        after=h.state
        self.assertEqual(after["phase"],"UNRESOLVED")
        self.assertEqual([before[k] for k in ("units","stock","ratings","receipts")],
                         [after[k] for k in ("units","stock","ratings","receipts")])
        with self.assertRaises(ValueError):
            receipt(h)


class ConsecutiveWindows(unittest.TestCase):
    def setup_prior(self,**patch):
        v=foot(**patch)
        h=start(v)
        send(h)
        send(h,None)
        cp=h.checkpoint()
        w=dict(prior=digest(cp),clock=[8,3],quiet=True,
               arrivals={"p":stock(model="infantry",count=1,purpose="RESTORE")},
               offers={"fit":["RESTORE",[["p",1]]]})
        return cp,w

    def test_followup_seals_new_points_against_the_right_receipt(self):
        cp,w=self.setup_prior()
        child=m.followup(cp,w,expected=digest(cp),authorized=digest(w))
        self.assertTrue(child["units"]["u"]["changed"])
        self.assertEqual(child["units"]["u"]["spent"],"0")
        self.assertEqual(child["stock"]["a"]["count"],2)
        h=engine.Engine(m.name,child,21)
        send(h)
        send(h,None)
        self.assertEqual(receipt(h)["units"]["u"]["steps"],5)
        self.assertEqual(receipt(h)["units"]["u"]["spent"],"1/2")
        self.assertEqual(receipt(h)["stock"]["a"]["purpose"],"IMPROVE")

    def test_refuse_substitution_skips_and_end_of_campaign(self):
        cp,w=self.setup_prior()
        for patch in (dict(prior="fake"),dict(clock=[9,1]),dict(quiet=False),dict(extra=True),
                      dict(arrivals={"a":stock()},offers={})):
            with self.assertRaises(ValueError):
                m.followup(cp,w|patch,expected=digest(cp),authorized=digest(w|patch))
        with self.assertRaises(ValueError):
            m.followup(cp,w|dict(offers={}),expected=digest(cp),authorized=digest(w))
        cp,w=self.setup_prior(clock=[111,3])
        with self.assertRaises(ValueError):
            m.followup(cp,w,expected=digest(cp),authorized=digest(w))

    def test_consumed_lot_cannot_be_reintroduced(self):
        cp,w=self.setup_prior(stock={"a":stock(model="infantry",count=4)})
        w.update(arrivals={"a":w["arrivals"]["p"]},offers={"fit":["RESTORE",[["a",1]]]})
        with self.assertRaises(ValueError):
            m.followup(cp,w,expected=digest(cp),authorized=digest(w))

    def test_retirement_persists_across_gt_rollover(self):
        cp,w=self.setup_prior(stock={"a":stock(model="infantry",count=4)})
        h=engine.Engine(m.name,m.followup(cp,w,expected=digest(cp),authorized=digest(w)),27)
        send(h)
        send(h,None)
        child=h.checkpoint()
        third=dict(prior=digest(child),quiet=True,clock=[9,1],offers={},arrivals={})
        ok=m.followup(child,third,expected=digest(child),authorized=digest(third))
        self.assertEqual(ok["plan"]["retired"],["a","p"])
        third.update(arrivals={"a":stock()})
        with self.assertRaises(ValueError):
            m.followup(child,third,expected=digest(child),authorized=digest(third))

    def test_quiet_transfer_does_not_revive_an_exhausted_lot(self):
        cp,w=self.setup_prior(stock={"a":stock(model="infantry"),
                                     "lost":stock(model="infantry",spent="10")})
        with self.assertRaisesRegex(ValueError,"UNRESOLVED_DF_POINT_COLLAPSE"):
            m.followup(cp,w,expected=digest(cp),authorized=digest(w))
