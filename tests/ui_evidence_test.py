# -*- coding: utf-8 -*-
"""ui_evidence 的纯逻辑回归（不开窗口）。

真实事故：打包 exe 在 Windows 上点开「批量工具」后，截图里对话框明明在，
`state.json` 却写 `dialogs: []`，证据误判成“没打开”。原因是 Tk 的
Toplevel 挂在创建它的 master（文件室视图的 Frame）下面，只扫主窗口一层
永远找不到。这里用假控件树把这条钉住，避免以后又退回一层扫描。
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import ui_evidence  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
EVIDENCE = ROOT / "ui_evidence.py"


class FakeToplevel(object):
    def __init__(self, title, mapped=True):
        self._title = title
        self._mapped = mapped
        self._children = []

    def winfo_children(self):
        return list(self._children)

    def winfo_class(self):
        return "Toplevel"

    def winfo_exists(self):
        return True

    def winfo_ismapped(self):
        return self._mapped

    def title(self):
        return self._title


class FakeFrame(object):
    def __init__(self, children=None):
        self._children = list(children or [])

    def winfo_children(self):
        return list(self._children)

    def winfo_class(self):
        return "Frame"


def _dialog(mapped=True):
    top = FakeToplevel("文件工具", mapped=mapped)
    tab = FakeFrame()
    top._children.append(tab)
    return top


class ToplevelScanTest(unittest.TestCase):
    def test_finds_dialog_nested_under_view_frame(self):
        dialog = _dialog()
        view = FakeFrame([dialog])          # 文件室视图（Frame）持有对话框
        body = FakeFrame([view])
        root = FakeFrame([body])
        self.assertEqual(ui_evidence._filetools_dialogs(root), [dialog])

    def test_finds_dialog_directly_under_root(self):
        dialog = _dialog()
        root = FakeFrame([dialog])
        self.assertEqual(ui_evidence._filetools_dialogs(root), [dialog])

    def test_ignores_other_titles(self):
        other = FakeToplevel("缺失文件")
        root = FakeFrame([FakeFrame([_dialog(), other])])
        found = ui_evidence._filetools_dialogs(root)
        self.assertEqual([w.title() for w in found], ["文件工具"])

    def test_depth_limit_stops_runaway_trees(self):
        deep = _dialog()
        node = FakeFrame([deep])
        for _ in range(12):
            node = FakeFrame([node])
        self.assertEqual(ui_evidence._filetools_dialogs(node), [])

    def test_unmapped_dialog_still_counts_as_opened(self):
        # 关窗过程中会短暂 unmapped；「是否打开」按存在算，按可见算会闪。
        dialog = _dialog(mapped=False)
        self.assertTrue(ui_evidence._filetools_dialogs(FakeFrame([dialog])))


class NavTargetsTest(unittest.TestCase):
    def test_eight_workbenches_exposed(self):
        # 证据步骤按名字找导航项；这里少一个，CI 就会在那一页前面卡住
        for key in ("projects", "competition", "product", "data", "event", "auto",
                    "media", "doctools", "files", "dashboard"):
            self.assertIn(key, ui_evidence.NAV_TARGETS)


class DialogOwnerTest(unittest.TestCase):
    """页签与关闭按钮记在 FileToolsDialog 上，Toplevel 只负责显示。"""

    class Btn(object):
        def winfo_ismapped(self):
            return True

        def winfo_width(self):
            return 60

        def winfo_height(self):
            return 24

        def winfo_rootx(self):
            return 10

        def winfo_rooty(self):
            return 20

    def _win(self):
        dialog = _dialog()
        owner = type("Owner", (), {})()
        owner._tab_buttons = {"convert": self.Btn(), "organize": self.Btn()}
        owner.btn_close = self.Btn()
        owner.tab = "rename"
        dialog.evidence_owner = owner
        win = type("Win", (), {})()
        win.nav_items = {}
        win.views = {}
        win.current = "files"
        win._dialogs = [dialog]
        win.winfo_children = lambda: [dialog]
        win.winfo_class = lambda: "Frame"
        return win, dialog

    def test_tab_and_close_targets_come_from_owner(self):
        win, _dialog_obj = self._win()
        targets = ui_evidence.collect_targets(win)
        names = [t["name"] for t in targets]
        self.assertIn("filetools:tab:convert", names)
        self.assertIn("filetools:tab:organize", names)
        self.assertIn("filetools:close", names)

    def test_state_reads_current_tab_from_owner(self):
        win, _dialog_obj = self._win()
        state = ui_evidence.collect_state(_FakeRoot([win._dialogs[0]]), win)
        self.assertEqual(state["filetools_tab"], "rename")
        self.assertIn("文件工具", state["dialogs"])


class _FakeRoot(object):
    def __init__(self, children):
        self._children = children

    def winfo_children(self):
        return list(self._children)

    def winfo_class(self):
        return "Tk"

    def winfo_rootx(self):
        return 0

    def winfo_rooty(self):
        return 0

    def winfo_width(self):
        return 900

    def winfo_height(self):
        return 600

    def title(self):
        return "班级操作台"


class TargetTest(unittest.TestCase):
    class W(object):
        def __init__(self, mapped=True, w=40, h=20, x=100, y=50):
            self._mapped, self._w, self._h, self._x, self._y = mapped, w, h, x, y

        def winfo_ismapped(self):
            return self._mapped

        def winfo_width(self):
            return self._w

        def winfo_height(self):
            return self._h

        def winfo_rootx(self):
            return self._x

        def winfo_rooty(self):
            return self._y

    def test_center_uses_absolute_screen_coords(self):
        row = ui_evidence._target("nav:files", self.W(), {"page": "files"})
        self.assertEqual((row["x"], row["y"]), (120, 60))

    def test_unmapped_widget_has_no_target(self):
        self.assertIsNone(ui_evidence._target("nav:files", self.W(mapped=False), {}))

    def test_tiny_widget_has_no_target(self):
        self.assertIsNone(ui_evidence._target("nav:files", self.W(w=1, h=1), {}))


class SiblingTopLevelTest(unittest.TestCase):
    """设置对话框挂在真正的 Tk 根上，和 App 是兄弟；只扫 App 会漏。"""

    def test_dialogs_helper_exists(self):
        self.assertTrue(hasattr(ui_evidence, "_dialogs"))

    def test_dialog_targets_cover_sibling_root(self):
        # 源码层面钉住：对话框遍历必须走 _dialogs，不能退回只扫 App
        src = EVIDENCE.read_text(encoding="utf-8")
        body = src[src.index("def _dialogs("):src.index("def _filetools_dialogs(")]
        self.assertIn("winfo_toplevel", body)
        self.assertIn("settings:envcheck", src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
