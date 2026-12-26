"""Offline CLI regression tests. No model, credentials, or external packages."""

import io
import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import demo
import our_system


class DemoCliTests(unittest.TestCase):
    def setUp(self):
        def mock(target, name, **options):
            replacement = patch.object(target, name, **options)
            self.addCleanup(replacement.stop)
            return replacement.start()

        def fixture(name):
            if name == "route1-100题.json":
                return {str(i): {"qid": i, "question": f"Q{i}", "gold": "Y",
                                 "steps": ["return X", "return the property of #1"]}
                        for i in [0, 1, 20]}
            if name == "规范关系表-清洗.json":
                return ["property"]
            if name == "our_system_store_mh262k_new.json":
                return [{"table": "facts", "等式": "X is Y", "origin": i} for i in [1, 2]]
            raise AssertionError(name)

        self.read = mock(demo, "read_data", side_effect=fixture)
        self.env = mock(demo, "load_environment")
        self.runtime = mock(demo, "check_runtime")
        self.live = mock(demo, "live_decompose", side_effect=RuntimeError("secret"))
        self.template = mock(our_system, "load_query_template", return_value="Ask {question}")
        mock(our_system, "_hybrid_retrieve", return_value=[0])
        self.direct_answer = our_system._direct_answer
        self.answer = mock(our_system, "_direct_answer", return_value=("Y", 0, 0))

    def invoke(self, args, expected=0):
        output, errors = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(errors):
            try:
                demo.main(args)
            except SystemExit as exc:
                self.assertEqual(exc.code, expected, errors.getvalue())
            else:
                self.assertEqual(expected, 0)
            self.assertIs(sys.stdout, output)
            self.assertIs(sys.stderr, errors)
        return output.getvalue(), errors.getvalue()

    def test_help_without_data_runtime_or_environment(self):
        out, _ = self.invoke(["--help"])
        self.assertIn("--template", out)
        self.assertIn("zero-based", out)
        self.read.assert_not_called()
        self.env.assert_not_called()
        self.runtime.assert_not_called()
        self.answer.assert_not_called()

    def test_defaults_read_store_once_and_use_signatures(self):
        out, _ = self.invoke([])
        self.runtime.assert_called_once_with("3b", False)
        self.assertIn("Question 1 = Q1", out)
        self.assertIn("Question 20 = Q20", out)
        self.assertIn("2 before P2, 1 after signature", out)
        self.assertEqual(sum(c.args[0].endswith("new.json") for c in self.read.call_args_list), 1)
        self.assertEqual(self.answer.call_count, 2)
        self.assertIn("QUESTION CARD", self.answer.call_args.args[1])

    def test_zero_id_without_model_and_explicit_selection(self):
        out, _ = self.invoke(["0"])
        self.assertIn("Question 0 = Q0", out)
        self.assertIn("1/1", out)
        self.runtime.assert_called_once_with("3b", False)

    def test_client_failure_stops_before_second_hop_or_next_question(self):
        agent = demo.make_agent("3b")
        client = Mock()
        client.chat.completions.create.side_effect = ConnectionError("private detail")
        agent._create_oai_client = lambda: client
        self.answer.side_effect = self.direct_answer
        routes = self.read.side_effect("route1-100题.json")
        routes["0"]["steps"].append("return the country of #2")
        self.read.side_effect = [routes, [{"table": "facts", "等式": "X is Y"}]]
        with patch.object(demo, "make_agent", return_value=agent), \
                patch.dict(os.environ, {"OUR_SYSTEM_MECH_ANSWER": ""}), \
                patch.object(our_system.time, "sleep") as sleep:
            out, err = self.invoke(["0", "1"], expected=1)
        self.assertEqual(client.chat.completions.create.call_count, 3)
        self.assertEqual(sleep.call_count, 2)
        self.assertEqual(self.answer.call_count, 1)
        self.assertIn("Question 0", err)
        self.assertIn("hop 1", err)
        self.assertIn("ConnectionError", err)
        self.assertNotIn("private detail", err)
        self.assertNotIn("Incorrect", out)
        self.assertNotIn("Lab normalized exact", out)

    def test_benchmark_caller_retains_empty_tuple_on_client_failure(self):
        agent = demo.make_agent("3b")
        del agent.raise_on_answer_error
        agent._create_oai_client = Mock(side_effect=ConnectionError("offline"))
        with patch.dict(os.environ, {"OUR_SYSTEM_MECH_ANSWER": ""}), \
                patch.object(our_system.time, "sleep"), redirect_stderr(io.StringIO()):
            result = self.direct_answer(agent, "question", [])
        self.assertEqual(result, ("", 0, 0))
        self.assertEqual(agent._create_oai_client.call_count, 3)

    def test_blank_answer_suppresses_batch_score_even_after_success(self):
        self.answer.side_effect = [("Y", 1, 1), ("   ", 1, 1)]
        out, err = self.invoke(["0", "1", "20"], expected=1)
        self.assertEqual(self.answer.call_count, 2)
        self.assertIn("Correct", out)
        self.assertIn("Question 1", err)
        self.assertIn("empty answer", err)
        self.assertNotIn("Incorrect", out)
        self.assertNotIn("Lab normalized exact", out)

    def test_nonempty_wrong_answer_is_scored(self):
        self.answer.return_value = ("UNKNOWN", 1, 1)
        out, _ = self.invoke(["0"])
        self.assertIn("Incorrect", out)
        self.assertIn("Lab normalized exact = 0/1", out)

    def test_template_and_flags_in_any_order(self):
        self.invoke(["--template", "gpt", "0", "--mab", str(ROOT), "20"])
        self.runtime.assert_called_once_with("gpt", False)
        self.assertEqual(self.template.call_args.args[-1], str(ROOT))
        self.assertEqual(self.answer.call_count, 2)
        self.assertEqual(self.answer.call_args.args[1], "Ask What is the property of X?")

    def test_invalid_selections_fail_before_requests(self):
        for args in [["0", "100"], ["0", "00"], ["3b", "-1"], ["other", "1"],
                     ["--mab"], ["--mab", str(ROOT)], ["--unknown"], ["--tem"]]:
            with self.subTest(args=args):
                self.invoke(args, expected=2)
        self.live.assert_not_called()
        self.answer.assert_not_called()

    def test_no_template_fallback_even_with_live(self):
        with patch.dict(os.environ, {"MAB_HOME": ""}):
            for template in ["", "missing placeholder"]:
                self.template.return_value = template
                _, err = self.invoke(["--live", "0", "--template"], expected=2)
                self.assertIn("--template requires", err)
        self.runtime.assert_not_called()
        self.live.assert_not_called()
        self.answer.assert_not_called()

    def test_missing_template_directory(self):
        _, err = self.invoke(["0", "--template", "--mab", str(ROOT / "demo.py")], expected=2)
        self.assertIn("directory does not exist", err)
        self.template.assert_not_called()
        self.answer.assert_not_called()

    def test_live_runtime_failure_reports_fallback_without_exception_text(self):
        out, err = self.invoke(["--live", "deepseek", "1"])
        self.live.assert_called_once_with("Q1", {"property"})
        self.assertIn("Using saved steps", err)
        self.assertNotIn("secret", err)
        self.assertIn("1/1", out)


if __name__ == "__main__":
    unittest.main()
