"""Run from the project root with python -B -m unittest discover -s tests -v."""
import contextlib
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from check import check
from planner.barter import chance

RULE = json.loads((ROOT / "knowledge/piglin.json").read_text(encoding="utf-8"))


class Planner(unittest.TestCase):
    def test_simple(self):
        self.assertAlmostEqual(chance(10, 2, RULE), 0.38390627188723125)
        self.assertAlmostEqual(chance(28, 2, RULE), 0.7423613555654838)

    def test_boundaries(self):
        self.assertEqual(chance(0, 0, RULE), 1)
        self.assertEqual(chance(0, 1, RULE), 0)
        self.assertEqual(chance(1, 9, RULE), 0)
        with self.assertRaises(ValueError):
            chance(-1, 2, RULE)

    def test_multi_hit(self):
        self.assertAlmostEqual(chance(1, 7, RULE), (20/423)*2/5)
        self.assertAlmostEqual(chance(2, 16, RULE), (20/423/5)**2)
        self.assertAlmostEqual(chance(2, 9, RULE), (20/423)**2 * 24/25)


class Installation(unittest.TestCase):
    """Use tiny synthetic archives. No launcher profile or player data is touched."""
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "本地 project"
        self.mock = Path(folder.name) / "mock"
        for folder in ("config", "knowledge"):
            shutil.copytree(ROOT / folder, self.root / folder)
        self.options = self.root / "game/1.16.1/options.txt"
        self.options.parent.mkdir(parents=True)
        self.jar = self.mock / "versions/1.16.1/1.16.1.jar"
        self.jar.parent.mkdir(parents=True)

    def fake_jar(self, weight=20):
        entry = {"name": RULE["item"], "weight": weight,
                 "functions": [{"function": "minecraft:set_count",
                                "count": {"min": 4, "max": 8, "type": "minecraft:uniform"}}]}
        table = {"pools": [{"rolls": 1, "entries": [entry, {"name": "dummy", "weight": 403}]}]}
        with ZipFile(self.jar, "w") as z:
            z.writestr("version.json", json.dumps({"id": "1.16.1", "world_version": 2567}))
            z.writestr(RULE["asset"], json.dumps(table))

    def run_check(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return check(self.root, self.mock)

    def test_no_jar(self):
        self.assertEqual(self.run_check(), 1)

    def test_no_options(self):
        self.fake_jar()
        self.assertEqual(self.run_check(), 1)

    def test_wrong_options(self):
        self.fake_jar()
        self.options.write_text("version:9999\n", encoding="utf-8")
        self.assertEqual(self.run_check(), 1)

    def test_good_installation(self):
        self.fake_jar()
        self.options.write_text("version:2567\n", encoding="utf-8")
        self.assertEqual(self.run_check(), 0)

    def test_unexpected_rule(self):
        self.fake_jar(weight=19)
        with self.assertRaises(ValueError):
            self.run_check()


if __name__ == "__main__":
    unittest.main()
