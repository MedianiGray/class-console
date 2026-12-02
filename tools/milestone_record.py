# -*- coding: utf-8 -*-
"""里程碑核心文件自动记账。

只在明确判定“这份文件达到里程碑”时调用，不做全仓库自动提交：
- 只暂存命令行点名的核心文件，以及自动刷新的核心文件索引；
- 暂存区已有别的改动、分支不是 main、仓库处于合并中时，直接拒绝；
- 提交前先跑核心文件存在性检查，提交信息统一以 `milestone:` 开头；
- 提交后默认推送到 GitHub `origin/main`，推送失败会保留本地提交并如实报错。

用法：
    python tools/milestone_record.py \
        --files docs/能力证据矩阵.md docs/核心文件与环境指引.md \
        --message "能力证据与跨环境口径收口" \
        --reason "0.42.6 发布后首次把测试、实机、试用分档并落到核心文件机制"
"""

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

import core_files  # noqa: E402


class MilestoneError(RuntimeError):
    pass


def git(*args, check=True):
    proc = subprocess.run(
        ["git", "-c", "core.quotepath=false", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if check and proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        raise MilestoneError(detail or "git %s 失败" % " ".join(args))
    return proc


def normalize(paths):
    root = ROOT.resolve()
    out = []
    for raw in paths:
        path = Path(raw)
        if not path.is_absolute():
            path = ROOT / path
        resolved = path.resolve()
        try:
            rel = resolved.relative_to(root)
        except ValueError:
            raise MilestoneError("文件不在仓库内：%s" % raw)
        if not resolved.is_file():
            raise MilestoneError("文件不存在或不是普通文件：%s" % raw)
        out.append(rel.as_posix())
    return out


def ensure_repo_state(allow_branch=False):
    top = git("rev-parse", "--show-toplevel").stdout.strip()
    if Path(top).resolve() != ROOT.resolve():
        raise MilestoneError("当前脚本不在 Git 仓库根目录：%s" % top)

    branch = git("symbolic-ref", "--short", "-q", "HEAD", check=False)
    if branch.returncode != 0:
        raise MilestoneError("当前是 detached HEAD，请先切回 main")
    current = branch.stdout.strip()
    if current != "main" and not allow_branch:
        raise MilestoneError("当前分支是 %s，里程碑记账只允许在 main 上执行" % current)

    git_dir = Path(git("rev-parse", "--git-dir").stdout.strip())
    if (git_dir / "MERGE_HEAD").exists():
        raise MilestoneError("仓库处于合并中，先处理完合并再记账")

    staged = git("diff", "--cached", "--name-only").stdout.splitlines()
    if staged:
        raise MilestoneError(
            "暂存区已有别的改动，拒绝把无关内容混进里程碑提交：%s" % ", ".join(staged)
        )


def ensure_core(paths, allow_non_core):
    core = {rel for rel, _layer, _role in core_files.CORE}
    outside = [rel for rel in paths if rel not in core]
    if outside and not allow_non_core:
        raise MilestoneError(
            "以下文件未登记为核心文件，先补进 tools/core_files.py 的 CORE 清单：%s"
            % ", ".join(outside)
        )


def check_core_files():
    proc = subprocess.run(
        [sys.executable, "tools/core_files.py", "--check"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        raise MilestoneError("核心文件检查未通过：\n%s" % detail)


def refresh_index():
    proc = subprocess.run(
        [sys.executable, "tools/core_files.py", "--write"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        raise MilestoneError("核心文件索引刷新失败：\n%s" % detail)


def changed_for(paths):
    proc = git("status", "--porcelain", "--", *paths)
    return bool(proc.stdout.strip())


def main(argv=None):
    parser = argparse.ArgumentParser(description="把里程碑核心文件记进 Git 并推到 GitHub")
    parser.add_argument("--files", nargs="+", required=True, help="本次达到里程碑的核心文件")
    parser.add_argument("--message", required=True, help="一句话说明这次里程碑")
    parser.add_argument("--reason", default="核心文件达到里程碑", help="判定依据，写进提交正文")
    parser.add_argument("--no-push", action="store_true", help="只本地提交，不推 GitHub")
    parser.add_argument("--dry-run", action="store_true", help="只检查并打印计划，不提交")
    parser.add_argument(
        "--allow-non-core",
        action="store_true",
        help="允许未登记文件（默认拒绝；仅限临时排障）",
    )
    parser.add_argument(
        "--allow-branch",
        action="store_true",
        help="允许在非 main 分支提交（仅限分支演练；仍推送到 origin/main）",
    )
    args = parser.parse_args(argv)

    try:
        ensure_repo_state(args.allow_branch)
        paths = normalize(args.files)
        ensure_core(paths, args.allow_non_core)
        check_core_files()

        if args.dry_run:
            print("将记账的核心文件：")
            for rel in paths:
                print("  - %s" % rel)
            print("提交信息：milestone: %s" % args.message)
            print("推送目标：origin/main" if not args.no_push else "推送：跳过（--no-push）")
            return 0

        if not changed_for(paths):
            print("指定文件没有可提交改动，跳过。")
            return 0

        git("add", "--", *paths)
        staged = git("diff", "--cached", "--name-only").stdout.splitlines()
        allowed = set(paths)
        unexpected = [rel for rel in staged if rel not in allowed]
        if unexpected:
            raise MilestoneError(
                "暂存区出现未预期文件，已停止提交：%s" % ", ".join(unexpected)
            )

        diff_check = git("diff", "--cached", "--quiet", check=False)
        if diff_check.returncode == 0:
            print("暂存区没有差异，跳过。")
            return 0

        body = [
            "里程碑核心文件：",
            *["- %s" % rel for rel in paths],
            "",
            "判定依据：%s" % args.reason,
            "",
            "由 tools/milestone_record.py 记账。",
        ]
        git("commit", "-m", "milestone: %s" % args.message, "-m", "\n".join(body))
        sha = git("rev-parse", "--short", "HEAD").stdout.strip()
        print("已提交 %s：milestone: %s" % (sha, args.message))

        refresh_index()
        if changed_for(["docs/核心文件索引.md"]):
            git("add", "--", "docs/核心文件索引.md")
            git(
                "commit",
                "-m",
                "docs: 刷新核心文件索引（milestone: %s）" % args.message,
            )
            index_sha = git("rev-parse", "--short", "HEAD").stdout.strip()
            print("已提交 %s：刷新核心文件索引" % index_sha)

        if not args.no_push:
            proc = git("push", "origin", "HEAD:main", check=False)
            if proc.returncode != 0:
                detail = (proc.stderr or proc.stdout).strip()
                raise MilestoneError(
                    "本地提交 %s 已生成，但推送到 GitHub 失败：\n%s\n"
                    "处理网络或凭据后执行：git push origin HEAD:main" % (sha, detail)
                )
            print("已推送到 origin/main。")
        return 0
    except MilestoneError as exc:
        print("里程碑记账未完成：%s" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
