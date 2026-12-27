"""CU. Synthetic terrain and a small ordered-dice table."""
from copy import deepcopy
import unittest

from land import fire_lanes as f
from land.kernel import digest
from tests_land.test_strongpoints import engagement,ground


def fixture():
    t = dict(faces=2,divisor=6,zero_raw_max=2,phasing_shift=-1,
             rows=[[11,12,[0,1,2,3]],[21,22,[1,3,4,6]]])
    return dict(scene=engagement(level=0),table=t,scope="COMMON",reply="COMMON",
                floor="COMMON",cap="COMMON")


def approach(*ways):
    v = fixture()
    e = v["scene"]
    e["origins"],e["assault"] = [],{}
    for i,way in enumerate(ways):
        key = chr(98+i)
        e["origins"].append(ground(key))
        e["assault"][str(i)] = key
        if way:
            e["ways"][key] = way
    return v


def check(v,shooters=None):
    firing = sorted(set(v["scene"]["assault"].values())) if shooters is None else shooters
    return f.lanes(v,firing,expected=digest([v,firing]))


def shoot(v,n,shift,dice=None,active=False):
    row = [2,1] if dice is None else dice
    data = dict(context=v,raw=n,shifts=shift,dice=row,phasing=active)
    return f.audit(data,expected=digest(data))


