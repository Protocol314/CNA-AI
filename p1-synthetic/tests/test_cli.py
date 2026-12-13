import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from cna_core.cli import main


class CliTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)

    def invoke(self, *args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            exit_code = main(args, base=self.base)
        return exit_code, json.loads(output.getvalue())

    def test_cli_lifecycle(self):
        code, created = self.invoke("demo", "trial")
        self.assertEqual(code, 0)
        args = ("verify", "trial", "--anchor", created["anchor"])
        code, result = self.invoke(*args)
        self.assertEqual(code, 0)
        self.assertEqual(result["engine_resume_hash"], result["full_hash"])
        self.assertEqual(self.invoke("demo", "trial")[0], 2)
        path = self.base / "trial" / "events.jsonl"
        lines = path.read_bytes().splitlines(keepends=True)
        path.write_bytes(b"".join(lines[:4] + lines[5:]))
        code, failure = self.invoke(*args)
        self.assertEqual((code, failure["seq"]), (5, 5))

    def test_cli_rejects_unsafe_path(self):
        code, error = self.invoke("demo", "../bad")
        self.assertEqual(code, 2)
        self.assertNotIn("../bad", str(error))
        self.assertFalse(list(self.base.iterdir()))
