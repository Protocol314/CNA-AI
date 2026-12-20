"""AZ. Tiny simultaneous DEV placement with synthetic first-line truck lots."""
from copy import deepcopy
from itertools import product
import unittest

from land import deployment as deploy, atlas
from land.kernel import Session, replay
from tests_land.test_atlas import reading
from tests_land.test_scenarios import period


def sample():
    chart = {k:dict(side=side, level="brigade" if not parent else "company",
                    assigned=parent, limit=3)
             for k, side, parent in (("x","AX",None), ("y","AX","x"), ("z","CW",None))}
    pieces = {k:dict(physical="p"+k, stack=4, kind="line", motor=False,
                     combat=True, on_route=False) for k in chart}
    plans = {"AX":{"one":dict(at={"x":"a"}, loads={"x":{"light":1}, "y":{"light":2}}),
                   "two":dict(at={"x":"a"}, loads={"x":{"light":3}})},
             "CW":{"one":dict(at={"z":"a"}, loads={}),
                   "two":dict(at={"z":"c"}, loads={})}}
    return dict(window=period(), board=atlas.build(reading(), reading()),
                catalog=chart, entries=[dict(id="x", sites=["a"]), dict(id="z", sites=["a","c"])],
                pieces=pieces, plans=plans, limits=dict(route=8, companies=4),
                trucks={"AX":{"a":{"light":3}}, "CW":{}}, approved=True)


def start():
    return deploy.opening(**sample())


def submit(h, side, option):
    h.submit("order-"+side, h.version, side, "PLACE", [option])


class DeploymentTests(unittest.TestCase):
    def test_all_orders_deterministic_and_replay(self):
        initial = start()
        for x, y in product(("one", "two"), repeat=2):
            finals = []
            for order in (("CW","AX"), ("AX","CW")):
                game = Session(deploy, initial, 99)
                for camp in order:
                    submit(game, camp, x if camp == "AX" else y)
                    self.assertEqual(game.candidates(camp), [])
                self.assertEqual(game.record()["cursor"], 0)
                finals.append(game.state)
                self.assertEqual(replay(deploy, initial, 99, game.record()).state, game.state)
            self.assertEqual(*finals)
            if y == "one":
                self.assertEqual(finals[0]["phase"], "BLOCKED")
                self.assertEqual(finals[0]["placed"], {})
            else:
                self.assertEqual(finals[0]["phase"], "READY")
                self.assertEqual(finals[0]["placed"]["y"]["at"], "a")
                self.assertEqual(finals[0]["placed"]["y"]["parent"], "x")
                self.assertEqual(finals[0]["placed"]["z"]["at"], "c")
                self.assertEqual(sum(u["trucks"].get("light", 0) for u in
                                     finals[0]["placed"].values()), 3)

    def test_first_choice_not_visible_through_opponent_orders(self):
        a, b = (Session(deploy, start()) for _ in range(2))
        submit(a, "CW", "one")
        submit(b, "CW", "two")
        self.assertEqual(a.observe("AX"), b.observe("AX"))
        self.assertEqual(a.candidates("AX"), b.candidates("AX"))
        self.assertNotIn("z", a.observe("AX")["roster"])
        self.assertNotIn("pz", str(a.observe("AX")))
        self.assertEqual(a.state["placed"], {})
        submit(b, "AX", "one")
        self.assertNotIn("z", b.observe("AX")["placed"])

    def test_stage_reentry_and_order_tamper(self):
        s = start()
        game = Session(deploy, s)
        submit(game, "AX", "two")
        with self.assertRaises(ValueError):
            Session(deploy, game.state)
        before = game.record()
        for side in ("AX", "CW"):
            with self.assertRaises(ValueError):
                game.submit("e", 1, side, "PLACE", ["none"])
        self.assertEqual(before, game.record())
        submit(game, "CW", "two")
        with self.assertRaises(ValueError):
            Session(deploy, game.state)
        falsified = game.record()
        falsified["events"][0]["args"][0] = "one"
        with self.assertRaises(ValueError):
            replay(deploy, s, 0, falsified)

    def test_reject_incomplete_duplicate_or_extra_material(self):
        for change in ("fake", "loss", "foreign", "elsewhere", "cross", "location", "double",
                       "empty", "alias", "more", "absent"):
            v = sample()
            p = v["plans"]["AX"]["one"]
            if change == "fake":
                p["loads"]["x"] = {"stolen":1}
            if change == "loss":
                p["loads"]["x"] = {"light":0}
            if change == "foreign":
                p["loads"]["z"] = p["loads"].pop("x")
            if change == "elsewhere":
                v["trucks"]["AX"] = {"b":{"light":3}}
            if change == "cross":
                p["at"]["z"] = "c"
            if change == "location":
                p["at"]["x"] = "c"
            if change == "double":
                p["at"]["y"] = "a"
            if change == "empty":
                p["at"].clear()
            if change == "alias":
                v["pieces"]["z"]["physical"] = "px"
            if change == "more":
                v["pieces"]["x"]["side"] = "CW"
            if change == "absent":
                del v["pieces"]["y"]
            with self.subTest(change=change), self.assertRaises(ValueError):
                deploy.opening(**v)

    def test_stack_per_plan_and_western_boundary(self):
        for key in ("stack", "board", "west", "sites", "capacity"):
            v = sample()
            if key == "stack":
                v["pieces"]["x"]["stack"] = 10
            if key == "board":
                v["board"]["cells"]["a"]["limit"] += 20
            if key == "west":
                board = reading()
                board["cells"]["a"]["west"] = True
                v["board"] = atlas.build(board, deepcopy(board))
            if key == "sites":
                v["entries"][0]["sites"].append("invalid")
            if key == "capacity":
                v["limits"]["companies"] = True
            with self.subTest(key=key), self.assertRaises(ValueError):
                deploy.opening(**v)

    def test_explicit_development_approval_and_no_ranked_root(self):
        v = sample()
        del v["approved"]
        with self.assertRaises(ValueError):
            deploy.opening(**v)
        v["window"]["ranked"] = True
        with self.assertRaises(ValueError):
            deploy.opening(**v, approved=True)
        with self.assertRaises(ValueError):
            Session(deploy, start(), profile="FULL-STRICT")

    def test_original_approval_binds_plans_and_truck_totals(self):
        for key in ("location", "supply", "physical", "stack", "window"):
            s = start()
            c = s["config"]
            if key == "location":
                c["plans"]["CW"]["two"]["at"]["z"] = "a"
            if key == "supply":
                c["trucks"]["AX"]["a"]["light"] += 1
                for p in c["plans"]["AX"].values():
                    p["loads"]["x"]["light"] += 1
            if key == "physical":
                c["pieces"]["z"]["physical"] = "other"
            if key == "stack":
                c["pieces"]["x"]["stack"] = 0
            if key == "window":
                c["window"] = period(case="beta")
            with self.subTest(key=key), self.assertRaises(ValueError):
                Session(deploy, s)

    def test_no_independent_route_use_by_attached_child(self):
        data = sample()
        data["limits"]["route"] = 0
        data["pieces"]["y"].update(on_route=True, motor=True)
        with self.assertRaises(ValueError):
            deploy.opening(**data)
