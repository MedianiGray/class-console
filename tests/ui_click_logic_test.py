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


class SelfCheckStepTest(unittest.TestCase):
    """自检这一步：必须真的出结论，不是点完没反应就被判通过。"""

    def test_steps_present(self):
        names = [s[0] for s in logic.STEPS]
        for name in ("nav:settings", "settings:envcheck"):
            self.assertIn(name, names)
        self.assertIn("dialog:close", names)

    def test_settings_closed_by_generic_target(self):
        # 设置窗的关闭键就是那个「关闭」按钮，按文案暴露成 dialog:close；
        # 曾经写成 settings:close，界面上根本没有这个名字，第 40 步必挂
        steps = [s for s in logic.STEPS if s[2].get("no_dialog") == "设置"]
        self.assertTrue(steps)
        self.assertEqual(steps[0][0], "dialog:close")

    def test_env_rule(self):
        before = {"env": "还没有自检。"}
        self.assertTrue(logic.build_ok({"env": "自检：5 项通过，2 项待办"},
                                       {"env": "自检：", "changed": "env"}, before)[0])
        self.assertFalse(logic.build_ok({"env": "还没有自检。"},
                                        {"env": "自检：", "changed": "env"}, before)[0])
        # 只出「自检：」但没结果，不能算过
        self.assertFalse(logic.build_ok({"env": "自检："},
                                        {"env": "自检："}, before)[0])


class WriteStepTest(unittest.TestCase):
    """真写一步的判定：落库后条数要涨，涨错了必须判失败。"""

    def test_steps_include_real_save(self):
        names = [s[0] for s in logic.STEPS]
        self.assertIn("projects:name", names)
        self.assertIn("projects:save", names)
        # 打字那一步必须带 type，且内容与事后查库用的名字是同一个
        step = next(s for s in logic.STEPS if s[0] == "projects:name")
        self.assertEqual(step[2].get("type"), logic.PROBE_NAME)
        save = next(s for s in logic.STEPS if s[0] == "projects:save")
        self.assertEqual(save[2].get("counter"), ("projects", 1))

    def test_counter_rules(self):
        before = {"counters": {"projects": 7}}
        self.assertTrue(logic.build_ok({"counters": {"projects": 8}},
                                 {"counter": ("projects", 1)}, before)[0])
        self.assertFalse(logic.build_ok({"counters": {"projects": 7}},
                                  {"counter": ("projects", 1)}, before)[0])
        self.assertFalse(logic.build_ok({"counters": {"projects": 9}},
                                  {"counter": ("projects", 1)}, before)[0])
        # 读不到计数时不能默认通过
        self.assertFalse(logic.build_ok({"counters": {}},
                                  {"counter": ("projects", 1)}, before)[0])
        self.assertFalse(logic.build_ok({"counters": {"projects": 8}},
                                  {"counter": ("projects", 1)}, None)[0])

    def test_save_step_requires_dialog_gone(self):
        step = next(s for s in logic.STEPS if s[0] == "projects:save")
        self.assertEqual(step[2].get("no_dialog"), "新建项目")


if __name__ == "__main__":
    unittest.main(verbosity=2)
