"""EU. Artificial arrival ledger and matching physical records."""
from copy import deepcopy
import unittest

from land import scenarios,short_entries as m
from land.kernel import digest
from tests_land.test_loadout import entry,setup
from tests_land.test_counter_sizes import weights
from tests_land.test_opening_ready import seal


def card(n,when):
    return dict(locator=["book",1,1,n],at=when.copy(),position=[1,1,n],
                reading=dict(code="a",strength="N",basic=2,entry=None),
                mark="B2",notes=[])


def packet():
    w=scenarios.window("60.22",[1,1],[[2,3]],[[1,1],[2,3]],"AX",[1,3],mode="COMBINED")
    soon,late=[1,2],[2,3]
    now=["PRESENT",None]
    later=["BEFORE",None]
    held=["HELD",None]
    spans={"a":[[0,"a",now,now]],"b":[[0,None,later,later],[1,"b",now,now]],
           "c":[[0,None,later,later],[5,"c",now,now]],"d":[[0,None,held,held]],
           "e":[[0,None,later,later],[6,"e",now,now]]}
    h=seal(dict(spans=spans,faces={k:["f"+k] for k in spans},entry=digest("start"),
                policy="AGREE",proof=digest("facts"),pending_swaps=[],changes=digest("changes"),
                strict="UNRESOLVED",activated=False))
    base=seal(dict(parents=dict(history=h["seal"]),date=[1,1],units=dict(
            a=dict(unit=dict(physical="fa",side="CW",at="A0101"))),deferred=["d"],
            omitted={},strict="UNRESOLVED",activated=False))
    load=setup("N",nation="CW",spec=entry("a",maximum="9"))
    people={}
    first={}
    second={}
    for n,k,t in ((2,"b",soon),(3,"c",late)):
        rec=card(n,t)
        people[k]=dict(row="oa"+k,face="f"+k,position=[1,1,n],locator=["book",1,1,n],
                       side="CW",at=t.copy())
        first["oa"+k]=rec
        second["f"+k]=deepcopy(rec)
    trucks=[[[1,2],[0,2,1]],[[2,3],[0,0,0]]]
    return dict(window=w,history=h,base=base,national=load["national"],systems=load["systems"],
                us=load["us"],weights=weights(),people=people,bounds=[-4,4],
                first=dict(cards=first,trucks=trucks),
                second=dict(cards=second,trucks=deepcopy(trucks)),
                readers=[digest("r1"),digest("r2")])


def edit(v,change,key="b"):
    for which,label in (("first","oa"),("second","f")):
        v[which]["cards"][label+key].update(deepcopy(change))


def bind(v):
    return m.audit(v,expected=digest(v))


def rebind(v):
    v["base"]["parents"]["history"]=seal(v["history"])["seal"]
    seal(v["base"])


