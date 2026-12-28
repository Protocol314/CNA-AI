"""EP. A deliberately small, internally consistent set of original-free witnesses."""
from copy import deepcopy
import json
import unittest

from land import opening_manifest as m
from land.kernel import SIDES,digest
from tests_land import test_opening_armor as armor,test_reserve_trucks as trucks
from tests_land import test_opening_depots as depots


def replay(module,packet):
    if module is trucks:
        g=module.exercise(packet)
        module.complete(g)
    elif module is armor:
        g=module.game(packet)
        module.finish(g)
    else:
        g=module.game(packet)
        module.run_to_end(g)
    return g.checkpoint()


def book(units):
    h=dict(spans={},faces={},proof=digest("data"),entry=digest("b"),changes=digest("swap"),
           pending_swaps=[],policy="AGREE",strict="UNRESOLVED",activated=False)
    for k,u in units.items():
        h["spans"][k]=[[0,k,["PRESENT",None],["PRESENT",None]]]
        h["faces"][k]=[u["physical"]]
    return h|dict(seal=digest(h))


def pin(v):
    v["pins"]={k:digest(v[k]) for k in ("trucks","armor","depots","history")}
    return v


def packet():
    aj=armor.build()
    w=aj["layout"]
    def edit(x):
        x["ground"]=deepcopy(w["ground"])
    rv=trucks.build(edit=edit)
    rv["sites"]["A0101"].update(name="C1",type="CITY")
    rv["sites"]["A0506"].update(name="C2",type="CITY")
    dv=depots.packet()
    prior=dv["prior"]
    prior["grid"]=dict(sheets="ABCDE",rows=21,pitch=33)
    prior["occupied"]=dict(AX=["A0101"],CW=["A0506","B1232"])
    for s in ("first","second"):
        prior[s]["border"]+=[None]*17
        for t in "CD":
            prior[s]["spans"][t]+=[[] for _ in range(17)]
    dv["sites"]["A0101"]=depots.place("AX","CITY","AIRFIELD")
    dv["pin"]=digest(prior)
    return pin(dict(proof=digest("host"),stop=aj["stop"],history=book(w["army"]["units"]),
                    trucks=replay(trucks,rv),armor=replay(armor,aj),depots=replay(depots,dv)))


def read(v):
    return m.combine(v,expected=digest(v))


