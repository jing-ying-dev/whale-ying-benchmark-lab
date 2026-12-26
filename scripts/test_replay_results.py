"""Run from the Lab root with python -I -S -B scripts/test_replay_results.py."""

import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import replay_results as replay


class ReplayTests(unittest.TestCase):
    def test_archive(self):
        report = replay.replay(replay.DEFAULT_DIR)
        self.assertEqual(report["stored_ok_mismatches"], [])
        self.assertEqual(
            [group["correct_per_run"] for group in report["groups"].values()],
            [[47, 47, 47], [51, 50, 54], [49, 51, 49]],
        )

    def test_demo_normalization(self):
        self.assertEqual(replay.normalize("  A.  B-c! "), "a  bc")
        self.assertNotEqual(replay.normalize("the city"), replay.normalize("city"))

    def setUp(self):
        self.rows = [{"qid": i, "gold": "ABC", "final": "abc.", "ok": True} for i in range(100)]

    def invoke(self):
        def fixture(path, **kwargs):
            if path.name.startswith("3b-"):
                return json.dumps(self.rows)
            return json.dumps([self.rows, self.rows, self.last])

        out, err = io.StringIO(), io.StringIO()
        with patch.object(Path, "read_text", fixture), redirect_stdout(out), redirect_stderr(err), \
                patch.object(sys, "argv", ["replay_results.py", "--results-dir", "fake", "--json"]):
            try:
                code = replay.main()
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue(), err.getvalue()

    def test_false_verdict_does_not_determine_score(self):
        self.last = self.rows.copy()
        self.last[0] = dict(self.last[0], ok=False)
        code, out, _ = self.invoke()
        self.assertEqual(code, 1)
        report = json.loads(out)
        self.assertEqual(len(report["stored_ok_mismatches"]), 2)
        for group in report["groups"].values():
            self.assertEqual(group["correct_per_run"], [100] * 3)

    def test_reject_incomplete_duplicate_or_changed_gold(self):
        for bad_rows, reason in [
            (self.rows[:-1], "lacks qids"),
            (self.rows[:-1] + [self.rows[0]], "duplicate qid"),
            ([dict(self.rows[0], gold="xyz")] + self.rows[1:], "inconsistent gold"),
            ([dict(self.rows[0], qid=False)] + self.rows[1:], "invalid qid"),
            ([dict(self.rows[0], final=None)] + self.rows[1:], "string final"),
        ]:
            with self.subTest(reason=reason):
                self.last = bad_rows
                code, out, err = self.invoke()
                self.assertEqual((code, out), (2, ""))
                self.assertIn(reason, err)


if __name__ == "__main__":
    unittest.main()
