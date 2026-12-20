"""Invented schedule identifiers and timing only."""
from copy import deepcopy
import unittest

from land.schedule import link


def fixture():
    subjects = {"s":dict(id="s", side="AX", strict="UNRESOLVED", propagate=False,
                         event_ids=["join", "leave", "back"])}
    contexts, mentions, events = {}, {}, []
    for k, kind, label, day, previous in [("join","arrive","ARRIVE",4,[]),
                                         ("leave","withdraw","WD",8,["join"]),
                                         ("back","return","RTN",9,["leave"])]:
        h, m = "row-" + k, "m-" + k
        common = dict(side="AX", at=[day, 2])
        contexts[h] = dict(common, id=h, kind=label, mentions=[m], events=[k], scope=[],
                           row_exclusions={}, applied=False, propagate=False)
        mentions[m] = dict(common, id=m, row=h, subject="s", kind=label, role="NAMED",
                           ordinal=1, status="LINK")
        e = dict(common, id=k, subject="s", kind=kind, row=h, mention=m, strict="UNRESOLVED",
                 group=None, applied=False, inherit_members=False, prior_subject="s", rebound=False)
        if previous:
            e.update(predecessors=previous, review="DIRECT", scope=[], exclusions=[],
                     requires_actual_withdrawal=(kind=="return"))
        else:
            e.update(flags=["QUALIFIED"], row_scopes=[], row_exclusions=[])
        events.append(e)
    return events, subjects, contexts, mentions


class ScheduleTest(unittest.TestCase):
    def test_sorted_held_and_copied(self):
        data = fixture()
        data[0].reverse()
        before = deepcopy(data)
        result = link(*data)
        self.assertEqual([e["id"] for e in result], ["join", "leave", "back"])
        self.assertEqual(result[0]["flags"], ["QUALIFIED"])
        self.assertEqual(result[1]["flags"], [])
        self.assertTrue(result[2]["requires_actual_withdrawal"])
        result[0]["at"].append(1)
        result[2]["predecessors"].clear()
        self.assertEqual(data, before)

    def test_nonarrival_roles(self):
        for kind, role, label, flag in [("attach","ATTACHED","ARRIVE","NOT_ARRIVAL"),
                                        ("replace","OLD","REPLACE","REPLACEMENT_ONLY")]:
            e, s, c, m = fixture()
            e[0].update(kind=kind, flags=[flag])
            m["m-join"].update(kind=label, role=role)
            c["row-join"]["kind"] = label
            self.assertEqual(link(e,s,c,m)[0]["kind"], kind)
            e[0]["flags"] = []
            with self.assertRaises(ValueError):
                link(e,s,c,m)

    def test_origin_exception_and_rebound(self):
        e, s, c, m = fixture()
        e[0].update(row=None, mention=None, flags=["OA_ONLY"])
        c.pop("row-join")
        m.pop("m-join")
        self.assertIsNone(link(e,s,c,m)[0]["row"])
        e[0]["flags"] = []
        with self.assertRaises(ValueError):
            link(e,s,c,m)
        e, s, c, m = fixture()
        s["other"] = dict(s["s"], id="other", event_ids=[])
        m["m-join"]["subject"] = "other"
        e[0].update(prior_subject="other", rebound=True, flags=["HQ_ONLY"])
        self.assertTrue(link(e,s,c,m)[0]["rebound"])
        e[0]["rebound"] = False
        with self.assertRaises(ValueError):
            link(e,s,c,m)

    def test_cross_references_and_approval(self):
        for index, key, patch in [(0,0,dict(side="CW")), (0,0,dict(at=[4,True])),
                                  (0,1,dict(at=[0,2])), (0,0,dict(id="back")),
                                  (0,2,dict(predecessors=["join"])),
                                  (0,1,dict(predecessors=["back"])),
                                  (0,0,dict(strict="READY")), (0,0,dict(applied=True)),
                                  (0,0,dict(inherit_members=True)), (0,0,dict(row=None)),
                                  (0,0,dict(row_exclusions=["s"])),
                                  (0,0,dict(row_scopes=["unknown"])),
                                  (1,"s",dict(event_ids=["join","leave"])),
                                  (2,"row-back",dict(mentions=[])),
                                  (2,"row-join",dict(events=["join","join"])),
                                  (3,"m-back",dict(row="row-join")),
                                  (3,"m-leave",dict(ordinal=2))]:
            data = fixture()
            data[index][key].update(patch)
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                link(*data)

    def test_groups_are_context_only(self):
        data = fixture()
        row = data[0][2]
        row["group"] = dict(id="back", at=row["at"], subject="s", applied=False,
                            inherit_members=False, predecessors=["leave"], support=["join"],
                            blocked_by=[], context_only=[], review="DIRECT")
        self.assertEqual(link(*data)[2]["group"], row["group"])
        row["group"]["support"] = ["missing"]
        with self.assertRaises(ValueError):
            link(*data)

    def test_excluded_mention_must_not_gain_an_event(self):
        e, s, c, m = fixture()
        s["out"] = dict(s["s"], id="out", event_ids=[])
        m["excluded"] = dict(m["m-join"], id="excluded", subject="out", role="EXCLUDE",
                             ordinal=2)
        c["row-join"]["mentions"].append("excluded")
        c["row-join"]["row_exclusions"] = {"excluded":"out"}
        e[0]["row_exclusions"] = ["out"]
        self.assertEqual(len(link(e,s,c,m)), len(e))
        m["excluded"]["subject"] = "s"
        with self.assertRaises(ValueError):
            link(e,s,c,m)

    def test_unreferenced_and_incomplete_inputs_fail_closed(self):
        e, s, c, m = fixture()
        del c["row-back"]["kind"], m["m-back"]["kind"]
        with self.assertRaises(ValueError):
            link(e,s,c,m)
        e, s, c, m = fixture()
        del m["m-back"]["status"]
        with self.assertRaises(ValueError):
            link(e,s,c,m)
        e, s, c, m = fixture()
        e.pop()
        s["s"]["event_ids"].pop()
        c["row-back"]["events"].clear()
        with self.assertRaises(ValueError):
            link(e,s,c,m)
