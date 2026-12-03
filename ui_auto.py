# -*- coding: utf-8 -*-
"""v0.37 自动化工作台：规则、批处理队列、运行回滚与定时值守。"""

import datetime
import os
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import automation as au
from database import AUTO_ACTIONS, AUTO_SCHEDULES
from theme import C, FONT


def _size_text(n):
    try:
        n = int(n)
    except (TypeError, ValueError):
        return "—"
    if n < 1024:
        return "%d B" % n
    if n < 1024 * 1024:
        return "%.1f KB" % (n / 1024.0)
    return "%.1f MB" % (n / 1048576.0)


def _relative(path, root):
    """表格里只留相对位置，避免每行都以同一段长路径开头。"""
    if not path:
        return "—"
    try:
        p = str(path)
        if root:
            rel = os.path.relpath(p, str(root))
            if rel and not rel.startswith("..") and not os.path.isabs(rel):
                return rel
        return os.path.basename(p)
    except (OSError, ValueError):
        return os.path.basename(str(path))


def _path_text(path, limit=18):
    """规则表里的路径只留末两级，避免整列都是同一段前缀。"""
    p = str(path or "")
    if not p:
        return "—"
    if len(p) <= limit:
        return p
    try:
        parts = Path(p).parts
        tail = str(Path(*parts[-2:])) if len(parts) > 2 else Path(p).name
        s = "%s\\…\\%s" % (parts[0], tail)
        if len(s) <= limit:
            return s
        s = "…\\" + tail
        return s if len(s) <= limit else s[:limit - 1] + "…"
    except (OSError, ValueError):
        return p if len(p) <= limit else p[:limit - 1] + "…"


def _time_text(value):
    """规则表只到分钟；秒留给运行台账，避免把「上次 / 下次」挤断。"""
    if not value:
        return "—"
    s = str(value)
    return s[:16] if len(s) >= 19 and s[4] == "-" and s[13] == ":" else s


def _schedule_text(rule):
    kind = rule.get("schedule_kind") or "手动"
    if kind == "间隔":
        return "每 %d 分钟" % int(rule.get("interval_min") or 60)
    if kind == "每天":
        return "每天 %s" % (rule.get("daily_time") or "08:00")
    return "手动"


