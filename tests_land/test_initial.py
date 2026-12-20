"""Fictional Group Five cases. Nothing here grants a strict opening."""
from copy import deepcopy
import unittest

from land import initial, deployment
from land.kernel import digest, Session, replay
from tests_land.test_deployment import sample, submit


def config(**changes):
    c = sample()
    c.pop("window")
    return dict(c, initiative="AX", provenance=digest(["sample"])) | changes


def payload():
    stock = dict(land=[["A0302", 1, 4, 0]], reserve=[[2,3,4]],
                 supply=[[2,None,0,1]], air=[[7,2]], pilots=[5,2,6], sgsu=1)
    data = dict(AX=stock, CW=deepcopy(stock), MT=dict(air=[[3,2,1]], pilots=[3,2], aa=3, capacity=3),
                airfields=["A0302",None], strips=["C0801"], basins=["E1414"], water=[None])
    data["CW"]["land"] = [[None,None,None,None]]
    rows = {"l":dict(side="AX",sites=["A0302"],mode="SINGLE"),
            "r":dict(side="CW",sites=["D","E"],mode="REGION")}
    ctx = dict(fleet=[2,4,5], fleet_move=[2,2], lanes=[1,4], aa=[1,4,2], port=3, radius=[2,1],
               dummies=[2,2], malta=6, cw=7, initiative="AX", first=[1,1], last=[111,3],
               fuel=True, maintenance=False)
    return dict(rows=rows, order=["l","r"], reading=data, context=ctx,
                surface={"A0302":"HOLD"}, evidence=digest("source"))


class CampaignSetup(unittest.TestCase):
    def test_unknown_quantities_and_location_constraints_are_not_zero(self):
        data = payload()
        review = initial.inventory(**data)
        self.assertIsNone(review["first_line"]["r"]["counts"])
        self.assertEqual(review["first_line"]["r"]["sites"], ["D","E"])
        self.assertEqual(review["first_line"]["l"]["counts"], [1,4,0])
        self.assertEqual(review["first_line"]["l"]["blocked"], ["HOLD"])
        self.assertEqual(review["assets"]["AX"]["supply"][0], [2,None,0,1])
        self.assertIsNone(review["canonical"])
        self.assertEqual(review["phase"], "INITIAL_REVIEW")
        data["reading"]["MT"]["air"].clear()
        self.assertTrue(review["assets"]["MT"]["air"])
        with self.assertRaises(ValueError):
            Session(initial, review)

    def test_deny_time_scope_and_unsupported_settings(self):
        for patch in (dict(first=[4,2]), dict(last=[60,2]), dict(initiative=""),
                      dict(maintenance=True), dict(fuel=1), dict(lanes=[1,1]),
                      dict(port=True), dict(fleet_move=[1,4]), dict(malta=13),
                      dict(abstract=True)):
            v = payload()
            v["context"].update(patch)
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                initial.inventory(**v)

    def test_malformed_source_material(self):
        for mutate in (
            lambda v:v.update(order=["l","l"]), lambda v:v.update(order=["l"]),
            lambda v:v.update(surface={}), lambda v:v.update(evidence="missing"),
            lambda v:v["reading"]["CW"].update(land=[["B0102",1,3,2]]),
            lambda v:v["reading"]["AX"].update(land=[["A0302",None,0,1]]),
            lambda v:v["reading"]["AX"].update(air=[[5,6]]),
            lambda v:v["reading"]["CW"].update(reserve=[[0,True,0]]),
            lambda v:v["reading"].update(strips=["E0110","E0110"]),
            lambda v:v["reading"].update(basins=["A0099"]),
            lambda v:v["reading"]["MT"].update(air=[[2,2,6]]),
            lambda v:v["reading"]["AX"].update(supply=[[2,3,-1,None]])):
            v = payload()
            mutate(v)
            with self.subTest(mutate=mutate), self.assertRaises(ValueError):
                initial.inventory(**v)

    def test_bad_label_or_off_board_choice_rejected_before_join(self):
        for mode, sites in (("SINGL",["D","E"]), ("CHOICE",["E0000","C9999"]),
                            ("RADIUS",["B6135+2"]), ("REGION",["D","D"]),
                            ("REGION",["A0302"]), ("MIXED",["A0302","D9999+1"])):
            v = payload()
            v["rows"]["r"].update(mode=mode, sites=sites)
            with self.subTest(sites=sites), self.assertRaises(ValueError):
                initial.inventory(**v)

    def test_unmarked_quantities_at_a_land_hex_are_flagged(self):
        v = payload()
        v["surface"]["A0302"] = "LAND"
        v["reading"]["AX"]["land"][0][1:] = [None]*3
        row = initial.inventory(**v)["first_line"]["l"]
        self.assertIn("UNMARKED", row["blocked"])

    def test_choice_order_does_not_change_land_receipt(self):
        start = initial.opening(**config())
        original = deepcopy(start)
        candidates = []
        for order in (("AX","CW"),("CW","AX")):
            h = Session(initial, start)
            submit(h, order[0], "two")
            self.assertNotIn("z", h.observe("AX")["roster"])
            self.assertEqual(h.state["placed"], {})
            submit(h, order[1], "two")
            self.assertEqual(h.state["phase"], "READY")
            result = initial.handoff(start, 0, h.record())
            self.assertEqual(result["clock"], [1,1])
            self.assertEqual(result["profile"], "DEV-CAMPAIGN")
            self.assertEqual(result["initiative"], "AX")
            self.assertEqual(replay(initial, start, 0, h.record()).state, h.state)
            candidates.append(result["units"])
        self.assertEqual(start, original)
        self.assertEqual(*candidates)

    def test_unfinished_and_occupied_disallow_activation(self):
        s = initial.opening(**config())
        h = Session(initial, s)
        for side in ("AX","CW"):
            submit(h, side, "one")
            with self.assertRaises(ValueError):
                initial.handoff(s, 0, h.record())
        self.assertEqual(h.state["phase"], "BLOCKED")

    def test_cross_profile_replay_or_altered_start_rejected(self):
        for setting in (dict(provenance="abc"),dict(approved=False),dict(initiative="SYS")):
            with self.assertRaises(ValueError):
                initial.opening(**config(**setting))
        short = deployment.opening(**sample())
        with self.assertRaises(ValueError):
            Session(initial, short)
        v = initial.opening(**config())
        with self.assertRaises(ValueError):
            Session(deployment, v)
        v["config"]["window"]["start"] = [2,1]
        v["seal"] = digest(v["config"])
        with self.assertRaises(ValueError):
            Session(initial, v)
