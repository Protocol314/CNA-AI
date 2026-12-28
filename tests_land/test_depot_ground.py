"""EN. A split coastal row, a short border, and a repeated map label."""
from copy import deepcopy
import unittest

from land import depot_ground as m
from land.kernel import digest


def data():
    first=dict(border=[2,3,None,None],held=[],
               spans=dict(C=[[[1,6]],[[1,3],[5,5]],[[1,3]],[]],
                          D=[[[1,6]],[[1,4]],[],[]]))
    return dict(grid=dict(sheets="BCDE",pitch=5,rows=4),first=first,second=deepcopy(first),
                readers=[digest("a"),digest("b")],proof=digest("map"),radius=1,
                occupied=dict(AX=["C0102","C0205"],CW=["C0104","D0201"]),
                air=["C0201","D0102"])


def inspect(v):
    return m.inspect(v,expected=digest(v))


class Ground(unittest.TestCase):
    def test_break_and_return(self):
        r=inspect(data())
        for k in ("C0204","C0401","D0205"):
            self.assertEqual(r["cells"][k]["hold"],["NO_LAND"])
        self.assertEqual(r["cells"]["C0205"]["area"],"CW")
        self.assertEqual(r["cells"]["C0205"]["hold"],["OPPOSING"])
        self.assertNotIn("C0205",r["menus"]["CW"]["real"])

    def test_border(self):
        r=inspect(data())
        self.assertEqual(r["cells"]["C0203"]["area"],"AX")
        self.assertEqual(r["cells"]["C0103"]["area"],"CW")
        self.assertEqual(r["cells"]["C0303"]["area"],"AX")
        self.assertEqual(r["cells"]["D0201"]["area"],"CW")
        self.assertIn("D0201",r["menus"]["CW"]["real"])

    def test_one_identity(self):
        r=inspect(data())
        self.assertEqual(r["index"]["D0101"],"C0106")
        self.assertEqual(r["cells"]["C0106"]["sites"],["C0106","D0101"])
        self.assertIn("C0106",r["menus"]["CW"]["real"])
        self.assertNotIn("D0101",r["menus"]["CW"]["real"])
        self.assertEqual(len(r["cells"]),42)

    def test_exterior(self):
        r=inspect(data())
        self.assertIn("EDGE",r["cells"]["C0101"]["hold"])
        self.assertIn("EDGE",r["cells"]["D0106"]["hold"])
        self.assertIn("C0201",r["menus"]["AX"]["real"])

    def test_nearest_all(self):
        v=data()
        v["occupied"]["CW"].append("C0103")
        r=inspect(v)
        self.assertIn("RADIUS",r["cells"]["C0102"]["hold"])
        self.assertEqual(r["cells"]["C0102"]["nearest"],1)
        self.assertNotIn("C0102",r["menus"]["AX"]["real"])
        self.assertIn("C0102",inspect(data())["menus"]["AX"]["real"])
        self.assertEqual(r["cells"]["C0103"]["nearest"],0)
        self.assertIn("C0103",r["menus"]["CW"]["real"])

    def test_neighbor_sheet(self):
        v=data()
        v["first"]["border"][1]=v["second"]["border"][1]=5
        r=inspect(v)
        self.assertEqual(r["cells"]["C0205"]["hold"],["RADIUS"])
        self.assertEqual(r["cells"]["C0205"]["nearest"],1)

    def test_facility(self):
        v=data()
        v["air"].append("D0101")
        r=inspect(v)
        for side,air in (("AX",["C0201"]),("CW",["D0102","C0106"])):
            self.assertEqual(set(r["menus"][side]["real"])-set(r["menus"][side]["dummy"]),set(air))

    def test_disagreement_changes_only_band(self):
        v=data()
        v["second"]["border"][0]=3
        r=inspect(v)
        self.assertEqual(r["cells"]["C0103"]["hold"],["BORDER"])
        self.assertIsNone(r["cells"]["C0103"]["area"])
        for k in ("C0102","C0104"):
            self.assertFalse(r["cells"][k]["hold"])

    def test_coast_or_overlap(self):
        v=data()
        v["first"]["held"]=["D0101","C0204"]
        v["second"]["spans"]["D"][1]=[[1,3]]
        r=inspect(v)
        for k in ("C0106","C0204","D0204"):
            self.assertEqual(r["cells"][k]["hold"],["COAST"])
        self.assertFalse(r["cells"]["D0203"]["hold"])

    def test_disputed_alias(self):
        v=data()
        for side in ("first","second"):
            v[side]["spans"]["D"][0]=[[2,6]]
        self.assertEqual(inspect(v)["cells"]["C0106"]["hold"],["COAST"])
        v=data()
        for side in ("first","second"):
            v[side]["border"][0]=None
        self.assertEqual(inspect(v)["cells"]["C0106"]["hold"],["BORDER"])

    def test_mixed_positions(self):
        v=data()
        v["occupied"]["AX"].append("C0106")
        v["occupied"]["CW"].append("D0101")
        with self.assertRaisesRegex(ValueError,"EN_MIXED"):
            inspect(v)

    def test_off_sheet_units_count(self):
        v=data()
        v["occupied"]["CW"]=["B0205"]
        r=inspect(v)
        self.assertIn("RADIUS",r["cells"]["C0201"]["hold"])
        self.assertIn("C0202",r["menus"]["AX"]["real"])

    def test_source(self):
        v=data()
        pin=digest(v)
        v["air"]=[]
        with self.assertRaises(ValueError):
            m.inspect(v,expected=pin)
        for change in (dict(second=v["first"]),dict(readers=[digest("copy")]*2),
                       dict(extra=1),dict(radius=False),dict(proof=1),dict(air=["B0102"]),
                       dict(occupied=dict(CW=[],AX=["C0203"])),dict(air=["D0101","C0106"])):
            with self.assertRaises(ValueError):
                inspect(v|change)

    def test_bad_lines(self):
        for row in ([[0,1]],[[1,3],[2,5]],[[1,3],[4,5]],[[1,7]],[[1,True]],[[2]],"x"):
            v=data()
            v["first"]["spans"]["C"][0]=row
            with self.assertRaises(ValueError):
                inspect(v)
        for b in ([],[True,2,None,None],[1,6,2,1],[7,1,1,1],[1,0,-1,1]):
            v=data()
            v["second"]["border"]=b
            with self.assertRaises(ValueError):
                inspect(v)

    def test_land_required_before_exclusion(self):
        for label in ("C0401","C0204","B0306"):
            v=data()
            v["occupied"]["CW"].append(label)
            if label=="B0306":
                for scan in ("first","second"):
                    v[scan]["spans"]["C"][2]=[[2,3]]
            with self.assertRaisesRegex(ValueError,"EN_OCCUPIED_LAND"):
                inspect(v)
        v=data()
        v["second"]["held"]=["C0102"]
        with self.assertRaisesRegex(ValueError,"EN_OCCUPIED_LAND"):
            inspect(v)

    def test_shared_inner_storage(self):
        for part in ("held","line","pair"):
            v=data()
            a,b=v["first"],v["second"]
            if part=="held":
                b["held"]=a["held"]
            if part=="line":
                b["spans"]["C"]=a["spans"]["C"].copy()
            if part=="pair":
                b["spans"]["C"][0]=a["spans"]["C"][0].copy()
            with self.assertRaisesRegex(ValueError,"EN_COPY"):
                inspect(v)

    def test_audit_only(self):
        v=data()
        base=deepcopy(v)
        r=inspect(v)
        self.assertFalse(r["activated"])
        self.assertEqual(r["strict"],"UNRESOLVED")
        self.assertEqual(r.pop("seal"),digest(r))
        r["cells"]["C0201"]["sites"].clear()
        self.assertEqual(v,base)
