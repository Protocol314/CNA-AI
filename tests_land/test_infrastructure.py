from copy import deepcopy
import unittest

from land import engine, infrastructure
from land.kernel import digest
from tests_land.test_works import worksite


def proposal():
    s = worksite()
    v = {k:s[k] for k in ("windows","date","workers","sites","actor","jobs")}
    anchor = v["sites"].pop("tile")
    v["sites"] = {k:dict(anchor,at=k,stores=31,fuel=21,water=17,occupied=None) for k in "abcd"}
    v["sites"]["b"]["road"] = "damaged"
    for w in v["windows"]:
        w["weather"] = dict.fromkeys("abcd","normal")
    for u in v["workers"].values():
        u["at"] = "a"
    v["jobs"] = {"go":dict(kind="road",at="a",crew=["a"])}
    rates = dict(road=[1,5,0],rail=[3,4,0],rail_joint=[2,4,0],rail_repair=[1,4,0],
                 facility=[2,9,7],facility_repair=[1,8,6],dismantle=[1,0,0])
    rules = dict(infantry=4,road_span=3,rail_span=3,rail_team=2,fort_limit=2,facility_cap=1,hot=4,
                 returns=dict(stores=7,fuel=3),variants={"TEXT":rates,"CHART":dict(
                   rates,rail=[2,4,0],facility=[1,9,1],facility_repair=[1,8,1])})
    return dict(proof=digest("org"),setup=v,basis="COMMON",rules=rules,targets={"go":["a","b","c"]},
                adjacent=dict(a=["b","c"],b=["a","d"],c=["a"],d=["b"]),line=[])


def launch(x):
    start = infrastructure.opening(x,expected=digest(x))
    return engine.Engine(infrastructure.name,start,3)


def send(h,action,*args):
    h.submit("work-"+str(h.version),h.version,"CW",action,list(args))


def step(h,op="START",job="go"):
    send(h,op,job)
    send(h,"CLOSE")
    send(h,"OPEN")


def track():
    x = proposal()
    p = x["setup"]
    x["line"] = ["c","a","b","d"]
    for k,s in p["sites"].items():
        s["rail"] = "intact" if k=="c" else "gap"
    x["targets"]["go"] = ["a"]
    p["jobs"]["go"]["kind"] = "rail"
    p["workers"]["a"].update(level="company",role="rail")
    return x


def center():
    x = proposal()
    x["targets"]["go"] = ["a"]
    x["setup"]["jobs"]["go"]["kind"] = "facility"
    x["setup"]["sites"]["a"]["terrain"] = "village"
    return x


