from pathlib import Path as P
import unittest, json, sys
from hashlib import sha256
ROOT = P(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

class Layout(unittest.TestCase):
    def test_layout(self):
        for p in ROOT.iterdir():
            if p.is_dir():
                self.assertFalse(p.name.startswith(("p1-", "p2-")))
        for stage,n in (("p1",14),("p2",29)):
            base=ROOT/"archive"/stage
            self.assertEqual(len(list(base.glob(stage+"-*"))),n)

    def test_legacy_entry(self):
        from harness import land_regression as suites
        for key in suites.suites():
            script,_=suites.entry(key)
            self.assertTrue(script.is_file(),key)
        self.assertEqual(len(suites.suites()),44)

    def test_migration(self):
        from harness import land_check
        history={}
        for p in sorted(land_check.EVIDENCE.glob("*.json")):
            history.update(json.loads(p.read_bytes())["files"])
            if p.stem=="EK":
                break
        for name in ["README.md","land/terrain.py","harness/land_check.py"]:
            damaged=history|{name:"0"*64}
            with self.assertRaises(ValueError):
                land_check.apply_layout(damaged)
        land_check.apply_layout(history)
        self.assertEqual(history["README.md"],land_check.sha(ROOT/"README.md"))
        with self.assertRaises(ValueError):
            land_check.apply_layout(history)

    def test_synthetic_archive(self):
        root = ROOT / "archive/p1/p1-synthetic"
        manifest = (root / "evidence/checksums.sha256").read_bytes()
        self.assertEqual(sha256(manifest).hexdigest(),
                         "27836a3ae1b03df118162d0db41397a3ac8459cf34f041a57d76fb59a11979b2")
        changes = json.loads((root.parent / "synthetic-docs.json").read_bytes())
        self.assertEqual(set(changes), {"schemas/protocol.md", "schemas/ADR-001.md",
                                        "evidence/README.md"})
        for line in manifest.decode().splitlines():
            expected, name = line.split("  ", 1)
            if name in changes:
                self.assertEqual(changes[name]["before"], expected)
                expected = changes[name]["after"]
            self.assertEqual(sha256((root / name).read_bytes()).hexdigest(), expected, name)

    def test_old_rules(self):
        from land import terrain, accounts, encounter, battle_link
        for path in (terrain._BASE,accounts._BASE,encounter._CLOSE):
            self.assertTrue(path.is_relative_to(ROOT/"archive/p2"))
        self.assertTrue(callable(battle_link._legacy))

if __name__=="__main__":
    unittest.main()
