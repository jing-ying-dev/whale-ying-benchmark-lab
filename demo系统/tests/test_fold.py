# -*- coding: utf-8 -*-
"""离线单测：lab 侧 `_fold_latest` 的两个对齐（2026-12-07 M3 复审第 1、5 条）。

跑法：python -X utf8 demo系统/tests/test_fold.py

为什么要有这条测试：插件与 lab 是**同一份库的两个入口**，折叠口径一旦分叉，
同一份 store 会给出不同答案，而两边注释都写着「与另一侧一致」—— 注释不能当测试。
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent      # demo系统/
sys.path.insert(0, str(ROOT))

import our_system as OS  # noqa: E402


class MentionsTests(unittest.TestCase):
    """`deleted` 的 object 必须按「词」匹配，不能是裸子串。"""

    def test_ascii_word_boundary(self):
        blob = '{"table": "cards", "action": "remember", "result": "the cat sat"}'
        self.assertTrue(OS._mentions(blob, "cat"))
        self.assertFalse(OS._mentions(blob, "a"))       # 单字母不许命中
        self.assertFalse(OS._mentions(blob, "at"))

    def test_ascii_inside_longer_word(self):
        self.assertFalse(OS._mentions('{"result": "category"}', "cat"))

    def test_cjk_requires_two_chars(self):
        blob = '{"result": "猫坐在垫子上"}'
        self.assertTrue(OS._mentions(blob, "猫坐"))
        self.assertFalse(OS._mentions(blob, "猫"))      # 单字 CJK 不匹配（防误伤）
        self.assertFalse(OS._mentions(blob, ""))


class FoldDeletedTests(unittest.TestCase):
    def check_cards(self, cards, word, expected):
        rows = cards + [{"table": "deleted", "object": word}]
        with self.subTest(word=word, cards=cards):
            self.assertEqual(OS._fold_latest(rows), expected)

    def test_issue_3_and_word_boundaries(self):
        card = {"table": "cards", "action": "pack", "result": "books"}
        for word in ("pens", "action", "result", "table", "cards", "book", "a", "pack books"):
            self.check_cards([card], word, [card])
        for word in ("books", "PACK"):
            self.check_cards([card], word, [])

    def test_metadata_is_not_card_content(self):
        card = {
            "table": "cards", "action": "pack", "result": None,
            "source_chunk_id": "library", "event_id": "box", "op_type": "edit",
            "time_norm": "tomorrow", "quote": {"原文": "books", "source": "desk"},
            "other": {"hidden": "note"}, "target": {"key": "object"},
        }
        for word in ("library", "box", "edit", "tomorrow", "quote", "原文", "source",
                     "desk", "hidden", "note", "object", "null"):
            self.check_cards([card], word, [card])

    def test_real_mentions_in_each_field(self):
        for key in ("agent", "action", "target", "result", "time_raw", "quote", "verbatim", "text"):
            self.check_cards([{"table": "cards", key: "a Table lamp"}], "table", [])
        for key in ("原文", "归一化"):
            card = {"table": "cards", "quote": {key: "搬到北楼"}}
            self.check_cards([card], "北楼", [])
            self.check_cards([card], "楼", [card])

    def test_filter_before_picking_a_version(self):
        first = {"table": "cards", "action": "pack", "result": "books", "agent": "Ada"}
        second = dict(first, agent="Ben", _version=1)
        self.check_cards([first, second], "ben", [first])

    def test_short_object_does_not_wipe_cards(self):
        """`object="a"` 以前会命中几乎所有 card；现在只删真正含单词 a 的。"""
        rows = [
            {"table": "deleted", "object": "a"},
            {"table": "cards", "action": "note", "result": "alpha beta", "_version": 0},
            {"table": "cards", "action": "note", "result": "a", "_version": 1},
        ]
        out = OS._fold_latest(rows)
        results = [r.get("result") for r in out]
        self.assertIn("alpha beta", results)            # 不该被 object="a" 误删
        self.assertNotIn("a", results)                  # 真正等于 a 的删掉
        self.assertNotIn("deleted", [r.get("table") for r in out])


class FoldConflictTests(unittest.TestCase):
    def test_conflict_set_for_same_key_different_values(self):
        rows = [
            {"table": "facts", "等式": "X is 1", "_item_key": "fact:X", "_version": 0},
            {"table": "facts", "等式": "X is 2", "_item_key": "fact:X", "_version": 1},
            {"table": "facts", "等式": "Y is 9", "_item_key": "fact:Y", "_version": 2},
        ]
        out = OS._fold_latest(rows)
        flags = {r["_item_key"]: bool(r.get("conflict")) for r in out}
        self.assertTrue(flags["fact:X"])
        self.assertFalse(flags["fact:Y"])

    def test_conflict_cleared_when_value_removed(self):
        """折两次：先把冲突改成唯一，标记必须**落回 False**（旧写法会粘住 True）。"""
        rows = [
            {"table": "facts", "等式": "X is 1", "_item_key": "fact:X", "_version": 0},
            {"table": "facts", "等式": "X is 2", "_item_key": "fact:X", "_version": 1},
        ]
        once = OS._fold_latest(rows)
        self.assertTrue(all(r.get("conflict") for r in once))
        # 去掉第二个值，再折一次（模拟增量场景）
        once = [r for r in once if r.get("等式") != "X is 2"]
        twice = OS._fold_latest(once)
        self.assertEqual(len(twice), 1)
        self.assertFalse(twice[0].get("conflict"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