class InfrastructureTests(unittest.TestCase):
    def test_combined_road_once_per_cell_and_replay(self):
        h = launch(proposal())
        send(h,"START","go")
        s = h.observe("CW")["sites"]
        self.assertEqual(s["a"]["stores"],16)
        self.assertEqual(s["b"]["stores"],31)
        send(h,"CLOSE")
        self.assertEqual(h.observe("CW")["sites"]["b"]["road"],"damaged")
        send(h,"OPEN")
        s = h.observe("CW")["sites"]
        self.assertEqual([s[k]["road"] for k in "abcd"],["intact"]*3+["gap"])
        cp = h.checkpoint()
        self.assertEqual(engine.restore(cp,expected=digest(cp)).record(),h.record())
        self.assertFalse(h.disposition().strict)

    def test_target_is_direct_not_a_chain(self):
        for cells in (["a","b","d"],["b","a"],["a","a"],[]):
            x = proposal()
            x["targets"]["go"] = cells
            with self.assertRaisesRegex(ValueError,"CO_TARGET"):
                launch(x)

    def test_remote_claim_atomic(self):
        for issue in ({"control":"AX"},{"occupied":"AX"},{"road":"none"},{"road":"intact"}):
            x = proposal()
            x["setup"]["sites"]["c"].update(issue)
            h = launch(x)
            before = h.record()
            with self.assertRaisesRegex(ValueError,"ILLEGAL_ORDER"):
                send(h,"START","go")
            self.assertEqual(h.record(),before)

    def test_no_partial_funding(self):
        x = proposal()
        x["setup"]["sites"]["a"]["stores"] = 14
        self.assertNotIn(["START",["go"]],launch(x).candidates("CW"))

    def test_one_project_claim_per_road_cell(self):
        x = proposal()
        s = x["setup"]
        s["workers"]["i"]["at"] = "b"
        s["jobs"]["b"] = dict(kind="road",at="b",crew=["i"])
        x["targets"]["b"] = ["b"]
        h = launch(x)
        send(h,"START","b")
        self.assertNotIn(["START",["go"]],h.candidates("CW"))

    def test_crew_limits_and_joint_work(self):
        x = proposal()
        x["setup"]["workers"]["a"]["level"] = "company"
        self.assertNotIn(["START",["go"]],launch(x).candidates("CW"))
        x["setup"]["jobs"]["go"]["crew"].append("i")
        step(launch(x))

    def test_new_track_first_gap_only_and_advance(self):
        x = track()
        x["basis"] = "CHART"
        p = x["setup"]
        p["jobs"]["next"] = dict(crew=["b"],kind="rail",at="b")
        p["workers"]["b"] = dict(p["workers"]["a"],at="b")
        x["targets"]["next"] = ["b"]
        h = launch(x)
        self.assertNotIn(["START",["next"]],h.candidates("CW"))
        step(h)
        self.assertNotIn(["START",["next"]],h.candidates("CW"))
        step(h,"CONTINUE")
        self.assertIn(["START",["next"]],h.candidates("CW"))
        self.assertEqual(h.observe("CW")["sites"]["a"]["stores"],27)

    def test_rail_split_and_joint(self):
        x = track()
        self.assertNotIn(["START",["go"]],launch(x).candidates("CW"))
        x["setup"]["workers"]["i"] = deepcopy(x["setup"]["workers"]["a"])
        x["setup"]["jobs"]["go"]["crew"].append("i")
        h = launch(x)
        step(h)
        step(h,"CONTINUE")
        self.assertEqual(h.observe("CW")["sites"]["a"]["rail"],"intact")

    def test_rail_repair_not_extension(self):
        x = proposal()
        for k in "abc":
            x["setup"]["sites"][k]["rail"] = "damaged"
        x["setup"]["jobs"]["go"]["kind"] = "rail"
        h = launch(x)
        step(h)
        self.assertEqual(h.observe("CW")["sites"]["a"]["stores"],19)
        self.assertTrue(all(h.observe("CW")["sites"][k]["rail"]=="intact" for k in "abc"))
        x["setup"]["sites"]["c"]["rail"] = "gap"
        self.assertNotIn(["START",["go"]],launch(x).candidates("CW"))

    def test_break_or_spoofed_head(self):
        for line in (["a","b"],["c","a","d"],["c","a","b","a"]):
            x = track()
            x["line"] = line
            with self.assertRaisesRegex(ValueError,"CO_LINE"):
                launch(x)
        x = track()
        x["setup"]["sites"]["b"]["railhead"] = True
        with self.assertRaisesRegex(ValueError,"CO_HEAD"):
            launch(x)

    def test_temporary_quota_and_duration(self):
        x = center()
        self.assertNotIn(["START",["go"]],launch(x).candidates("CW"))
        x["basis"] = "TEXT"
        s = x["setup"]
        s["sites"]["b"]["terrain"] = "village"
        s["jobs"]["next"] = dict(kind="facility",at="b",crew=["b"])
        s["workers"]["b"] = dict(s["workers"]["a"],at="b")
        x["targets"]["next"] = ["b"]
        h = launch(x)
        step(h)
        self.assertNotIn(["START",["next"]],h.candidates("CW"))
        self.assertFalse(h.observe("CW")["sites"]["a"]["facility"])
        step(h,"CONTINUE")
        self.assertTrue(h.observe("CW")["sites"]["a"]["facility"])
        self.assertEqual(h.observe("CW")["sites"]["a"]["fuel"],14)

    def test_facility_dismantle_disabled_until_completion(self):
        x = center()
        s = x["setup"]
        s["sites"]["a"].update(facility=True,control="AX")
        s["jobs"]["go"]["kind"] = "dismantle"
        h = launch(x)
        send(h,"START","go")
        self.assertEqual(h.observe("CW")["dismantling"],["a"])
        self.assertEqual(h.observe("CW")["sites"]["a"]["stores"],31)
        send(h,"CLOSE")
        send(h,"OPEN")
        self.assertFalse(h.observe("CW")["sites"]["a"]["facility"])
        self.assertEqual(h.observe("CW")["sites"]["a"]["stores"],38)
        self.assertNotIn(["START",["go"]],h.candidates("CW"))

    def test_city_requires_restoration(self):
        x = center()
        site = x["setup"]["sites"]["a"]
        site.update(terrain="city",facility_major=True,facility=True,facility_damaged=True)
        x["basis"] = "TEXT"
        self.assertNotIn(["START",["go"]],launch(x).candidates("CW"))
        site["city_restored"] = True
        h = launch(x)
        step(h)
        self.assertEqual(h.observe("CW")["sites"]["a"]["fuel"],15)

    def test_hidden_windows_and_weather_boundary(self):
        x = proposal()
        x["setup"]["windows"][0]["weather"]["c"] = "hot"
        h = launch(x)
        self.assertNotIn(["START",["go"]],h.candidates("CW"))
        self.assertNotIn("windows",h.observe("CW"))
        self.assertNotIn("sites",h.observe("AX"))
        self.assertFalse(h.candidates("AX"))
        x["setup"]["windows"][1]["weather"].pop("a")
        with self.assertRaisesRegex(ValueError,"CO_WEATHER"):
            launch(x)

    def test_source_and_custody(self):
        x = proposal()
        manifest = digest(x)
        x["targets"]["go"] = ["a"]
        with self.assertRaisesRegex(ValueError,"CO_MANIFEST"):
            infrastructure.opening(x,expected=manifest)
        x["rules"]["variants"]["TEXT"]["rail"][0] = True
        with self.assertRaisesRegex(ValueError,"CO_RATE"):
            launch(x)

    def test_private_host_metadata_is_not_a_seat_field(self):
        for bucket,key in (("workers","i"),("sites","b")):
            x = proposal()
            x["setup"][bucket][key]["private"] = "hidden"
            with self.assertRaisesRegex(ValueError,"CO_FIELDS"):
                launch(x)

    def test_missing_remote_occupation_is_not_vacant(self):
        x = proposal()
        del x["setup"]["sites"]["c"]["occupied"]
        with self.assertRaisesRegex(ValueError,"CO_FIELDS"):
            launch(x)

    def test_corrupt_host_state_rejected_at_engine_boundary(self):
        valid = launch(proposal()).state
        for key in ("workers","sites","current","locked","jobs"):
            for marker in ("absent",None,False):
                with self.subTest(key=key,marker=marker):
                    s = deepcopy(valid)
                    if marker=="absent":
                        del s["base"][key]
                    else:
                        s["base"][key] = marker
                    with self.assertRaises(ValueError):
                        engine.Engine(infrastructure.name,s,3)
