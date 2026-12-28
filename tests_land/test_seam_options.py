"""EM. Artificial pairs and double impressions along a shared border."""
from copy import deepcopy
import unittest

from land import engine,seam_options as m
from land.kernel import digest


def reading(land,legs):
    return dict(land=land,leg=list(legs),visible=[True]*len(land),coast=[False]*len(land))


def packet(cells=("C","R","G","V"),legs="rt"):
    a=reading(list(cells),legs)
    return dict(first=a,second=deepcopy(a),proof=digest("host"),readers=[digest("1"),digest("2")],
                key="BC03" if len(cells)==4 else "BC02",grid=dict(sheets="BC",rows=5,pitch=6),
                prior=dict(scope="HOLD",legs=[],stamp=digest("scan")))


def costs():
    return dict(terrain=dict(clear=[5,5,7,8],gravel=[5,5,9,8],rough=[7,9,11,8],vegetation=[5,7,4,8]),
                crossing={},road=[2,"3/2","1/3"],salt_allowed=[],desert_excluded=[],
                track_factor="1/2",dev_d10=True)


def review(v):
    return m.inspect(v,expected=digest(v))


def evaluate(v,ways,**kwargs):
    args=dict(expected=digest(v),rules=costs(),side="CW",motor=True,reverse=False,
              ways=ways,slots=False,limit=50)
    return m.compare(v,**(args|kwargs))


class Options(unittest.TestCase):
    def test_even(self):
        r=review(packet(["C","VR"],"0"))
        self.assertEqual(r["positions"],[["B0206"],["C0201"]])
        self.assertEqual(r["leg"],[""])
        self.assertEqual(r["uncertain"],[1])
        self.assertEqual(len(r["samples"]),2)

    def test_overlap(self):
        r=review(packet())
        self.assertEqual(r["positions"][1],["B0307","C0301"])
        self.assertEqual(len(r["positions"]),3)
        self.assertEqual(len(r["samples"]),2)
        for path in r["samples"]:
            a,b=path["legs"]
            self.assertEqual(a["destination"],b["origin"])
            self.assertEqual([a["link"],b["link"]],["road","track"])

    def test_disagreement(self):
        v=packet()
        v["second"]["land"][0]="G"
        self.assertEqual(review(v)["uncertain"],[0,1])
        self.assertEqual(len(review(v)["samples"]),4)

    def test_road(self):
        r=evaluate(packet(),["road","track"])
        self.assertTrue(r["same_cp"] and r["same_bp"])
        self.assertEqual(r["common"],[["3/2","1/3"],["7/2","2"]])
        self.assertFalse(r["access"])
        self.assertEqual(r["strict"],"UNRESOLVED")

    def test_reverse_track(self):
        r=evaluate(packet(),["track","road"],reverse=True)
        self.assertFalse(r["same_cp"] or r["same_bp"])
        self.assertIsNone(r["common"])
        self.assertEqual({x["charges"][0][0] for x in r["trials"]},{"5/2","9/2"})

    def test_equal_price_different_wear(self):
        v=packet(["V","C","G","R"],"tt")
        r=evaluate(v,["track","track"])
        self.assertTrue(r["same_cp"])
        self.assertFalse(r["same_bp"])
        self.assertIsNone(r["common"])
        self.assertTrue(evaluate(v,["track","track"],motor=False)["common"])

    def test_one_way(self):
        v=packet(["C","CR"],"0")
        self.assertIsNone(evaluate(v,[""])["common"])
        self.assertEqual(evaluate(v,[""],reverse=True)["common"],[["5","7"]])

    def test_partial_reading(self):
        v=packet()
        v["second"]["visible"][2]=False
        with self.assertRaisesRegex(ValueError,"EM_PLAN"):
            evaluate(v,["road",""])
        self.assertTrue(evaluate(v,["road",""],slots=True)["common"])

    def test_water(self):
        for v in (packet(["C","C","C","X"],"?x"),packet(["C","X"],"0"),
                  packet(["C","CR"],"x")):
            self.assertEqual(review(v)["result"],"WATER")
            self.assertEqual(review(v)["samples"],[])
            with self.assertRaisesRegex(ValueError,"UNRESOLVED_EM"):
                evaluate(v,[""])

    def test_thin_coast(self):
        v=packet(["C","CX"],"0")
        for k in ("first","second"):
            v[k]["coast"][1]=True
        self.assertEqual(review(v)["result"],"HOLD")
        for other in ("?","t","x"):
            v=packet(["C","G"],"0")
            v["second"]["leg"]=[other]
            self.assertEqual(review(v)["result"],"HOLD")

    def test_insufficient(self):
        with self.assertRaisesRegex(ValueError,"EM_NOT_COMMON"):
            evaluate(packet(["C","CR"],"0"),[""],limit=6)

    def test_forbidden_orders(self):
        for bad in (["track","road"],["rail",""],[""],[False,""],["","",""]):
            with self.assertRaises(ValueError):
                evaluate(packet(),bad)
        for bad in (dict(limit=True),dict(side="*"),dict(slots=0),dict(reverse=0)):
            with self.assertRaises(ValueError):
                evaluate(packet(),["",""],**bad)

    def test_inputs(self):
        v=packet()
        for bad in (dict(first=v["second"]),dict(readers=[digest("copy")]*2),
                    dict(prior=v["prior"]|dict(scope="BI")),dict(proof="bad"),dict(key="BD03"),
                    dict(key="BC02"),dict(key="BC06"),dict(extra=1)):
            with self.assertRaises(ValueError):
                review(v|bad)
        for bad in (dict(land=["Z"]*4),dict(visible=[1]*4),dict(leg=["r","u"]),
                    dict(land=["CC"]*4),dict(coast=[None]*4)):
            with self.assertRaises(ValueError):
                review(v|dict(first=v["first"]|bad))

    def test_provenance(self):
        v=packet()
        pin=digest(v)
        v["second"]["visible"][0]=False
        with self.assertRaises(ValueError):
            m.inspect(v,expected=pin)

    def test_common_has_no_write_through(self):
        r=evaluate(packet(),["road","track"])
        r["common"][0][0]="100"
        self.assertEqual(r["trials"][0]["charges"][0][0],"3/2")

    def test_coast_conflict(self):
        for i in range(4):
            v=packet()
            v["second"]["coast"][i]=True
            self.assertEqual(review(v)["result"],"HOLD")
        v=packet()
        for k in ("first","second"):
            v[k]["coast"][1]=True
        self.assertEqual(review(v)["result"],"HOLD")
        v=packet(["C","R"],"r")
        v["second"]["coast"][1]=True
        self.assertEqual(review(v)["result"],"HOLD")

    def test_returned_trials(self):
        before=packet()
        v=deepcopy(before)
        r=evaluate(v,["","track"])
        cp=r["trials"][0]["checkpoint"]
        self.assertEqual(engine.restore(cp,expected=digest(cp)).version,2)
        cp["record"]["events"][1]["args"]=[""]
        with self.assertRaises(ValueError):
            engine.restore(cp,expected=digest(cp))
        self.assertEqual(v,before)
