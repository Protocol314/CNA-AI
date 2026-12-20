import unittest

from land import engine, service
from land.kernel import digest


def unit(uid, parent="", first=1, hold=False):
    return dict(faces=["face/"+uid], first=[first,1], group="group", parent=parent, hold=hold)


def row(key, n, target="group", prior=(), exclude=(), add=(), checks=None):
    return dict(id=key, at=[n,1], target=target, prior=list(prior), exclude=list(exclude),
                add=list(add), kind="return" if prior else "withdraw", checks=checks or {})


def ok(*units):
    return {key:[True,3,4] for key in units}


def data():
    roster = dict(hq=unit("hq"), a=unit("a"), b=unit("b","a"), c=unit("c",first=4),
                  d=unit("d",hold=True), e=unit("e"))
    return dict(proof=digest("test"),units=roster,events=[
        row("first",1,"a",checks=ok("a","b")),
        row("rest",2,exclude=["a","e"],checks=ok("hq")),
        row("one",3,"b",["first"]),
        row("all",4,prior=["first","rest"]),
        row("again",5,exclude=["a"],checks=ok("hq","c","e")),
        row("last",6,prior=["again"],exclude=["e"])])


def game(v=None):
    v = v if v is not None else data()
    return engine.Engine(service.name, service.opening(v,expected=digest(v)), 0)


def run(g, count=6):
    for _ in range(count):
        key = g.observe("CW")["next"]
        g.submit("go"+str(g.version),g.version,"CW","process",[key])
    return g.state


class ServiceTests(unittest.TestCase):
    def test_earlier_return(self):
        s = run(game(),4)
        self.assertEqual(s["away"],{})
        self.assertEqual(s["log"][2]["returned"],{"b":"first"})
        self.assertEqual(s["log"][3]["returned"],{"hq":"rest","a":"first"})

    def test_first_date_and_identity_hold(self):
        s = run(game(),2)
        self.assertEqual(s["away"],{"a":"first","b":"first","hq":"rest"})
        self.assertEqual(s["log"][1]["held"],["d"])
        self.assertNotIn("c",s["log"][1]["departed"])

    def test_excluded_tree_later_cycle(self):
        s = run(game())
        self.assertEqual(s["away"],{"e":"again"})
        self.assertEqual(s["log"][-1]["returned"],{"hq":"again","c":"again"})
        self.assertEqual(s["phase"],"REVIEWED")

    def test_missed_deadline_and_ratio(self):
        v = data()
        v["events"][0]["checks"] = {"a":[False,4,4],"b":[True,5,7]}
        s = run(game(v))
        self.assertEqual(s["lost"],{"a":"first","b":"first"})
        self.assertEqual(s["log"][2]["returned"],{})
        self.assertEqual(s["log"][3]["returned"],{"hq":"rest"})

    def test_no_new_hq_from_later_group(self):
        v = data()
        v["events"][3]["prior"] = ["first"]
        del v["events"][4]["checks"]["hq"]
        self.assertEqual(run(game(v))["away"],{"e":"again","hq":"rest"})

    def test_alternate_faces_and_nomination(self):
        v = data()
        v["units"]["a"]["faces"].append("alt")
        v["events"][0]["add"] = ["e"]
        v["events"][3]["exclude"] = ["e"]
        v["events"][0]["checks"]["e"] = [True,1,1]
        del v["events"][4]["checks"]["e"]
        self.assertEqual(run(game(v))["away"],{"e":"first"})

    def test_earlier_losses_stay_out(self):
        v = data()
        v["events"][1]["checks"]["hq"] = [True,0,2]
        del v["events"][4]["checks"]["hq"]
        self.assertEqual(run(game(v))["lost"],{"hq":"rest"})

    def test_missing_or_forged_facts(self):
        for bad in ({},ok("a","b","c"),{"a":[1,3,4],"b":[True,3,4]},
                    {"a":[True,5,4],"b":[True,3,4]}):
            v = data()
            v["events"][0]["checks"] = bad
            with self.assertRaises(ValueError):
                game(v)

    def test_unrelated_or_future_source(self):
        for refs in (["again"],["one"],["first","first"],["rest"]):
            v = data()
            v["events"][2]["prior"] = refs
            with self.assertRaises(ValueError):
                game(v)

    def test_duplicate_face_or_bad_ancestry(self):
        for patch in (dict(faces=["face/b"]),dict(parent="b"),dict(group="c"),dict(first=[1,4])):
            v = data()
            v["units"]["a"].update(patch)
            with self.assertRaises(ValueError):
                game(v)

    def test_cross_group_ancestry(self):
        v = data()
        v["units"]["b"]["group"] = "other"
        with self.assertRaises(ValueError):
            game(v)

    def test_same_time_collision(self):
        v = data()
        v["events"].insert(1,row("clash",1,"b"))
        with self.assertRaises(ValueError):
            game(v)

    def test_reordered_or_duplicate_events(self):
        for k,x in (("id","first"),("at",[6,1]),("kind","return"),("exclude",["c","c"])):
            v = data()
            v["events"][1][k] = x
            with self.assertRaises(ValueError):
                game(v)

    def test_sealed_facts(self):
        v = data()
        with self.assertRaises(ValueError):
            service.opening(v,expected=digest("other"))
        root = service.opening(v,expected=digest(v))
        root["away"]["hq"] = "first"
        with self.assertRaises(ValueError):
            engine.Engine(service.name,root,0)

    def test_seat_and_clock(self):
        g = game()
        self.assertIsNone(g.observe("AX")["next"])
        self.assertFalse(g.candidates("AX"))
        for who,args in (("AX",["first"]),("CW",["rest"]),("CW",["first",True])):
            with self.assertRaises(ValueError):
                g.submit("x",0,who,"process",args)
        self.assertEqual(g.version,0)
        run(g)
        self.assertFalse(g.candidates("CW"))
        self.assertFalse(g.integrated)

    def test_replay_or_no_continuation(self):
        g = game()
        s = run(g,4)
        with self.assertRaises(ValueError):
            engine.Engine(service.name,s,0)
        cp = g.checkpoint()
        h = engine.restore(cp,expected=digest(cp))
        self.assertEqual(run(g,2),run(h,2))
        self.assertFalse(g.disposition().strict)
        cp["record"]["events"][0]["args"] = ["last"]
        with self.assertRaises(ValueError):
            engine.restore(cp,expected=digest(cp))


    def test_not_yet_present_is_not_a_source(self):
        v = data()
        v["events"] = [v["events"][1],row("early",4,"c",["rest"])]
        with self.assertRaises(ValueError):
            game(v)

    def test_malformed_history_is_rejected(self):
        for entry in ({},None,{"returned":False}):
            state = game().state
            state.update(log=[entry],plan=[entry],phase="REVIEWED")
            state["seal"] = digest([state["manifest"],state["plan"]])
            with self.assertRaises(ValueError):
                engine.Engine(service.name,state,0)
