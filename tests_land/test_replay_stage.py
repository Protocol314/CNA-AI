"""BF. Recompute states from authenticated commands by a second implementation."""
from copy import deepcopy
import unittest

from land import campaign, engine, operations, short_game
from land.kernel import digest
from land.replay_stage import review
from land.replay_outcome import routes, tally
from tests_land.test_campaign import setup, stage, held_game
from tests_land.test_operations import send, lead, close, walk, prepare
from tests_land.test_short_game import setup as short


def seal(bundle):
    record = bundle["record"]
    tip = record["root"] = digest([bundle[k] for k in ("profile","domain","seed","start")])
    for i,e in enumerate(record["events"]):
        e.update(before=tip,version=i)
        tip = digest(e)
    record.update(tip=tip,state=record["events"][-1]["after"])


def host(domain=campaign, config=None, seed=5):
    return engine.Engine(domain.name,domain.opening(**(setup() if config is None else config)),seed)


class Rebuild(unittest.TestCase):
    def check(self,h):
        b = h.checkpoint()
        before = deepcopy(b)
        result = review(b,expected=digest(b))
        self.assertEqual(result["final"],digest(h.state))
        self.assertEqual(result["commands"],h.version)
        self.assertEqual(result["status"],h.state["status"])
        self.assertEqual(b,before)
        return result

    def test_every_prefix_and_heat(self):
        c = setup()
        c["spec"]["weather"]["rules"]["weather"]["warm"] = {"hot":[11,33]}
        h = host(config=c)
        self.check(h)
        lead(h)
        send(h,"AX","MARCH","l",walk("b"))
        close(h,"AX")
        send(h,"CW","START")
        close(h,"CW")
        stage(h,"CW")
        stage(h)
        stage(h,"CW")
        b = h.checkpoint()
        for i in range(1,len(b["record"]["events"])+1):
            prefix = deepcopy(b)
            r = prefix["record"]
            del r["events"][i:]
            r["cursor"] = sum(len(e["draws"]) for e in r["events"])
            seal(prefix)
            self.assertEqual(review(prefix,expected=digest(prefix))["commands"],i)
        self.check(h)

    def test_quiet_stage_and_short_modes(self):
        h = host(operations,prepare())
        stage(h)
        self.check(h)
        for rule in ({},dict(later="ROLL",holder="AX?",roll=True)):
            h = host(short_game,short(**rule))
            for _ in range(4):
                stage(h)
            self.assertEqual(self.check(h)["status"],"SHORT_COMPLETE")

    def test_both_early_boundaries_and_interruptions(self):
        for choice in ("hold","break","deadline","opening"):
            c = held_game() if choice in ("hold","break") else setup(ax="f",cw="a")
            if choice in ("deadline","opening"):
                c["spec"]["outcome"]["config"]["rules"]["first"] = 1 if choice=="opening" else 2
            h = host(config=c)
            if choice == "break":
                for dest in ("b","a"):
                    lead(h)
                    send(h,"AX","MARCH","l",walk(dest))
                    close(h,"AX")
                    send(h,"CW","START")
                    close(h,"CW")
                stage(h)
            if choice != "opening":
                for _ in range(3):
                    stage(h)
            self.assertEqual(self.check(h)["status"],"TERMINAL")

    def test_rehashed_changes_to_valid_shaped_events(self):
        h = host()
        lead(h)
        send(h,"AX","MARCH","l",walk("b"))
        close(h,"AX")
        for i,patch in ((0,{"args":["CW"]}),(2,{"actor":"CW"}),(3,{"args":["l",walk("c")]}),
                        (1,{"after":"2"*64}),(1,{"draws":[]}),(2,{"action":"HANDOFF"}),
                        (5,{"after":digest(h.state)})):
            b = h.checkpoint()
            b["record"]["events"][i].update(patch)
            if "draws" in patch:
                b["record"]["cursor"] = 0
            seal(b)
            with self.subTest(i=i,fields=list(patch)),self.assertRaises(ValueError):
                review(b,expected=digest(b))

    def test_broken_opening_is_not_a_valid_prefix(self):
        h = host()
        for key in ("history","link","seal","held","date","sites","turn","positions","parked"):
            b = h.checkpoint()
            s = b["start"]
            if key == "date":
                s[key][1] += 1
            elif key == "turn":
                s[key]["units"]["l"]["spent"] = "9"
            elif key == "held":
                s[key] = True
            elif key == "sites":
                s[key]["a"]["fuel"] += 1
            elif key == "positions":
                s[key]["l"]["at"] = "b"
            elif key == "parked":
                s[key]["ghost"] = {}
            else:
                s[key] = "f"*64
            r = b["record"]
            r["root"] = r["tip"] = digest([b[k] for k in ("profile","domain","seed","start")])
            r["state"] = digest(s)
            with self.subTest(key=key),self.assertRaises(ValueError):
                review(b,expected=digest(b))

    def test_unsupported_domain_or_motor_rejected(self):
        for h in (host(config=setup(motor="l")),):
            b = h.checkpoint()
            with self.assertRaises(ValueError):
                review(b,expected=digest(b))

    def test_direction_and_independent_score_thresholds(self):
        cfg = setup()["spec"]["outcome"]
        net = cfg["config"]["network"]
        net["truck"] += [["f","b",1],["f","c",8],["b","f",2]]
        self.assertEqual(routes(net)["f"],4)
        net["supply"][0].reverse()
        self.assertEqual(routes(net),{})
        s = host().state
        s["positions"]["l"]["at"] = "d"
        winner,level,values = tally(s)
        self.assertEqual((winner,level),("CW","MARGINAL"))
        self.assertEqual(values["location"],{"AX":11,"CW":12})
        self.assertEqual(values["total_half"],{"AX":30,"CW":32})

class ReplaySchema(unittest.TestCase):
    def test_short_ordinal_and_mode_are_independent_of_digest(self):
        from land import replay_opening
        good = short()["setup"]["config"]["window"]
        for patch in ({"start":[9,0]}, {"stop":[10,4]}, {"start":[True,1]},
                      {"holder":"X"},{"roll":0},{"length":3},{"later":"STALE"},
                      {"through":[11,1]},{"select":"CALENDAR"},{"roll":True}):
            row = good | patch
            row["seal"] = digest({k:v for k,v in row.items() if k != "seal"})
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                replay_opening.short_window(row)

    def test_march_requires_arrays_even_after_resealing(self):
        h = host()
        lead(h)
        send(h,"AX","MARCH","l",walk("b"))
        b = h.checkpoint()
        b["record"]["events"][-1]["args"] = ["l",[{"b":11,"":12}]]
        seal(b)
        with self.assertRaises(ValueError):
            review(b,expected=digest(b))

class Unsupported(unittest.TestCase):
    def test_blank_goals_and_fabricated_production_are_not_valid(self):
        from land.replay_outcome import decision
        for plan in ([],[[],[]],[["a"],["a"]],[["absent"],["b"]]):
            cfg = setup()["spec"]["outcome"]["config"] | dict(goals=plan)
            with self.assertRaises(ValueError):
                decision(cfg,{},[1,3],True,True)
        for row in (["AX","anything",4,1],["AX","gun",True,0]):
            s = host().state
            s["config"]["spec"]["outcome"]["ledger"]["replacements"]["other"] = row
            with self.assertRaises(ValueError):
                tally(s)
