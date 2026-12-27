"""DP. Synthetic loadouts with independent slot, movement and fire limits."""
from copy import deepcopy
import unittest

from land import loadout as m, arrival_strength as dm
from land.kernel import digest
from tests_land.test_arrival_strength import row,source
from tests_land.test_characteristics import entry,table,check
from tests_land.test_weapon_profiles import weapon,load,packet


def setup(text,*,nation="IT",spec=None,note=None,code="a",weapons=None):
    units=source(row(text,code=code))
    units["units"]["1"]["side"]="CW" if nation=="CW" else "AX"
    report=dm.review(units,expected=digest(units))
    if spec is None:
        spec=entry(role="ARB",maximum="5",slots="AR5",cpa="22")
    raw=table(spec,nation=nation)
    team=check(raw)
    roster=dict(source=units,report=report,catalog=team,nations={"1":nation},alternatives={})
    if weapons is None:
        weapons=[weapon("A","AR","16 - 7 3 5 - 2/1 1 -",nation=nation),
                 weapon("B","AR","19 - 8 2 3 - 3/1 1 -",nation=nation),
                 weapon("D","LA","13 2 - 1 2 - (2)/(1) 1 -",nation=nation),
                 weapon("H","HA","13 3 - 6 4 - (2)/(1) 1 -",nation=nation),
                 weapon("T",nation=nation)]
        if nation=="IT":
            weapons.append(weapon("I","LA","0+ 2 - 1 2 - (2)/(1) 1 -",nation=nation))
        if nation=="CW":
            weapons.extend(weapon(k,flags=("US",)) for k in ("U","V"))
    notes={} if note is None else {"1":[["sample",5,1,1],note]}
    return dict(roster=roster,weapons=load(*weapons),notes=notes,national=raw,systems=packet(*weapons),
                heavy=["H"] if nation=="IT" and any(w["model"]=="H" for w in weapons) else [],us=3,combat=8,add=1)


def review(v):
    return m.review(v,expected=digest(v))["units"]["1"]


def read(*args,**kw):
    return review(setup(*args,**kw))


def fort():
    return entry(role="ARC",maximum="4AA",slots="FX0+AA4",cpa="0")


