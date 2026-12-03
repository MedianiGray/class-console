# -*- coding: utf-8 -*-
"""点击证据判定逻辑的回归（不需要 Windows、不需要桌面）。

真实点击只能在 windows-latest 上跑，但「点了算不算通过」是纯逻辑：
页面变没变、对话框开没开、页签对不对、状态栏有没有反应。这里把它钉住，
避免判定漏洞让失败被当成通过（那比没有证据更糟）。
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import ui_click_logic as logic  # noqa: E402


BASE = {"page": "files", "dialogs": [], "filetools_tab": "", "status": "先选输入，再预检。"}


class BuildOkTest(unittest.TestCase):
    def test_missing_state_fails(self):
        ok, why = logic.build_ok(None, {"page": "files"})
        self.assertFalse(ok)
        self.assertIn("state.json", why)

    def test_state_error_fails(self):
        ok, why = logic.build_ok({"error": "boom"}, {})
        self.assertFalse(ok)
        self.assertIn("boom", why)

    def test_page_mismatch_fails(self):
        ok, why = logic.build_ok(dict(BASE, page="dashboard"), {"page": "files"})
        self.assertFalse(ok)
        self.assertIn("dashboard", why)

    def test_dialog_opened_passes(self):
        ok, _ = logic.build_ok(dict(BASE, dialogs=["新建项目"]), {"dialog": "新建项目"})
        self.assertTrue(ok)

    def test_dialog_missing_fails(self):
        ok, why = logic.build_ok(dict(BASE), {"dialog": "新建项目"})
        self.assertFalse(ok)
        self.assertIn("新建项目", why)

    def test_dialog_not_closed_fails(self):
        ok, why = logic.build_ok(dict(BASE, dialogs=["文件工具"]), {"no_dialog": "文件工具"})
        self.assertFalse(ok)
        self.assertIn("没有关掉", why)

    def test_dialog_closed_passes(self):
        ok, _ = logic.build_ok(dict(BASE), {"no_dialog": "文件工具"})
        self.assertTrue(ok)

    def test_tab_mismatch_fails(self):
        ok, why = logic.build_ok(dict(BASE, filetools_tab="rename"),
                                 {"filetools_tab": "convert"})
        self.assertFalse(ok)
        self.assertIn("rename", why)

    def test_changed_requires_movement(self):
        before = dict(BASE)
        ok, why = logic.build_ok(dict(BASE), {"changed": "status"}, before)
        self.assertFalse(ok)
        self.assertIn("点了没变化", why)

    def test_changed_passes_when_status_moves(self):
        before = dict(BASE)
        after = dict(BASE, status="先选音频。")
        ok, _ = logic.build_ok(after, {"changed": "status"}, before)
        self.assertTrue(ok)

    def test_changed_without_before_fails_loudly(self):
        ok, why = logic.build_ok(dict(BASE, status="x"), {"changed": "status"})
        self.assertFalse(ok)
        self.assertIn("缺少点击前的状态", why)


class StepsTest(unittest.TestCase):
    def test_every_step_has_name_label_and_expectation(self):
        for step in logic.STEPS:
            self.assertEqual(len(step), 3, step)
            name, label, expect = step
            self.assertTrue(name and label)
            self.assertTrue(expect, name)

    def test_eight_workbenches_are_clicked(self):
        # 八个工作台在侧栏「专项工作台」浮层里，路径是 组头 → 卡片 → 页内按钮
        names = [s[0] for s in logic.STEPS]
        self.assertIn("group:project", names)
        for view in ("projects", "competition", "product", "data", "event", "auto",
                     "media", "doctools"):
            self.assertIn("pop:%s" % view, names)
        for view in ("projects", "competition", "product", "data", "event", "auto"):
            self.assertIn("%s:new" % view, names)
        for view in ("media", "doctools"):
            self.assertIn("%s:preflight" % view, names)
        self.assertIn("files:tools", names)

    def test_every_opened_dialog_is_closed(self):
        opened = [s[2].get("dialog") for s in logic.STEPS if "dialog" in s[2]]
        closed = [s[2].get("no_dialog") for s in logic.STEPS if "no_dialog" in s[2]]
        for title in opened:
            self.assertIn(title, closed, "开了「%s」却没关" % title)


if __name__ == "__main__":
    unittest.main(verbosity=2)
