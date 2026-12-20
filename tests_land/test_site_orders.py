from copy import deepcopy
from itertools import product
import unittest

from land import engine, site_orders as so
from land.kernel import digest


def sample():
    def u(uid,side,mode,sites,part=None):
        return dict(side=side,physical="face"+uid,row="line"+uid,mode=mode,primary=sites,
                    part=part,detached=["A2420"] if part else [],source_holds=["ELIGIBILITY"])
    members = {"p":u("p","AX","REGION",["A","B"]),
               "s":u("s","AX","SPLIT",["A2520"],"part"),
               "x":u("x","AX","NAME",["HARBOR"]),
               "y":u("y","CW","NAME",["RANGE"]),
               "z":u("z","CW","MIXED",["CITY","C1420"])}
    lines = {m["row"]:[uid] for uid,m in members.items()}
    lines["part"] = []
    surface = dict.fromkeys(["A2420","A2520","B2221","C1420","C1620","C1720","C2720"],"LAND")
    return dict(roster=dict(activated=False,strict="UNRESOLVED",units=members,rows=lines),
                surface=surface, names={"CITY":["C1620","C1720"],"HARBOR":["BOX"]},
                areas={"RANGE":["C2720","C1420"]}, train=["linez"],
                split={"s":[1,"A2520","A2420",5]}, proof="a"*64)


def opened(data=None):
    v = sample() if data is None else data
    return so.opening(v, expected=digest(v))


def engine_run():
    return engine.Engine(so.name,opened(),7)