class Manifest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base=packet()

    def setUp(self):
        self.v=deepcopy(self.base)

    def test_whole(self):
        r=read(self.v)
        self.assertEqual(len(r["units"]),13)
        self.assertFalse(r["activated"])
        self.assertEqual(r["strict"],"UNRESOLVED")
        self.assertEqual(r["date"],[1,1])
        self.assertEqual(r["depot_status"],"PLACED")
        self.assertEqual(r["stop"],self.v["stop"])
        self.assertIn("UNLISTED",r["holds"])
        self.assertEqual(set(r["roots"]),{u["controller"] for u in r["units"].values()})
        for piece in r["units"].values():
            self.assertEqual(piece["service"]["physical"],piece["unit"]["physical"])
        self.assertEqual(r.pop("seal"),digest(r))

    def test_no_double_counting(self):
        r=read(self.v)
        self.assertEqual(r["trucks"]["AX"]["attached"],[2,3,0])
        self.assertEqual(r["trucks"]["CW"]["attached"],[0,1,2])
        self.assertEqual(r["trucks"]["AX"]["combined"],[5,7,0])
        self.assertEqual(r["trucks"]["CW"]["combined"],[1,8,4])
        for k,u in r["units"].items():
            if any(u["controlled"]):
                self.assertIsNone(u["unit"]["attached"])

    def test_depots_and_vehicles(self):
        r=read(self.v)
        self.assertTrue(r["reserve"])
        self.assertEqual(sum(sum(q.values()) for q in r["broken"].values()),5)
        self.assertEqual(r["depots"]["AX"]["ground"],[104,2,9,3])
        self.assertEqual(len(r["depots"]["CW"]["dummy"]),1)

    def test_status(self):
        self.v["history"]["spans"]["a"][0][3]=["AWAY","event"]
        self._seal()
        with self.assertRaisesRegex(ValueError,"EP_COHORT"):
            read(self.v)

    def _seal(self):
        h=self.v["history"]
        del h["seal"]
        h["seal"]=digest(h)
        pin(self.v)

    def test_deferred(self):
        self.v["history"]["spans"]["later"]=[[0,None,["HELD",None],["HELD",None]]]
        self.v["history"]["faces"]["later"]=["awaiting"]
        self._seal()
        r=read(self.v)
        self.assertIn("DEFERRED",r["holds"])
        self.assertEqual(r["deferred"],["later"])
        self.assertNotIn("later",r["units"])

    def test_shared_counter(self):
        book=self.v["history"]
        book["faces"]["a"].extend(book["faces"]["b1"])
        self._seal()
        with self.assertRaisesRegex(ValueError,"EP_FACES"):
            read(self.v)

    def test_unscheduled(self):
        h=self.v["history"]
        h["faces"]["spare"]=["spare"]
        h["spans"]["spare"]=[[0,None,["VOID",None],["VOID",None]]]
        self._seal()
        with self.assertRaisesRegex(ValueError,"EP_COHORT"):
            read(self.v)

    def test_fixed_depot_outside_catalog(self):
        rv=json.loads(self.v["trucks"]["start"]["source"])
        rv["sites"]["A0506"]["depot"]=digest("no row")
        self.v["trucks"]=replay(trucks,rv)
        with self.assertRaisesRegex(ValueError,"EP_FIXED"):
            read(pin(self.v))

    def test_history_out_of_phase(self):
        h=self.v["history"]
        h["spans"]["b1"].append([1,None,["BEFORE",None],["BEFORE",None]])
        self._seal()
        with self.assertRaisesRegex(ValueError,"EP_SUCCESSION"):
            read(self.v)

    def test_physical(self):
        self.v["history"]["faces"]["b1"]=["other"]
        self._seal()
        with self.assertRaisesRegex(ValueError,"EP_FACE"):
            read(self.v)

    def test_no_extra_opening_unit(self):
        self.v["history"]["spans"]["spare"]=[[0,"spare",["PRESENT",None],["PRESENT",None]]]
        self.v["history"]["faces"]["spare"]=["spare"]
        self._seal()
        with self.assertRaisesRegex(ValueError,"EP_COHORT"):
            read(self.v)

    def test_bad_meta(self):
        for change in (dict(extra=True),dict(proof="x"),dict(stop=digest("other")),
                       dict(history={}),dict(trucks=self.v["depots"])):
            with self.assertRaises(ValueError):
                read(self.v|change)

    def test_time(self):
        self.v["history"]["spans"]["b2"][0][0]=1
        self._seal()
        with self.assertRaisesRegex(ValueError,"EP_EPOCH"):
            read(self.v)

    def test_wrong_layout(self):
        q=armor.build()
        q["layout"]["proof"]=digest("another")
        self.v["armor"]=replay(armor,armor.refresh(q))
        with self.assertRaisesRegex(ValueError,"EP_LAYOUT"):
            read(pin(self.v))

    def test_other_positions(self):
        dv=json.loads(self.v["depots"]["start"]["source"])
        dv["prior"]["occupied"]["CW"].append("E0505")
        dv["pin"]=digest(dv["prior"])
        self.v["depots"]=replay(depots,dv)
        with self.assertRaisesRegex(ValueError,"EP_LOCATIONS"):
            read(pin(self.v))

    def test_off_ledger_facility_alias(self):
        aj=json.loads(self.v["armor"]["start"]["source"])
        ground=aj["layout"]["ground"]
        ground["menus"]["a"].append("D0101")
        ground["sites"]["D0101"]="LAND"
        for which in ("first","second"):
            ground[which]["D0101"]=["COMMON",False,"AIRFIELD"]
        self.v["armor"]=replay(armor,armor.refresh(aj))
        self.v["stop"]=aj["stop"]
        rv=trucks.build(edit=lambda x:x.update(ground=deepcopy(ground)))
        rv["sites"]["A0101"].update(name="C1",type="CITY")
        rv["sites"]["A0506"].update(name="C2",type="CITY")
        rv["sites"]["D0101"]=trucks.place("AX","west",air="AIRFIELD")
        self.v["trucks"]=replay(trucks,rv)
        dv=json.loads(self.v["depots"]["start"]["source"])
        for which in ("first","second"):
            dv["prior"][which]["spans"]["C"][0].append([34,34])
        dv["prior"]["air"].append("C0134")
        dv["sites"]["C0134"]=depots.place("CW",facility="AIRFIELD")
        dv["pin"]=digest(dv["prior"])
        self.v["depots"]=replay(depots,dv)
        with self.assertRaisesRegex(ValueError,"EP_ENEMY"):
            read(pin(self.v))

    def test_unsigned_history(self):
        for key in ("proof","entry","changes","pending_swaps"):
            self.v=deepcopy(self.base)
            del self.v["history"][key]
            self._seal()
            with self.assertRaisesRegex(ValueError,"EP_HISTORY"):
                read(self.v)

    def test_other_facility(self):
        dv=json.loads(self.v["depots"]["start"]["source"])
        dv["sites"]["A0101"]["facility"]="STRIP"
        self.v["depots"]=replay(depots,dv)
        with self.assertRaisesRegex(ValueError,"EP_SITE"):
            read(pin(self.v))

    def test_old_record(self):
        for role in ("trucks","armor","depots"):
            v=deepcopy(self.base)
            v[role]["record"]["events"].pop()
            with self.assertRaises(ValueError):
                read(v)
            with self.assertRaises(ValueError):
                read(pin(v))

    def test_conflict_cannot_disappear(self):
        v=json.loads(self.v["depots"]["start"]["source"])
        v["lots"]["post"]["stock"][2]=12
        self.v["depots"]=replay(depots,v)
        r=read(pin(self.v))
        self.assertEqual(r["depot_status"],"CONFLICT")
        self.assertIn("CAPACITY",r["holds"])
        self.assertEqual(r["depots"]["CW"]["conflicts"],{"D0102":[0,0,3,0]})

    def test_result_is_detached(self):
        r=read(self.v)
        r["units"]["a"]["unit"]["side"]="CW"
        self.assertEqual(self.v,self.base)
        self.assertEqual(read(self.v)["units"]["a"]["unit"]["side"],"AX")
