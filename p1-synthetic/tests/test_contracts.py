import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from cna_data.contracts import BUNDLE, digest, load_dataset, parse


class InputTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        for name in ("manifest", "geography", "roster"):
            self.write(name, self.read(name, BUNDLE))

    def read(self, name, root=None):
        return json.loads(((root or self.path) / (name + ".json")).read_bytes())

    def write(self, name, data):
        (self.path / (name + ".json")).write_text(json.dumps(data), encoding="utf-8")

    def test_two_approved_sources(self):
        self.assertEqual(load_dataset(self.path), load_dataset())
        manifest = self.read("manifest")
        self.assertEqual(len(manifest["sources"]), 2)
        self.assertEqual(load_dataset().data_hash, digest(manifest))

    def test_missing_null_duplicate_extra(self):
        original = self.read("manifest")
        for sources in ([], [None], original["sources"][:1], original["sources"][:1] * 2):
            with self.subTest(sources=sources), self.assertRaises(ValueError):
                self.write("manifest", dict(original, sources=sources))
                load_dataset(self.path)
        self.write("manifest", dict(original, path="../unexpected"))
        with self.assertRaises(ValueError):
            load_dataset(self.path)

    def test_profile_and_scope_fail_closed(self):
        original = self.read("manifest")
        for key, value in (("profile", "FULL-STRICT"), ("profile", ""),
                           ("profile", None), ("schema", "v0")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.write("manifest", dict(original, **{key: value}))
                load_dataset(self.path)
        original["sources"][0]["status"] = "PENDING"
        self.write("manifest", original)
        with self.assertRaises(ValueError):
            load_dataset(self.path)

    def test_untrusted_rehash(self):
        geo, manifest = self.read("geography"), self.read("manifest")
        geo["aliases"][0]["alias"] = "EAST.CHANGED"
        self.write("geography", geo)
        with self.assertRaises(ValueError):
            load_dataset(self.path)
        manifest["sources"][0]["sha256"] = digest(geo)
        self.write("manifest", manifest)
        with self.assertRaises(ValueError):
            load_dataset(self.path)

    def test_missing_file(self):
        with TemporaryDirectory() as empty, self.assertRaises(ValueError):
            load_dataset(Path(empty))

    def test_json_rejects_ambiguity(self):
        for raw in (b'{"a":0,"a":1}', b'{"x":NaN}', b'1.5', b'-Infinity', b'1e9',
                    b'1' * 100, b'\xff', b'[' * 1001 + b']' * 1001,
                    b'{"x":"\\ud800"}', b' ' * 1_000_000):
            with self.subTest(size=len(raw)), self.assertRaises(ValueError):
                parse(raw)
