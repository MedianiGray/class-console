# -*- coding: utf-8 -*-
"""布局顺序的静态回归（不需要桌面）。

真实事故：项目工作台的底部动作条在主区之后 pack，主区 expand 把空间吃满，
动作条只剩 1×1、按钮点不到；空态卡片里另有一个「新建项目」，所以肉眼
很容易以为没事。这条规则用源码顺序钉住：会伸展的主区之前，底部条要先占位。
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# 这些视图的主区必须是最后一个伸展的，底部动作条要在它之前占位
BOTTOM_FIRST = ["ui_projects.py"]


class BottomBarOrderTest(unittest.TestCase):
    def test_bottom_bar_packed_before_expanding_area(self):
        for name in BOTTOM_FIRST:
            src = (ROOT / name).read_text(encoding="utf-8")
            bottom = src.find('pack(side="bottom"')
            expanding = src.find('pack(fill="both", expand=True')
            self.assertGreater(bottom, -1, "%s 没有找到底部条" % name)
            self.assertGreater(expanding, -1, "%s 没有找到伸展主区" % name)
            self.assertLess(bottom, expanding,
                            "%s 的底部条排在了伸展主区之后，会被挤成 1×1" % name)

    def test_action_bar_buttons_are_referenced(self):
        # 证据脚本按名字找按钮；改名会让点击证据直接失效
        src = (ROOT / "ui_projects.py").read_text(encoding="utf-8")
        self.assertIn("self.btn_new", src)
        gear = (ROOT / "ui_main.py").read_text(encoding="utf-8")
        self.assertIn("self.gear_btn = gear", gear)
        for name in ("ui_media.py", "ui_doc_tools.py"):
            body = (ROOT / name).read_text(encoding="utf-8")
            self.assertIn("self.btn_pre", body, name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
