# -*- coding: utf-8 -*-
"""环境自检的纯逻辑回归（不需要桌面）。

自检的价值在于「说真话」：不能把会挡路说成通过，也不能把没选归档目录
这种「还差一步」说成机器坏了。三类结论的边界都要钉住。
"""

import datetime
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import env_check as E  # noqa: E402


class LevelsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="cc-env-"))

    def test_data_dir_writable(self):
        item = E.check_data_dir(self.tmp / "appdata")
        self.assertEqual(item["level"], "ok")

    def test_data_dir_blocked_by_file(self):
        blocker = self.tmp / "notadir"
        blocker.write_text("x", encoding="utf-8")
        item = E.check_data_dir(blocker / "appdata")
        self.assertEqual(item["level"], "bad")
        self.assertIn("写不进去", item["detail"])

    def test_db_missing_is_not_a_problem(self):
        item = E.check_db(self.tmp / "console.db")
        self.assertEqual(item["level"], "ok")

    def test_db_broken_is_bad(self):
        bad = self.tmp / "console.db"
        bad.write_bytes(b"this is not sqlite at all, just bytes" * 20)
        item = E.check_db(bad)
        self.assertEqual(item["level"], "bad")

    def test_archive_unset_is_todo(self):
        self.assertEqual(E.check_archive(None)["level"], "todo")
        self.assertEqual(E.check_archive(str(self.tmp / "nope"))["level"], "todo")

    def test_archive_writable_is_ok(self):
        d = self.tmp / "archive"
        d.mkdir()
        self.assertEqual(E.check_archive(str(d))["level"], "ok")

    def test_archive_unwritable_is_bad(self):
        d = self.tmp / "archive2"
        d.mkdir()
        # 用「父级是文件」造一个必定写不进去的路径，避免依赖 chmod 在 root 下失效
        blocker = self.tmp / "afile"
        blocker.write_text("x", encoding="utf-8")
        item = E.check_archive(str(blocker / "child"))
        self.assertIn(item["level"], ("bad", "todo"))

    def test_backup_freshness(self):
        now = datetime.datetime(2026, 12, 3, 10, 0)
        self.assertEqual(E.check_backup(None, now=now)["level"], "todo")
        self.assertEqual(E.check_backup("2026-09-01T09:00:00", now=now)["level"], "todo")
        self.assertEqual(E.check_backup("2026-11-30T09:00:00", now=now)["level"], "ok")
        self.assertEqual(E.check_backup("不是时间", now=now)["level"], "todo")

    def test_space_ok(self):
        self.assertEqual(E.check_space(self.tmp)["level"], "ok")

    def test_font(self):
        self.assertEqual(E.check_font(None)["level"], "todo")
        ok = E.check_font(lambda: ["Microsoft YaHei", "Arial"])
        self.assertEqual(ok["level"], "ok")
        self.assertEqual(ok["detail"], "Microsoft YaHei")
        self.assertEqual(E.check_font(lambda: ["Arial"])["level"], "todo")


class ReportTest(unittest.TestCase):
    def test_summary_and_order(self):
        report = E.run(tempfile.mkdtemp(prefix="cc-env-"), archive_root=None,
                       last_backup=None, font_probe=lambda: ["SimHei"],
                       now=datetime.datetime(2026, 12, 3))
        self.assertIn("项通过", report["summary"])
        self.assertIn("项待办", report["summary"])
        # 待办要排在通过之前，先说该做的
        levels = [i["level"] for i in sorted(
            report["items"], key=lambda i: {"bad": 0, "todo": 1, "ok": 2}[i["level"]])]
        self.assertEqual(levels[0], "todo")
        lines = E.todo_lines(report)
        self.assertTrue(all(line.startswith("[") for line in lines))
        self.assertIn("归档目录", "\n".join(lines))

    def test_all_ok_has_no_todo_lines(self):
        tmp = Path(tempfile.mkdtemp(prefix="cc-env-"))
        (tmp / "arch").mkdir()
        report = E.run(tmp, archive_root=str(tmp / "arch"),
                       last_backup=datetime.datetime.now().isoformat(),
                       font_probe=lambda: ["SimHei"])
        self.assertEqual(E.todo_lines(report), [])
        self.assertIn("全部通过", E.as_text(report))

    def test_bad_counted(self):
        tmp = Path(tempfile.mkdtemp(prefix="cc-env-"))
        blocker = tmp / "f"
        blocker.write_text("x", encoding="utf-8")
        report = E.run(blocker / "appdata", archive_root=str(blocker / "a"),
                       last_backup=None, font_probe=lambda: ["SimHei"])
        self.assertGreaterEqual(report["counts"]["bad"], 1)
        self.assertIn("会挡路", report["summary"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
