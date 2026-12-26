"""CE. Resolve the post-exchange branch in the real command stream."""
import unittest

from land import engine, assault_balance as ce
from land.kernel import SIDES,digest
from tests_land.test_encounter import send
from tests_land.test_fallback import reload
from tests_land.test_strength import facts,source


def setup(hit=2,*,pin=False):
    c = source(pin=pin)
    for side in SIDES:
        c["units"][side+"g"]["origin"] = "battery"+side
    c["tables"]["anti"]["rows"] = [[11,66,[hit,hit]]]
    c.update(reading=facts(),expected=digest(facts()),policy="CONTEXT")
    return c


def terms():
    return dict(retreat=2,penalty=1,pin=1,attack=6,defend=4)


def make(c=None,mode="AGREED",rates=None,seed=3):
    rules = terms() if rates is None else rates
    v = setup() if c is None else c
    return engine.Engine(ce.name,ce.opening(v,rules=rules,mode=mode,proof=digest(rules)),seed)


def run(h,plan=None,fire=(),reverse=False):
    if plan is None:
        plan = {}
    for _ in range(24):
        if h.state["phase"] not in ("FIRE","ASSIGN","ABSORB"):
            return h
        for side in reversed(SIDES) if reverse else SIDES:
            menu = h.candidates(side)
            if not menu:
                continue
            op,args = menu[0]
            if op == "FIRE":
                target = "CW" if side == "AX" else "AX"
                args = [args[0],target+"i" if side in fire else ""]
            elif op == "ASSIGN":
                k = args[0]
                args = [k,*plan.get(k,([1,2] if k.endswith("t") else [0,2]))]
            else:
                args = max(menu,key=lambda x:x[1][0].get("1"+side+"t",0))[1]
            send(h,side,op,*args)
            break
        else:
            raise AssertionError("no legal command")
    raise AssertionError("nonterminal")


def count(h):
    return sum(d["accepted"] for e in h.record()["events"] for d in e["draws"])


