"""BE. Real engine commands, fabricated limits, map and troop strength."""
from copy import deepcopy
import unittest

from land import campaign, clock_audit, deployment, scenarios, short_game
from land.kernel import Session, SIDES, replay
from tests_land.test_campaign import stage
from tests_land.test_operations import prepare, send, walk, close


def setup(*,start=(9,2),stop=(10,2),through=None,holder="CW",later="NORMAL",roll=False,
          mode="COMBINED",case="trial",**changes):
    window = scenarios.window(case,list(start),[list(stop)],[list(start),list(stop)],holder,
                              list(through or start),mode=mode,later=later,roll=roll)
    c = prepare()
    board = c["setup"]["config"]
    initial = deployment.opening(**(board | {"window":window}))
    h = Session(deployment,initial,c["seed"])
    for side in SIDES:
        send(h,side,"PLACE","start")
    spec = c["spec"]
    spec.update(outcome=None,ratings={str(gt):dict(AX=1,CW=0)
                                     for gt in range(start[0],stop[0]+1)})
    return dict(setup=initial,seed=c["seed"],receipt=h.record(),spec=spec) | changes


class Short(unittest.TestCase):
    def test_partial_campaign_ends_without_rolling_next_initiative(self):
        s = short_game.opening(**setup())
        h = Session(short_game,s,16)
        send(h,"CW","FIRST","AX")
        send(h,"CW","DETERMINE")
        send(h,"AX","START")
        send(h,"AX","MARCH","l",walk("b"))
        close(h,"AX")
        send(h,"CW","START")
        close(h,"CW")
        self.assertEqual(h.state["date"],[9,3])
        self.assertEqual(h.state["positions"]["l"]["at"],"b")
        self.assertEqual(h.state["turn"]["winner"],"CW")
        for first in ("CW","AX","CW"):
            stage(h,first)
        end = h.state
        self.assertEqual(end["date"],[10,2])
        self.assertEqual(end["turn"]["os"],2)
        self.assertEqual(end["status"],"SHORT_COMPLETE")
        self.assertEqual((end["completed"],end["portions"],end["turns"]),(4,8,1))
        self.assertIsNone(end["terminal"])
        self.assertEqual(end["assessment"]["status"],"UNRESOLVED")
        self.assertFalse(any(h.candidates(k) for k in SIDES))
        self.assertEqual(replay(short_game,s,16,h.record()).state,end)
        with self.assertRaises(ValueError):
            Session(short_game,end)

    def test_initial_override_repeated_roll_and_mandated_multi_turn(self):
        for patch,expected in (({},1),(dict(through=(10,1)),0),
                (dict(holder="AX?",later="ROLL"),3),(dict(holder="AX?",later="ROLL",roll=True),4)):
            h = Session(short_game,short_game.opening(**setup(**patch)))
            for _ in range(4):
                stage(h)
            self.assertEqual(sum(e["action"] == "INITIATIVE" for e in h.record()["events"]),expected)

    def test_deny_profile_mix_or_incomplete_handoff(self):
        for mode in ("LAND","LAND_AIR","LAND_LOGISTICS"):
            with self.assertRaises(ValueError):
                short_game.opening(**setup(mode=mode))
        with self.assertRaises(ValueError):
            short_game.opening(**prepare())
        with self.assertRaises(ValueError):
            campaign.opening(**setup())
        for change in (lambda c:c["spec"].update(outcome=prepare()["spec"]["outcome"]),
                       lambda c:c["receipt"]["events"].pop(),lambda c:c["spec"]["ratings"].pop("10")):
            c = deepcopy(setup())
            change(c)
            with self.assertRaises(ValueError):
                short_game.opening(**c)

    def test_audit_uses_the_scenario_policy_including_end_at_limit(self):
        s = short_game.opening(**setup(start=(111,2),stop=(111,3),later="ROLL"))
        h = Session(short_game,s)
        rows = []
        def act(side,op,*args):
            before = h.state
            t = before["turn"]
            send(h,side,op,*args)
            rows.append(dict(before=before["date"],after=h.state["date"],holder=t["winner"],
                             first=t["first"],active=t["active"],actor=side,action=op,args=list(args),
                             status=h.state["status"]))
        for i in range(2):
            if i:
                act("AX","INITIATIVE")
            winner = h.state["turn"]["winner"]
            act(winner,"FIRST","AX")
            act(winner,"DETERMINE")
            for side in SIDES:
                for op in ("START","FINISH_MOVES","END","HANDOFF"):
                    act(side,op)
        c = dict(start=[111,2],stop=[111,3],policy=["CW","ROLL"])
        self.assertEqual(clock_audit.audit(rows,**c)["status"],"SHORT_COMPLETE")
        with self.assertRaises(ValueError):
            clock_audit.audit(rows,**(c | {"policy":["CW","NORMAL"]}))
        with self.assertRaises(ValueError):
            clock_audit.audit(rows,**(c | {"policy":["CW"]}))

