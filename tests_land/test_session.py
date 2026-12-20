import unittest
from concurrent.futures import ThreadPoolExecutor

from land.kernel import Session, replay, require


class Die:
    name = "fixture/v1"

    @staticmethod
    def validate(s):
        require(s["total"] <= 6, "OVER")

    @staticmethod
    def observe(s, actor):
        return {"score": s["total"]}

    @staticmethod
    def choices(s, actor):
        if actor == "AX":
            yield "ROLL", [1]
            yield "BREAK", []

    @staticmethod
    def apply(s, actor, op, args, roll):
        s["total"] += roll(6)
        if op == "BREAK":
            s["total"] += 7


class WriterTests(unittest.TestCase):
    def setUp(self):
        self.state = {"total": 0}
        self.h = Session(Die, self.state, seed=17)

    def test_bad_commands_rollback_including_draw(self):
        for order in [("x", 0, "CW", "ROLL", [1]), ("x", 0, "AX", "ROLL", [True]),
                      ("x", False, "AX", "ROLL", [1]), ("", 0, "AX", "ROLL", [1]),
                      ("x", 0, "AX", "BREAK", []), ("x", 0, "AX", "ROLL", [1.0])]:
            before = self.h.record()
            with self.assertRaises(ValueError):
                self.h.submit(*order)
            self.assertEqual(before, self.h.record())
        self.h.submit("x", 0, "AX", "ROLL", [1])
        self.assertEqual(self.h.record()["events"][0]["draws"][0]["index"], 0)
        with self.assertRaisesRegex(ValueError, "DUPLICATE"):
            self.h.submit("x", 1, "AX", "ROLL", [1])

    def test_isolation_and_version(self):
        self.state["total"] = 20
        self.h.state["total"] = 30
        self.h.observe("AX")["score"] = 33
        self.h.candidates("AX")[0][1][0] = 40
        self.assertEqual(self.h.state, {"total": 0})
        with self.assertRaises(ValueError):
            self.h.submit("stale", 42, "AX", "ROLL", [1])
        self.assertFalse(self.h.candidates("CW"))

    def test_replay_and_tamper(self):
        self.h.submit("ok", 0, "AX", "ROLL", [1])
        result = self.h.record()
        self.assertEqual(replay(Die, self.state, 17, result).state, self.h.state)
        for key in ("before", "after", "draws", "args", "actor"):
            modified = self.h.record()
            modified["events"][0][key] = None
            with self.assertRaises(ValueError):
                replay(Die, self.state, 17, modified)
        result["events"].clear()
        with self.assertRaises(ValueError):
            replay(Die, self.state, 17, result)

    def test_writer_serializes_contenders(self):
        def submit(name):
            try:
                self.h.submit(name, 0, "AX", "ROLL", [1])
                return True
            except ValueError:
                return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sum(pool.map(submit, ["id1", "id2"])), 1)
        self.assertEqual(self.h.version, 1)

    def test_strict_not_runnable(self):
        with self.assertRaises(ValueError):
            Session(Die, self.state, profile="FULL-STRICT")

    def test_no_menu_that_cannot_be_submitted(self):
        class LongRoute(Die):
            @staticmethod
            def choices(s, actor):
                yield "ROUTE", ["x" * 95] * 96

        with self.assertRaisesRegex(ValueError, "ORDER_SIZE"):
            Session(LongRoute, self.state).candidates("AX")

    def test_caller_cannot_rewrite_order_during_apply(self):
        data = [1]

        class Caller(Die):
            @staticmethod
            def apply(s, actor, op, args, roll):
                data[0] = 2
                s["total"] += args[0]
                args[0] = 3

        h = Session(Caller, self.state)
        h.submit("1", 0, "AX", "ROLL", data)
        self.assertEqual(h.record()["events"][0]["args"], [1])
        self.assertEqual(replay(Caller, self.state, 0, h.record()).state, {"total": 1})
