"""Standalone synthetic checkpoint writer and adversarial integrity checks."""
from copy import deepcopy
from hashlib import sha256
import json
import unittest

from land.replay_audit import DOMAINS, audit


def marker(value):
    text = json.dumps(value, ensure_ascii=True, separators=(",", ":"), sort_keys=True)
    return sha256(text.encode("ascii")).hexdigest()


def seal(bundle):
    """Recompute links, including for structurally invalid records under test."""
    record = bundle["record"]
    chain = marker([bundle[field] for field in ("profile", "domain", "seed", "start")])
    record["root"] = chain
    state = marker(bundle["start"])
    drawn = 0
    for event in record["events"]:
        event["before"] = chain
        drawn += len(event["draws"])
        state = event["after"]
        chain = marker(event)
    record.update(cursor=drawn, state=state, tip=chain)
    return bundle


def fixture(*, domain="BD/campaign-v1", seed=687, commands=3, requests=None):
    """Use a synthetic transcript unrelated to any actual move or victory."""
    events, pos = [], 0
    for index in range(commands):
        draws = []
        faces_by_event = ([129]*24 + [256], [], [2, 5, 11, 33, 131]) if requests is None else requests
        for faces in faces_by_event[index]:
            while True:
                key = ("land/v1/%d/%d" % (seed, pos)).encode("ascii")
                value = int(sha256(key).hexdigest()[:2], 16)
                accepted = value <= 255 - (256 % faces)
                draws.append(dict(index=pos, raw=value, faces=faces, accepted=accepted))
                pos += 1
                if accepted:
                    break
        events.append(dict(id="fixture-" + str(index), version=index, actor=("AX", "CW")[index%2],
                           action="CHECK", args=[{"name": "합성", "units": [index, True, None]}],
                           draws=draws, after=marker({"counter": index, "cursor": pos})))
    return seal(dict(domain=domain, seed=seed, profile="DEV-LAND",
                     start={"payload": ["sample", 42], "enabled": False}, record={"events": events}))