class PostExchange(unittest.TestCase):
    def test_arrival_exposure_has_its_own_settlement(self):
        v = setup(3)
        v["units"]["CWt"]["arrived"] = True
        with self.assertRaisesRegex(ValueError,"CE_ARRIVAL"):
            make(v)

    def test_mixed_site_is_not_an_ordinary_defense(self):
        v = setup(3)
        v["units"]["AXt"]["origin"] = "oCW"
        with self.assertRaisesRegex(ValueError,"CE_ORIGIN"):
            make(v)

    def test_pins_cannot_hide_missing_rating(self):
        v = setup(0,pin=True)
        del v["units"]["CWt"]
        v["units"]["CWi"]["close"] = 0
        h = run(make(v),{"AXt":[0,3]},fire=["AX"])
        self.assertEqual(h.state["reason"],"UNRESOLVED_CE_ZERO_RATING")
        self.assertFalse(h.state["extra"])
        self.assertEqual(count(h),2)
        self.assertEqual(h.state,reload(h).state)

    def test_unpriced_reply_cannot_imply_free_combat(self):
        h = run(make(setup(3)),{"AXt":[0,3],"AXi":[0,0]})
        r = h.state["report"]
        self.assertEqual(r["case"],"ATTACK_LOST")
        self.assertEqual(r["unpriced"],["AXi","AXt","CWi","CWt"])
        self.assertFalse(r["charges"])
        self.assertEqual(h.state,reload(h).state)

    def test_preserve_ordinary_result_and_damage_payment(self):
        h = run(make(setup(1)))
        s = h.state
        self.assertEqual(s["phase"],"DONE")
        self.assertEqual(s["report"]["case"],"ASSAULT")
        self.assertEqual(s["report"]["result"],s["battle"]["result"])
        self.assertEqual(count(h),8)
        self.assertFalse(s["extra"])
        self.assertFalse(h.disposition().strict)
        self.assertEqual(h.state,reload(h).state)

    def test_active_lost_orders_a_recheck_and_no_second_shot(self):
        h = run(make(),{"AXi":[0,0]})
        r = h.state["report"]
        self.assertEqual(r["case"],"ATTACK_LOST")
        self.assertEqual(h.state["phase"],"RECHECK")
        self.assertEqual(r["original"],{"AX":2,"CW":4})
        self.assertEqual(r["remaining"],{"AX":0,"CW":2})
        self.assertFalse(r["due"])
        self.assertFalse(r["result"])
        self.assertEqual(count(h),4)
        self.assertEqual(r["wrecks"]["AXt"],dict(at="oAX",anti=0,close=2))
        self.assertEqual(r["charges"],dict(AXi=6,AXt=6,CWi=4,CWt=4))
        self.assertEqual(h.state,reload(h).state)

    def test_both_lost_no_automatic_defender_charge(self):
        h = run(make(mode="SURVIVORS"),{"AXi":[0,0],"CWi":[0,0]})
        self.assertEqual(h.state["report"]["case"],"BOTH_LOST")
        self.assertFalse(h.state["report"]["due"])
        self.assertEqual(count(h),4)
        self.assertEqual(h.state,reload(h).state)

    def test_last_defender_allocation_may_not_be_backdated(self):
        h = run(make(),{"CWi":[0,0]})
        self.assertEqual(h.state["reason"],"UNRESOLVED_CE_DEFENSE_LOST")
        self.assertEqual(h.state["phase"],"BLOCKED")
        self.assertEqual(h.state["report"]["case"],"DEFENSE_LOST")
        self.assertFalse(h.state["report"]["due"])
        self.assertEqual(count(h),4)
        self.assertEqual(h.state,reload(h).state)

    def test_explicit_survivor_comparison_keeps_all_surviving_counters(self):
        h = run(make(mode="SURVIVORS"),{"CWi":[0,0]})
        r = h.state["report"]
        self.assertEqual(r["case"],"DEFENSE_LOST")
        self.assertEqual(h.state["phase"],"RETREAT_DUE")
        self.assertEqual(r["due"],dict(units=["CWi","CWt"],distance=2,dp=1))
        self.assertEqual(r["survivors"]["CW"],{"CWi":2,"CWt":1})
        self.assertFalse(h.candidates("CW"))
        self.assertEqual(count(h),4)
        self.assertEqual(h.state,reload(h).state)

    def test_original_no_defense_withheld_armor_stays(self):
        h = run(make(setup(0)),{"CWi":[0,0],"CWt":[0,0]})
        r = h.state["report"]
        self.assertEqual(r["case"],"NO_DEFENSE")
        self.assertEqual(r["due"]["units"],["CWi","CWt"])
        self.assertEqual(h.state["battle"]["no_exposure"],["AX"])
        self.assertEqual(count(h),0)
        self.assertEqual(h.state,reload(h).state)

    def test_no_defender_left_is_not_a_retreat(self):
        v = setup(3)
        del v["units"]["CWi"]
        h = run(make(v))
        self.assertEqual(h.state["phase"],"RECHECK")
        self.assertEqual(h.state["report"]["case"],"VACANT")
        self.assertFalse(h.state["report"]["survivors"]["CW"])
        self.assertFalse(h.state["report"]["due"])
        self.assertEqual(count(h),4)
        self.assertEqual(h.state,reload(h).state)

    def test_rear_gun_at_the_site_prevents_vacancy(self):
        v = setup(3)
        del v["units"]["CWi"]
        v["units"]["CWg"]["origin"] = "oCW"
        h = run(make(v))
        self.assertEqual(h.state["reason"],"UNRESOLVED_CE_REAR")
        self.assertNotEqual(h.state["report"]["case"],"VACANT")
        self.assertFalse(h.state["report"]["due"])
        self.assertEqual(h.state,reload(h).state)

    def test_only_pins_left_is_a_zero_defense_shift(self):
        v = setup(3,pin=True)
        h = run(make(v),fire=["AX"])
        s = h.state
        self.assertEqual(s["phase"],"DONE")
        self.assertEqual(s["report"]["case"],"ALL_PINNED")
        self.assertEqual(s["report"]["survivors"]["CW"],{"CWi":2})
        self.assertFalse(s["report"]["due"])
        self.assertEqual(s["report"]["diff"]["actual_d"],0)
        self.assertEqual(s["report"]["diff"]["ratio"],1)
        self.assertEqual(len(s["extra"]),4)
        self.assertEqual(count(h),10)
        self.assertEqual(h.state,reload(h).state)

    def test_initial_all_pins_preempt_failure_to_assign(self):
        v = setup(0,pin=True)
        del v["units"]["CWt"]
        h = run(make(v),{"AXt":[0,3]},fire=["AX"])
        self.assertEqual(h.state["report"]["case"],"ALL_PINNED")
        self.assertEqual(count(h),6)
        self.assertEqual(len(h.state["extra"]),4)
        self.assertEqual(h.state,reload(h).state)

    def test_active_and_other_owners_exchange_roles(self):
        for active,other in (("CW","AX"),("AX","CW")):
            v = setup() | dict(active=active)
            h = run(make(v),{other+"i":[0,0]},reverse=True)
            j = run(make(v),{other+"i":[0,0]})
            self.assertEqual(h.state,j.state)
            self.assertEqual(h.state["report"]["case"],"DEFENSE_LOST")
            self.assertEqual(h.state["report"]["charges"][active+"i"],6)
            self.assertEqual(h.state["report"]["charges"][other+"i"],4)
            self.assertEqual(h.state,reload(h).state)

    def test_no_initial_attack_and_no_mandate_are_not_kills(self):
        h = run(make(),{"AXt":[0,0],"AXi":[0,0]})
        self.assertEqual(h.state["reason"],"UNRESOLVED_AK_NO_ATTACK")
        self.assertEqual(h.state["phase"],"BLOCKED")
        self.assertFalse(h.state["report"])
        self.assertEqual(count(h),0)

    def test_no_rating_not_equivalent_to_pinning(self):
        v = setup()
        del v["units"]["CWt"]
        v["units"]["CWi"]["close"] = 0
        h = run(make(v),{"AXt":[0,3],"CWi":[0,0]})
        self.assertEqual(h.state["reason"],"UNRESOLVED_CE_ZERO_RATING")
        self.assertFalse(h.state["extra"])
        self.assertEqual(count(h),0)

    def test_wrong_mode_wrong_rate_and_invalid_hash(self):
        for value in (False,True,"",-1,0):
            for field in terms():
                with self.subTest(field=field,value=value),self.assertRaises(ValueError):
                    make(rates=terms() | {field:value})
        with self.assertRaises(ValueError):
            make(mode="STRICT")
        with self.assertRaises(ValueError):
            ce.opening(setup(),rules=terms(),mode="AGREED",proof="stale")

    def test_orders_remain_sealed_and_tampering_does_not_advance(self):
        h = make()
        send(h,"AX","FIRE","AXg","")
        self.assertNotIn("AXg",str(h.observe("CW")))
        old = h.checkpoint()
        with self.assertRaises(ValueError):
            send(h,"CW","ABSORB",{})
        self.assertEqual(h.checkpoint(),old)
        send(h,"CW","FIRE","CWg","")
        send(h,"CW","ASSIGN","CWi",0,0)
        self.assertNotIn("CWi",str(h.observe("AX")))
        self.assertNotIn("rules",h.observe("CW"))
        self.assertEqual(h.state,reload(h).state)

    def test_outcome_does_not_release_hidden_losses(self):
        h = run(make(mode="SURVIVORS"),{"CWi":[0,0]})
        for side in SIDES:
            data = h.observe(side)
            other = "AX" if side=="CW" else "CW"
            self.assertNotIn(other+"t",str(data))
            self.assertNotIn("wrecks",data)
            self.assertNotIn("charges",data)
            self.assertFalse(h.candidates(side))
        self.assertEqual(h.state,reload(h).state)

    def test_recompute_obligations_loss_claims_and_ownership(self):
        h = run(make(mode="SURVIVORS"),{"CWi":[0,0]})
        for k in ("original","remaining","survivors","wrecks","charges","due"):
            s = h.state
            s["report"][k].clear()
            with self.subTest(k=k),self.assertRaises(ValueError):
                ce.validate(s)
        for k,v in (("mode","AGREED"),("phase","DONE"),("reason","FREE"),("extra",[1])):
            with self.assertRaises(ValueError):
                ce.validate(h.state | {k:v})
        with self.assertRaises(ValueError):
            engine.Engine(ce.name,h.state,2)

    def test_no_replacement_roll_for_missing_cell(self):
        v = setup(0,pin=True)
        del v["units"]["CWt"]
        t = v["tables"]["close"]
        t["gaps"] = [[0,"defend",11,66]]
        h = run(make(v),{"AXt":[0,3]},fire=["AX"])
        self.assertEqual(h.state["reason"],"UNRESOLVED_CRT_GAP")
        self.assertEqual(h.state["phase"],"BLOCKED")
        self.assertFalse(h.candidates("CW"))
        self.assertEqual(len(h.state["extra"]),4)
        self.assertEqual(count(h),6)
        self.assertEqual(h.state,reload(h).state)