class ShortArrivals(unittest.TestCase):
    def test_both_ends_and_remaining(self):
        q=bind(packet())
        self.assertEqual(q["initial"],["a"])
        self.assertEqual(q["pending"],["d"])
        self.assertEqual(q["future"],["e"])
        self.assertEqual(q["calendar"][0],[])
        self.assertEqual(q["calendar"][1],["b"])
        self.assertEqual(q["calendar"][-1],["c"])
        self.assertEqual(q["units"]["c"]["stack"],2)
        self.assertEqual(q["units"]["b"]["toe"],9)
        self.assertEqual(q["units"]["b"]["morale"],[2,2])
        self.assertEqual(q["units"]["b"]["pace"],13)
        self.assertEqual(q["trucks"][1],[0,2,1])
        self.assertFalse(q["activated"])
        self.assertEqual(q["strict"],"UNRESOLVED")
        self.assertEqual(q.pop("seal"),digest(q))

    def test_payload_on_arrival_date(self):
        v=packet()
        raw=setup("2xA",nation="CW",spec=entry("a",role="ARB",maximum="5",slots="AR5",cpa="23"))
        v["national"]=raw["national"]
        for k in ("b","c"):
            edit(v,dict(reading=dict(strength="2xA",code="a",basic=3,entry=-2),notes=["ORDER"]),k)
        r=bind(v)["units"]["b"]
        self.assertEqual((r["toe"],r["pace"],r["morale"]),(2,16,[3,-2]))
        self.assertEqual(r["notes"],["ORDER"])
        self.assertEqual(r["lots"][0]["qty"],2)

    def test_unknown_model_remains_unrated(self):
        v=packet()
        edit(v,dict(reading=dict(strength="2xQ",code="a",basic=-1,entry=-2)))
        r=bind(v)["units"]["b"]
        self.assertIsNone(r["pace"])
        self.assertIn("UNKNOWN_MODEL",r["issues"])

    def test_no_calendar_rebinding(self):
        for change in ("at","locator","position","side","face"):
            v=packet()
            v["people"]["b"][change]=dict(at=[1,3],locator=["book",1,1,5],
                      position=[1,2,3],side="AX",face="fc")[change]
            with self.subTest(change=change),self.assertRaises(ValueError):
                bind(v)

    def test_bad_initial_identity(self):
        for k in ("first","duration","index","omit","repeat"):
            v=packet()
            if k=="first":
                v["base"]["units"]["a"]["unit"]["physical"]="fb"
                seal(v["base"])
            elif k=="duration":
                v["window"]["length"]+=1
            elif k=="index":
                v["base"]["deferred"]=[]
                seal(v["base"])
            elif k=="omit":
                del v["people"]["c"]
            else:
                v["people"]["e"]=deepcopy(v["people"]["b"])
            with self.subTest(k=k),self.assertRaises(ValueError):
                bind(v)

    def test_withdrawal_is_not_an_entry(self):
        for changes in ([[2,"a",["AWAY","ref"],["AWAY","ref"]]],
                        [[1,"a",["PRESENT",None],["PRESENT",None]]]):
            v=packet()
            v["history"]["spans"]["a"].extend(changes)
            rebind(v)
            with self.assertRaises(ValueError):
                bind(v)

    def test_duplicate_physical_address(self):
        v=packet()
        v["people"]["c"]["position"]=[1,1,2]
        edit(v,dict(position=[1,1,2]),"c")
        with self.assertRaises(ValueError):
            bind(v)

    def test_contradictions(self):
        for pos in ("at","mark","notes","strength","same_row","same_lots","same_id"):
            v=packet()
            a,b=v["first"],v["second"]
            row=b["cards"]["fb"]
            if pos=="same_id":
                v["readers"][1]=v["readers"][0]
            elif pos=="same_row":
                row["reading"]=a["cards"]["oab"]["reading"]
            elif pos=="same_lots":
                b["trucks"]=a["trucks"]
            elif pos=="strength":
                row["reading"]["strength"]="U3"
            else:
                row[pos]=dict(at=[1,3],mark="XH4",notes=["CHANGE"])[pos]
            with self.subTest(pos=pos),self.assertRaises(ValueError):
                bind(v)

    def test_missing_or_extra_truck_rows(self):
        for row in ([[1,2],[0,0,0]],[[2,1],[1,1,1]],None,[[1,1],[True,1,2]]):
            v=packet()
            for which in ("first","second"):
                if row:
                    v[which]["trucks"].append(deepcopy(row))
                else:
                    v[which]["trucks"].pop()
            with self.assertRaises(ValueError):
                bind(v)

    def test_profile_and_pin(self):
        v=packet()
        pin=digest(v)
        v["people"]["b"]["proof"]="forged"
        with self.assertRaises(ValueError):
            m.audit(v,expected=pin)
        with self.assertRaises(ValueError):
            bind(packet()|dict(granted=True))

    def test_nonland_collision(self):
        for k,face in (("b","other"),("other","fb"),("other","fa")):
            v=packet()
            v["base"]["omitted"][k]=dict(physical=face,kind="SHIP",evidence=digest("ship"))
            seal(v["base"])
            with self.subTest(k=k,face=face),self.assertRaises(ValueError):
                bind(v)

    def test_initial_site_and_army(self):
        for attr,bad in (("side","ALIEN"),("at","C0000"),("at","BOX/")):
            v=packet()
            v["base"]["units"]["a"]["unit"][attr]=bad
            seal(v["base"])
            with self.subTest(key=attr),self.assertRaises(ValueError):
                bind(v)

    def test_formation_morale(self):
        for basic,at in ((-1000,None),(5,3),(2,3),(-1,-5)):
            v=packet()
            edit(v,dict(reading=dict(strength="N",code="a",basic=basic,entry=at)))
            with self.subTest(basic=basic,entry=at),self.assertRaises(ValueError):
                bind(v)
        v=packet()
        edit(v,dict(reading=dict(strength="N",code="a",basic=4,entry=-4)))
        self.assertEqual(bind(v)["units"]["b"]["morale"],[4,-4])

    def test_more_than_one_identity_on_face(self):
        v=packet()
        v["history"]["faces"]["b"]=["fa"]
        rebind(v)
        with self.assertRaises(ValueError):
            bind(v)
