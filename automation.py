# -*- coding: utf-8 -*-
"""v0.37 自动化规则引擎：目录监听、批处理队列、定时调度与回滚。

边界：
  - 只在本地文件系统内复制 / 移动，不删除源文件（移动是搬运，不是删除）；
  - 目标目录不能等于或位于源目录内，避免自我递归；
  - 同一规则用「路径 + 大小 + 修改时间」指纹去重，源文件改了才会再处理；
  - 不做云端调度，也不写 Windows 计划任务；应用关闭即停止定时器。
"""

import csv
import datetime
import os
import re
import shutil
import threading
import time
from pathlib import Path

from database import (AUTO_ACTIONS, AUTO_ITEM_STATUS, AUTO_RUN_STATUS,
                      RepositoryError, now_full)


class AutomationError(RuntimeError):
    pass


def _stamp(dt: datetime.datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def _parse_stamp(text: str):
    text = (text or "").strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def _ext_set(rule: dict) -> set:
    raw = rule.get("extensions") or ""
    if isinstance(raw, (list, tuple)):
        parts = [str(x) for x in raw]
    else:
        parts = str(raw).replace("，", ",").replace("；", ",").replace(
            ";", ",").replace(" ", ",").split(",")
    out = set()
    for p in parts:
        p = p.strip().lower()
        if not p:
            continue
        out.add(p if p.startswith(".") else "." + p)
    return out


def _contains_terms(rule: dict) -> list:
    raw = rule.get("name_contains") or ""
    if isinstance(raw, (list, tuple)):
        parts = [str(x) for x in raw]
    else:
        parts = str(raw).replace("，", ",").replace("；", ",").split(",")
    return [p.strip().lower() for p in parts if p.strip()]


def _fingerprint(path: Path, stat) -> str:
    return "%s|%d|%d" % (str(path).lower(), int(stat.st_size), int(stat.st_mtime_ns))


def _matches(rule: dict, path: Path, exts: set, terms: list, regex) -> bool:
    name = path.name
    if name.startswith("~$"):
        return False
    suffix = path.suffix.lower()
    if exts and suffix not in exts:
        return False
    if terms and not any(t in name.lower() for t in terms):
        return False
    if regex is not None and not regex.search(name):
        return False
    return True


def _unique_target(target: Path) -> Path:
    """同名不覆盖；冲突时在扩展名前加 _v2、_v3。"""
    if not target.exists():
        return target
    stem, suffix = target.stem, target.suffix
    for i in range(2, 1000):
        candidate = target.with_name("%s_v%d%s" % (stem, i, suffix))
        if not candidate.exists():
            return candidate
    raise AutomationError("同名文件过多，无法生成不冲突的目标名")


def validate_rule_paths(rule: dict) -> tuple:
    source = Path(rule.get("source_dir") or "")
    target = Path(rule.get("target_dir") or "")
    if not str(source) or not str(target):
        raise AutomationError("源目录与目标目录都不能为空")
    if not source.exists() or not source.is_dir():
        raise AutomationError("源目录不存在或不是文件夹：%s" % source)
    if source.resolve() == target.resolve():
        raise AutomationError("目标目录不能与源目录相同")
    if source.resolve() in target.resolve().parents:
        raise AutomationError("目标目录不能放在源目录里面")
    try:
        regex = re.compile(rule.get("regex")) if rule.get("regex") else None
    except re.error as e:
        raise AutomationError("正则表达式不合法：%s" % e)
    return source, target, regex


def scan(repo, rule: dict) -> dict:
    """扫描源目录，返回待处理清单；只读，不写任何文件。"""
    source, target, regex = validate_rule_paths(rule)
    exts = _ext_set(rule)
    terms = _contains_terms(rule)
    seen = repo.auto_seen_fingerprints(rule["id"])
    recursive = bool(rule.get("recursive"))
    max_files = int(rule.get("max_files") or 200)
    candidates, scanned, excluded, errors = [], 0, 0, []
    seen_count = 0

    if recursive:
        walker = os.walk(str(source), onerror=lambda e: errors.append(
            "%s：%s" % (getattr(e, "filename", source), getattr(e, "strerror", e))))
    else:
        def _flat(root):
            try:
                yield root, [], [f.name for f in Path(root).iterdir() if f.is_file()]
            except OSError as e:
                errors.append("%s：%s" % (root, e))
        walker = _flat(str(source))

    for root, _dirs, files in walker:
        for name in files:
            p = Path(root) / name
            scanned += 1
            if not _matches(rule, p, exts, terms, regex):
                excluded += 1
                continue
            try:
                st = p.stat()
                fp = _fingerprint(p, st)
            except OSError as e:
                errors.append("%s：%s" % (name, e))
                continue
            if fp in seen:
                seen_count += 1
                continue
            try:
                rel = p.relative_to(source)
            except ValueError:
                errors.append("%s：不在源目录下" % p)
                continue
            candidates.append({"source_path": str(p), "relative": str(rel),
                               "size": int(st.st_size), "mtime": int(st.st_mtime_ns),
                               "fingerprint": fp})
            if len(candidates) >= max_files:
                break
        if len(candidates) >= max_files:
            break

    candidates.sort(key=lambda x: x["source_path"].lower())
    total = sum(c["size"] for c in candidates)
    return {"source": str(source), "target": str(target), "candidates": candidates,
            "scanned": scanned, "excluded": excluded, "seen": seen_count,
            "total_bytes": total, "errors": errors}


def preview(repo, rule: dict) -> dict:
    result = scan(repo, rule)
    result["matched"] = len(result["candidates"])
    return result


def run(repo, rule: dict, trigger="手动", cancel_event=None, progress=None) -> dict:
    """执行一次规则：开始即落运行记录，逐文件写条目，结束写汇总。

    单个文件失败不中断整批；取消时把剩余项记为跳过。返回运行摘要。
    """
    run_id = repo.start_auto_run(rule["id"], trigger)
    items, done, skipped, failed, moved_bytes = [], 0, 0, 0, 0
    scanned = matched = 0
    message = ""
    status = "完成"
    try:
        scan_result = scan(repo, rule)
        scanned = scan_result["scanned"]
        candidates = scan_result["candidates"]
        matched = len(candidates)
        target_dir = Path(scan_result["target"])
        source_dir = Path(scan_result["source"])
        for cand in candidates:
            if cancel_event is not None and cancel_event.is_set():
                items.append(dict(cand, target_path="", status="跳过",
                                  error="用户取消，未处理"))
                skipped += 1
                continue
            src = Path(cand["source_path"])
            dst = _unique_target(target_dir / Path(cand["relative"]))
            try:
                dst.parent.mkdir(parents=True, exist_ok=True)
                if rule.get("action") == "移动":
                    shutil.move(str(src), str(dst))
                else:
                    shutil.copy2(str(src), str(dst))
                if not dst.exists():
                    raise AutomationError("目标文件未生成")
                items.append(dict(cand, target_path=str(dst), status="完成", error=""))
                done += 1
                moved_bytes += int(cand["size"])
            except Exception as e:
                items.append(dict(cand, target_path=str(dst), status="失败",
                                  error="%s：%s" % (type(e).__name__, e)))
                failed += 1
            if progress:
                try:
                    progress(len(items), matched)
                except Exception:
                    pass
        seen_items = [it for it in items if it["status"] == "完成"]
        if seen_items:
            repo.mark_auto_seen(rule["id"], seen_items)
        if cancel_event is not None and cancel_event.is_set():
            status = "已取消"
            message = "运行被用户取消；已完成 %d 个，剩余未处理。" % done
        elif failed and done:
            status = "部分失败"
        elif failed:
            status = "失败"
        scan_errors = scan_result.get("errors") or []
        if scan_errors:
            message = "扫描告警：%s" % "；".join(scan_errors[:3])
        if not candidates:
            message = message or "没有需要处理的新文件。"
    except Exception as e:
        status = "失败"
        message = "%s：%s" % (type(e).__name__, e)
    summary = {"run_id": run_id, "rule_id": rule["id"], "status": status,
               "scanned": scanned, "matched": matched, "done": done,
               "skipped": skipped, "failed": failed, "bytes": moved_bytes,
               "message": message}
    try:
        if items:
            repo.add_auto_items(run_id, items)
        repo.finish_auto_run(run_id, summary)
        fresh = repo.get_auto_rule(rule["id"])
        if fresh:
            now = datetime.datetime.now()
            repo.update_auto_rule_clock(rule["id"], _stamp(now),
                                        next_run_at(fresh, now))
    except RepositoryError as e:
        summary["message"] = "%s（写库失败：%s）" % (message, e)
    return summary


def rollback(repo, run_id) -> dict:
    """回滚一次已完成运行：复制删产物，移动搬回源目录。

    目标文件若已被改动（大小不一致）则跳过，不删除用户后来改过的文件。
    """
    runs = [r for r in repo.list_all_auto_runs() if int(r["id"]) == int(run_id)]
    if not runs:
        raise AutomationError("运行记录不存在")
    run = runs[0]
    if run["status"] == "运行中":
        raise AutomationError("运行尚未结束，不能回滚")
    if run["status"] in ("已回滚", "回滚部分失败") or run["status"] == "已取消":
        raise AutomationError("这次运行已经回滚或已取消")
    items = repo.list_auto_items(run_id)
    rule = repo.get_auto_rule(run["rule_id"])
    rolled, failed, errors = [], 0, []
    for it in reversed(items):
        if it["status"] != "完成":
            continue
        src = Path(it["source_path"])
        dst = Path(it["target_path"]) if it.get("target_path") else None
        try:
            if dst is None or not dst.exists():
                errors.append("%s：目标文件已不在，视为已回滚" % it["source_path"])
                rolled.append(it)
                continue
            if rule.get("action") == "移动":
                back = src
                if back.exists():
                    back = _unique_target(back.with_name(
                        "%s_restored%s" % (back.stem, back.suffix)))
                back.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(dst), str(back))
            else:
                if int(dst.stat().st_size) != int(it.get("size") or 0):
                    raise AutomationError("目标文件大小已变，可能被改动，未删除")
                dst.unlink()
            rolled.append(it)
        except Exception as e:
            failed += 1
            errors.append("%s：%s" % (it["source_path"], e))
    fps = [it.get("fingerprint") for it in rolled if it.get("fingerprint")]
    if fps:
        repo.remove_auto_seen(rule["id"], fps)
    status = "回滚部分失败" if failed else "已回滚"
    message = ("回滚 %d 个，失败 %d 个。" % (len(rolled), failed))
    if errors:
        message += " " + "；".join(errors[:3])
    repo.mark_auto_rollback(run_id, [it["id"] for it in rolled], status, message)
    return {"run_id": run_id, "status": status, "rolled": len(rolled),
            "failed": failed, "message": message}


