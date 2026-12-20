"""AZ. The two actors' AJ command loop must observe the selected endpoints."""
from copy import deepcopy
import unittest

from land import deployment, short_orders as short
from land.kernel import SIDES, Session, replay, digest
from tests_land.test_deployment import sample, submit
from tests_land.test_orders import setup
from tests_land.test_scenarios import period


def inputs(window=None, other="two"):
    v = sample()
    v["window"] = window or period()
    initial = deployment.opening(**v)
    h = Session(deployment, initial)
    submit(h, "AX", "one")
    submit(h, "CW", other)
    data = setup()
    units = {k:dict(data["units"]["A"], size=v["pieces"][k]["stack"],
                    side=u["side"], parent=u["parent"] or None)
             for k, u in h.state["roster"].items()}
    times = v["window"]
    ratings = {str(i):data["ratings"] for i in range(times["start"][0], times["stop"][0]+1)}
    return dict(initial=initial, seed=0, receipt=h.record(), units=units,
                rules=data["rules"], ratings=ratings, reserve_dp=2)


def pulse(h):
    def act(actor, op, args=None):
        h.submit(str(h.version), h.version, actor, op, args or [])
    if h.state["turn"]["phase"] == "INITIATIVE":
        act("AX", "INITIATIVE")
    s = h.state["turn"]
    first = s["winner"]
    act(first, "FIRST", [first])
    for side in (first, next(k for k in SIDES if k != first)):
        act(side, "START")
        act(side, "END")
    return [s["gt"], s["os"], first]


class ShortTests(unittest.TestCase):
    def test_no_extra_initiative_or_terminal_os(self):
        initial = short.opening(**inputs())
        h = Session(short, initial, 19)
        history = [pulse(h) for _ in range(6)]
        self.assertEqual(history[:2], [[9,2,"CW"],[9,3,"CW"]])
        self.assertEqual(history[-1][:2], [11,1])
        self.assertEqual(len({r[-1] for r in history[2:5]}), 1)
        self.assertEqual(h.state["turn"]["os"], 1)
        self.assertEqual(h.state["turn"]["phase"], "DONE")
        self.assertFalse(any(h.candidates(k) for k in SIDES))
        self.assertEqual(sum(e["action"] == "INITIATIVE" for e in h.record()["events"]), 2)
        self.assertEqual(replay(short, initial, 19, h.record()).state, h.state)

    def test_explicit_roll_every_os(self):
        w = period(holder="CW?", through=[9,2], roll=True, later="ROLL")
        h = Session(short, short.opening(**inputs(w)))
        for _ in range(w["length"]):
            self.assertEqual(h.state["turn"]["phase"], "INITIATIVE")
            pulse(h)
        self.assertEqual(sum(e["action"] == "INITIATIVE" for e in h.record()["events"]), 6)

    def test_no_blocked_receipt_or_changed_unit(self):
        with self.assertRaisesRegex(ValueError, "AZ_NOT_READY"):
            short.opening(**inputs(other="one"))
        for key in ("parent", "side", "receipt", "count", "rating", "spent", "seed"):
            v = inputs()
            if key == "parent":
                v["units"]["y"]["parent"] = None
            if key == "side":
                v["units"]["z"]["side"] = "AX"
            if key == "receipt":
                v["receipt"]["events"][0]["args"] = ["two"]
            if key == "count":
                del v["units"]["y"]
            if key == "rating":
                del v["ratings"]["10"]
            if key == "spent":
                v["units"]["x"]["spent"] = "1"
            if key == "seed":
                v["seed"] = 6
            with self.subTest(key=key), self.assertRaises(ValueError):
                short.opening(**v)

    def test_no_forged_seed_checkpoint_or_side_leak(self):
        initial = short.opening(**inputs())
        h = Session(short, initial)
        self.assertEqual(set(h.observe("AX")["units"]), {"x","y"})
        self.assertNotIn("receipt", h.observe("AX"))
        pulse(h)
        with self.assertRaises(ValueError):
            Session(short, h.state)
        fake = deepcopy(initial)
        fake["turn"]["winner"] = "AX"
        with self.assertRaises(ValueError):
            Session(short, fake)

    def test_formation_weight_bound_to_placement(self):
        for patch in (dict(size=5), dict(transport=9)):
            v = inputs()
            v["units"]["y"].update(patch)
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                short.opening(**v)

    def test_reject_damaged_shapes_before_dispatch(self):
        initial = short.opening(**inputs())
        for path in (("window",), ("turn","units"), ("turn","gt"), ("config","receipt"),
                     ("turn","units","x","spent"), ("config","rules","collapse")):
            v = deepcopy(initial)
            node = v
            for part in path[:-1]:
                node = node[part]
            del node[path[-1]]
            v["seal"] = digest(v["config"])
            with self.subTest(path=path), self.assertRaises(ValueError):
                Session(short, v)
        v = deepcopy(initial)
        v["config"]["approved"] = True
        v["seal"] = digest(v["config"])
        with self.assertRaises(ValueError):
            Session(short, v)
