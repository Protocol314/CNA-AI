from concurrent.futures import ThreadPoolExecutor
import unittest

from cna_core.engine import Engine
from cna_data.contracts import digest


def request(name="c1", version=0, seat="ALPHA", target="EAST.GATE", **overrides):
    cmd = dict(run_id="slice-01", command_id=name, seat_id=seat,
               decision_id=f"d{version}", version=version, action="TRANSFER", to=target)
    return cmd | overrides


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.engine = Engine("slice-01", seed=17)

    def test_exact_thirds_and_rng_vector(self):
        bits = []
        for i, remaining in enumerate(("2/3", "1/3", "0")):
            rec = self.engine.submit("ALPHA", request(f"c{i}", i))
            self.assertEqual(rec["status"], "ACCEPTED")
            self.assertEqual(rec["event"]["target"], "WEST.GATE")
            self.assertEqual(rec["event"]["draw_index"], i)
            bits.append(rec["event"]["bit"])
            self.assertEqual(self.engine.snapshot()["balances"]["WEST.HUB"], remaining)
            self.assertEqual(rec["after"], digest(self.engine.snapshot()))
        self.assertEqual(bits, [0, 1, 1])
        self.assertEqual(self.engine.snapshot()["balances"]["WEST.GATE"], "1")
        self.reject(request("empty", 3), "INSUFFICIENT")

    def reject(self, cmd, code):
        before = self.engine.snapshot()
        result = self.engine.submit("ALPHA", cmd)
        self.assertEqual(result["status"], code)
        self.assertIsNone(result["event"])
        self.assertEqual(before, self.engine.snapshot())
        self.assertEqual(result["after"], result["before"])

    def test_authority_time_and_aliases(self):
        self.reject(request(run_id="slice-02"), "RUN")
        self.reject(request(seat="BETA"), "OWNER")
        self.reject(request(decision_id="d1"), "DECISION")
        self.reject(request(action="SET_STATE"), "FORBIDDEN")
        self.reject(request(target="WEST.HUB"), "NOT_ADJACENT")
        self.reject(request(target="EAST.DOCK"), "NOT_ADJACENT")
        self.reject(request(target="WEST.VOID"), "UNKNOWN_CELL")
        self.assertEqual(self.engine.submit("ALPHA", request())["event"]["bit"], 0)
        self.reject(request(), "DUPLICATE")
        self.reject(request(version=1, target="WEST.HUB"), "DUPLICATE")
        self.reject(request("c2"), "STALE")
        self.assertEqual(self.engine.submit("ALPHA", request("c2", 1))["event"]["draw_index"], 1)

    def test_invalid_wire_does_not_enter_log(self):
        for bad in (None, {}, request(version=False), request(version=1.0), request(amount=0),
                    request(seed=1), request(name="x" * 34), request(action=";cmd"),
                    request(target=["WEST.HUB"]), request(name="../x")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.engine.submit("ALPHA", bad)
        self.assertEqual(self.engine.checkpoint()["seq"], 0)
        with self.assertRaises(ValueError):
            Engine("slice-01", seed=True)

    def test_caller_cannot_patch_engine(self):
        command = request()
        reply = self.engine.submit("ALPHA", command)
        command["to"] = "EAST.DOCK"
        reply["event"]["bit"] = 7
        self.engine.snapshot()["balances"].clear()
        self.engine.checkpoint()["state"]["seen"].clear()
        self.assertEqual(self.engine.records()[0]["command"]["to"], "EAST.GATE")
        self.assertEqual(self.engine.records()[0]["event"]["bit"], 0)
        self.assertEqual(self.engine.snapshot()["balances"]["WEST.HUB"], "2/3")
        self.reject(request(), "DUPLICATE")

    def test_single_writer_on_same_version(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            codes = list(pool.map(lambda n: self.engine.submit("ALPHA", request(n))["status"],
                                  ("first", "second")))
        self.assertCountEqual(codes, ["ACCEPTED", "STALE"])
        self.assertEqual(self.engine.snapshot()["draws"], 1)

    def test_deterministic_and_different_seeds(self):
        a, b = Engine("slice-01", 17), Engine("slice-01", 99)
        for e in (self.engine, a, b):
            e.submit("ALPHA", request())
        self.assertEqual(a.records(), self.engine.records())
        self.assertNotEqual(a.checkpoint()["tip"], b.checkpoint()["tip"])

    def test_key_types_and_log_bound_are_atomic(self):
        class Key(str):
            pass

        cmd = request()
        cmd[Key("run_id")] = cmd.pop("run_id")
        with self.assertRaises(ValueError):
            self.engine.submit("ALPHA", cmd)
        self.assertEqual(self.engine.checkpoint()["seq"], 0)
        for _ in range(256):
            self.engine.submit("ALPHA", request(action="PATCH"))
        before = self.engine.checkpoint()
        with self.assertRaises(ValueError):
            self.engine.submit("ALPHA", request())
        self.assertEqual(self.engine.checkpoint(), before)

    def test_reverse_transfer_and_conservation(self):
        from fractions import Fraction
        self.assertEqual(self.engine.submit("DELTA", request(seat="DELTA"))["status"], "OWNER")
        for i, (seat, target) in enumerate((
            ("ALPHA", "WEST.GATE"), ("BETA", "EAST.DOCK"),
            ("GAMMA", "EAST.GATE"), ("BETA", "WEST.HUB")
        )):
            rec = self.engine.submit(seat, request(f"x{i}", i, seat, target))
            self.assertEqual(rec["status"], "ACCEPTED")
            values = self.engine.snapshot()["balances"].values()
            self.assertEqual(sum(map(Fraction, values)), 1)
        self.assertEqual(self.engine.snapshot()["balances"]["WEST.HUB"], "1")
