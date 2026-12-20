import unittest
from land import encounter as e
from land.kernel import Session, replay


def tables(hit=1, pin=False):
    cap = 66
    row = dict(lo=None, hi=-1, attack=[cap], defend=[cap],
               capt_a=[], capt_d=[], engage=[], retreat=[[], [], []])
    close = dict(divisor=7, ratio=4, shift=1, columns=[row, row | dict(lo=0, hi=None)],
                 sizes=[], prisoners=[0]*6, loss=[20], gaps=[],
                 correction=dict(column=99, printed=11, corrected=12, id="test"))
    anti = dict(faces=6, divisor=7, zero_raw_max=3, phasing_shift=0, rows=[[11, cap, [hit, hit]]])
    barrage = dict(faces=6, divisor=7, columns=[[1, 100, [[11, cap, "PIN" if pin else "NONE"]]]])
    return dict(anti=anti, barrage=barrage, close=close)


def mixed(*, hit=1, pin=False):
    units = {}
    for side in ("AX", "CW"):
        def unit(tag, role, n, close=0, anti=0, defense=0, gun=0):
            units[side+tag] = dict(side=side, origin="o"+side, role=role, steps=n,
                                   close=close, anti=anti, armor=defense, gun=gun, arrived=False)
        unit("t", "armor", 3, 4, 9, 1)
        unit("i", "line", 2, 2)
        unit("g", "rear", 1, gun=14)
    return e.opening(units, "AX", tables(hit, pin))


def send(game, side, op, *args):
    game.submit("u"+str(game.version), game.version, side, op, list(args))


def fight(start, seed=3):
    game = Session(e, start, seed)
    for _ in range(64):
        if game.state["phase"] in ("DONE", "BLOCKED"):
            return game
        for side in ("AX", "CW"):
            menu = game.candidates(side)
            if not menu:
                continue
            op, args = menu[0]
            if op == "FIRE":
                args = [side+"g", ("CW" if side == "AX" else "AX")+"i"]
            elif op == "ASSIGN":
                k = args[0]
                if k.endswith("t") and ["ASSIGN", [k, 1, 2]] in menu:
                    args = [k, 1, 2]
                elif k.endswith("i"):
                    args = menu[-1][1]
            elif op == "ABSORB":
                args = max(menu, key=lambda p:p[1][0].get("1"+side+"t", 0))[1]
            send(game, side, op, *args)
            break
        else:
            raise AssertionError("empty menu")
    raise AssertionError("progress")


class Encounter(unittest.TestCase):
    def test_mixed(self):
        start = mixed()
        game = fight(start)
        s = game.state
        self.assertEqual(s["phase"], "DONE")
        self.assertEqual(s["points"], {"AX":8, "CW":8})
        self.assertEqual(s["losses"], {"AX":{"AXt":1}, "CW":{"CWt":1}})
        self.assertEqual(s["result"]["loss_a"], 20)
        self.assertEqual(len([d for row in game.record()["events"] for d in row["draws"]
                              if d["accepted"]]), 12)
        self.assertEqual(replay(e, start, 3, game.record()).state, s)

    def test_sealed_fire_and_no_friendly_target(self):
        h = Session(e, mixed())
        with self.assertRaises(ValueError):
            send(h, "AX", "FIRE", "AXg", "AXi")
        send(h, "AX", "FIRE", "AXg", "CWi")
        self.assertNotIn("AXg", str(h.observe("CW")))
        self.assertFalse(h.record()["cursor"])

    def test_no_double_allocation(self):
        h = Session(e, mixed())
        for side in ("AX", "CW"):
            send(h, side, "FIRE", side+"g", "")
        for side in ("AX", "CW"):
            self.assertTrue(h.candidates(side))
            for op, args in h.candidates(side):
                self.assertNotEqual(args[0], side+"g")
                self.assertLessEqual(sum(args[1:]), h.state["units"][args[0]]["steps"])
        send(h, "AX", "ASSIGN", "AXi", 0, 2)
        with self.assertRaises(ValueError):
            send(h, "AX", "ASSIGN", "AXt", 2, 2)

    def test_missing_cell_preserves_draws(self):
        s = mixed()
        s["tables"]["close"]["gaps"] = [[i, "attack", 11, 66] for i in (None, 0)]
        h = fight(s)
        self.assertEqual(h.state["phase"], "BLOCKED")
        self.assertIn("CRT_GAP", h.state["reason"])
        self.assertEqual(replay(e, s, 3, h.record()).record(), h.record())

    def test_no_armor_on_board(self):
        s = mixed()
        for k in ("AXt", "CWt"):
            s["units"][k]["armor"] = 0
            s["units"][k]["role"] = "line"
        h = fight(s)
        self.assertEqual(h.state["phase"], "BLOCKED")
        self.assertIn("REDIRECT", h.state["reason"])

    def test_invalid_rear(self):
        s = mixed()
        s["units"]["CWg"]["anti"] = 1
        with self.assertRaises(ValueError):
            Session(e, s)

    def test_withheld_armor_is_present_but_not_exposed(self):
        h = Session(e, mixed())
        for side in ("AX", "CW"):
            send(h, side, "FIRE", side+"g", "")
        for side in ("AX", "CW"):
            send(h, side, "ASSIGN", side+"i", 0, 2)
            send(h, side, "ASSIGN", side+"t", int(side == "AX"), 0)
        self.assertEqual(h.state["no_exposure"], ["AX"])
        self.assertEqual(h.record()["cursor"], 0)
        self.assertEqual(h.state["damage"], dict(AX=0, CW=0))

    def test_pin_both_and_armor_only(self):
        h = fight(mixed(pin=True))
        self.assertEqual(set(h.state["pinned"]), {"AXi", "CWi"})
        self.assertEqual(h.state["points"], dict(AX=4, CW=4))

    def test_retreat_arrival_only_absorbs(self):
        s = mixed()
        s["units"]["CWx"] = s["units"]["CWt"] | dict(arrived=True)
        h = fight(s)
        self.assertNotIn("CWx", h.state["assignments"])
        self.assertIn("2CWx", h.state["claims"]["CW"])

    def test_oversized_escaped_id_cannot_break_later_menu(self):
        s = mixed()
        s["units"]["한"*72] = s["units"].pop("AXt")
        with self.assertRaisesRegex(ValueError, "AK_UNIT"):
            Session(e, s)
