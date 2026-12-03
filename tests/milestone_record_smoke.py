# -*- coding: utf-8 -*-
"""里程碑自动记账脚本的隔离冒烟测试。

在临时 Git 仓库里模拟最小核心文件清单，验证：
1. 有改动时只提交点名的文件并刷新索引；
2. 暂存区已有无关改动时拒绝提交；
3. 未登记为核心文件时拒绝提交；
4. 没有改动时不产生空提交；
5. 默认推送路径只在真实仓库生效，测试统一用 --no-push。
"""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
import milestone_record  # noqa: E402


def run(cmd, cwd, check=True):
    return subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=check,
    )


class MilestoneRecordSmoke(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "tools").mkdir()
        (self.root / "notes").mkdir()
        (self.root / "docs").mkdir()
        shutil.copy2(REPO / "tools" / "milestone_record.py", self.root / "tools")
        (self.root / "tools" / "core_files.py").write_text(
            "# -*- coding: utf-8 -*-\n"
            "from pathlib import Path\n"
            "import sys\n"
            "CORE = [(\"notes/core.md\", \"证据\", \"测试核心文件\")]\n"
            "def main(argv):\n"
            "    if \"--write\" in argv:\n"
            "        body = Path(\"notes/core.md\").read_text(encoding=\"utf-8\")\n"
            "        Path(\"docs/核心文件索引.md\").write_text(\"# 索引\\n\" + body, encoding=\"utf-8\")\n"
            "    print(\"CORE OK\")\n"
            "    return 0\n"
            "if __name__ == \"__main__\":\n"
            "    raise SystemExit(main(sys.argv[1:]))\n",
            encoding="utf-8",
        )
        (self.root / "notes" / "core.md").write_text("v1\n", encoding="utf-8")
        (self.root / "notes" / "other.md").write_text("v1\n", encoding="utf-8")
        (self.root / "docs" / "核心文件索引.md").write_text("# 索引\nv1\n", encoding="utf-8")
        (self.root / "README.md").write_text("tmp\n", encoding="utf-8")
        run(["git", "init", "-q", "-b", "main"], self.root)
        run(["git", "config", "user.name", "Test"], self.root)
        run(["git", "config", "user.email", "test@example.com"], self.root)
        run(["git", "add", "-A"], self.root)
        run(["git", "commit", "-q", "-m", "init"], self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def invoke(self, *args, check=False):
        return run(
            [sys.executable, "tools/milestone_record.py", *args],
            self.root,
            check=check,
        )

    def test_commits_only_named_core_file(self):
        (self.root / "notes" / "core.md").write_text("v2\n", encoding="utf-8")
        (self.root / "notes" / "other.md").write_text("v2\n", encoding="utf-8")
        proc = self.invoke(
            "--files", "notes/core.md",
            "--message", "测试核心文件更新",
            "--reason", "冒烟",
            "--no-push",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        subject = run(["git", "log", "-1", "--format=%s", "HEAD~1"], self.root).stdout.strip()
        self.assertEqual(subject, "milestone: 测试核心文件更新")
        files = run(
            ["git", "-c", "core.quotepath=false", "show", "--format=", "--name-only", "HEAD~1"],
            self.root,
        ).stdout.splitlines()
        self.assertIn("notes/core.md", files)
        self.assertNotIn("notes/other.md", files)
        index_files = run(
            ["git", "-c", "core.quotepath=false", "show", "--format=", "--name-only", "HEAD"],
            self.root,
        ).stdout.splitlines()
        self.assertIn("docs/核心文件索引.md", index_files)

    def test_refuses_when_unrelated_change_is_staged(self):
        (self.root / "notes" / "core.md").write_text("v2\n", encoding="utf-8")
        (self.root / "notes" / "other.md").write_text("v2\n", encoding="utf-8")
        run(["git", "add", "notes/other.md"], self.root)
        proc = self.invoke(
            "--files", "notes/core.md",
            "--message", "不应提交",
            "--no-push",
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("暂存区已有别的改动", proc.stderr)

    def test_extra_files_go_in_as_supporting_changes(self):
        (self.root / "notes" / "core.md").write_text("v2\n", encoding="utf-8")
        (self.root / "notes" / "other.md").write_text("v2\n", encoding="utf-8")
        proc = self.invoke(
            "--files", "notes/core.md", "notes/other.md",
            "--message", "核心文件加配套实现",
            "--no-push",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        body = run(["git", "log", "-1", "--format=%B", "HEAD~1"], self.root).stdout
        self.assertIn("配套改动", body)
        files = run(
            ["git", "-c", "core.quotepath=false", "show", "--format=", "--name-only", "HEAD~1"],
            self.root,
        ).stdout.splitlines()
        self.assertIn("notes/other.md", files)

    def test_refuses_when_no_core_file_named(self):
        (self.root / "notes" / "other.md").write_text("v2\n", encoding="utf-8")
        proc = self.invoke(
            "--files", "notes/other.md",
            "--message", "不应提交",
            "--no-push",
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("没有点名任何已登记的核心文件", proc.stderr)

    def test_no_change_makes_no_empty_commit(self):
        before = run(["git", "rev-parse", "HEAD"], self.root).stdout.strip()
        proc = self.invoke(
            "--files", "notes/core.md",
            "--message", "空跑",
            "--no-push",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("没有可提交改动", proc.stdout)
        after = run(["git", "rev-parse", "HEAD"], self.root).stdout.strip()
        self.assertEqual(before, after)


    def test_ssh_url_mapping(self):
        self.assertEqual(
            milestone_record.ssh_url("https://github.com/MedianiGray/class-console.git"),
            "git@github.com:MedianiGray/class-console.git",
        )
        self.assertEqual(
            milestone_record.ssh_url("git@github.com:MedianiGray/class-console.git"),
            "git@github.com:MedianiGray/class-console.git",
        )
        self.assertIsNone(milestone_record.ssh_url("https://gitlab.com/a/b.git"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
