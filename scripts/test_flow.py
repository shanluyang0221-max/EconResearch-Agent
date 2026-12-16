import shutil
import tempfile
import unittest
from pathlib import Path

from demo import demo
from era import dump, read, save
from estimate import prepare
from flow import advance
from sources import verify


class Flow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.base = Path(cls.tmp.name) / "base"
        cls.r = demo(cls.base, "python")
        cls.s = read(cls.base / "flow.json")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.d = self.base.parent / self._testMethodName
        self.d.mkdir()
        shutil.copy(self.base / "flow.json", self.d / "flow.json")

    def test_resume(self):
        self.assertEqual(advance(self.d, "status")["next"], "done")
        self.assertEqual(advance(self.d, "status")["changed"], [])

    def test_block(self):
        advance(self.d, "rewind", dict(stage="direction", reason="换方向"))
        with self.assertRaises(ValueError):
            advance(self.d, "attach", {})
        with self.assertRaises(ValueError):
            advance(self.d, "direction", dict(confirmed=False, reply="不同意"))
        self.assertEqual(advance(self.d, "status")["next"], "direction")

    def test_approval(self):
        advance(self.d, "rewind", dict(stage="approve", reason="重审"))
        x = read(self.d / "flow.json")
        x["start"]["demo"] = False
        save(self.d / "flow.json", dump(x))
        with self.assertRaises(ValueError):
            advance(self.d, "approve", dict(actor="demo", confirmed=True, reply="同意"))

    def test_evidence(self):
        p = dict(self.s["review"]["papers"][0])
        p["anchor"] = "找不到的结论"
        with self.assertRaises(ValueError):
            verify(p)

    def test_file(self):
        x = read(self.d / "flow.json")
        x["attach"]["_files"][str(self.d / "gone")] = "00"
        save(self.d / "flow.json", dump(x))
        self.assertIn("attach", advance(self.d, "status")["changed"])

    def test_did(self):
        self.assertAlmostEqual(self.r["result"]["beta"], -0.20882623333)
        self.assertEqual(self.r["result"]["used"], 360)

    def test_na_key(self):
        from era import audit

        f = self.d / "region.csv"
        f.write_text("code,year,y\nNA,2020,2\nNULL,2021,\n", encoding="utf8")
        audit_result = audit(f, ["code", "year"], "year", ["y"])
        self.assertEqual(audit_result["incomplete"], 0)
        self.assertEqual(audit_result["missing"]["y"], 1)

    def test_wrong_direction(self):
        self.assertLess(self.r["result"]["lower"], 0.12)
        self.assertGreater(self.r["result"]["upper"], 0.12)

    def test_strict(self):
        p = self.base / "panel.csv"
        lines = p.read_text().splitlines()
        for rows in (lines + [lines[1]], lines[:-1]):
            f = self.d / "bad.csv"
            f.write_text("\n".join(rows))
            with self.assertRaises(ValueError):
                prepare(f, self.s["model"])

    def test_ols(self):
        m = dict(self.s["model"], method="ols")
        r, _ = prepare(self.base / "panel.csv", m)
        self.assertEqual(r["clusters"], 60)


if __name__ == "__main__":
    unittest.main()