class Bounds(unittest.TestCase):
    def test_audit_rejects_early_claim_and_disguised_campaign(self):
        from tests_land.test_clock_audit import advanced, stage as rows
        probe = advanced()[:5]
        probe[-1]["status"] = "TERMINAL"
        for records,stop,policy in ((probe,[1,2],["AX","NORMAL"]),
                (rows(9,3,final="TERMINAL"),[10,1],["AX","NORMAL"]),
                (rows(1,1),[111,3],["AX"]+["NORMAL"]*332)):
            with self.subTest(stop=stop), self.assertRaises(ValueError):
                clock_audit.audit(records,start=records[0]["before"],stop=stop,policy=policy)

    def test_no_forged_holder_or_end_roles(self):
        h = Session(short_game,short_game.opening(**setup()))
        stage(h)
        changed = h.state
        changed["turn"]["winner"] = "AX"
        with self.assertRaises(ValueError):
            short_game.validate(changed)
        for _ in range(3):
            stage(h)
        for field,value in (("winner","CW" if h.state["turn"]["winner"] == "AX" else "AX"),
                            ("gt",9),("first","CW"),("active","AX")):
            s = h.state
            s["turn"][field] = value
            with self.subTest(field=field),self.assertRaises(ValueError):
                short_game.validate(s)
        self.assertEqual(h.state["via"][-1],"SHORT_LIMIT")

    def result(self,case,facts):
        from tests_land.test_short_victory import config
        c = setup(case=case,start=(1,1),stop=(1,1),
                  assessment=dict(config=config(case),facts=facts))
        h = Session(short_game,short_game.opening(**c))
        self.assertIsNone(h.state["assessment"])
        send(h,"CW","FIRST","AX")
        send(h,"CW","DETERMINE")
        send(h,"AX","START")
        send(h,"AX","MARCH","l",walk("b"))
        close(h,"AX")
        send(h,"CW","START")
        close(h,"CW")
        self.assertIsNone(h.state["terminal_event"])
        self.assertIsNone(h.state["terminal"])
        self.assertEqual(h.state["status"],"SHORT_COMPLETE")
        return h.state["assessment"]

    def test_only_end_position_scores_and_never_qualifies(self):
        result = self.result("62.2",dict(l={},r={}))
        self.assertEqual(result["status"],"DEV")
        self.assertEqual(result["result"]["points"],dict(AX=14,CW=35))
        self.assertFalse(result["result"]["strict"])

    def test_supply_evidence_is_local_to_destination(self):
        facts = dict(l=dict(supply={"a":["point","line"]}),r=dict(supply={"f":[]}))
        self.assertEqual(self.result("60.23",facts)["reason"],"UNRESOLVED_BE_ROUTE")
        facts["l"]["supply"]["b"] = ["line","point"]
        self.assertEqual(self.result("60.23",facts)["result"]["winner"],"AX")
        facts["l"]["supply"] = ["point","line"]
        with self.assertRaises(ValueError):
            self.result("60.23",facts)

    def test_cannot_score_a_target_outside_the_opening_map(self):
        from tests_land.test_short_victory import config
        cfg = config("63.92")
        cfg["sites"].append("absent")
        cfg["areas"] = {"phantom":["absent"]}
        cfg["points"] = {"phantom":5}
        with self.assertRaises(ValueError):
            short_game.opening(**setup(case="63.92",assessment=dict(config=cfg,facts=dict(l={},r={}))))

    def test_reject_forged_score_config_before_first_order(self):
        for proof in (dict(config={},facts=dict(l={},r={})),
                      dict(config={},facts=dict(l={"toe":100},r={}))):
            with self.assertRaises(ValueError):
                short_game.opening(**setup(case="62.2",assessment=proof))