class ReplayAudit(unittest.TestCase):
    def reject(self, bundle, *, pin=None):
        with self.assertRaises(ValueError):
            audit(bundle, expected=marker(bundle) if pin is None else pin)

    def test_empty_and_all_registered_domains(self):
        self.assertEqual(len(DOMAINS), 31)
        self.assertTrue({"BC/linked-os-v1", "BC/vehicle-return-v1", "BD/campaign-v1",
                         "BE/short-v1"} <= set(DOMAINS))
        for name in DOMAINS:
            b = fixture(domain=name, commands=0)
            self.assertEqual(audit(b, expected=marker(b)), dict(commands=0, draws=0,
                             tip=b["record"]["root"], final=marker(b["start"])))
        for attr, value in (("tip", marker("different")), ("state", marker("other")),
                            ("cursor", False), ("cursor", 1)):
            b = fixture(commands=0)
            b["record"][attr] = value
            self.reject(b)

    def test_rejected_samples_contribute_to_cursor(self):
        for seed in (0, 687, (1 << 63)-1):
            b = fixture(seed=seed)
            previous = deepcopy(b)
            rec = b["record"]
            result = audit(b, expected=marker(b))
            self.assertEqual(previous, b)
            self.assertEqual(result, dict(commands=3, draws=rec["cursor"],
                                           tip=rec["tip"], final=rec["state"]))
            self.assertGreater(result["draws"], 30)
            self.assertEqual(result, audit(dict(reversed(list(b.items()))), expected=marker(b)))

    def test_external_manifest_and_chain_are_separate(self):
        original = fixture()
        pin = marker(original)
        for stale in ("", "xx", pin.upper(), pin + " ", pin.encode(), None, True):
            with self.assertRaises(ValueError):
                audit(original, expected=stale)
        changed = deepcopy(original)
        changed["record"]["events"][1]["args"] = ["new"]
        self.reject(changed)
        self.reject(seal(changed), pin=pin)
        for field, value in (("start", {"other": 3}), ("domain", "BC/linked-os-v1"), ("seed", 0)):
            self.reject(original | {field: value})

    def test_schema_keys_are_closed_at_every_level(self):
        for level in range(4):
            b = fixture()
            rec = b["record"]
            event = rec["events"][0]
            row = (b, rec, event, event["draws"][0])[level]
            for key in list(row):
                old = row.pop(key)
                with self.subTest(level=level, missing=key):
                    self.reject(b)
                row[key] = old
            row["unknown"] = True
            self.reject(b)

    def test_resealed_unknown_profile_and_invalid_source(self):
        for field, value in (("domain", "unregistered"), ("domain", "BE/short-v9"),
                             ("seed", True), ("seed", -1), ("seed", 1 << 63),
                             ("profile", "FULL-STRICT"), ("start", []), ("start", None)):
            self.reject(seal(fixture(commands=0) | {field: value}))

    def test_event_identity_and_payload_after_resealing(self):
        for patch in (dict(version=False), dict(version=1), dict(id=""), dict(id=" base"),
                      dict(id="x"*97), dict(actor="OTHER"), dict(action="bad\n"),
                      dict(args="free"), dict(args=[2.5]), dict(after="f"*63),
                      dict(after="F"*64), dict(after=1)):
            b = fixture()
            b["record"]["events"][0].update(patch)
            with self.subTest(patch=patch):
                self.reject(seal(b))
        for op in ("duplicate", "drop", "reverse"):
            b = fixture()
            events = b["record"]["events"]
            if op == "duplicate":
                events[1]["id"] = events[0]["id"]
            elif op == "drop":
                events.pop(1)
            else:
                events.reverse()
            self.reject(seal(b))

    def test_before_is_previous_event_hash_and_final_is_last_state_hash(self):
        for attr in ("root", "state", "tip", "cursor"):
            b = fixture()
            b["record"][attr] = 0 if attr == "cursor" else marker("wrong")
            self.reject(b)
        b = fixture()
        first, second, last = b["record"]["events"]
        second["before"] = first["after"]
        last["before"] = marker(second)
        b["record"]["tip"] = marker(last)
        self.reject(b)
        b = fixture()
        b["record"]["events"][0]["after"] = marker("changed")
        self.reject(b)

    def test_draw_index_raw_faces_and_acceptance_types(self):
        for key, value in (("index", False), ("index", 1), ("faces", True),
                           ("faces", 1), ("faces", 257), ("raw", -1), ("raw", True),
                           ("accepted", 0), ("accepted", 1)):
            b = fixture()
            b["record"]["events"][0]["draws"][0][key] = value
            with self.subTest(key=key, value=value):
                self.reject(seal(b))
        for field in ("raw", "accepted"):
            b = fixture()
            row = b["record"]["events"][-1]["draws"][-1]
            row[field] = row[field] ^ 1 if field == "raw" else not row[field]
            self.reject(seal(b))
        b = fixture()
        b["record"]["events"][-1]["draws"][0]["index"] = 0
        self.reject(seal(b))

    def test_no_dangling_rejections_or_mid_roll_face_switch(self):
        b = fixture(commands=1)
        draws = b["record"]["events"][0]["draws"]
        pos = next(i for i, row in enumerate(draws) if not row["accepted"])
        draws[pos+1].update(faces=256, accepted=True)
        self.reject(seal(b))
        del draws[pos+1:]
        self.reject(seal(b))
        b = fixture()
        first, second, _ = b["record"]["events"]
        second["draws"] = first["draws"][pos+1:]
        del first["draws"][pos+1:]
        self.reject(seal(b))

    def test_every_supported_die_size_and_resealed_wrong_seed(self):
        requests = (range(2, 257), range(256, 1, -1), [])
        b = fixture(requests=requests)
        result = audit(b, expected=marker(b))
        samples = [s for event in b["record"]["events"] for s in event["draws"]]
        self.assertEqual(result["draws"], len(samples))
        self.assertEqual(sum(s["accepted"] for s in samples), 2 * 255)
        self.assertGreater(result["draws"], 2 * 255)
        b["seed"] += 1
        self.reject(seal(b))

    def test_bad_container_types_have_a_consistent_error(self):
        for value in (None, [], {}, True, "record"):
            if type(value) is not dict:
                self.reject(value)
            b = fixture()
            b["record"] = value
            self.reject(b)
            for field in ("events", "draws"):
                if type(value) is list:
                    continue
                b = fixture()
                row = b["record"] if field == "events" else b["record"]["events"][0]
                row[field] = value
                self.reject(b)

    def test_command_byte_limit_and_canonical_types(self):
        b = fixture(commands=1)
        event = b["record"]["events"][0]
        shell = json.dumps([event["action"], [""]], separators=(",", ":"))
        event["args"] = ["x" * (8192 - len(shell))]
        seal(b)
        self.assertEqual(audit(b, expected=marker(b))["commands"], 1)
        event["args"][0] += "y"
        self.reject(seal(b))
        deep = []
        for _ in range(42):
            deep = [deep]
        for value in (["눈"*1600], [("tuple",)], [{1: "bad"}], deep):
            event["args"] = value
            self.reject(seal(b))
