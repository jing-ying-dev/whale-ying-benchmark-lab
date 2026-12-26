import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compare_runs import ARCHIVES, DEFAULT_DIR, read_outcomes


class PairedOutcomes(unittest.TestCase):
    def test_saved_pairs(self):
        scores = read_outcomes(DEFAULT_DIR)
        for control, treatment, gains, losses in (
            ("archive_r1", "3D_H-O", 1, 1), ("3D_H-N", "3D_H-O", 43, 8),
            ("3D_H-R", "3D_H-O", 46, 3), ("3C_3B_N", "3C_3B_O", 37, 4),
            ("3C_mini_N", "3C_mini_O", 17, 11),
        ):
            a, b = scores[control], scores[treatment]
            self.assertEqual((len(b - a), len(a - b)), (gains, losses))

    def test_rejects_damage_and_drift(self):
        name = "paired-outcomes.csv"
        rows = (DEFAULT_DIR / name).read_text(encoding="utf-8").splitlines()
        first = rows[1].split(",")
        flipped = ",".join([first[0], str(1 - int(first[1])), *first[2:]])
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            shutil.copy(DEFAULT_DIR / ARCHIVES["3B BM25"][0], directory)
            for case in (rows[:-1], rows + rows[1:2], [rows[0], flipped, *rows[2:]],
                         [rows[0], rows[1][:-1] + "2", *rows[2:]]):
                (directory / name).write_text("\n".join(case), encoding="utf-8")
                with self.assertRaises(ValueError):
                    read_outcomes(directory)


if __name__ == "__main__":
    unittest.main()