def next_run_at(rule: dict, base: datetime.datetime) -> str:
    kind = rule.get("schedule_kind") or "手动"
    if kind == "手动" or not rule.get("enabled", True):
        return ""
    if kind == "间隔":
        minutes = max(1, int(rule.get("interval_min") or 60))
        return _stamp(base + datetime.timedelta(minutes=minutes))
    if kind == "每天":
        try:
            hour, minute = [int(x) for x in (rule.get("daily_time") or "08:00").split(":")]
        except (ValueError, AttributeError):
            hour, minute = 8, 0
        candidate = base.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if candidate <= base:
            candidate += datetime.timedelta(days=1)
        return _stamp(candidate)
    return ""


def due_rules(repo, now=None) -> list:
    now = now or datetime.datetime.now()
    due = []
    for rule in repo.list_all_auto_rules():
        if not rule.get("enabled") or rule.get("schedule_kind") == "手动":
            continue
        next_dt = _parse_stamp(rule.get("next_run") or "")
        if next_dt is None:
            next_text = next_run_at(rule, now)
            repo.update_auto_rule_clock(rule["id"], rule.get("last_run") or "", next_text)
            continue
        if next_dt <= now:
            due.append(rule)
    due.sort(key=lambda r: r.get("next_run") or "")
    return due


