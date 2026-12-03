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


if __name__ == "__main__":
    unittest.main(verbosity=2)
