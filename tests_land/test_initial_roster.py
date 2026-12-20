"""Invented opening references. No original names, positions or counter values."""
from copy import deepcopy
import unittest

from land import initial_roster, muster, schedule
from land.kernel import canonical


def fixture():
    def base(uid, **extra):
        return dict(id=uid, side="CW", at=[1, 1], **extra)

    subjects, faces, oa, events, contexts, mentions = {}, {}, {}, [], {}, {}
    for uid in ("alpha", "beta", "symbol", "a", "b", "c", "d", "e", "h", "later"):
        scope = ("SPECIAL" if uid == "symbol" else
                 "TABLE" if uid in ("alpha", "beta") else "ROW_REFERENCE")
        subjects[uid] = dict(id=uid, side="CW", key=uid, scope=scope, strict="UNRESOLVED",
                             propagate=False, event_ids=[])
    for number, uid in enumerate(("a", "b", "c", "d", "e", "h", "later"), 1):
        start = [2, 1] if uid == "later" else [1, 1]
        fid, oid = "face." + uid, "line." + uid
        faces[fid] = dict(id=fid, position=[1, number, 1], subject=uid, a=uid, b=uid,
                          primary=True, status="AGREE")
        oa[oid] = base(oid, subject=uid, table="alpha" if uid in ("a", "b", "c", "later") else "beta",
                       key=uid, role="PRIMARY", uncertain=False)
        oa[oid]["at"] = start
        entry = base(uid, face=fid, oa=oid, start=None, applied=False, basis="OA_DEPLOYED",
                     review="INDEXED")
        entry["at"] = start
        subjects[uid].update(entry=entry, face_ids=[fid], oa_ids=[oid])

    for rid, locations in (("north", ["A0102"]), ("south", ["C0202", "D0302"]),
                           ("west", ["town"])):
        contexts[rid] = base(rid, kind="INITIAL", location=locations, events=[], mentions=[],
                             scope=[], applied=False, propagate=False, row_exclusions={})

    def mention(mid, rid, uid, role="NAMED", **extras):
        c = contexts[rid]
        c["mentions"].append(mid)
        mentions[mid] = base(mid, kind="INITIAL", row=rid, role=role, ordinal=len(c["mentions"]),
                             subject=uid, key=uid, status="D06" if role == "DUPLICATE" else "LINK",
                             **extras)
        if role == "EXCLUDE":
            c["row_exclusions"][mid] = uid

    mention("group", "north", "alpha")
    mention("except", "north", "b", "EXCLUDE")
    mention("future", "north", "later", "EXCLUDE")
    mention("guest", "north", "d", "ATTACHED")
    mention("copy", "south", "b", "DUPLICATE", same_as="named")
    mention("named", "south", "b")
    mention("hq", "west", "beta", direct="h")
    mention("token", "west", "symbol")

    def event(eid, uid, mid=None, kind="initial", flags=()):
        m = mentions.get(mid, {})
        rid = m.get("row")
        prior = m.get("subject", uid)
        exclusions = []
        if rid:
            contexts[rid]["events"].append(eid)
            exclusions = list(contexts[rid]["row_exclusions"].values())
        events.append(base(eid, subject=uid, prior_subject=prior, rebound=prior != uid,
                           kind=kind, mention=mid, row=rid, flags=list(flags), group=None,
                           row_exclusions=exclusions, row_scopes=[], applied=False,
                           inherit_members=False, strict="UNRESOLVED"))
        subjects[uid]["event_ids"].append(eid)
        if kind == "initial" and "entry" in subjects[uid]:
            subjects[uid]["entry"]["start"] = eid

    event("table", "alpha", "group")
    event("b.start", "b", "named")
    event("c.start", "c", flags=["OA_DEPLOYED"])
    event("d.attach", "d", "guest", "attach", ["NOT_ARRIVAL"])
    event("h.start", "h", "hq", flags=["HQ_ONLY"])
    event("s.start", "symbol", "token", flags=["QUALIFIED"])
    linked = schedule.link(events, subjects, contexts, mentions)
    return muster.scan(subjects, faces, oa, linked), subjects, oa, linked, contexts, mentions