def tick(repo, now=None, max_runs=2, cancel_event=None, progress=None) -> list:
    """调度一拍：最多处理 max_runs 条到期规则，剩余留到下一拍。"""
    now = now or datetime.datetime.now()
    results = []
    for rule in due_rules(repo, now)[:max_runs]:
        result = run(repo, rule, trigger="定时", cancel_event=cancel_event,
                     progress=progress)
        repo.update_auto_rule_clock(rule["id"], _stamp(now),
                                    next_run_at(rule, now))
        results.append(result)
    return results


def simulate_week(repo, start=None, days=7, step_min=5, feeder=None,
                  cancel_event=None) -> dict:
    """用虚拟时钟跑满若干天，验证定时规则不重不漏；不等待真实时间。"""
    start = start or datetime.datetime.now().replace(second=0, microsecond=0)
    steps = int((days * 24 * 60) / max(1, step_min))
    runs = done = failed = 0
    last_day = None
    for i in range(steps + 1):
        now = start + datetime.timedelta(minutes=i * step_min)
        if feeder is not None and now.day != last_day:
            last_day = now.day
            try:
                feeder(now)
            except Exception:
                pass
        for result in tick(repo, now=now, max_runs=4, cancel_event=cancel_event):
            runs += 1
            done += result.get("done", 0)
            failed += result.get("failed", 0)
    return {"days": days, "steps": steps + 1, "runs": runs,
            "done": done, "failed": failed}


