# -*- coding: utf-8 -*-
"""核心文件索引生成器。

只登记“换环境、交验收、复现版本”时必须找得到的文件；临时截图、构建目录、
__pycache__ 不进索引。脚本不复制文件，只核对存在性并取 Git 最近提交。
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# (路径, 分层, 角色)
CORE = [
    ("version.py", "热", "桌面权威版本号、版本标签与发布说明来源"),
    ("web/index.html", "热", "网页版版本号、线上入口与前端逻辑"),
    ("README.md", "热", "对外安装、下载、环境与使用口径"),
    ("AGENTS.md", "热", "仓库维护约定与里程碑记账入口"),
    ("CHANGELOG.md", "热", "版本变更记录与实测证据回填"),
    ("release/v0.42.6-release-body.md", "热", "当前 0.42.6 Release 说明"),
    (".github/workflows/windows-build.yml", "门禁", "打包前 GUI 冒烟、打包后真实窗口启动检查"),
    (".github/workflows/windows-gui-smoke.yml", "门禁", "主分支改动后的 Windows GUI 回归"),
    (".github/workflows/windows-docs-smoke.yml", "门禁", "文档工具链路的 Windows 回归"),
    ("tools/core_files.py", "门禁", "核心文件登记、存在性检查与索引生成"),
    ("tools/milestone_record.py", "门禁", "里程碑核心文件自动提交并推送 GitHub"),
    ("tools/ui_click_evidence.py", "门禁", "打包 exe 的真实鼠标点击证据"),
    ("tools/ui_click_logic.py", "门禁", "点击证据的步骤与判定（纯逻辑）"),
    ("docs/核心文件与环境指引.md", "热", "跨环境权威版本、分层与冲突口径"),
    ("tests/selftest.py", "证据", "桌面核心数据与业务逻辑自检"),
    ("tests/gui_smoke.py", "证据", "八个工作台、文件室、助手与导航 GUI 回归"),
    ("tests/competition_smoke.py", "证据", "赛事报名、评审、质量门与答辩包链路"),
    ("tests/product_smoke.py", "证据", "产品六表、上线检查与发布包链路"),
    ("tests/data_event_smoke.py", "证据", "数据清洗、活动结项与质量门链路"),
    ("tests/media_smoke.py", "证据", "媒体转码、预检与摘要链路"),
    ("tests/ai_smoke.py", "证据", "助手路由、会话与兜底链路"),
    ("tests/docs_smoke.py", "证据", "PDF/Word/图片批处理、取消、重试与撤销链路"),
    ("tests/milestone_record_smoke.py", "证据", "里程碑记账脚本的隔离回归"),
    ("ui_evidence.py", "证据", "实机点击证据：写按钮坐标与界面状态"),
    ("tests/ui_evidence_test.py", "证据", "证据状态收集的纯逻辑回归"),
    ("tests/ui_click_logic_test.py", "证据", "点击判定规则的回归"),
    ("tests/ui_layout_order_test.py", "证据", "底部动作条布局顺序的回归"),
    ("env_check.py", "验收", "环境自检的判定逻辑（换班前先看这台机器缺什么）"),
    ("tests/env_check_test.py", "验收", "环境自检三类结论的回归"),
    ("docs/能力证据矩阵.md", "证据", "自动测试、Windows 实机、真实试用分档"),
    ("docs/v1.0-发布门禁与走查签署.md", "证据", "人工走查与签署门禁"),
    ("docs/业务验收对照与走查表.md", "证据", "业务方试用与验收对照"),
    ("index.html", "热", "官网服务台与下载入口"),
]


def git_last(rel: str):
    path = ROOT / rel
    if not path.exists():
        return "缺失", "-"
    try:
        out = subprocess.run(
            ["git", "log", "-1", "--format=%cs%x09%h", "--", rel],
            cwd=ROOT, capture_output=True, text=True, check=False,
        ).stdout.strip()
        if not out:
            return "未跟踪", "-"
        date, sha = out.split("\t", 1)
        return date, sha
    except OSError:
        return "无 Git", "-"


def rows():
    missing = []
    for rel, layer, role in CORE:
        date, sha = git_last(rel)
        if date == "缺失":
            missing.append(rel)
        yield rel, layer, role, date, sha
    return missing


def render_markdown():
    missing = []
    lines = [
        "# 核心文件索引（自动生成）",
        "",
        "> 由 `tools/core_files.py` 生成；只列换环境、交验收、复现版本必须找得到的文件。",
        "> 临时截图、构建目录、`__pycache__` 不进索引。",
        "",
        "| 文件 | 分层 | 角色 | 最近提交 | 提交号 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for rel, layer, role, date, sha in rows():
        if date == "缺失":
            missing.append(rel)
        lines.append(f"| `{rel}` | {layer} | {role} | {date} | `{sha}` |")
    lines.append("")
    if missing:
        lines.append("## 缺失文件")
        lines.append("")
        for rel in missing:
            lines.append(f"- `{rel}`")
        lines.append("")
    return "\n".join(lines), missing


def main(argv):
    write = "--write" in argv
    text, missing = render_markdown()
    if write:
        target = ROOT / "docs" / "核心文件索引.md"
        target.write_text(text, encoding="utf-8")
        print(f"写入 {target.relative_to(ROOT)}")
    else:
        print(text)
    if "--check" in argv and missing:
        print("核心文件缺失：%s" % ", ".join(missing), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
