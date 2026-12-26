"""Data and validation checks for the post-release 3G comparison."""

import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_3g as check


class RetrievalComparison(unittest.TestCase):
    folder = check.DEFAULT_DIR / "3g"

    def test_paired_finals(self):
        rows = check.read_finals(self.folder / "finals.csv")
        source = check.DEFAULT_DIR / check.ARCHIVES["3B BM25"][0]
        gold = {r["qid"]: r["gold"] for r in json.loads(source.read_text(encoding="utf-8-sig"))}
        hits = check.score(rows, gold)
        self.assertEqual([len(hits[a]) for a in check.ARMS], [49, 49, 47, 51])
        self.assertEqual(hits["N"], hits["O"])
        changed = {i for i, row in rows.items() if row["N"] != row["O"]}
        self.assertEqual(changed, {25, 41, 48, 95})
        self.assertTrue(all(rows[i]["O"] == "UNKNOWN" for i in changed))
        raw, current = hits["H-R"], hits["H-O"]
        self.assertEqual(current - raw, {13, 56, 65, 87, 97})
        self.assertEqual(raw - current, {48})
        self.assertEqual(check.interval(raw, current), (0, 9))
        prior = check.read_outcomes(check.DEFAULT_DIR)["3D_H-O"]
        self.assertEqual((len(raw & prior), len(current & prior)), (41, 45))

    def test_recorded_sizes(self):
        sizes = check.input_totals(self.folder / "inputs.csv")
        self.assertEqual(sum(s["steps"] for s in sizes.values()), 939)
        for arm, evidence, user in (("H-R", 230719, 317339), ("H-O", 1153320, 1239908)):
            self.assertEqual(dict(sizes[arm]), dict(steps=254, records=2540,
                                                    evidence_chars=evidence, user_chars=user))

    def test_invalid_rows(self):
        for name, read in (("inputs.csv", check.input_totals), ("finals.csv", check.read_finals)):
            with (self.folder / name).open(encoding="utf-8", newline="") as stream:
                rows = list(csv.reader(stream))
            bad_rows = [rows[1], ["100", *rows[-1][1:]], rows[-1][:-1], [*rows[-1], "extra"],
                        [*rows[-1][:-1], ""], [*rows[-1][:-1], "two\nlines"]]
            if name == "inputs.csv":
                bad_rows.extend([["99", "bad", "1", "10", "50", "75"],
                                 ["99", "H-O", "1", "9", "50", "75"]])
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / name
                for bad in [None, *bad_rows]:
                    with self.subTest(name=name, bad=bad):
                        with path.open("w", encoding="utf-8", newline="") as stream:
                            writer = csv.writer(stream)
                            writer.writerows(rows[:-1])
                            if bad is not None:
                                writer.writerow(bad)
                        with self.assertRaises(ValueError):
                            read(path)


if __name__ == "__main__":
    unittest.main()