class SiteOrders(unittest.TestCase):
    def test_region_samples_and_mixed_choices(self):
        h = engine_run()
        self.assertEqual(h.candidates("AX"), [
            ["prefer",["p",k]] for k in ("A2420","A2520","B2221")])
        self.assertEqual(h.candidates("CW"), [["prefer",["y","C1420"]],["prefer",["y","C2720"]]])
        h.submit("pick",0,"CW","prefer",["y","C1420"])
        self.assertEqual(h.candidates("CW"), [
            ["prefer",["z",k]] for k in ("C1420","C1620","C1720")])

    def test_offboard_and_company_preserve_one_face(self):
        g = engine_run()
        for i,actor in enumerate(("CW","AX","CW")):
            g.submit(str(i),i,actor,*g.candidates(actor)[-1])
        result = so.summary(g.state)
        self.assertEqual(len(result),5)
        self.assertEqual(result["x"]["main"],"BOX/HARBOR")
        self.assertEqual(result["s"]["reserve"],dict(at="A2420",companies=1,total=5,points=None))
        self.assertEqual(result["s"]["main"],"A2520")
        self.assertTrue(result["z"]["training"])
        self.assertTrue(result["y"]["sample"])
        self.assertFalse(result["z"]["sample"])
        self.assertFalse(g.disposition().strict)
        self.assertEqual(g.disposition().outcome,"PROPOSED")
        self.assertEqual(g.candidates("AX")+g.candidates("CW"),[])

    def test_no_foreign_or_premature_summary(self):
        h = engine_run()
        with self.assertRaises(ValueError):
            so.summary(h.state)
        h.submit("p",0,"AX","prefer",["p","B2221"])
        self.assertNotIn("B2221",str(h.observe("CW")))
        self.assertNotIn("face",str(h.observe("CW")))
        for i,(side,args) in enumerate((("CW",["p","A2520"]),("AX",["y","C1420"]),
                                        ("AX",["p","B2221"]),("CW",["y","A2520"]))):
            before=h.record()
            with self.assertRaises(ValueError):
                h.submit(f"deny{i}",1,side,"prefer",args)
            self.assertEqual(before,h.record())

    def test_stale_restore_and_different_proof(self):
        h = engine_run()
        h.submit("one",0,"CW",*h.candidates("CW")[0])
        for uid,i in (("one",1),("two",0)):
            with self.assertRaises(ValueError):
                h.submit(uid,i,"CW",*h.candidates("CW")[0])
        cp = h.checkpoint()
        self.assertEqual(engine.restore(cp,expected=digest(cp)).state,h.state)
        cp["record"]["events"][0]["args"][1] = "C2720"
        with self.assertRaises(ValueError):
            engine.restore(cp,expected=digest(cp))

    def test_immutable_and_not_ranked(self):
        data=sample()
        initial=opened(data)
        self.assertIn(so.name,engine.packages(review=True))
        self.assertNotIn(so.name,engine.packages())
        with self.assertRaises(ValueError):
            engine.Engine(so.name,initial,3,profile="FULL-STRICT")
        with self.assertRaises(ValueError):
            so.opening(data,expected="0"*64)
        h=engine_run()
        h.submit("one",0,"AX",*h.candidates("AX")[0])
        with self.assertRaises(ValueError):
            engine.Engine(so.name,h.state,3)
        obs=h.observe("AX")
        obs.clear()
        self.assertTrue(h.observe("AX"))

    def test_radius_is_geometric_and_checks_coverage(self):
        v=sample()
        v["roster"]["units"]["z"].update(mode="RADIUS",primary=["C1420+1"])
        v["train"]=[]
        disk={"C1420","C1419","C1421","C1320","C1321","C1520","C1521"}
        v["surface"].update(dict.fromkeys(disk,"LAND"))
        w=engine.Engine(so.name,opened(v),1)
        w.submit("a",0,"CW",*w.candidates("CW")[0])
        self.assertEqual({q[1][-1] for q in w.candidates("CW")},disk)
        del v["surface"]["C1421"]
        with self.assertRaises(ValueError):
            opened(v)

    def test_distance_parity_and_sheet(self):
        from land.atlas import printed_neighbors
        samples=[f"B{r:02}{c:02}" for r,c in product(range(4,9),range(2,7))]
        for k,t in product(samples,repeat=2):
            self.assertEqual(so.distance(k,t)==1,printed_neighbors(k,t))
            self.assertEqual(so.distance(k,t),so.distance(t,k))
        with self.assertRaises(ValueError):
            so.distance("A2020","B2020")

    def test_source_holds_cannot_be_overridden(self):
        for update in (lambda v:v["roster"].update(activated=True),
                       lambda v:v["roster"].update(strict=True),
                       lambda v:v["roster"]["units"]["p"].update(physical="faces"),
                       lambda v:v["roster"]["rows"]["linep"].clear(),
                       lambda v:v["roster"]["units"]["z"].update(mode="CHOICE"),
                       lambda v:v["surface"].update(C1420="SEA"),
                       lambda v:v["names"].update(CITY=["C1620","C1620"]),
                       lambda v:v["areas"].update(CITY=["C1420"]),
                       lambda v:v["train"].append("other"),
                       lambda v:v["split"].clear()):
            v=sample()
            update(v)
            with self.assertRaises(ValueError):
                opened(v)

    def test_no_double_or_forced_split(self):
        for a in ([True,"A2520","A2420",5],[1,"A2520","A2520",5],
                  [1,"A2420","A2520",5],[2,"A2520","A2420",0]):
            v=sample()
            v["split"]["s"]=a
            with self.assertRaises(ValueError):
                opened(v)

    def test_private_selection_cannot_rewrite_options(self):
        start=opened()
        x=deepcopy(start)
        x["cards"]["p"]["options"]=["A2420"]
        with self.assertRaises(ValueError):
            so.validate(x)
        x=deepcopy(start)
        x["picks"]["p"]="A0101"
        with self.assertRaises(ValueError):
            so.validate(x)


    def test_resealed_cards_still_require_the_original_source(self):
        for change in (lambda c:c["p"].update(side="CW"),
                       lambda c:c.pop("z"),
                       lambda c:c["x"].update(options=["BOX/FAKE"]),
                       lambda c:c["p"].update(holds=[])):
            v=opened()
            change(v["cards"])
            v["seal"]=digest([v["manifest"],v["cards"]])
            with self.assertRaises(ValueError):
                engine.Engine(so.name,v,11)

    def test_malformed_inputs_inconsistent_training_and_host(self):
        for change in (lambda v:v["roster"]["units"].update(s=None),
                       lambda v:v["roster"]["units"]["s"].pop("primary"),
                       lambda v:v["roster"]["units"]["s"].update(part=[]),
                       lambda v:v["roster"]["units"]["s"].update(part="linez"),
                       lambda v:v["roster"]["units"]["s"].update(role="PRIOR"),
                       lambda v:v["train"].append("part")):
            v=sample()
            change(v)
            with self.assertRaises(ValueError):
                opened(v)
        for entry in ({"side":"CW"},{"primary":["A"]}):
            v=sample()
            v["roster"]["units"]["t"]=v["roster"]["units"]["p"] | dict(physical="facet") | entry
            v["roster"]["rows"]["linep"].append("t")
            with self.assertRaises(ValueError):
                opened(v)


    def test_summary_rebuilds_even_fixed_locations(self):
        game = engine_run()
        for i,actor in enumerate(("AX","CW","CW")):
            game.submit(str(i),i,actor,*game.candidates(actor)[0])
        forged=game.state
        forged["cards"]["x"]["options"]=["BOX/MISSING"]
        forged["seal"]=digest([forged["manifest"],forged["cards"]])
        with self.assertRaises(ValueError):
            so.summary(forged)
