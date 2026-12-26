# -*- coding: utf-8 -*-
"""离线单测：query 模板注入（不联网、不调 LLM）。

跑法：python -X utf8 demo系统/tests/test_query_template.py

为什么要有这条测试：模板是 benchmark 的**硬前提**，而它「谁套」很容易搞错 ——
框架（conversation_creator）已经套过一次，demo系统/tmp 入口没有。这两件事以前只写在文档里，
2026-12-07 M3 复审指出「仓内入口没法复现 91/48」；这里把两个落点都钉死：
① `apply_query_template` 开关语义；② demo 的 `single_hop_card` 在开启时确实走了模板。
"""
import os
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent      # demo系统/
sys.path.insert(0, str(ROOT))

import our_system as OS  # noqa: E402

TPL = ("Pretend you are a knowledge management system. The newer fact has larger serial number. "
       "Question: {question}\nAnswer:")


class ApplyTemplateTests(unittest.TestCase):
    def test_replaces_question(self):
        agent = types.SimpleNamespace(query_template=TPL)
        msg = OS.apply_query_template(agent, "Who is X?")
        self.assertIn("Who is X?", msg)
        self.assertNotIn("{question}", msg)
        self.assertTrue(msg.startswith("Pretend"))
        self.assertTrue(msg.endswith("Answer:"))

    def test_explicit_empty_string_means_off(self):
        """`query_template=""` 是「明确关闭」，不许再回落到环境变量。"""
        agent = types.SimpleNamespace(query_template="")
        old = os.environ.get(OS.QUERY_TEMPLATE_ENV)
        os.environ[OS.QUERY_TEMPLATE_ENV] = "1"
        try:
            self.assertEqual(OS.apply_query_template(agent, "Q?"), "Q?")
        finally:
            if old is None:
                os.environ.pop(OS.QUERY_TEMPLATE_ENV, None)
            else:
                os.environ[OS.QUERY_TEMPLATE_ENV] = old

    def test_unset_means_off(self):
        agent = types.SimpleNamespace()
        old = os.environ.pop(OS.QUERY_TEMPLATE_ENV, None)
        try:
            self.assertEqual(OS.apply_query_template(agent, "Q?"), "Q?")
        finally:
            if old is not None:
                os.environ[OS.QUERY_TEMPLATE_ENV] = old

    def test_env_switch_loads_template(self):
        """环境变量开启时，自己去 `utils.templates` 取，并缓存到 agent 上。"""
        fake = _install_fake_templates(lambda sub, name, agent: TPL)
        old = os.environ.get(OS.QUERY_TEMPLATE_ENV)
        os.environ[OS.QUERY_TEMPLATE_ENV] = "1"
        try:
            agent = types.SimpleNamespace(sub_dataset="factconsolidation_sh_262k",
                                          agent_name="Agentic_memory_our_system")
            msg = OS.apply_query_template(agent, "Q?")
            self.assertIn("Q?", msg)
            self.assertEqual(agent.query_template, TPL)      # 缓存下来
        finally:
            _restore(fake)
            if old is None:
                os.environ.pop(OS.QUERY_TEMPLATE_ENV, None)
            else:
                os.environ[OS.QUERY_TEMPLATE_ENV] = old


class LoadTemplateTests(unittest.TestCase):
    def test_missing_module_returns_empty(self):
        fake = _install_fake_templates(None)                 # import 会失败
        try:
            self.assertEqual(OS.load_query_template("sub", "agent"), "")
        finally:
            _restore(fake)

    def test_get_template_missing_returns_empty(self):
        def boom(sub, name, agent):
            raise KeyError(name)
        fake = _install_fake_templates(boom)
        try:
            self.assertEqual(OS.load_query_template("sub", "agent"), "")
        finally:
            _restore(fake)


class DemoWiringTests(unittest.TestCase):
    """`single_hop_card` 开着模板时必须把模板交给 `_direct_answer`。"""

    def _run(self, template):
        import demo as D
        captured = {}

        def fake_answer(agent, message, rows):
            captured["message"] = message
            return ("42", 0, 0)

        orig_r, orig_a = OS._hybrid_retrieve, OS._direct_answer
        OS._hybrid_retrieve = lambda agent, query, rows: list(range(len(rows)))
        OS._direct_answer = fake_answer
        try:
            agent = types.SimpleNamespace(retrieve_num=1, query_template=template)
            rows = [{"table": "facts", "等式": "X is Y"}]
            ans, topk = D.single_hop_card(agent, "Who is X?", rows, "card", 1, 1)
        finally:
            OS._hybrid_retrieve, OS._direct_answer = orig_r, orig_a
        return ans, captured["message"]

    def test_template_on(self):
        ans, msg = self._run(TPL)
        self.assertEqual(ans, "42")
        self.assertIn("Who is X?", msg)
        self.assertNotIn("{question}", msg)
        self.assertNotIn("QUESTION CARD", msg)

    def test_template_off_keeps_question_card(self):
        ans, msg = self._run("")
        self.assertEqual(ans, "42")
        self.assertIn("QUESTION CARD", msg)


# ---------------- 伪造 MemoryAgentBench 的 utils.templates ----------------

_SAVED = {}


def _install_fake_templates(get_template):
    """把 `utils` / `utils.templates` 换成假的。

    get_template 为 None ⇒ 让 import 失败（模块置 None）；否则挂上这个函数。
    """
    global _SAVED
    _SAVED = {k: sys.modules.get(k) for k in ("utils", "utils.templates")}
    if get_template is None:
        sys.modules["utils"] = None
        sys.modules["utils.templates"] = None
        return True
    utils = types.ModuleType("utils")
    utils.__path__ = []
    mod = types.ModuleType("utils.templates")
    mod.get_template = get_template
    utils.templates = mod
    sys.modules["utils"] = utils
    sys.modules["utils.templates"] = mod
    return True


def _restore(_token):
    for k, v in _SAVED.items():
        if v is None:
            sys.modules.pop(k, None)
        else:
            sys.modules[k] = v


if __name__ == "__main__":
    unittest.main(verbosity=2)