class AutoView(ttk.Frame):
    PERM = "auto:run"
    RULE_COLS = ("name", "source", "target", "action", "schedule", "enabled", "last", "next")
    RULE_HEADS = {"name": "规则", "source": "源目录", "target": "目标目录",
                  "action": "动作", "schedule": "调度", "enabled": "状态",
                  "last": "上次运行", "next": "下次运行"}
    RULE_WIDTHS = {"name": 110, "source": 172, "target": 172, "action": 42,
                   "schedule": 84, "enabled": 44, "last": 128, "next": 128}
    QUEUE_COLS = ("file", "size", "state")
    QUEUE_HEADS = {"file": "文件", "size": "大小", "state": "状态"}
    QUEUE_WIDTHS = {"file": 560, "size": 64, "state": 64}
    RUN_COLS = ("id", "time", "trigger", "status", "done", "failed", "bytes", "message")
    RUN_HEADS = {"id": "运行", "time": "开始", "trigger": "触发", "status": "状态",
                 "done": "完成", "failed": "失败", "bytes": "字节", "message": "说明"}
    RUN_WIDTHS = {"id": 44, "time": 140, "trigger": 42, "status": 70,
                  "done": 44, "failed": 44, "bytes": 68, "message": 300}
    ITEM_COLS = ("file", "size", "state", "error")
    ITEM_HEADS = {"file": "文件", "size": "大小", "state": "条目", "error": "错误"}
    ITEM_WIDTHS = {"file": 420, "size": 60, "state": 56, "error": 300}
    NEXT_COLS = ("no", "time", "kind")
    NEXT_HEADS = {"no": "序", "time": "预计时间", "kind": "调度"}
    NEXT_WIDTHS = {"no": 40, "time": 170, "kind": 220}

    def __init__(self, master, repo, window):
        super().__init__(master)
        self.repo = repo
        self.window = window
        self.current_pid = None
        self.project_map = {}
        self.rules = []
        self.runs = []
        self.preview = None
        self.preview_rule_id = None
        self.buttons = []
        self.rule_buttons = []
        self.run_buttons = []
        self._work = None
        self._alive = True
        self.last_export = ""
        self.cancel_event = None
        self._sched_after = None
        self._build()
        self.bind("<Destroy>", self._on_destroy)

    def _build(self):
        style = ttk.Style(self)
        style.configure("Section.TLabel", font=(FONT, 10, "bold"),
                        background=C["bg"], foreground=C["text"])
        top = ttk.Frame(self)
        top.pack(fill="x", padx=18, pady=(0, 6))
        ttk.Label(top, text="项目", style="Muted.TLabel").grid(row=0, column=0, sticky="w")
        self.project_var = tk.StringVar(value="")
        self.project_cb = ttk.Combobox(top, textvariable=self.project_var,
                                       state="readonly", width=46)
        self.project_cb.grid(row=0, column=1, sticky="w", padx=(8, 8))
        self.project_cb.bind("<<ComboboxSelected>>", lambda e: self._on_project())
        # 留引用：实机点击证据要按真实坐标点这个按钮
        self.btn_new = ttk.Button(top, text="新建项目", style="Accent.TButton",
                                  command=lambda: self.project_dialog(None))
        self.btn_new.grid(row=0, column=2, padx=2)
        self.btn_edit = ttk.Button(top, text="编辑", style="Ghost.TButton",
                                   command=lambda: self.project_dialog("edit"))
        self.btn_edit.grid(row=0, column=3, padx=2)
        ttk.Button(top, text="刷新", style="Ghost.TButton",
                   command=self.refresh).grid(row=0, column=4, padx=(2, 4))
        self.project_hint = ttk.Label(top, text="", style="Muted.TLabel")
        self.project_hint.grid(row=1, column=1, sticky="w",
                               padx=(8, 0), pady=(4, 0))
        self.summary = ttk.Label(top, text="", style="Muted.TLabel")
        self.summary.grid(row=1, column=2, columnspan=3, sticky="e", pady=(4, 0))
        top.columnconfigure(1, weight=1)

        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=18, pady=(0, 4))
        self.tab_rules = ttk.Frame(self.nb)
        self.tab_queue = ttk.Frame(self.nb)
        self.tab_runs = ttk.Frame(self.nb)
        self.tab_sched = ttk.Frame(self.nb)
        self.nb.add(self.tab_rules, text="规则 / 预演")
        self.nb.add(self.tab_queue, text="批处理队列")
        self.nb.add(self.tab_runs, text="运行 / 回滚")
        self.nb.add(self.tab_sched, text="定时 / 值守")
        self._build_rules()
        self._build_queue()
        self._build_runs()
        self._build_sched()
        self.after(50, self.refresh)

    def _mk_tree(self, parent, cols, heads, widths, height=6, expand=True):
        wrap = ttk.Frame(parent)
        wrap.pack(fill="both" if expand else "x", expand=expand,
                  padx=14, pady=(6, 0))
        tree = ttk.Treeview(wrap, columns=cols, show="headings",
                            selectmode="browse", height=height)
        for c in cols:
            tree.heading(c, text=heads[c], anchor="w")
            tree.column(c, width=widths[c], anchor="w",
                        stretch=(c in ("target", "message", "error", "relative", "file")))
        tree.tag_configure("zebra", background=C["zebra"])
        tree.tag_configure("green", foreground=C["green"])
        tree.tag_configure("orange", foreground=C["orange"])
        tree.tag_configure("red", foreground=C["red"])
        ysb = ttk.Scrollbar(wrap, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=ysb.set)
        tree.pack(side="left", fill="both", expand=True)
        ysb.pack(side="right", fill="y")
        return tree

    def _button(self, parent, text, cmd, style="Ghost.TButton", track=None):
        btn = ttk.Button(parent, text=text, style=style, command=cmd)
        btn.pack(side="left", padx=(0, 6))
        (track if track is not None else self.buttons).append(btn)
        return btn

    # ---------- 规则 / 预演 ----------
    def _build_rules(self):
        hint = ttk.Frame(self.tab_rules)
        hint.pack(fill="x", padx=14, pady=(8, 0))
        ttk.Label(hint, text="规则列表", style="Section.TLabel").pack(side="left")
        self.rule_detail = ttk.Label(hint, text="先新建规则，再预演目录。", style="Muted.TLabel")
        self.rule_detail.pack(side="left", padx=(10, 0))
        self.rule_footer = ttk.Label(hint, text="", style="Muted.TLabel")
        self.rule_footer.pack(side="right")

        bar = ttk.Frame(self.tab_rules)
        bar.pack(side="bottom", fill="x", padx=14, pady=(6, 10))
        btns = ttk.Frame(bar)
        btns.pack(fill="x")
        self._button(btns, "新建规则", self.rule_dialog, "Accent.TButton", self.rule_buttons)
        self._button(btns, "预演目录", self.preview_rule)
        self._button(btns, "立即运行", self.run_rule)
        self.btn_more = ttk.Button(btns, text="更多操作", style="Ghost.TButton",
                                   command=self._open_rule_menu)
        self.btn_more.pack(side="left", padx=(0, 6))
        self.rule_buttons.append(self.btn_more)

        self.rule_tree = self._mk_tree(self.tab_rules, self.RULE_COLS,
                                       self.RULE_HEADS, self.RULE_WIDTHS, height=7)
        self.rule_tree.bind("<<TreeviewSelect>>", lambda e: self._on_rule_select())
        self.rule_tree.bind("<Double-1>", lambda e: self.rule_dialog("edit"))

    def _open_rule_menu(self):
        menu = tk.Menu(self, tearoff=0, font=(FONT, 9))
        menu.add_command(label="编辑规则", command=lambda: self.rule_dialog("edit"))
        menu.add_command(label="启用 / 停用", command=self.toggle_rule)
        menu.add_separator()
        menu.add_command(label="打开源目录", command=lambda: self.open_rule_dir("source"))
        menu.add_command(label="打开目标目录", command=lambda: self.open_rule_dir("target"))
        menu.add_separator()
        menu.add_command(label="删除规则", command=self.remove_rule)
        try:
            x = self.btn_more.winfo_rootx()
            y = self.btn_more.winfo_rooty() + self.btn_more.winfo_height() + 2
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()

    # ---------- 队列 ----------
    def _build_queue(self):
        head = ttk.Frame(self.tab_queue)
        head.pack(fill="x", padx=14, pady=(8, 0))
        ttk.Label(head, text="预演结果", style="Section.TLabel").pack(side="left")
        self.queue_rule = ttk.Label(head, text="尚未预演", style="Muted.TLabel")
        self.queue_rule.pack(side="left", padx=(10, 0))
        self.queue_stats = ttk.Label(head, text="", style="Muted.TLabel")
        self.queue_stats.pack(side="right")

        status = ttk.Frame(self.tab_queue)
        status.pack(fill="x", padx=14, pady=(6, 0))
        self.progress = ttk.Progressbar(status, maximum=100, value=0, length=200)
        self.progress.pack(side="left")
        self.progress_label = ttk.Label(status, text="就绪",
                                        style="Muted.TLabel")
        self.progress_label.pack(side="left", padx=(10, 0))

        bar = ttk.Frame(self.tab_queue)
        bar.pack(side="bottom", fill="x", padx=14, pady=(6, 10))
        ttk.Button(bar, text="重新预演", style="Accent.TButton",
                   command=self.preview_rule).pack(side="left", padx=(0, 6))
        ttk.Button(bar, text="运行队列", style="Accent.TButton",
                   command=self.run_rule).pack(side="left", padx=(0, 6))
        self.btn_cancel = ttk.Button(bar, text="取消运行", style="Ghost.TButton",
                                     command=self.cancel_run, state="disabled")
        self.btn_cancel.pack(side="left", padx=(0, 6))
        self.queue_footer = ttk.Label(bar, text="预演只读，不会移动或复制任何文件。",
                                      style="Muted.TLabel")
        self.queue_footer.pack(side="right")

        self.queue_tree = self._mk_tree(self.tab_queue, self.QUEUE_COLS,
                                        self.QUEUE_HEADS, self.QUEUE_WIDTHS, height=11)

    # ---------- 运行 ----------
    def _build_runs(self):
        head = ttk.Frame(self.tab_runs)
        head.pack(fill="x", padx=14, pady=(8, 0))
        ttk.Label(head, text="运行记录", style="Section.TLabel").pack(side="left")
        self.run_detail = ttk.Label(head, text="先选一条运行查看逐文件条目。", style="Muted.TLabel")
        self.run_detail.pack(side="left", padx=(10, 0))

        bar = ttk.Frame(self.tab_runs)
        bar.pack(side="bottom", fill="x", padx=14, pady=(4, 8))
        self._button(bar, "回滚选中运行", self.rollback_run, "Accent.TButton", self.run_buttons)
        self._button(bar, "导出运行台账", self.export_book, "Accent.TButton")
        self._button(bar, "打开台账目录", self.open_export)
        ttk.Button(bar, text="刷新", style="Ghost.TButton",
                   command=self.refresh_runs).pack(side="left", padx=(0, 6))
        self.run_footer = ttk.Label(bar, text="回滚只处理本次运行中「完成」的条目。",
                                    style="Muted.TLabel")
        self.run_footer.pack(side="right")

        self.run_tree = self._mk_tree(self.tab_runs, self.RUN_COLS,
                                      self.RUN_HEADS, self.RUN_WIDTHS, height=4,
                                      expand=False)
        self.run_tree.bind("<<TreeviewSelect>>", lambda e: self._fill_items())

        sub = ttk.Frame(self.tab_runs)
        sub.pack(fill="both", expand=True, padx=14, pady=(6, 0))
        self.item_tree = self._mk_tree(sub, self.ITEM_COLS,
                                       self.ITEM_HEADS, self.ITEM_WIDTHS, height=6)

    # ---------- 定时 ----------
    def _build_sched(self):
        card = tk.Frame(self.tab_sched, bg=C["card"], highlightthickness=1,
                        highlightbackground=C["line"])
        card.pack(fill="x", padx=14, pady=(8, 4))
        inner = ttk.Frame(card)
        inner.pack(fill="x", padx=12, pady=8)
        ttk.Label(inner, text="应用内后台调度", style="Section.TLabel").grid(
            row=0, column=0, sticky="w", padx=(0, 18))
        self.sched_state = ttk.Label(inner, text="未启动", style="Muted.TLabel")
        self.sched_state.grid(row=0, column=1, sticky="w", padx=(0, 18))
        self.sched_tick = ttk.Label(inner, text="", style="Muted.TLabel")
        self.sched_tick.grid(row=0, column=2, sticky="w", padx=(0, 18))
        self.sched_last = ttk.Label(inner, text="", style="Muted.TLabel")
        self.sched_last.grid(row=0, column=3, sticky="w", padx=(0, 18))
        self.sched_error = ttk.Label(inner, text="", style="Muted.TLabel")
        self.sched_error.grid(row=0, column=4, sticky="w")
        inner.columnconfigure(4, weight=1)

        bar = ttk.Frame(self.tab_sched)
        bar.pack(fill="x", padx=14, pady=(4, 4))
        ttk.Button(bar, text="启动后台调度", style="Accent.TButton",
                   command=self.start_scheduler).pack(side="left", padx=(0, 6))
        ttk.Button(bar, text="停止后台调度", style="Ghost.TButton",
                   command=self.stop_scheduler).pack(side="left", padx=(0, 6))
        ttk.Button(bar, text="关闭即停说明", style="Ghost.TButton",
                   command=self.scheduler_help).pack(side="left", padx=(0, 6))
        self.btn_preview_next = ttk.Button(bar, text="预检未来 8 次", style="Ghost.TButton",
                                           command=self.preview_next)
        self.btn_preview_next.pack(side="left", padx=(0, 6))

        ttk.Label(self.tab_sched, text="未来运行时间（按所选规则的调度推算）",
                  style="Muted.TLabel").pack(anchor="w", padx=14, pady=(6, 0))
        self.next_footer = ttk.Label(self.tab_sched, text="", style="Muted.TLabel")
        self.next_footer.pack(side="bottom", anchor="w", padx=14, pady=(4, 10))
        self.next_tree = self._mk_tree(self.tab_sched, self.NEXT_COLS,
                                       self.NEXT_HEADS, self.NEXT_WIDTHS, height=8)

    # ---------- 项目 ----------
    def refresh(self, select_pid=None):
        try:
            projects = self.repo.list_projects("auto")
        except Exception:
            projects = []
        self.project_map = {}
        labels = []
        for p in projects:
            base = "%s（%s）" % (p.get("name") or "未命名", p.get("status") or "")
            label = base
            if label in self.project_map:
                label = "%s #%d" % (base, p["id"])
            self.project_map[label] = p["id"]
            labels.append(label)
        self.project_cb["values"] = labels
        ids = [p["id"] for p in projects]
        wanted = select_pid if select_pid in ids else self.current_pid
        if wanted not in ids:
            wanted = ids[0] if ids else None
        if wanted is None:
            self.project_var.set("")
            self.current_pid = None
            self._load_project(None)
            self.summary.configure(text="还没有自动化项目")
            self.project_hint.configure(text="新建项目，定义一条「源目录 → 目标目录」规则，再预演。")
            return
        label = [k for k, v in self.project_map.items() if v == wanted][0]
        self.project_var.set(label)
        self.current_pid = wanted
        self._load_project(wanted)

    def _on_project(self):
        self.current_pid = self.project_map.get(self.project_var.get())
        self._load_project(self.current_pid)

    def _load_project(self, pid):
        state = "normal" if pid else "disabled"
        for btn in self.buttons + self.rule_buttons + self.run_buttons:
            try:
                btn.configure(state=state)
            except tk.TclError:
                pass
        for tree in (self.rule_tree, self.run_tree, self.item_tree,
                     self.queue_tree, self.next_tree):
            tree.delete(*tree.get_children())
        self.rules, self.runs, self.preview = [], [], None
        self.preview_rule_id = None
        self.queue_rule.configure(text="尚未预演")
        self.queue_stats.configure(text="")
        self.progress.configure(value=0)
        self.progress_label.configure(text="就绪，尚未运行")
        self.rule_detail.configure(text="先新建规则，再预演目录。")
        self.run_detail.configure(text="先选一条运行查看逐文件条目。")
        self.next_footer.configure(text="")
        if pid is None:
            self.rule_footer.configure(text="")
            self.run_footer.configure(text="")
            return
        project = self.repo.find_project(pid)
        if project is None:
            return
        self.rules = self.repo.list_auto_rules(pid)
        self.runs = self.repo.list_auto_runs(pid, limit=60)
        self._fill_rules()
        self._fill_runs()
        enabled = len([r for r in self.rules if r.get("enabled")])
        self.summary.configure(text="%d 条规则 · %d 条启用 · %d 次运行" % (
            len(self.rules), enabled, len(self.runs)))
        self.project_hint.configure(text="%s · %s · 源目录 %s" % (
            project.get("stage"), project.get("status"),
            "已配置" if self.rules else "待配置"))
        self._poll_scheduler()

    def _fill_rules(self, select_id=None):
        self.rule_tree.delete(*self.rule_tree.get_children())
        for i, r in enumerate(self.rules):
            tags = (str(r["id"]), "zebra" if i % 2 else "",
                    "green" if r.get("enabled") else "orange")
            self.rule_tree.insert("", "end", tags=tags,
                                  values=(r["name"], _path_text(r["source_dir"]),
                                          _path_text(r["target_dir"]),
                                          r["action"], _schedule_text(r),
                                          "启用" if r.get("enabled") else "停用",
                                          _time_text(r.get("last_run")),
                                          _time_text(r.get("next_run"))))
        if select_id:
            for iid in self.rule_tree.get_children():
                if str(select_id) in self.rule_tree.item(iid)["tags"]:
                    self.rule_tree.selection_set(iid)
                    self.rule_tree.focus(iid)
                    break
        self.rule_footer.configure(text="%d 条规则；双击一行编辑，预演只读。" % len(self.rules))
        self._on_rule_select()

    def _fill_runs(self, select_id=None):
        self.run_tree.delete(*self.run_tree.get_children())
        self.run_tree.configure(height=max(1, min(4, len(self.runs))))
        for i, r in enumerate(self.runs):
            tag = {"完成": "green", "失败": "red", "部分失败": "orange",
                   "已回滚": "orange", "回滚部分失败": "red",
                   "已取消": "orange"}.get(r["status"], "")
            self.run_tree.insert("", "end",
                                 tags=(str(r["id"]), "zebra" if i % 2 else "", tag),
                                 values=(r["id"], r.get("started_at"), r.get("trigger"),
                                         r["status"], r.get("done"), r.get("failed"),
                                         r.get("bytes"), r.get("message") or "—"))
        if select_id:
            for iid in self.run_tree.get_children():
                if str(select_id) in self.run_tree.item(iid)["tags"]:
                    self.run_tree.selection_set(iid)
                    self.run_tree.focus(iid)
                    break
        self.run_footer.configure(text="共 %d 次运行；回滚只处理「完成」的条目。" % len(self.runs))
        self._fill_items(run_id=select_id)

    def _selected_id(self, tree):
        sel = tree.selection()
        if not sel:
            return None
        try:
            return int(tree.item(sel[0])["tags"][0])
        except (ValueError, IndexError, KeyError):
            return None

    def _selected_rule(self):
        rid = self._selected_id(self.rule_tree)
        if rid is None:
            return None
        return next((r for r in self.rules if int(r["id"]) == rid), None)

    def _on_rule_select(self):
        rule = self._selected_rule()
        if rule is None:
            return
        filt = " · ".join(x for x in [
            ("扩展名 " + rule["extensions"]) if rule.get("extensions") else "",
            ("文件名含 " + rule["name_contains"]) if rule.get("name_contains") else "",
            ("正则 " + rule["regex"]) if rule.get("regex") else "",
            "递归" if rule.get("recursive") else "仅一级"] if x)
        self.rule_detail.configure(text="%s · %s · 单次上限 %s" % (
            rule["action"], _schedule_text(rule), rule.get("max_files") or 200))
        self.rule_footer.configure(text=filt or "无过滤条件，目录内全部文件都在范围内。")

    def _fill_items(self, run_id=None):
        self.item_tree.delete(*self.item_tree.get_children())
        if run_id is None:
            run_id = self._selected_id(self.run_tree)
        if run_id is None:
            self.run_detail.configure(text="先选一条运行查看逐文件条目。")
            return
        run = next((r for r in self.runs if int(r["id"]) == run_id), None)
        items = self.repo.list_auto_items(run_id)
        rule = None
        if run and run.get("rule_id"):
            rule = next((r for r in self.rules
                         if int(r["id"]) == int(run["rule_id"])), None)
            if rule is None:
                try:
                    rule = self.repo.get_auto_rule(run["rule_id"])
                except Exception:
                    rule = None
        src_root = rule.get("source_dir") if rule else None
        dst_root = rule.get("target_dir") if rule else None
        for i, it in enumerate(items):
            tag = {"完成": "green", "失败": "red", "已回滚": "orange",
                   "跳过": "orange"}.get(it["status"], "")
            src_rel = _relative(it["source_path"], src_root)
            dst_rel = _relative(it.get("target_path"), dst_root)
            label = src_rel if src_rel == dst_rel else "%s → %s" % (src_rel, dst_rel)
            self.item_tree.insert("", "end",
                                  tags=(str(it["id"]), "zebra" if i % 2 else "", tag),
                                  values=(label, _size_text(it.get("size")), it["status"],
                                          it.get("error") or ""))
        if run:
            dest = (" · 写入 %s" % Path(rule["target_dir"]).name
                    if rule and rule.get("target_dir") else "")
            self.run_detail.configure(text="运行 #%s · %s · 完成 %s / 失败 %s · %d 条明细%s" % (
                run_id, run["status"], run.get("done"), run.get("failed"), len(items), dest))
            self.run_footer.configure(text=run.get("message") or
                                      "回滚只处理本次运行中「完成」的条目。")

    # ---------- 规则操作 ----------
    def _log(self, act, obj):
        try:
            self.repo.add_log(act, obj, getattr(self.window, "operator_name", "系统"),
                              self.window.role_label())
        except Exception:
            pass

    def rule_dialog(self, mode=None):
        if not self.current_pid:
            messagebox.showinfo("自动化规则", "先新建或选择一个自动化项目。", parent=self)
            return
        editing = mode == "edit"
        rule = self._selected_rule() if editing else None
        if editing and rule is None:
            messagebox.showinfo("自动化规则", "先在规则列表里选一条规则。", parent=self)
            return
        top = tk.Toplevel(self)
        top.title("编辑自动化规则" if editing else "新建自动化规则")
        top.transient(self.winfo_toplevel())
        top.resizable(False, False)
        top.grab_set()
        body = ttk.Frame(top, padding=16)
        body.pack(fill="both", expand=True)
        v = {
            "name": tk.StringVar(value=(rule or {}).get("name", "")),
            "source": tk.StringVar(value=(rule or {}).get("source_dir", "")),
            "target": tk.StringVar(value=(rule or {}).get("target_dir", "")),
            "action": tk.StringVar(value=(rule or {}).get("action", "复制")),
            "schedule": tk.StringVar(value=(rule or {}).get("schedule_kind", "手动")),
            "interval": tk.StringVar(value=str((rule or {}).get("interval_min", 60))),
            "daily": tk.StringVar(value=(rule or {}).get("daily_time", "08:00")),
            "ext": tk.StringVar(value=(rule or {}).get("extensions", "")),
            "contains": tk.StringVar(value=(rule or {}).get("name_contains", "")),
            "regex": tk.StringVar(value=(rule or {}).get("regex", "")),
            "max": tk.StringVar(value=str((rule or {}).get("max_files", 200))),
        }
        rec = tk.BooleanVar(value=bool((rule or {}).get("recursive", True)))
        enabled = tk.BooleanVar(value=bool((rule or {}).get("enabled", True)))

        ttk.Label(body, text="规则名称", style="Muted.TLabel").grid(row=0, column=0, sticky="w", pady=4)
        ttk.Entry(body, textvariable=v["name"], width=52).grid(
            row=0, column=1, columnspan=3, sticky="we", padx=(8, 0), pady=4)

        ttk.Label(body, text="源目录", style="Muted.TLabel").grid(row=1, column=0, sticky="w", pady=4)
        ttk.Entry(body, textvariable=v["source"], width=48).grid(
            row=1, column=1, sticky="we", padx=(8, 4), pady=4)
        ttk.Button(body, text="浏览…", style="Ghost.TButton",
                   command=lambda: self._pick_dir(v["source"], top)).grid(
            row=1, column=2, pady=4)
        ttk.Label(body, text="监听这个文件夹里的新文件。", style="Muted.TLabel").grid(
            row=1, column=3, sticky="w", padx=(8, 0))

        ttk.Label(body, text="目标目录", style="Muted.TLabel").grid(row=2, column=0, sticky="w", pady=4)
        ttk.Entry(body, textvariable=v["target"], width=48).grid(
            row=2, column=1, sticky="we", padx=(8, 4), pady=4)
        ttk.Button(body, text="浏览…", style="Ghost.TButton",
                   command=lambda: self._pick_dir(v["target"], top)).grid(
            row=2, column=2, pady=4)
        ttk.Label(body, text="不能等于源目录，也不能放在源目录内。", style="Muted.TLabel").grid(
            row=2, column=3, sticky="w", padx=(8, 0))

        ttk.Label(body, text="动作 / 调度", style="Muted.TLabel").grid(row=3, column=0, sticky="w", pady=4)
        act = ttk.Combobox(body, textvariable=v["action"], values=list(AUTO_ACTIONS),
                           state="readonly", width=10)
        act.grid(row=3, column=1, sticky="w", padx=(8, 0), pady=4)
        sched = ttk.Combobox(body, textvariable=v["schedule"], values=list(AUTO_SCHEDULES),
                             state="readonly", width=12)
        sched.grid(row=3, column=2, sticky="w", pady=4)
        ttk.Checkbutton(body, text="包含子文件夹", variable=rec).grid(
            row=3, column=3, sticky="w", padx=(8, 0))

        ttk.Label(body, text="间隔 / 每日", style="Muted.TLabel").grid(row=4, column=0, sticky="w", pady=4)
        interval = ttk.Spinbox(body, from_=1, to=10080, textvariable=v["interval"], width=8)
        interval.grid(row=4, column=1, sticky="w", padx=(8, 0), pady=4)
        daily = ttk.Entry(body, textvariable=v["daily"], width=10)
        daily.grid(row=4, column=2, sticky="w", pady=4)
        ttk.Label(body, text="间隔按分钟；每天写 HH:MM。", style="Muted.TLabel").grid(
            row=4, column=3, sticky="w", padx=(8, 0))

        ttk.Label(body, text="扩展名 / 上限", style="Muted.TLabel").grid(row=5, column=0, sticky="w", pady=4)
        ttk.Entry(body, textvariable=v["ext"], width=20).grid(
            row=5, column=1, sticky="w", padx=(8, 0), pady=4)
        maxbox = ttk.Spinbox(body, from_=1, to=1000, textvariable=v["max"], width=8)
        maxbox.grid(row=5, column=2, sticky="w", pady=4)
        ttk.Label(body, text="扩展名如 txt,csv；上限 1–1000。", style="Muted.TLabel").grid(
            row=5, column=3, sticky="w", padx=(8, 0))

        ttk.Label(body, text="文件名含 / 正则", style="Muted.TLabel").grid(row=6, column=0, sticky="w", pady=4)
        ttk.Entry(body, textvariable=v["contains"], width=20).grid(
            row=6, column=1, sticky="w", padx=(8, 0), pady=4)
        ttk.Entry(body, textvariable=v["regex"], width=24).grid(
            row=6, column=2, columnspan=2, sticky="we", pady=4)
        ttk.Label(body, text="文件名含任一关键词；正则只匹配文件名，保存时校验。",
                  style="Muted.TLabel").grid(row=7, column=0, columnspan=4,
                                             sticky="w", pady=(0, 4))
        ttk.Checkbutton(body, text="保存后启用这条规则", variable=enabled).grid(
            row=8, column=0, columnspan=2, sticky="w", pady=4)
        ttk.Label(body, text="说明", style="Muted.TLabel").grid(row=9, column=0, sticky="nw", pady=4)
        note = tk.Text(body, width=50, height=3, wrap="word")
        note.insert("1.0", (rule or {}).get("note", ""))
        note.grid(row=9, column=1, columnspan=3, sticky="we", padx=(8, 0), pady=4)

        def save():
            name = v["name"].get().strip()
            if not name:
                messagebox.showwarning("自动化规则", "规则名称不能为空。", parent=top)
                return
            data = {"name": name, "source_dir": v["source"].get().strip(),
                    "target_dir": v["target"].get().strip(),
                    "action": v["action"].get(), "schedule_kind": v["schedule"].get(),
                    "interval_min": v["interval"].get(), "daily_time": v["daily"].get(),
                    "extensions": v["ext"].get().strip(),
                    "name_contains": v["contains"].get().strip(),
                    "regex": v["regex"].get().strip(),
                    "recursive": rec.get(), "max_files": v["max"].get(),
                    "enabled": enabled.get(), "note": note.get("1.0", "end").strip()}
            try:
                if editing:
                    rid = self.repo.update_auto_rule(rule["id"], data)
                    self._log("更新自动化规则", name)
                else:
                    rid = self.repo.add_auto_rule(self.current_pid, data)
                    self._log("新建自动化规则", "%s；%s → %s" % (
                        name, data["source_dir"], data["target_dir"]))
            except Exception as e:
                messagebox.showerror("自动化规则", str(e), parent=top)
                return
            try:
                fresh = self.repo.get_auto_rule(rid)
                if fresh and fresh.get("enabled"):
                    next_text = au.next_run_at(fresh, datetime.datetime.now())
                    self.repo.update_auto_rule_clock(rid, fresh.get("last_run") or "",
                                                     next_text)
            except Exception:
                pass
            top.destroy()
            self._load_project(self.current_pid)
            self._fill_rules(select_id=rid)

        bar = ttk.Frame(body)
        bar.grid(row=10, column=0, columnspan=4, sticky="e", pady=(12, 0))
        ttk.Button(bar, text="取消", style="Ghost.TButton",
                   command=top.destroy).pack(side="right")
        ttk.Button(bar, text="保存", style="Accent.TButton",
                   command=save).pack(side="right", padx=(0, 8))
        body.columnconfigure(1, weight=1)
        top.wait_window()

    def _pick_dir(self, var, parent):
        path = filedialog.askdirectory(title="选择文件夹", parent=parent)
        if path:
            var.set(os.path.normpath(path))

    def toggle_rule(self):
        rule = self._selected_rule()
        if rule is None:
            return
        try:
            self.repo.set_auto_rule_enabled(rule["id"], not rule.get("enabled"))
        except Exception as e:
            messagebox.showerror("自动化规则", str(e), parent=self)
            return
        action = "停用" if rule.get("enabled") else "启用"
        try:
            fresh = self.repo.get_auto_rule(rule["id"])
            next_text = au.next_run_at(fresh, datetime.datetime.now()) if fresh else ""
            self.repo.update_auto_rule_clock(rule["id"], fresh.get("last_run") or "", next_text)
        except Exception:
            pass
        self._log(action + "自动化规则", rule["name"])
        self._load_project(self.current_pid)
        self._fill_rules(select_id=rule["id"])

    def remove_rule(self):
        rule = self._selected_rule()
        if rule is None:
            return
        if not messagebox.askyesno(
                "删除规则", "删除「%s」？\n规则、运行记录与已处理指纹都会删除；"
                "已复制或移动的文件不会被撤回。" % rule["name"], parent=self):
            return
        try:
            self.repo.remove_auto_rule(rule["id"])
        except Exception as e:
            messagebox.showerror("删除规则", str(e), parent=self)
            return
        self._log("删除自动化规则", rule["name"])
        self._load_project(self.current_pid)

    def open_rule_dir(self, which):
        rule = self._selected_rule()
        if rule is None:
            return
        path = rule.get("source_dir") if which == "source" else rule.get("target_dir")
        try:
            if path and Path(path).exists():
                os.startfile(path)
            else:
                messagebox.showwarning("打开目录", "目录不存在：%s" % (path or ""), parent=self)
        except Exception as e:
            messagebox.showerror("打开目录", str(e), parent=self)

    def preview_rule(self):
        rule = self._selected_rule()
        if rule is None:
            messagebox.showinfo("预演", "先在规则列表里选一条规则。", parent=self)
            return
        try:
            result = au.preview(self.repo, rule)
        except Exception as e:
            messagebox.showerror("预演失败", str(e), parent=self)
            return
        self.preview = result
        self.preview_rule_id = rule["id"]
        self.queue_rule.configure(text="规则「%s」· %s · 写入 %s" % (
            rule["name"], _schedule_text(rule), Path(result["target"]).name))
        self.queue_stats.configure(text="扫描 %d · 匹配 %d · 已处理 %d · 排除 %d · %s" % (
            result["scanned"], result["matched"], result["seen"],
            result["excluded"], _size_text(result["total_bytes"])))
        self.queue_tree.delete(*self.queue_tree.get_children())
        for i, c in enumerate(result["candidates"]):
            self.queue_tree.insert("", "end",
                                   tags=(str(i), "zebra" if i % 2 else "",
                                         "orange" if not c["size"] else ""),
                                   values=(c["relative"], _size_text(c["size"]), "待处理"))
        self.progress.configure(value=0)
        self.progress_label.configure(text="预演完成 · 尚未运行")
        self.queue_footer.configure(
            text=("预演只读：会有 %d 个文件被%s。%s" % (
                result["matched"], "移动" if rule["action"] == "移动" else "复制",
                ("扫描告警：%s" % "；".join(result["errors"][:3])) if result["errors"] else
                "已处理过的文件不会重复处理。")))
        self.nb.select(self.tab_queue)

    # ---------- 运行 ----------
    def run_rule(self):
        rule = self._selected_rule()
        if rule is None:
            messagebox.showinfo("运行", "先在规则列表里选一条规则。", parent=self)
            return
        if self._work is not None:
            messagebox.showinfo("运行", "上一批还在跑，先等它结束或取消。", parent=self)
            return
        try:
            result = au.preview(self.repo, rule)
        except Exception as e:
            messagebox.showerror("运行前预演失败", str(e), parent=self)
            return
        if not result["candidates"]:
            messagebox.showinfo("运行", "没有需要处理的新文件；已处理过的文件会自动跳过。",
                                parent=self)
            return
        verb = "移动" if rule["action"] == "移动" else "复制"
        if not messagebox.askyesno(
                "立即运行", "将对 %d 个文件执行「%s」：\n%s → %s\n\n%s" % (
                    len(result["candidates"]), verb, result["source"],
                    result["target"],
                    "移动会把源文件搬走，可在运行记录里回滚。" if verb == "移动"
                    else "复制不删除源文件，可在运行记录里删除本次产物。"), parent=self):
            return
        self.preview = result
        self.preview_rule_id = rule["id"]
        self.cancel_event = threading.Event()
        self.progress.configure(value=0)
        self.progress_label.configure(text="准备运行…")
        self.btn_cancel.configure(state="normal")
        self._start_worker(lambda: au.run(self.repo, rule, "手动",
                                          cancel_event=self.cancel_event,
                                          progress=self._progress),
                           "run")

    def _progress(self, n, total):
        if self._work is not None:
            self._work.put(("progress", n, total))

    def cancel_run(self):
        if self.cancel_event is not None:
            self.cancel_event.set()
            self.progress_label.configure(text="已发出取消，正在收尾…")
            self.btn_cancel.configure(state="disabled")

    def _start_worker(self, fn, tag):
        self._work = queue.Queue()
        self.progress.configure(value=0)

        def worker():
            try:
                result = fn()
                self._work.put(("done", result))
            except Exception as e:
                self._work.put(("error", "%s：%s" % (type(e).__name__, e)))

        self._worker_tag = tag
        threading.Thread(target=worker, daemon=True, name="auto-ui-work").start()
        self.after(100, self._poll_work)

    def _poll_work(self):
        if not self._alive:
            return
        q = self._work
        if q is None:
            return
        try:
            while True:
                msg = q.get_nowait()
                if msg[0] == "progress":
                    n, total = msg[1], msg[2]
                    pct = int(n * 100 / total) if total else 0
                    self.progress.configure(value=pct)
                    self.progress_label.configure(text="已处理 %d / %d" % (n, total))
                elif msg[0] == "done":
                    self._finish_work(msg[1])
                    return
                elif msg[0] == "error":
                    self._finish_work(None, msg[1])
                    return
        except queue.Empty:
            pass
        self.after(100, self._poll_work)

    def _finish_work(self, result, error=None):
        tag = getattr(self, "_worker_tag", "")
        self._work = None
        self.cancel_event = None
        self.btn_cancel.configure(state="disabled")
        if error:
            self.progress_label.configure(text="没有完成：" + error)
            messagebox.showerror("自动化运行", error, parent=self)
            return
        if tag == "run":
            self.progress.configure(value=100 if result.get("status") != "已取消" else 0)
            self.progress_label.configure(text="运行 #%s · %s · 完成 %s / 失败 %s" % (
                result.get("run_id"), result.get("status"), result.get("done"),
                result.get("failed")))
            self._log("运行自动化规则", "运行 #%s；%s" % (
                result.get("run_id"), result.get("status")))
            self.refresh_runs(select_id=result.get("run_id"))
            self.nb.select(self.tab_runs)
            messagebox.showinfo("自动化运行", "运行 #%s：%s\n完成 %s 个，失败 %s 个，跳过 %s 个。%s" % (
                result.get("run_id"), result.get("status"), result.get("done"),
                result.get("failed"), result.get("skipped"),
                ("\n" + result.get("message")) if result.get("message") else ""), parent=self)
        elif tag == "rollback":
            self.refresh_runs(select_id=result.get("run_id"))
            self.nb.select(self.tab_runs)
            messagebox.showinfo("回滚结果", "运行 #%s：%s\n已回滚 %s 个，失败 %s 个。%s" % (
                result.get("run_id"), result.get("status"), result.get("rolled"),
                result.get("failed"), ("\n" + result.get("message")) if result.get("message") else ""),
                parent=self)
        elif tag == "tick":
            self.refresh_runs()
            count = len(result or [])
            messagebox.showinfo("调度一拍", "这一拍运行了 %d 条到期规则。" % count, parent=self)
        elif tag == "export":
            self.last_export = result["dir"]
            self._log("导出自动化运行台账", result["dir"])
            messagebox.showinfo("导出运行台账",
                                "已导出 %d 个文件到：\n%s\n\n规则 %d 条，运行 %d 次。" % (
                                    len(result["files"]), result["dir"],
                                    result["rules"], result["runs"]), parent=self)

    def refresh_runs(self, select_id=None):
        try:
            self.runs = self.repo.list_auto_runs(self.current_pid, limit=60)
        except Exception:
            self.runs = []
        self._fill_runs(select_id)
        if self.current_pid:
            enabled = len([r for r in self.rules if r.get("enabled")])
            self.summary.configure(text="%d 条规则 · %d 条启用 · %d 次运行" % (
                len(self.rules), enabled, len(self.runs)))

    def rollback_run(self):
        if self._work is not None:
            messagebox.showinfo("回滚", "上一批还在跑，先等它结束或取消。", parent=self)
            return
        run_id = self._selected_id(self.run_tree)
        if run_id is None:
            messagebox.showinfo("回滚", "先在运行记录里选一次运行。", parent=self)
            return
        run = next((r for r in self.runs if int(r["id"]) == run_id), None)
        if run is None:
            return
        if run["status"] != "完成":
            messagebox.showinfo("回滚", "只有状态为「完成」的运行可以回滚；"
                                "当前是「%s」。" % run["status"], parent=self)
            return
        if not messagebox.askyesno(
                "回滚运行 #%s" % run_id,
                "会处理这次运行中状态为「完成」的 %s 个文件：\n"
                "复制模式删除本次产物；移动模式把文件搬回源目录。\n"
                "目标文件被改过（大小不一致）时不会删除。" % run.get("done"),
                parent=self):
            return
        self._start_worker(lambda: au.rollback(self.repo, run_id), "rollback")
        self.nb.select(self.tab_runs)

    def export_book(self):
        if not self.current_pid:
            return
        if self._work is not None:
            messagebox.showinfo("导出运行台账", "上一批还在跑，先等它结束或取消。", parent=self)
            return
        default = Path.home() / "Documents" / "班级操作台交付"
        path = filedialog.askdirectory(title="选择运行台账输出目录",
                                       initialdir=str(default), parent=self)
        if not path:
            return
        out = Path(path) / ("自动化运行台账-%s" % datetime.datetime.now().strftime("%Y%m%d-%H%M"))
        self._start_worker(lambda: au.export_runbook(self.repo, self.current_pid, out), "export")

    def open_export(self):
        path = self.last_export
        if not path or not Path(path).exists():
            messagebox.showinfo("打开台账目录", "还没有导出运行台账。", parent=self)
            return
        try:
            os.startfile(path)
        except Exception as e:
            messagebox.showerror("打开台账目录", str(e), parent=self)

    # ---------- 定时 ----------
    def start_scheduler(self):
        try:
            self.window.start_auto_scheduler()
        except Exception as e:
            messagebox.showerror("后台调度", str(e), parent=self)
            return
        self._poll_scheduler()
        messagebox.showinfo("后台调度", "已启动应用内调度：每 20 秒检查一次到期规则；"
                            "关闭应用即停止。", parent=self)

    def stop_scheduler(self):
        sched = getattr(self.window, "auto_scheduler", None)
        if sched is not None:
            sched.stop()
        self._poll_scheduler()

    def scheduler_help(self):
        messagebox.showinfo(
            "后台调度边界",
            "这是应用内后台线程，不是 Windows 计划任务，也不接云端。\n"
            "应用开着才会跑；关闭应用即停。\n"
            "需要长期无人值守时，请让应用保持打开。",
            parent=self)

    def _poll_scheduler(self):
        if not self._alive:
            return
        sched = getattr(self.window, "auto_scheduler", None)
        if sched is None:
            self.sched_state.configure(text="未启动 · 关闭应用即停")
            self.sched_tick.configure(text="每 20 秒检查一次到期规则")
            self.sched_last.configure(text="上次检查：—")
            self.sched_error.configure(text="")
        else:
            self.sched_state.configure(text=("运行中" if sched.running else "已停止")
                                       + " · 应用内线程")
            self.sched_tick.configure(text="每 %d 秒一拍 · 最多 2 条/拍" % sched.tick_seconds)
            self.sched_last.configure(text="上次检查：%s" % (sched.last_tick or "—"))
            self.sched_error.configure(text=("错误：%s" % sched.last_error) if sched.last_error
                                       else ("本拍运行 %d 条" % len(sched.last_results)))
            if sched.dirty.is_set():
                sched.dirty.clear()
                self.refresh_runs()
        if self._sched_after:
            try:
                self.after_cancel(self._sched_after)
            except tk.TclError:
                pass
        self._sched_after = self.after(1500, self._poll_scheduler)

    def preview_next(self):
        rule = self._selected_rule()
        if rule is None:
            messagebox.showinfo("预检", "先在规则列表里选一条规则。", parent=self)
            return
        self.next_tree.delete(*self.next_tree.get_children())
        kind = _schedule_text(rule)
        if rule.get("schedule_kind") == "手动":
            self.next_footer.configure(text="这条规则是手动调度，不会自动运行。")
            return
        base = datetime.datetime.now().replace(second=0, microsecond=0)
        for i in range(8):
            text = au.next_run_at(rule, base)
            if not text:
                break
            self.next_tree.insert("", "end", tags=(str(i), "zebra" if i % 2 else ""),
                                  values=(i + 1, text, kind))
            base = datetime.datetime.strptime(text, "%Y-%m-%d %H:%M:%S")
        self.next_footer.configure(text="按「%s」推算；实际运行还受应用是否开着影响。" % kind)

    # ---------- 项目对话框 ----------
    def project_dialog(self, mode=None):
        editing = mode == "edit" and self.current_pid
        project = self.repo.find_project(self.current_pid) if editing else None
        top = tk.Toplevel(self)
        top.title("编辑自动化项目" if editing else "新建自动化项目")
        top.transient(self.winfo_toplevel())
        top.resizable(False, False)
        top.grab_set()
        body = ttk.Frame(top, padding=16)
        body.pack(fill="both", expand=True)
        vars_ = {
            "name": tk.StringVar(value=(project or {}).get("name", "")),
            "owner": tk.StringVar(value=(project or {}).get("owner", "")),
            "start_date": tk.StringVar(value=(project or {}).get("start_date", "")),
            "due_date": tk.StringVar(value=(project or {}).get("due_date", "")),
        }
        for i, (label, key, width) in enumerate((
                ("项目名称", "name", 36), ("负责人", "owner", 24),
                ("开始日期", "start_date", 16), ("截止日期", "due_date", 16))):
            ttk.Label(body, text=label, style="Muted.TLabel").grid(
                row=i, column=0, sticky="w", pady=4)
            ttk.Entry(body, textvariable=vars_[key], width=width).grid(
                row=i, column=1, sticky="we", padx=(8, 0), pady=4)
        ttk.Label(body, text="值守目标", style="Muted.TLabel").grid(
            row=4, column=0, sticky="nw", pady=4)
        goal = tk.Text(body, width=42, height=4, wrap="word")
        goal.insert("1.0", (project or {}).get("goal", ""))
        goal.grid(row=4, column=1, sticky="we", padx=(8, 0), pady=4)
        ttk.Label(body, text="新建自动套 5 项交付物：规则、预演、队列、定时、回滚。",
                  style="Muted.TLabel").grid(row=5, column=0, columnspan=2,
                                             sticky="w", pady=(6, 0))

        def save():
            name = vars_["name"].get().strip()
            if not name:
                messagebox.showwarning("自动化项目", "项目名称不能为空。", parent=top)
                return
            data = {"name": name, "kind": "auto",
                    "owner": vars_["owner"].get().strip(),
                    "start_date": vars_["start_date"].get().strip(),
                    "due_date": vars_["due_date"].get().strip(),
                    "goal": goal.get("1.0", "end").strip()}
            try:
                if editing:
                    self.repo.update_project(self.current_pid, data)
                    pid = self.current_pid
                else:
                    data.update({"stage": "定义", "status": "进行中"})
                    pid = self.repo.add_project(data)
                    added = self.repo.apply_project_template(pid, "auto")
                    self._log("新建自动化项目", "%s；交付物 %d" % (name, added))
            except Exception as e:
                messagebox.showerror("自动化项目", str(e), parent=top)
                return
            top.destroy()
            self.refresh(pid)
            if not editing:
                self.after(20, self.rule_dialog)

        bar = ttk.Frame(body)
        bar.grid(row=6, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(bar, text="取消", style="Ghost.TButton",
                   command=top.destroy).pack(side="right")
        ttk.Button(bar, text="保存", style="Accent.TButton",
                   command=save).pack(side="right", padx=(0, 8))
        body.columnconfigure(1, weight=1)
        top.wait_window()

    def _on_destroy(self, event=None):
        if event is not None and event.widget is not self:
            return
        self._alive = False
        if self._sched_after:
            try:
                self.after_cancel(self._sched_after)
            except tk.TclError:
                pass
            self._sched_after = None