class FireLanes(unittest.TestCase):
    def test_one_volley_per_target_and_direction(self):
        v = approach(None,None)
        x = dict(context=v,power={"c":2,"b":4},reply=6,dice=[[2,1],[2,1]])
        out = f.salvo(x,expected=digest(x))
        self.assertEqual(out["against_active"]["damage"],3)
        self.assertEqual(out["against_passive"]["damage"],1)
        self.assertFalse(out["approved"])
        y = x|dict(dice=[[1,1],[2,1],[2,1]])
        with self.assertRaises(ValueError):
            f.salvo(y,expected=digest(y))

    def test_immunity_rejects_unearned_draws(self):
        v = approach([["cliff_down"],"track"])
        x = dict(context=v,power={"b":18},reply=6,dice=[[1,2],[2,1]])
        with self.assertRaises(ValueError):
            f.salvo(x,expected=digest(x))
        x.update(reply=0,dice=[[1,2],None])
        self.assertIsNone(f.salvo(x,expected=digest(x))["against_active"])

    def test_level_terrain_and_best_inside(self):
        v = fixture()
        v["scene"].update(land="rough")
        v["scene"]["target"]["fort"] = 1
        q = check(v)
        self.assertEqual(q["outgoing"],[-2])
        self.assertEqual(q["incoming"],[-2,0])
        v["reply"] = "BOTH"
        self.assertEqual(check(v)["incoming"],[-2])
        v["reply"] = "ONE"
        self.assertEqual(check(v)["incoming"],[0])

    def test_all_origins_slope_one_charge(self):
        v = approach([["up"],""],[["down"],"track"],[["up","wadi"],"road"])
        self.assertEqual(check(v)["outgoing"],[-1])
        self.assertEqual(check(v)["exposed"],["b","c","d"])

    def test_mixed_clear_and_ridge(self):
        v = approach([["ridge"],"road"],None)
        self.assertEqual(check(v)["outgoing"],[0])
        self.assertEqual(check(v,["b"])["outgoing"],[-2,0])
        self.assertEqual(check(v|dict(scope="FORCE"),["b"])["outgoing"],[0])
        self.assertEqual(check(v|dict(scope="GUNS"),["b"])["outgoing"],[-2])

    def test_two_ridges_plus_fort(self):
        v = approach([["ridge"],"road"],[["ridge"],"track"])
        v["scene"]["target"]["fort"] = 2
        self.assertEqual(check(v)["outgoing"],[-5])

    def test_blocked_origins_do_not_contribute_terrain_or_mines(self):
        v = approach([["cliff_up"],""],[["ridge"],"road"])
        v["scene"]["origins"][0] = ground("b","CW",known=False)
        v["reply"] = "BOTH"
        q = check(v,["c"])
        self.assertEqual((q["outgoing"],q["incoming"]),([-2],[-2]))
        v["scene"]["ways"]["c"] = [["ridge"],""]
        q = check(v,[])
        self.assertEqual((q["outgoing"],q["incoming"]),([],[]))

    def test_reject_unrecognized_terrain_and_table_policy(self):
        for k in ("wadi","minor","major"):
            v = fixture()
            v["scene"]["rules"]["edges"][k] = [0,-1,0]
            with self.assertRaises(ValueError):
                check(v)
        for k,value in (("dice","LOW_FIRST"),("noise",True),("target","AIR")):
            v = fixture()
            v["table"][k] = value
            with self.assertRaises(ValueError):
                check(v)

    def test_blocked_points_may_not_fire_or_be_hit(self):
        for key,link in (("down",""),("ridge","rail"),("cliff_up","track"),("cliff_down","road")):
            v = approach([[key],link],None)
            with self.assertRaisesRegex(ValueError,"CU_BLOCKED"):
                check(v)
            q = check(v,["c"])
            self.assertEqual(q["exposed"],["c"])
            self.assertEqual(q["forbidden"],["b"])
            self.assertEqual(q["outgoing"],[0])

    def test_return_immunity_on_track(self):
        v = approach([["cliff_down"],"track"])
        q = check(v)
        self.assertEqual(q["outgoing"],[-3])
        self.assertEqual(q["incoming"],[])
        self.assertEqual(q["immune"],["b"])
        self.assertEqual(q["exposed"],[])

    def test_mixed_down_cliff_has_no_invented_rule(self):
        q = check(approach([["cliff_down"],"track"],None))
        self.assertIsNone(q["outgoing"])
        self.assertIsNone(q["incoming"])

    def test_no_active_battery_does_not_erase_return(self):
        v = approach(None)
        q = check(v,[])
        self.assertEqual((q["outgoing"],q["incoming"]),([],[0]))

    def test_unknown_mine(self):
        v = fixture()
        v["scene"]["target"] = ground("a","CW",known=False)
        self.assertIsNone(check(v)["outgoing"])

    def test_duplicate_and_unknown_origins(self):
        for keys in (["b","b"],["a"],["not-a-site"],[False],[""]):
            with self.assertRaises(ValueError):
                check(fixture(),keys)

    def test_raw_low_still_uses_starred_column(self):
        for how in ("COMMON","STAR","ZERO"):
            v = fixture()|dict(floor=how)
            self.assertEqual(shoot(v,2,[-1])["damage"],1)
            self.assertEqual(shoot(v,2,[0])["damage"],1)

    def test_terrain_low_comparison(self):
        v = fixture()
        result = shoot(v,6,[-1])
        self.assertEqual(result["options"],[0,1])
        self.assertIsNone(result["damage"])
        self.assertTrue(result["floor"])
        self.assertEqual(shoot(v|dict(floor="STAR"),6,[-1])["damage"],1)
        self.assertEqual(shoot(v|dict(floor="ZERO"),6,[-1])["damage"],0)
        self.assertEqual(shoot(v,6,[-1],active=True)["damage"],0)

    def test_phasing_row_not_dice_arithmetic(self):
        v = fixture()
        self.assertEqual(shoot(v,6,[0],[1,2])["damage"],1)
        self.assertEqual(shoot(v,6,[0],[2,1])["damage"],3)
        self.assertEqual(shoot(v,6,[0],[2,1],True)["damage"],1)
        self.assertEqual(shoot(v,6,[0],[1,1],True)["damage"],1)

    def test_scale_half_context(self):
        self.assertEqual(shoot(fixture(),3,[0])["damage"],3)

    def test_upper_bound_timing(self):
        v = fixture()
        self.assertIsNone(shoot(v,24,[-1])["damage"])
        self.assertEqual(shoot(v|dict(cap="FIRST"),24,[-1])["damage"],4)
        self.assertEqual(shoot(v|dict(cap="LAST"),24,[-1])["damage"],6)
        self.assertEqual(shoot(v,24,[0])["damage"],6)

    def test_firing_at_distinct_shift_candidates(self):
        v = fixture()
        self.assertIsNone(shoot(v,12,[-1,0])["damage"])
        self.assertEqual(shoot(v,6,[-2,-1],active=True)["damage"],0)

    def test_same_inputs_no_mutation(self):
        v = approach([["ridge"],"road"],None)
        copy = deepcopy(v)
        self.assertEqual(check(v),check(copy))
        self.assertEqual(v,copy)
        with self.assertRaisesRegex(ValueError,"CU_SOURCE"):
            f.lanes(v,["b"],expected=digest(v))

    def test_malformed_tables(self):
        for key,val in (("faces",True),("rows",[[11,12,[0,1]]]),("divisor",5),
                        ("zero_raw_max",5),("phasing_shift",1)):
            v = fixture()
            v["table"][key] = val
            with self.assertRaises(ValueError):
                check(v)

    def test_bad_roll_data(self):
        for power,shifts,dice in ((True,[0],[1,2]),(0,[-1],[1,2]),(2,[1],[1,2]),
                                  (12,[],[1,1]),(2,[False],[2,2]),(2,[0],[True,2]),
                                  (6,[-1,-1],[2,1]),(6,[0],[2,3])):
            with self.assertRaises(ValueError):
                shoot(fixture(),power,shifts,dice)
