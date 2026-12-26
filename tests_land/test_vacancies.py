"""CD. Vacant slots are not permissions to recreate eliminated counters."""
import unittest

from land import engine, vacancies as cd
from land.kernel import digest
from tests_land.test_refit import stage
from tests_land.test_encounter import send
from tests_land.test_fallback import reload


def roster(*lost):
    x = stage()
    u = x["units"]
    u["a"]["attached"] = None
    u["b"]["assigned"] = "h"
    u["i"]["attached"] = "h"
    for k,v in u.items():
        v["physical"] = "tag-"+k
        if k in lost:
            v["steps"] = 0
    x["points"]["r"]["to"] = "h" if "h" in lost else "b"
    return dict(units=u,actor="CW",points={"r":x["points"]["r"]},rules=x["rules"],
                at=[2,1],base="h",members=["a","b"],cause=dict.fromkeys(lost,"combat"),
                small=[1,3],node="III.C.1")


def game(v):
    return engine.Engine(cd.name,cd.opening(v,expected=digest(v)),1)


class Vacancies(unittest.TestCase):
    def test_vacancy_and_actual_reassignment(self):
        v = roster("a")
        h = game(v)
        self.assertIn(["REPLACE",["a","i"]],h.candidates("CW"))
        self.assertEqual(h.state["accounts"]["units"]["i"]["assigned"],None)
        self.assertFalse(h.candidates("AX"))
        self.assertNotIn("slots",h.observe("AX"))
        send(h,"CW","REPLACE","a","i")
        s = h.state
        u = s["accounts"]["units"]
        self.assertEqual(s["slots"],dict(a="i",b="b"))
        self.assertEqual(u["i"]["assigned"],"h")
        self.assertEqual(u["i"]["attached"],"h")
        self.assertEqual(u["a"]["steps"],0)
        self.assertEqual(u["a"]["physical"],"tag-a")
        self.assertEqual(s["history"][0]["before"],None)
        self.assertEqual(s["history"][0]["after"],"h")
        self.assertEqual(s,reload(h).state)
        self.assertNotIn(["REPLACE",["a","i"]],h.candidates("CW"))

    def test_mere_detachment_and_absence_do_not_open_slots(self):
        for action in ("present","withdrawn","attached"):
            v = roster()
            if action == "withdrawn":
                v["units"]["a"]["withdrawn"] = True
            if action == "attached":
                u = v["units"]
                u["other"] = u["h"] | dict(physical="other")
                u["a"]["attached"] = "other"
            h = game(v)
            self.assertEqual(h.state["slots"],{"a":"a","b":"b"})
            self.assertNotIn(["REPLACE",["a","i"]],h.candidates("CW"))

    def test_previously_reassigned_unit_vacates_a_slot(self):
        v = roster()
        u = v["units"]
        u["other"] = u["h"] | dict(physical="other")
        u["a"]["assigned"] = "other"
        h = game(v)
        send(h,"CW","REPLACE","a","i")
        self.assertEqual(h.state["accounts"]["units"]["a"]["assigned"],"other")
        self.assertEqual(h.state["slots"]["a"],"i")
        self.assertEqual(h.state,reload(h).state)

    def test_no_replacement_with_other_assignment_or_unknown_attachment(self):
        for state in ("assigned","unattached","unlike","fixed","other"):
            v = roster("a")
            u = v["units"]
            if state == "assigned":
                u["other"] = u["h"] | dict(physical="other")
                u["i"]["assigned"] = "other"
            elif state == "unattached":
                u["i"]["attached"] = None
            elif state == "other":
                u["i"].update(attached=None,at="x")
            elif state == "fixed":
                u["i"]["fixed"] = True
            else:
                u["i"]["kind"] = "gun"
            h = game(v)
            old = h.checkpoint()
            with self.assertRaises(ValueError):
                send(h,"CW","REPLACE","a","i")
            self.assertEqual(old,h.checkpoint())

    def test_one_survivor_restores_only_the_hq_at_the_threshold(self):
        v = roster("h","a")
        v["rules"]["required"] = [1,2]
        h = game(v)
        self.assertEqual(h.state["eligible"],["b"])
        self.assertFalse(any(op == "REPLACE" for op,_ in h.candidates("CW")))
        send(h,"CW","REBUILD","r")
        s = h.state
        self.assertEqual(s["accounts"]["units"]["h"]["steps"],1)
        self.assertEqual(s["accounts"]["units"]["a"]["steps"],0)
        self.assertEqual(s["accounts"]["points"]["r"]["count"],4)
        self.assertEqual(s["accounts"]["units"]["h"]["spent"],"2")
        self.assertIsNone(s["accounts"]["units"]["i"]["attached"])
        self.assertFalse(any(op == "REBUILD" for op,_ in h.candidates("CW")))
        self.assertEqual(s,reload(h).state)

    def test_frozen_denominator_does_not_shrink_with_losses(self):
        h = game(roster("h","a"))
        self.assertEqual(h.state["eligible"],["b"])
        self.assertNotIn(["REBUILD",["r"]],h.candidates("CW"))
        self.assertEqual(h.state["accounts"]["points"]["r"]["count"],7)
        self.assertFalse(h.disposition().strict)

    def test_survivor_attached_to_another_hq_cannot_back_both(self):
        v = roster("h")
        u = v["units"]
        u["other"] = u["h"] | dict(steps=1,physical="other")
        u["a"]["attached"] = "other"
        h = game(v)
        self.assertEqual(h.state["eligible"],["b"])
        self.assertNotIn(["REBUILD",["r"]],h.candidates("CW"))
        self.assertEqual(h.state["accounts"]["units"]["a"]["attached"],"other")

    def test_missing_training_site_and_stock_never_debit(self):
        for changes in (dict(trained=False,progress=0),dict(at="b"),dict(count=2)):
            v = roster("h")
            v["points"]["r"].update(changes)
            h = game(v)
            cp = h.checkpoint()
            with self.assertRaises(ValueError):
                send(h,"CW","REBUILD","r")
            self.assertEqual(cp,h.checkpoint())

    def test_partial_refit_bills_attached_parent_and_preserves_identity(self):
        v = roster()
        v["units"]["b"]["attached"] = "h"
        h = game(v)
        send(h,"CW","REFIT","r",3)
        s = h.state["accounts"]
        self.assertEqual(s["units"]["b"]["steps"],8)
        self.assertEqual([s["units"][k]["spent"] for k in ("b","h")],["2","2"])
        self.assertEqual(s["points"]["r"]["count"],4)
        self.assertEqual(h.state,reload(h).state)

    def test_missing_verb_never_revives_a_small_casualty(self):
        for cap in (1,3,4,9):
            v = roster("a")
            v["units"]["a"]["maximum"] = cap
            v["points"]["r"]["to"] = "a"
            h = game(v)
            self.assertEqual(h.state["retired"]["a"]["verdict"],
                             "UNRESOLVED_ADD_13" if cap <= 3 else "NO_REBUILD")
            self.assertNotIn(["REBUILD",["r"]],h.candidates("CW"))
            self.assertFalse(any(op == "REFIT" for op,_ in h.candidates("CW")))
            send(h,"CW","REPLACE","a","i")
            self.assertEqual(h.state["accounts"]["units"]["a"]["steps"],0)
            self.assertEqual(h.state["accounts"]["points"]["r"]["count"],7)
            self.assertEqual(h.state["slots"]["a"],"i")

    def test_reject_repeated_or_fictitious_assignments_and_physical_ids(self):
        for edge in ("empty","duplicate","missing","masked","physical","active","bypass","calendar","phase"):
            v = roster()
            u = v["units"]
            if edge == "empty":
                v["members"] = []
            if edge == "duplicate":
                v["members"] = ["a","a","b"]
            if edge == "missing":
                v["members"] = ["a","none"]
            if edge == "masked":
                v["members"] = ["a"]
            if edge == "physical":
                u["i"]["physical"] = u["a"]["physical"]
            if edge == "active":
                v["cause"]["b"] = "combat"
            if edge == "bypass":
                u["i"]["cadre"] = ["a"]
            if edge == "calendar":
                v["at"][1] = 4
            if edge == "phase":
                v["node"] = "III.F"
            with self.subTest(edge=edge),self.assertRaises(ValueError):
                game(v)

    def test_breakdown_and_retirement_cannot_convert_to_casualties(self):
        for what in ("breakdown","dissolution","unknown"):
            v = roster("h")
            v["cause"]["h"] = what
            h = game(v)
            self.assertEqual(h.state["phase"],"BLOCKED")
            self.assertEqual(h.state["reason"],"UNRESOLVED_CD_LOSS")
            self.assertFalse(h.candidates("CW"))
            self.assertEqual(h.state,reload(h).state)

    def test_retired_hq_wrong_destination_needs_explicit_retarget(self):
        v = roster("h","a")
        h = game(v)
        self.assertIn(["RETARGET",["r","b"]],h.candidates("CW"))
        send(h,"CW","RETARGET","r","b")
        send(h,"CW","REFIT","r",3)
        send(h,"CW","CLOSE")
        self.assertEqual(h.state["phase"],"DONE")
        self.assertEqual(h.state["accounts"]["units"]["h"]["steps"],0)
        self.assertEqual(h.state["accounts"]["units"]["b"]["steps"],8)
        self.assertFalse(h.candidates("CW"))
        self.assertEqual(h.state,reload(h).state)

    def test_frozen_data_and_synthesized_vacancies_are_checked(self):
        h = game(roster("a"))
        send(h,"CW","REPLACE","a","i")
        for key in ("slot","base","record","command","points"):
            s = h.state
            if key == "slot":
                s["slots"]["b"] = "i"
            elif key == "base":
                s["config"]["base"] = "i"
            elif key == "record":
                s["history"][0]["unit"] = "a"
            elif key == "points":
                s["accounts"]["points"]["r"]["count"] = 0
            else:
                s["orders"].clear()
            with self.subTest(key=key),self.assertRaises(ValueError):
                cd.validate(s)
        with self.assertRaises(ValueError):
            engine.Engine(cd.name,h.state,1)
        with self.assertRaises(ValueError):
            cd.opening(roster("a"),expected=digest(roster("b")))

    def test_holds_cannot_be_bypassed_by_substitution_or_close(self):
        v = roster("a")
        v["points"]["r"]["spent"] = "4"
        h = game(v)
        self.assertEqual(h.candidates("CW"),[["HOLD",[]]])
        send(h,"CW","HOLD")
        self.assertEqual(h.state["phase"],"BLOCKED")
        self.assertEqual(h.state["reason"],"UNRESOLVED_AP_DESTINATION")
        self.assertFalse(h.candidates("CW"))
        self.assertEqual(h.state,reload(h).state)

    def test_unknown_loss_order_does_not_change_the_denominator(self):
        for other in (True,False):
            v = roster("h")
            u = v["units"]
            if other:
                u["other"] = u["h"] | dict(steps=1,physical="other")
                u["a"]["assigned"] = "other"
            else:
                u["a"]["withdrawn"] = True
            h = game(v)
            self.assertEqual(h.state["reason"],"UNRESOLVED_CD_FRAME")
            self.assertFalse(h.candidates("CW"))
            self.assertEqual(h.state,reload(h).state)

    def test_two_slots_require_distinct_substitutes(self):
        v = roster("a","b")
        u = v["units"]
        u["j"] = u["i"] | dict(physical="tag-j")
        h = game(v)
        send(h,"CW","REPLACE","a","i")
        self.assertNotIn(["REPLACE",["b","i"]],h.candidates("CW"))
        send(h,"CW","REPLACE","b","j")
        send(h,"CW","RETARGET","r","j")
        send(h,"CW","CLOSE")
        self.assertEqual(h.state["slots"],{"a":"i","b":"j"})
        self.assertEqual(h.state["history"][1]["time"],[2,1,2,2])
        self.assertEqual(h.state,reload(h).state)

    def test_hq_casualty_severs_all_links_to_it_before_rebuilding(self):
        v = roster("h")
        v["units"]["a"]["attached"] = "h"
        h = game(v)
        self.assertEqual(h.state["slots"],{"a":None,"b":None})
        self.assertEqual(h.state["eligible"],["a","b"])
        self.assertEqual(len(h.state["released"]),4)
        send(h,"CW","REBUILD","r")
        for k in ("a","b","i"):
            sub = h.state["accounts"]["units"][k]
            self.assertIsNone(sub["assigned"])
            self.assertIsNone(sub["attached"])
        self.assertEqual(h.state,reload(h).state)

    def test_training_collapse_and_fractional_overrun_block_changes(self):
        for key in ("h","i"):
            for edit in (dict(training=True),dict(cohesion=-10)):
                v = roster("a")
                v["units"][key].update(edit)
                h = game(v)
                self.assertNotIn(["REPLACE",["a","i"]],h.candidates("CW"))
                old = h.checkpoint()
                with self.assertRaises(ValueError):
                    send(h,"CW","REPLACE","a","i")
                self.assertEqual(old,h.checkpoint())
            v = roster("a")
            v["units"][key]["spent"] = "7/2"
            with self.assertRaisesRegex(ValueError,"FRACTIONAL"):
                game(v)

    def test_org_refit_may_not_silently_cross_collapse(self):
        for key in ("h","b"):
            v = roster()
            v["units"]["b"]["attached"] = "h"
            v["units"][key].update(spent="3",cohesion=-9)
            h = game(v)
            old = h.checkpoint()
            with self.assertRaises(ValueError):
                send(h,"CW","REFIT","r",3)
            self.assertEqual(old,h.checkpoint())
            self.assertIn(["CLOSE",[]],h.candidates("CW"))

    def test_withdrawal_while_reassigned_needs_a_dated_history(self):
        v = roster()
        u = v["units"]
        u["other"] = u["h"] | dict(physical="other")
        u["a"].update(assigned="other",withdrawn=True)
        h = game(v)
        self.assertEqual(h.state["reason"],"UNRESOLVED_CD_FRAME")
        self.assertFalse(h.candidates("CW"))
