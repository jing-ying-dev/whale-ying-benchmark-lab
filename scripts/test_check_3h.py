"""Offline regression tests for the 768-token report."""

import csv
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_3h as check


class CappedRuns(unittest.TestCase):
    def test_scores_vs_earlier_flags(self):
        report = check.report()
        self.assertEqual(report["correct"], {"R768": 4, "O768": 47})
        self.assertEqual([report[k] for k in ("both", "O_only", "R_only", "neither")], [1, 46, 3, 50])
        self.assertEqual(report["delta_pp"], 43)
        self.assertEqual(report["O768"]["shared_with_3D"], 44)
        self.assertEqual(report["O768"]["gained_vs_3D"], [6, 65, 75])
        self.assertEqual(report["O768"]["lost_vs_3D"], [38, 55, 60])
        hits = check.rescore(check.DEFAULT_DIR)
        self.assertEqual(hits["R768"], {11, 57, 83, 88})
        self.assertEqual(hits["R768"] & hits["O768"], {83})

    def test_cap_and_denominators(self):
        report = check.report()
        self.assertEqual(report["within_5_pct"], {"steps": 97, "first": 37, "questions": 29})
        self.assertEqual(report["equal_question_totals"], 0)
        self.assertEqual(report["equal_first_prefix_possible"], 11)
        self.assertEqual(report["O_vs_R_input_pct"], 1.88)
        for arm, expected in [("R768", [254, 176362, 768, 4733, 20, 1, 2]),
                              ("O768", [254, 179678, 766, 990, 4, 0, 3])]:
            names = ("steps", "prompt", "max_prompt", "rows", "median_rows", "empty", "length_stops")
            self.assertEqual([report[arm][k] for k in names], expected)
        self.assertTrue(check.close(95, 100))
        self.assertFalse(check.close(100, 94))

    def test_executed_hops(self):
        steps, hops = check.read_steps(check.DEFAULT_DIR / "3h/inputs.csv")
        self.assertEqual((hops[33], hops[57]), (2, 3))
        self.assertEqual(steps["R768"][32, 1][:3], (141, 141, 0))
        self.assertEqual(check.report()["by_executed_hops"], {
            "1": {"n": 1, "R": 0, "O": 0}, "2": {"n": 57, "R": 2, "O": 40},
            "3+": {"n": 42, "R": 2, "O": 7}})

    def test_reject_bad_counts(self):
        with (check.DEFAULT_DIR / "3h/inputs.csv").open(encoding="utf-8", newline="") as f:
            header, first, *rows = csv.reader(f)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "inputs.csv"
            for col, value in [("prompt", "769"), ("arm", "X"), ("output", "11"),
                               ("first_prefixes", ""), ("kept", "-1"), ("reason", "exhausted"),
                               ("empty_prompt", "766"), ("finish", "length"), ("hop", "2")]:
                with self.subTest(field=col):
                    bad = first.copy()
                    bad[header.index(col)] = value
                    with path.open("w", encoding="utf-8", newline="") as f:
                        csv.writer(f).writerows([header, bad, *rows])
                    with self.assertRaises(ValueError):
                        check.read_steps(path)

    def test_reject_incomplete_or_duplicate_finals(self):
        source = check.DEFAULT_DIR / "3h/finals.csv"
        lines = source.read_text(encoding="utf-8").splitlines(keepends=True)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "3h").mkdir()
            name = check.ARCHIVES["3B BM25"][0]
            (folder / name).write_bytes((check.DEFAULT_DIR / name).read_bytes())
            for changed in (lines[:-1], lines + [lines[1]], lines[:1] + ["0,,Italy\n"] + lines[2:]):
                (folder / "3h/finals.csv").write_text("".join(changed), encoding="utf-8")
                with self.assertRaises(ValueError):
                    check.rescore(folder)


if __name__ == "__main__":
    unittest.main()
