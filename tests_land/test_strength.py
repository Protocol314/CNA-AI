"""CC. Synthetic ratings, paired readings and sealed owner claims."""
from copy import deepcopy
import unittest

from land import encounter, engine, strength as cc
from land.kernel import SIDES,digest
from tests_land.test_encounter import mixed,send
from tests_land.test_fallback import reload


def facts():
    return dict(printed="ADD",correction="MULTIPLY",body="DIVIDE",factor=8,zero=3,
                rounding=[[19,2],[20,3]],fire=[[5,4],[2,5]],total=[30,4],
                split=[2,4,1],close=[[17,3],20,3],aa=[5,7,35])


def source(gun=13,anti=4,pin=False):
    s = mixed(hit=0,pin=pin)
    for t in s["tables"].values():
        t["divisor"] = 8
    for side in SIDES:
        s["units"][side+"g"]["gun"] = gun
        s["units"][side+"t"]["anti"] = anti
    return {k:s[k] for k in ("units","active","tables")}


def new(src=None,policy="CONTEXT"):
    return engine.Engine(cc.name,cc.opening(**(source() if src is None else src),
        reading=facts(),expected=digest(facts()),policy=policy),3)


def fire(h,target=True):
    for side in SIDES:
        send(h,side,"FIRE",side+"g",encounter.foe(side)+"i" if target else "")


def assign(h):
    for side in SIDES:
        if side+"i" not in h.state["pinned"]:
            send(h,side,"ASSIGN",side+"i",0,2)
        send(h,side,"ASSIGN",side+"t",1,2)


