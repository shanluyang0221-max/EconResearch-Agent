import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import era


class Check(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        self.p = self.d / "sample.csv"
        self.p.write_text(
            "id,year,value\n001,2020,1\n001,2020,\n,xx,2\n", encoding="utf8"
        )

    def cli(self, *args):
        return subprocess.check_output(
            [sys.executable, era.__file__, "--root", self.d, *args], encoding="utf8"
        )

    def test_keys(self):
        x = era.audit(self.p, ["id", "year"], "year", ["value"], self.p)
        self.assertEqual(
            (
                x["duplicates"],
                x["incomplete"],
                x["invalid_year"],
                x["missing"]["value"],
                x["unique_key_overlap"]["both"],
            ),
            (1, 1, 1, 1, 1),
        )

    def test_resume(self):
        self.cli(
            "A", "note", "demo", "假设", "题目", "样例", "核对", "--source", self.p
        )
        self.assertIn("核对", self.cli("A", "resume"))
        self.assertIn("题目", self.cli("all", "reuse", "样例"))
        self.p.write_text("new", encoding="utf8")
        self.assertIn("失效", self.cli("A", "resume"))
        self.p.unlink()
        self.assertIn("失效", self.cli("A", "resume"))

    def test_index(self):
        self.cli("B", "index", self.p)
        self.assertEqual(len(era.search(self.d / "B/index", ["value"])), 1)
        self.assertFalse(era.search(self.d / "B/index", ["no-match"]))

    def test_result(self):
        self.p.write_text(
            "spec,outcome,term,lower_pp,beta_pp,upper_pp,p\na,b,c,-1,0,1,1\n",
            encoding="utf8",
        )
        self.assertTrue(era.result(self.p, "a", "b", "c")["interval_contains_zero"])
        with self.assertRaises(ValueError):
            era.result(self.p, "a", "b", "d")
        with self.p.open("a") as f:
            f.write("a,b,c,-1,0,1,1\n")
        with self.assertRaises(ValueError):
            era.result(self.p, "a", "b", "c")

    def test_market(self):
        q = json.loads(self.cli("C", "market", "预算", "公开来源"))
        self.assertFalse(
            json.loads((Path(q["draft"]) / "config.fragment.json").read_text("utf8"))[
                0
            ]["enabled"]
        )
        self.p.write_text(
            '{"商品信息":{"商品标题":"预算","当前售价":"20","卖家":"private"}}\n{"title":"无关"}',
            encoding="utf8",
        )
        x = era.shortlist(self.p, ["预算"])
        self.assertEqual(len(x), 1)
        self.assertEqual(x[0]["price"], "20")
        self.assertNotIn("private", str(x))

    def test_empty(self):
        self.p.write_text("", encoding="utf8")
        with self.assertRaises(ValueError):
            era.audit(self.p, ["id"], "year", [])


if __name__ == "__main__":
    unittest.main()