class InitialRoster(unittest.TestCase):
    def test_positive_and_negative_links_are_separate(self):
        data = fixture()
        before = deepcopy(data)
        result = initial_roster.reconcile(*data)
        self.assertEqual(data, before)
        people, rows = result["people"], result["rows"]
        self.assertEqual(set(people), set("abcdeh"))
        self.assertEqual(people["a"]["rows"], ["north"])
        self.assertEqual(people["b"]["rows"], ["south"])
        self.assertEqual(people["b"]["exclusions"], ["north"])
        self.assertEqual(people["b"]["duplicates"], ["south"])
        self.assertEqual(people["b"]["sites"], ["C0202", "D0302"])
        self.assertEqual(people["c"]["groups"], ["table"])
        self.assertEqual(people["c"]["direct"], "c.start")
        self.assertEqual(people["c"]["rows"], ["north"])
        self.assertEqual(people["d"]["attachments"], ["north"])
        self.assertEqual(people["d"]["sites"], [])
        self.assertEqual(people["e"]["sites"], [])
        self.assertIn("NO_DIRECT_OR_GROUP", people["e"]["hold"])
        self.assertEqual(rows["west"]["direct"], ["h"])
        self.assertEqual(rows["west"]["groups"], [])
        self.assertEqual(rows["west"]["special"], ["symbol"])
        self.assertEqual(rows["north"]["people"], ["a", "c"])
        self.assertEqual(rows["north"]["excluded"], ["b", "later"])
        self.assertEqual(result["summary"]["linked"], 4)
        self.assertEqual(result["summary"]["unlinked"], 2)
        self.assertTrue(all(not p["activated"] for p in people.values()))
        self.assertFalse(result["approved"])
        self.assertEqual(result["strict"], "UNRESOLVED")
        data[3].reverse()
        self.assertEqual(canonical(result), canonical(initial_roster.reconcile(*data)))

    def test_location_domain_is_not_an_assignment(self):
        for mode, locations in (("SINGLE", ["A0402"]), ("CHOICE", ["E0502", "B0602"]),
                                ("MIXED", ["port", "B0702"]), ("REGION", ["D", "E"]),
                                ("RADIUS", ["D0802+7"]), ("NAME", ["oasis"])):
            data = fixture()
            data[4]["north"]["location"] = locations
            result = initial_roster.reconcile(*data)
            self.assertEqual(result["rows"]["north"]["mode"], mode)
            locations.clear()
            self.assertTrue(result["people"]["a"]["sites"])
            self.assertFalse(result["people"]["a"]["activated"])

    def test_alias_is_an_index_reference_not_a_second_parent(self):
        view, subjects, oa, events, contexts, mentions = fixture()
        oa["alias"] = dict(oa["line.d"], id="alias", table="alpha", role="ALIAS", alias="d")
        subjects["d"]["oa_ids"].append("alias")
        result = initial_roster.reconcile(view, subjects, oa, events, contexts, mentions)
        person = result["people"]["d"]
        self.assertEqual(person["aliases"], ["alias"])
        self.assertEqual(person["groups"], [])
        self.assertEqual(person["rows"], [])
        oa["alias"]["alias"] = "other"
        with self.assertRaises(ValueError):
            initial_roster.reconcile(view, subjects, oa, events, contexts, mentions)

    def test_opening_scope_and_source_holds(self):
        for patch in (
            lambda v,s,o,e,c,m: s["a"].update(oa_ids=["line.a", "line.b"]),
            lambda v,s,o,e,c,m: s["a"]["event_ids"].append("missing"),
            lambda v,s,o,e,c,m: s["a"]["entry"].update(review="UNRESOLVED"),
            lambda v,s,o,e,c,m: o.update(duplicate=dict(o["line.a"])),
            lambda v,s,o,e,c,m: o["line.a"].update(at=[3, 1]),
            lambda v,s,o,e,c,m: o["line.a"].update(uncertain=True),
            lambda v,s,o,e,c,m: v["e"].update(hold=[]),
            lambda v,s,o,e,c,m: v["a"].update(hold=["UNREVIEWED"]),
            lambda v,s,o,e,c,m: next(r for r in e if r["id"] == "b.start")["flags"].append("unknown"),
            lambda v,s,o,e,c,m: next(r for r in e if r["id"] == "table")["flags"].append("QUALIFIED"),
            lambda v,s,o,e,c,m: m["except"].update(direct="b"),
        ):
            data = fixture()
            patch(*data)
            with self.subTest(line=patch.__code__.co_firstlineno), self.assertRaises(ValueError):
                initial_roster.reconcile(*data)
        with self.assertRaises(ValueError):
            initial_roster.reconcile({}, {}, {}, [], {}, {})

    def test_malformed_reverse_links(self):
        for patch in (
            lambda v,s,o,e,c,m: v["a"].update(groups=[]),
            lambda v,s,o,e,c,m: v["b"].update(excluded=[]),
            lambda v,s,o,e,c,m: v["e"].update(activated=True),
            lambda v,s,o,e,c,m: v["a"].update(at=[True, 1]),
            lambda v,s,o,e,c,m: v.pop("e"),
            lambda v,s,o,e,c,m: s["a"]["entry"].update(applied=True),
            lambda v,s,o,e,c,m: o["line.a"].update(table="beta"),
            lambda v,s,o,e,c,m: e.append(e[0]),
            lambda v,s,o,e,c,m: e[0].update(inherit_members=True),
            lambda v,s,o,e,c,m: c["north"].update(events=[]),
            lambda v,s,o,e,c,m: c["north"].update(location=[]),
            lambda v,s,o,e,c,m: c["north"].update(location=["east", "east"]),
            lambda v,s,o,e,c,m: c["north"].update(location=["A123"]),
            lambda v,s,o,e,c,m: m["except"].update(subject="a"),
            lambda v,s,o,e,c,m: m["copy"].update(same_as="hq"),
            lambda v,s,o,e,c,m: m["copy"].update(status="LINK"),
            lambda v,s,o,e,c,m: m["hq"].update(direct="e"),
            lambda v,s,o,e,c,m: m["guest"].update(role="NAMED"),
            lambda v,s,o,e,c,m: m["group"].update(key="beta"),
        ):
            data = fixture()
            patch(*data)
            with self.subTest(line=patch.__code__.co_firstlineno), self.assertRaises(ValueError):
                initial_roster.reconcile(*data)