def export_runbook(repo, project_id, out_dir) -> dict:
    """导出自动化运行台账：规则 CSV、运行 CSV、条目 CSV 与 Markdown 摘要。"""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rules = repo.list_auto_rules(project_id)
    runs = repo.list_auto_runs(project_id, limit=200)
    items = []
    for run in runs:
        items.extend(repo.list_auto_items(run["id"]))
    files = []
    rule_csv = out / "自动化规则.csv"
    with open(rule_csv, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["规则", "源目录", "目标目录", "动作", "过滤", "调度", "状态",
                    "上次运行", "下次运行"])
        for r in rules:
            filt = ", ".join(x for x in [
                r.get("extensions") or "", r.get("name_contains") or "",
                r.get("regex") or ""] if x)
            sched = r.get("schedule_kind") or "手动"
            if sched == "间隔":
                sched += " %d 分钟" % int(r.get("interval_min") or 60)
            elif sched == "每天":
                sched += " %s" % (r.get("daily_time") or "08:00")
            w.writerow([r["name"], r["source_dir"], r["target_dir"],
                        r["action"], filt, sched,
                        "启用" if r.get("enabled") else "停用",
                        r.get("last_run") or "", r.get("next_run") or ""])
    files.append(rule_csv)
    run_csv = out / "自动化运行.csv"
    with open(run_csv, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["运行", "规则", "触发", "状态", "开始", "结束", "扫描",
                    "匹配", "完成", "跳过", "失败", "字节", "说明"])
        for r in runs:
            w.writerow([r["id"], r["rule_id"], r["trigger"], r["status"],
                        r["started_at"], r["finished_at"], r["scanned"],
                        r["matched"], r["done"], r["skipped"], r["failed"],
                        r["bytes"], r.get("message") or ""])
    files.append(run_csv)
    item_csv = out / "自动化条目.csv"
    with open(item_csv, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["运行", "源文件", "目标文件", "大小", "状态", "错误", "指纹"])
        for it in items:
            w.writerow([it["run_id"], it["source_path"], it["target_path"],
                        it["size"], it["status"], it.get("error") or "",
                        it.get("fingerprint") or ""])
    files.append(item_csv)
    summary = out / "自动化运行摘要.md"
    total_runs = len(runs)
    ok_runs = len([r for r in runs if r["status"] == "完成"])
    total_done = sum(int(r.get("done") or 0) for r in runs)
    total_failed = sum(int(r.get("failed") or 0) for r in runs)
    enabled = len([r for r in rules if r.get("enabled")])
    lines = ["# 自动化运行摘要", "",
             "- 规则：%d 条，启用 %d 条" % (len(rules), enabled),
             "- 运行：%d 次，完成 %d 次" % (total_runs, ok_runs),
             "- 文件：完成 %d 个，失败 %d 个" % (total_done, total_failed),
             "", "## 规则", ""]
    for r in rules:
        lines.append("- **%s**：%s → %s（%s，%s）" % (
            r["name"], r["source_dir"], r["target_dir"], r["action"],
            "启用" if r.get("enabled") else "停用"))
    lines += ["", "## 最近运行", ""]
    for r in runs[:20]:
        lines.append("- #%s %s · %s · 完成 %s / 失败 %s · %s" % (
            r["id"], r.get("started_at"), r["status"], r.get("done"),
            r.get("failed"), r.get("message") or "—"))
    summary.write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
    files.append(summary)
    return {"dir": str(out), "files": [str(p) for p in files],
            "runs": total_runs, "rules": len(rules)}


class AutoScheduler:
    """应用内后台调度器：默认 20 秒一拍，只跑到期规则，关闭应用即停。"""

    def __init__(self, db_path, tick_seconds=20):
        self.db_path = str(db_path)
        self.tick_seconds = max(5, int(tick_seconds))
        self._stop = threading.Event()
        self._thread = None
        self.dirty = threading.Event()
        self.last_tick = ""
        self.last_results = []
        self.last_error = ""

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="auto-scheduler",
                                        daemon=True)
        self._thread.start()

    def stop(self, timeout=3):
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=timeout)

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def _loop(self):
        # 启动后先等 5 秒，避开主窗口首帧与数据库初始化。
        if self._stop.wait(5):
            return
        while not self._stop.is_set():
            try:
                from database import LocalRepository
                repo = LocalRepository(Path(self.db_path))
                results = tick(repo, max_runs=2)
                self.last_results = results
                self.last_tick = now_full()
                self.last_error = ""
                if results:
                    self.dirty.set()
            except Exception as e:
                self.last_error = "%s：%s" % (type(e).__name__, e)
            if self._stop.wait(self.tick_seconds):
                return