class Loadouts(unittest.TestCase):
    def test_slowest_weapon_and_assignment(self):
        r=read("2xA+1xB")
        self.assertEqual((r["toe"],r["pace"],r["audit"]),(3,16,"CHECKED"))
        self.assertEqual(r["limits"]["AR"],dict(used=3,maximum=5,room=2,excess=0))
        self.assertEqual([x["model"] for x in r["lots"]],["A","B"])
        self.assertEqual(r["lots"][1]["fields"]["ratings"]["barrage"],8)

    def test_one_side_excess_does_not_use_other_slot(self):
        t=entry(role="ARB",maximum="4+2",slots="AR4+EX2")
        r=read("5xB+1xD",spec=t)
        self.assertEqual(r["audit"],"ENTRY_ONLY")
        self.assertEqual(r["limits"]["AR"]["excess"],1)
        self.assertEqual(r["limits"]["EX"]["room"],1)
        self.assertEqual(r["toe"],6)

    def test_exclusive_anti_air(self):
        t=entry(role="ARB",maximum="4+2",slots="AR4+EX2")
        for group in ("2xD","2xH"):
            self.assertEqual(read("3xA+"+group,spec=t)["audit"],"CHECKED")
        r=read("3xA+1xD+1xH",spec=t)
        self.assertIn("EXCLUSIVE",r["issues"])
        self.assertEqual(r["audit"],"HELD")

    def test_generic_anti_air(self):
        r=read("1xH+2xD",spec=entry(role="AAB",maximum="4",slots="AA4"))
        self.assertEqual(r["limits"]["AA"]["used"],3)

    def test_arrival_only_excess(self):
        r=read("8xB")
        self.assertEqual((r["toe"],r["limits"]["AR"]["excess"]),(8,3))
        self.assertEqual(r["audit"],"ENTRY_ONLY")

    def test_total_excess_plus_incompatible(self):
        r=read("4xB+2xD")
        self.assertEqual(r["audit"],"HELD")
        self.assertEqual(r["off_type"],2)
        self.assertEqual(r["limits"]["AR"]["used"],4)
        self.assertEqual(r["toe"],6)
        self.assertIn("OFF_TYPE",r["issues"])

    def test_tanks_all_or_mixed(self):
        t=entry(role="TKB",maximum="6†",slots="TK6")
        for label,cap in (("4xU",3),("1xU+3xV",3),("2xU+2xT",6),("2xT",6)):
            r=read(label,nation="CW",spec=t)
            self.assertEqual(r["limits"]["TK"]["maximum"],cap)
            self.assertNotIn("COMPOSITION",r["issues"])

    def test_headquarters_parenthesized(self):
        t=entry(role="HQ",maximum="(1)",slots="TK1",cpa="32*")
        r=read("1xT",spec=t)
        self.assertEqual(r["pace"],32)
        s=r["lots"][0]["fields"]
        self.assertEqual(set(s["conditional"]),{"air","anti","attack","defense"})
        self.assertEqual(s["ratings"]["armor"],6)

    def test_non_weapon_hq(self):
        r=read("N",spec=entry(role="HQ",maximum="-"))
        self.assertEqual(r["audit"],"NONE")
        self.assertIsNone(r["toe"])
        self.assertEqual(r["pace"],13)

    def test_absent_assignment(self):
        r=read("N")
        self.assertEqual(r["audit"],"HELD")
        self.assertIsNone(r["pace"])
        self.assertIn("MISSING_WEAPON",r["issues"])

    def test_air_carriage_restriction(self):
        t=entry(role="AAB",maximum="4",slots="AA4")
        r=read("1xI",spec=t)
        self.assertEqual(r["pace"],0)
        self.assertIsNone(r["combat"])
        self.assertEqual(r["lots"][0]["transport"],"TRUCK")
        r=read("1xI",spec=t,note="LIGHT")
        self.assertEqual(r["combat"],8)
        self.assertEqual(r["add"],1)

    def test_linked_fire_and_hold(self):
        r=read("6(2)xA+3xI",spec=fort(),note="LINKED")
        self.assertEqual(r["toe"],9)
        self.assertEqual(r["limits"]["AA"]["used"],3)
        self.assertEqual((r["pace"],r["combat"],r["add"]),(0,8,1))
        a,b=r["lots"]
        self.assertEqual((a["land"],a["sea"],a["assault"]),(2,6,False))
        self.assertEqual(a["transport"],"NEVER")
        self.assertEqual(b["transport"],"AFTER_GUNS")
        self.assertTrue(b["assault"])

    def test_unrestricted_coastal_fire(self):
        r=read("2xB+3xA",spec=fort(),note="COAST")
        self.assertEqual([x["land"] for x in r["lots"]],[2,3])
        self.assertEqual([x["sea"] for x in r["lots"]],[2,3])
        self.assertEqual(r["limits"]["AA"]["used"],0)
        self.assertEqual(r["audit"],"CHECKED")

    def test_coast_needs_source_and_guns(self):
        r=read("2xA",spec=fort())
        self.assertIn("COAST_NOTE",r["issues"])
        self.assertEqual(r["audit"],"HELD")
        self.assertIsNone(r["combat"])
        for text in ("1xD","1xT"):
            with self.assertRaises(ValueError):
                read(text,spec=fort(),note="COAST")

    def test_fire_limit_bound_to_matching_note(self):
        for t,n,x in ((None,None,"3(1)xA"),(fort(),"COAST","3(1)xA"),
                      (fort(),"LINKED","2xA+3(2)xI"),(None,"COAST","1xA")):
            with self.assertRaises(ValueError):
                read(x,spec=t,note=n)

    def test_note_provenance(self):
        v=setup("1xA",spec=fort(),note="COAST")
        for notes in ({"1":[["sample",5,1,2],"COAST"]},{"2":v["notes"]["1"]}):
            with self.assertRaises(ValueError):
                review(v|dict(notes=notes))

    def test_unresolved_weapon_is_local(self):
        r=read("1xQ")
        self.assertEqual(r["audit"],"HELD")
        self.assertIn("UNKNOWN_MODEL",r["issues"])
        self.assertEqual(r["toe"],1)
        self.assertIsNone(r["pace"])

    def test_wrong_class_does_not_resolve_cap(self):
        r=read("1xD",spec=entry(role="TKB",maximum="6†",slots="TK6"),nation="CW")
        self.assertIn("COMPOSITION",r["issues"])
        self.assertEqual(r["audit"],"HELD")

    def test_numeric_code_is_only_a_candidate(self):
        t=entry(code="23",role="ARB",maximum="3",slots="AR3")
        r=read("3xB",code="23",spec=t)
        self.assertIn("CODE",r["issues"])
        self.assertEqual(r["limits"]["AR"]["used"],3)
        self.assertEqual(r["audit"],"HELD")

    def test_mutation_and_pin(self):
        v=setup("2xB")
        pin=digest(v)
        before=deepcopy(v)
        t=m.review(v,expected=pin)
        self.assertFalse(t["activated"])
        self.assertEqual(t["strict"],"UNRESOLVED")
        t["units"]["1"]["lots"][0]["fields"]["ratings"]["barrage"]=44
        self.assertEqual(v,before)
        v["us"]=4
        with self.assertRaises(ValueError):
            m.review(v,expected=pin)

    def test_wrong_edition_or_record_key(self):
        for k in ("proof","status","keys"):
            v=setup("1xT")
            t=v["weapons"]
            if k=="proof":
                t["proof"]=None
            elif k=="status":
                t["strict"]="APPROVED"
            else:
                t["index"]["IT"]["T"]=t["index"]["IT"]["A"]
                t["seal"]=digest(t["index"])
            with self.assertRaises(ValueError):
                review(v)

    def test_wrong_reading_cannot_be_installed_as_base(self):
        v=setup("3xB")
        t=v["weapons"]
        t["index"]["IT"]["B"]["base"]["ratings"]["barrage"]=99
        t["seal"]=digest(t["index"])
        with self.assertRaises(ValueError):
            review(v)

    def test_numeric_parameters(self):
        for k in ("us","combat","add"):
            for n in (0,-1,False):
                with self.assertRaises(ValueError):
                    review(setup("2xB")|{k:n})

    def test_linked_unprinted_land_count(self):
        t=read("3xA",spec=fort(),note="LINKED")
        gun=t["lots"][0]
        self.assertIsNone(gun["land"])
        self.assertIsNone(gun["fields"]["ratings"]["vulnerability"])
        self.assertIn("LAND_LIMIT",t["issues"])
        self.assertEqual(gun["sea"],3)
        self.assertEqual(t["audit"],"CHECKED")

    def test_disallowed_heavy_variant(self):
        v=setup("1xH",spec=entry(role="AAB",maximum="4",slots="AA4"))
        v["heavy"]=[]
        r=review(v)
        self.assertEqual(r["audit"],"HELD")
        self.assertIn("HEAVY_MODEL",r["issues"])
        self.assertEqual(r["toe"],1)

    def test_tank_hq_and_mixed_target_signatures(self):
        r=read("1xT",spec=entry(role="HQ",maximum="(1)",slots="TK1",cpa="32*"))
        self.assertTrue(r["hq_tanks"])
        self.assertEqual(r["targets"],["ARMOR"])
        s=read("2xS+1xG",weapons=[
            weapon("S","AR",nation="IT",flags=("SP",)),
            weapon("G","AR","16 - 7 3 5 - 2/1 1 -",nation="IT")])
        self.assertEqual(s["targets"],["ARMOR","GUN"])
        self.assertEqual(s["toe"],3)

    def test_drop_assignment_separate_from_total(self):
        guns=[weapon("G","AR","12 - 7 3 1 - 1/1 1 -",flags=("LIFT",),nation="DE")]
        r=read("1xG",nation="DE",spec=entry(role="INB",maximum="5",slots="PA1"),
               weapons=guns)
        self.assertEqual(r["audit"],"HELD")
        self.assertIn("PARA_STRENGTH",r["issues"])
        self.assertEqual(r["limits"]["PA"]["used"],1)

    def test_linked_organic_aa_is_inconsistent(self):
        with self.assertRaises(ValueError):
            read("3xA+1xD",spec=fort(),note="LINKED")

    def test_emplaced_does_not_accept_sp_by_default(self):
        gun=weapon("S","AR",nation="IT",flags=("SP",))
        with self.assertRaises(ValueError):
            read("3xS",spec=fort(),note="COAST",weapons=[gun])

    def test_unprinted_heavy_source_is_required(self):
        v=setup("1xH",spec=entry(role="AAB",maximum="4",slots="AA4"))
        for key in ("A","Q"):
            with self.assertRaises(ValueError):
                review(v|dict(heavy=[key]))

    def test_unavailable_anti_armor_cannot_mask_invalid_restriction(self):
        with self.assertRaises(ValueError):
            read("3(1)xQ")

    def test_unresolved_code_blocks_additions(self):
        v=setup("2xA",code="wrong",spec=fort(),note="LINKED")
        v["roster"]["alternatives"]={"IT":{"wrong":"a"}}
        r=review(v)
        self.assertEqual(r["audit"],"HELD")
        self.assertIsNone(r["add"])

    def test_domestic_quota_ignores_special_parameter(self):
        for s in ("2xT","1xU+1xT"):
            t=read(s,nation="CW",spec=entry(role="TKB",maximum="2†",slots="TK2"))
            self.assertEqual(t["limits"]["TK"]["maximum"],2)

    def test_fresh_seal_does_not_change_source_catalogue(self):
        for tag in ("national","system"):
            v=setup("2xB")
            if tag=="system":
                t=v["weapons"]
                b=weapon("B","AR","11 - 4 2 3 - 3/1 1 -",nation="IT")
                t["index"]["IT"]["B"]=load(b)["index"]["IT"]["B"]
            else:
                t=v["roster"]["catalog"]
                spec=entry(role="ARB",maximum="1",slots="AR1")
                t["index"]=check(table(spec))["index"]
            t["seal"]=digest(t["index"])
            with self.assertRaises(ValueError):
                review(v)