class Strength(unittest.TestCase):
    def test_reject_missing_tables_before_any_order(self):
        for kind,key in (("barrage","columns"),("barrage","faces"),("anti","faces"),
                         ("anti","rows"),("close","columns"),("close","prisoners"),
                         ("close","correction"),("close","gaps")):
            c = source()
            del c["tables"][kind][key]
            with self.subTest(part=kind,key=key),self.assertRaises(ValueError):
                new(c)

    def test_reject_dice_gaps_and_ragged_columns(self):
        for edge in ("dice","anti","barrage","ratio","close"):
            c = source()
            t = c["tables"]
            if edge == "dice":
                t["anti"]["faces"] = True
            elif edge == "anti":
                t["anti"]["rows"] = [[11,42,[0,1]],[43,66,[1]]]
            elif edge == "barrage":
                t["barrage"]["columns"][0][2][0][1] = 65
            elif edge == "ratio":
                t["close"]["ratio"] = 1
            else:
                del t["close"]["columns"][0]["capt_d"]
            with self.subTest(edge=edge),self.assertRaises(ValueError):
                new(c)

    def test_multiple_examples_select_one_operator(self):
        x = cc.calibrate(facts(),expected=digest(facts()))
        self.assertEqual(x["matches"],dict(ADD=0,MULTIPLY=0,DIVIDE=5))
        self.assertFalse(x["strict"])

    def test_reject_modified_worked_example_even_after_resigning(self):
        for field,new_value in (("zero",4),("body","ADD"),("aa",[5,7,5]),("total",[29,4]),
                ("fire",[[5,4],[False,10]]),("split",[5,4,3]),("rounding",[[17,2],[18,3]]),
                ("close",[[12,8],20,2])):
            v = facts() | {field:new_value}
            with self.subTest(field=field),self.assertRaises(ValueError):
                cc.calibrate(v,expected=digest(v))
        with self.assertRaises(ValueError):
            cc.calibrate(facts(),expected="")

    def test_inclusive_half_and_adjacent_points(self):
        for raw in range(1,257):
            n = cc.strength("ANTI",raw,8,policy="CONTEXT")
            self.assertEqual(n,raw//8 + int(raw%8>=4))
        for invalid in (True,0,-1,1.2):
            with self.assertRaises(ValueError):
                cc.strength("BARRAGE",invalid,8,policy="CONTEXT")

    def test_conditional_low_strength_and_aa(self):
        for kind in ("CLOSE","PROBE"):
            self.assertEqual(cc.strength(kind,3,8,policy="COMMON",other=7),3)
            self.assertEqual(cc.strength(kind,3,8,policy="CONTEXT",other=8),0)
            with self.assertRaisesRegex(ValueError,"CC_OPERATOR"):
                cc.strength(kind,7,8,policy="COMMON",other=8)
        self.assertEqual(cc.strength("AA",153,8,policy="COMMON"),153)
        for kind in ("ARMOR","VULNERABILITY","CLOSE"):
            with self.assertRaises(ValueError):
                cc.strength(kind,3,8,policy="CONTEXT")

    def test_table_and_profile_must_be_pinned(self):
        for bad in ("barrage","anti","close"):
            c = source()
            c["tables"][bad]["divisor"] += 1
            with self.assertRaises(ValueError):
                new(c)
        with self.assertRaises(ValueError):
            new(policy="STRICT")
        h = new()
        cp = h.checkpoint()
        cp["start"]["reading"]["aa"][-1] += 1
        with self.assertRaises(ValueError):
            engine.restore(cp,expected=digest(cp))

    def test_no_roll_before_operator_agreement(self):
        h = new(policy="COMMON")
        fire(h)
        self.assertEqual(h.state["reason"],"UNRESOLVED_CC_OPERATOR")
        self.assertEqual(h.record()["cursor"],0)
        self.assertFalse(h.state["pinned"])
        self.assertFalse(h.candidates("CW"))
        self.assertEqual(h.state,reload(h).state)

    def test_anti_stop_is_not_a_free_roll(self):
        h = new(policy="COMMON")
        fire(h,False)
        assign(h)
        self.assertEqual(h.state["reason"],"UNRESOLVED_CC_OPERATOR")
        self.assertEqual(h.record()["cursor"],0)
        self.assertEqual(h.state,reload(h).state)

    def test_close_disagreement_consumes_no_dice(self):
        h = new(policy="COMMON")
        fire(h,False)
        for side in SIDES:
            for k in ("i","t"):
                send(h,side,"ASSIGN",side+k,0,2)
        for side in SIDES:
            send(h,side,*self._claim(h,side))
        self.assertEqual(h.state["reason"],"UNRESOLVED_CC_OPERATOR")
        self.assertEqual(h.record()["cursor"],0)
        self.assertEqual(h.state,reload(h).state)

    def _claim(self,h,side):
        op,args = h.candidates(side)[0]
        return op,*args

    def test_same_target_rounds_only_once(self):
        c = source(gun=3)
        units = c["units"]
        units["AXg"].update(role="front")
        units["AXu"] = units["AXg"].copy()
        h = new(c)
        send(h,"AX","FIRE","AXg","CWi")
        send(h,"AX","FIRE","AXu","CWi")
        send(h,"CW","FIRE","CWg","")
        self.assertEqual(h.state["power"],[["BARRAGE","CWi",6,1]])
        self.assertEqual(h.state["phase"],"ASSIGN")
        self.assertNotIn("power",h.observe("CW"))

    def test_do_not_merge_separate_targets_or_pull_a_zero_column(self):
        c = source(gun=3)
        u = c["units"]
        u["AXg"].update(role="front")
        u["AXu"] = u["AXg"].copy()
        u["CWj"] = u["CWi"].copy()
        h = new(c)
        send(h,"AX","FIRE","AXg","CWi")
        send(h,"AX","FIRE","AXu","CWj")
        send(h,"CW","FIRE","CWg","")
        self.assertEqual(h.state["reason"],"UNRESOLVED_CC_ZERO_BARRAGE")
        self.assertEqual(h.record()["cursor"],0)

    def test_out_of_chart_before_either_side_fires(self):
        c = source()
        c["units"]["AXg"]["gun"] = 808
        h = new(c)
        fire(h)
        self.assertEqual(h.state["reason"],"UNRESOLVED_BARRAGE_POWER")
        self.assertEqual(h.record()["cursor"],0)
        self.assertEqual(h.state,reload(h).state)

    def test_fractional_barrage_and_anti_half_in_one_sealed_exchange(self):
        h = new()
        fire(h)
        assign(h)
        for side in SIDES:
            send(h,side,*self._claim(h,side))
        s = h.state
        self.assertEqual(s["phase"],"DONE")
        self.assertEqual([r[3] for r in s["power"]],[2,2,1,1,2,2])
        self.assertFalse(h.disposition().strict)
        self.assertEqual(h.state,reload(h).state)
        bad = deepcopy(s)
        bad["power"][1][-1] += 1
        with self.assertRaises(ValueError):
            cc.validate(bad)

    def test_pins_never_grant_missing_close_power(self):
        h = new(source(pin=True))
        fire(h)
        self.assertEqual(set(h.state["pinned"]),{"AXi","CWi"})
        assign(h)
        for side in SIDES:
            send(h,side,*self._claim(h,side))
        self.assertEqual(h.state["points"],{"AX":8,"CW":8})
        self.assertEqual(h.state,reload(h).state)

    def test_completed_fire_log_cannot_disappear_mid_allocation(self):
        h = new()
        fire(h)
        for i in range(2):
            s = h.state
            s["power"] = []
            with self.assertRaises(ValueError):
                cc.validate(s)
            if i == 0:
                assign(h)

    def test_compare_actual_damage_and_raw_strength_before_rounding(self):
        h = new()
        fire(h)
        assign(h)
        for side in reversed(SIDES):
            send(h,side,*self._claim(h,side))
        for k in ("points","claims","losses","basic","damage","rolls"):
            s = h.state
            if k == "points":
                s["points"]["AX"] += 1
                s["power"][-2][2] += 1
            elif k == "claims":
                s["claims"]["AX"]["1AXt"] = 1
            elif k == "losses":
                s["losses"]["AX"] = {"AXt":9}
            elif k == "basic":
                s["differential"]["basic"] = 777
            elif k == "damage":
                s["damage"]["CW"] += 1
            else:
                s["rolls"].pop()
            with self.subTest(field=k),self.assertRaises(ValueError):
                cc.validate(s)
        self.assertNotIn("rolls",h.observe("CW"))
        self.assertEqual(h.state,reload(h).state)

    def test_interleaved_owners_use_the_same_sealed_choices(self):
        h = new()
        send(h,"CW","FIRE","CWg","AXi")
        send(h,"AX","FIRE","AXg","CWi")
        for tag,x,y in (("i",0,2),("t",1,2)):
            for side in reversed(SIDES):
                send(h,side,"ASSIGN",side+tag,x,y)
        for side in SIDES:
            send(h,side,*self._claim(h,side))
        self.assertEqual(h.state["phase"],"DONE")
        self.assertEqual(h.state,reload(h).state)
