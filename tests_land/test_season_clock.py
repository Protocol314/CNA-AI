import unittest

from land import engine, season_clock as clock
from land.kernel import digest


def fixture():
    names = ["spring","summer","fall","winter"]
    chances = dict(normal=[11,12],rain=[21,22])
    return dict(proof=digest("test"),dates=[[2000+i//48,i%48//4+1,i%4+1] for i in range(8)],
                diff=[],seasons=[[1,1,3,4],[4,1,6,4],[7,1,9,4],[10,1,12,4]],
                examples=[[1,1,3,4],[1,2,4,1]],locations=["9","7","9"],
                calendar=dict(spring=[[1,8]]),rules=dict(faces=2,zones=["AB","CD"],loss=5,water=2,
                    seasons=dict(fall=[[1,7]]),weather={k:chances for k in names}),
                sites=dict(a=dict(kind="land",section="A",well=0,capacity=5,water=3,fuel=1)),
                initiative=["AX","CW"]*12)


def start(v=None,profile="TEXT"):
    v = fixture() if v is None else v
    return clock.opening(v,policy=profile,expected=digest(v))


def game(profile="TEXT"):
    return engine.Engine(clock.name,start(profile=profile),31)


def advance(g,n):
    for _ in range(n):
        who = g.state["actor"]
        g.submit("os"+str(g.version),g.version,who,"determine",[])


class SeasonClock(unittest.TestCase):
    def test_reversal_and_last_week(self):
        rows = start()["weeks"]
        self.assertEqual([r["printed"] for r in rows],["fall"]*7+[None])
        self.assertEqual({r["selected"] for r in rows},{"spring"})

    def test_disagreement_not_silently_resolved(self):
        r = start(profile="EXAMPLE")["weeks"]
        self.assertEqual(r[0]["selected"],"winter")
        self.assertEqual(r[1]["selected"],"spring")
        g = game("COMMON")
        self.assertEqual(g.state["phase"],"UNRESOLVED")
        self.assertFalse(g.candidates("AX"))
        self.assertEqual(g.record()["cursor"],0)

    def test_legal_actor_and_one_draw_set(self):
        g = game()
        with self.assertRaises(ValueError):
            g.submit("x",0,"CW","determine",[])
        with self.assertRaises(ValueError):
            g.submit("x",0,"AX","determine",["winter"])
        advance(g,1)
        self.assertEqual(g.state["date"],[1,2])
        self.assertEqual(g.observe("AX"),g.observe("CW"))
        self.assertEqual(g.record()["cursor"],len(g.state["last"]["dice"]))
        self.assertEqual(g.state["actor"],"CW")
        self.assertNotIn("source",g.observe("AX"))

    def test_end_and_replay(self):
        g = game()
        advance(g,24)
        self.assertEqual(g.state["phase"],"END")
        self.assertEqual(g.state["last"]["date"],[8,3])
        self.assertFalse(g.candidates("CW"))
        self.assertFalse(g.disposition().strict)
        cp = g.checkpoint()
        r = engine.restore(cp,expected=digest(cp))
        self.assertEqual(r.record(),g.record())

    def test_date_advance_and_resume(self):
        g = game("EXAMPLE")
        advance(g,3)
        self.assertEqual(g.state["date"],[2,1])
        with self.assertRaises(ValueError):
            engine.Engine(clock.name,g.state,31)
        cp = g.checkpoint()
        h = engine.restore(cp,expected=digest(cp))
        advance(g,5)
        advance(h,5)
        self.assertEqual(g.record(),h.record())

    def test_incomplete_or_noncontinuous_dates(self):
        for row in ([2000,1,3],[2000,1,5],[2000,2,True],[2001,2,1]):
            v = fixture()
            v["dates"][4] = row
            with self.assertRaises(ValueError):
                start(v)

    def test_broken_ranges(self):
        for key,x in (("calendar",{"spring":[[1,7]]}),("calendar",{"fall":[[1,8]]}),
                      ("locations",["5","6","7"]),("diff",[1]),("initiative",["CW"])):
            v = fixture()
            v[key] = x
            with self.assertRaises(ValueError):
                start(v)

    def test_all_year_not_just_sample(self):
        for k,patch in ((1,[4,2,6,4]),(3,[9,1,12,4]),(0,[1,2,3,4])):
            v = fixture()
            v["seasons"][k] = patch
            with self.assertRaises(ValueError):
                start(v)

    def test_bad_example_and_unsupported_choice(self):
        v = fixture()
        v["examples"][1] = [5,1,7,1]
        with self.assertRaises(ValueError):
            start(v)
        with self.assertRaises(ValueError):
            start(profile="AUTO")

    def test_all_season_dice_validated(self):
        v = fixture()
        v["rules"]["weather"]["summer"] = {"normal":[11,12]}
        with self.assertRaises(ValueError):
            start(v)

    def test_tampering(self):
        v = fixture()
        with self.assertRaises(ValueError):
            clock.opening(v,policy="COMMON",expected=digest({}))
        s = start()
        s["weeks"][0]["selected"] = "summer"
        with self.assertRaises(ValueError):
            engine.Engine(clock.name,s,0)

    def test_different_policy_never_shares_root(self):
        self.assertNotEqual(game("TEXT").record()["root"],game("EXAMPLE").record()["root"])


    def test_wrap_and_stop_before_advancing_rng(self):
        v = fixture()
        v["dates"] = [[1999,12,w] for w in range(1,5)] + v["dates"][:4]
        v["calendar"] = dict(winter=[[1,4]],spring=[[5,8]])
        g = engine.Engine(clock.name,start(v,"COMMON"),0)
        advance(g,12)
        before = g.record()
        self.assertEqual(g.observe("AX")["date"],[5,1])
        self.assertEqual(g.state["phase"],"UNRESOLVED")
        for who in ("AX","CW"):
            with self.assertRaises(ValueError):
                g.submit("try",12,who,"determine",[])
        self.assertEqual(before,g.record())

    def test_extra_printed_last_week_rejected_as_a_different_edition(self):
        v = fixture()
        v["rules"]["seasons"]["fall"][0][1] = 8
        with self.assertRaises(ValueError):
            start(v)


    def test_bad_calendar_payload_yields_domain_error(self):
        for weeks in (None,[{}]):
            s = start()
            s["weeks"] = weeks
            s["seal"] = digest([s["manifest"],s["policy"],s["weeks"]])
            with self.assertRaises(ValueError):
                engine.Engine(clock.name,s,0)

    def test_initial_store_must_fit_av_input_before_roll(self):
        v = fixture()
        v["sites"]["a"]["water"] = 10**98
        with self.assertRaises(ValueError):
            start(v)


    def test_exponent_cannot_hide_oversize_input(self):
        for value in ("1e120","1e-2100"):
            v = fixture()
            v["sites"]["a"]["water"] = value
            with self.assertRaises(ValueError):
                start(v)
        v = fixture()
        v["sites"]["a"]["fuel"] = "3/4"
        self.assertEqual(start(v)["sites"]["a"]["fuel"],"3/4")
