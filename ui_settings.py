# -*- coding: utf-8 -*-
"""设置中心：外观 / 界面 / 数据 / 关于。

所有改动即时生效并写入本机 settings.json，不重启也不丢当前视图。
"""

import json
import os
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import archive
import ai
import env_check
import audit
import handover
import onboarding
import templates
import theme
from theme import FONT, C
from database import app_data_dir, FORM_TEMPLATES
from ui_audit import open_integrity
from ui_error import show_error
from version import VERSION, VERSION_LABEL

REPO_URL = "https://github.com/MedianiGray/class-console"
TPL_KINDS = [("text", "单行文本"), ("textarea", "多行文本"),
             ("date", "日期"), ("select", "下拉")]
TPL_KIND_MAP = dict(TPL_KINDS)
TPL_KIND_REV = {v: k for k, v in TPL_KINDS}
TPL_TYPES = ([("custom", "自定义材料"), ("general", "个人材料")] +
             [(k, v["label"]) for k, v in FORM_TEMPLATES.items() if k != "custom"])


def open_settings(window):
    SettingsDialog(window)


class SettingsDialog:
    def __init__(self, window):
        self.window = window
        self.top = tk.Toplevel(window.winfo_toplevel())
        self.top.title("设置")
        self.top.transient(window.winfo_toplevel())
        self.top.resizable(False, False)
        # 证据模式要能按坐标点到「开始自检」，Toplevel 得指回这个对象
        self.top.evidence_owner = self
        self.env_report = None
        self._center(560, 640)
        self._build()
        self.top.bind("<Escape>", lambda e: self.close())
        try:
            self.top.grab_set()
        except tk.TclError:
            pass

    def _center(self, w, h):
        top = self.window.winfo_toplevel()
        top.update_idletasks()
        x = top.winfo_rootx() + max(0, (top.winfo_width() - w) // 2)
        y = top.winfo_rooty() + max(0, (top.winfo_height() - h) // 3)
        self.top.geometry("%dx%d+%d+%d" % (w, h, x, y))

    # ---------- 环境自检 ----------
    def _env_card(self, parent):
        """换电脑、换班前先跑一遍：这台机器上哪些会挡路，哪些还差一步。"""
        card = self._section(parent, "环境自检")
        box = tk.Frame(card, bg=C["card"])
        box.pack(fill="x", padx=14, pady=12)
        tk.Label(box, text="数据目录、归档目录、备份、内置依赖、中文字体，一次看完。",
                 bg=C["card"], fg=C["sub"], font=(FONT, 9), anchor="w").pack(fill="x")
        row = tk.Frame(box, bg=C["card"])
        row.pack(fill="x", pady=(8, 0))
        self.btn_envcheck = ttk.Button(row, text="开始自检", style="Accent.TButton",
                                       command=self.run_env_check)
        self.btn_envcheck.pack(side="left")
        self.env_result = tk.Label(row, text="还没有自检。", bg=C["card"],
                                   fg=C["muted"], font=(FONT, 9), anchor="w")
        self.env_result.pack(side="left", padx=(10, 0))
        self.env_detail = tk.Label(box, text="", bg=C["card"], fg=C["sub"],
                                   font=(FONT, 9), anchor="w", justify="left",
                                   wraplength=480)
        self.env_detail.pack(fill="x", pady=(8, 0))

    def run_env_check(self):
        last = ""
        try:
            last = str(theme.load_ui("last_backup_at", "") or "")
        except Exception:
            last = ""
        try:
            families = list(self.top.tk.call("font", "families"))
        except Exception:
            families = None
        try:
            report = env_check.run(
                app_data_dir(),
                db_path=getattr(getattr(self.window, "repo", None), "db_path", None),
                archive_root=str(archive.root()),
                last_backup=last,
                font_probe=(lambda: families) if families is not None else None)
        except Exception as exc:
            self.env_result.config(text="自检没跑完：%s" % exc, fg=C["red"])
            return
        self.env_report = report
        self.env_result.config(text="自检：" + report["summary"],
                               fg=(C["red"] if report["counts"].get("bad")
                                   else C["text"]))
        lines = env_check.todo_lines(report)
        self.env_detail.config(
            text="\n".join(lines) if lines else "全部通过，可以放心收材料。")
        try:
            self.window.toast("自检完成：%s" % report["summary"])
        except Exception:
            pass

    # ---------- 构件 ----------
    def _section(self, parent, title):
        tk.Label(parent, text=title, bg=C["bg"], fg=C["muted"],
                 font=(FONT, 10, "bold"), anchor="w").pack(fill="x", pady=(16, 6))
        card = tk.Frame(parent, bg=C["card"], highlightthickness=1,
                        highlightbackground=C["line"])
        card.pack(fill="x")
        return card

    def _seg(self, parent, options, current, on_pick, padx=10, pady=7):
        """一排扁平选项：当前项用强调色淡底，其余灰字。"""
        box = tk.Frame(parent, bg=C["card"])
        for key, label in options:
            active = key == current
            btn = tk.Button(box, text=label, relief="flat", bd=0,
                            bg=C["primary_soft"] if active else C["card"],
                            fg=C["primary"] if active else C["muted"],
                            activebackground=C["primary_soft"] if active else C["bg_soft"],
                            activeforeground=C["primary"] if active else C["text"],
                            font=(FONT, 10), padx=padx, pady=pady, cursor="hand2",
                            command=lambda k=key: on_pick(k))
            btn.pack(side="left", padx=(0, 6))
        return box

    def _rule_field(self, parent, label, var):
        row = tk.Frame(parent, bg=C["card"])
        row.pack(fill="x", padx=14, pady=(4, 0))
        tk.Label(row, text=label, bg=C["card"], fg=C["sub"],
                 font=(FONT, 8), width=10, anchor="w").pack(side="left")
        ttk.Entry(row, textvariable=var).pack(side="left", fill="x", expand=True)
        return row

    def _open_help(self):
        self.close()
        self.window.open_help()

    def _build(self):
        for ch in self.top.winfo_children():
            ch.destroy()
        self.top.configure(bg=C["bg"])
        theme.apply_tk_defaults(self.top)

        # 底部固定操作条：先占位，避免被内容挤掉
        footer = tk.Frame(self.top, bg=C["bg"])
        footer.pack(side="bottom", fill="x", padx=20, pady=(6, 12))
        ttk.Button(footer, text="关闭", command=self.close).pack(side="right")
        ttk.Button(footer, text="使用帮助", command=self._open_help).pack(
            side="right", padx=(0, 8))
        tk.Label(footer, text="改动即时生效，下次打开仍保留", bg=C["bg"],
                 fg=C["sub"], font=(FONT, 9)).pack(side="left")

        # 中部滚动区
        body = tk.Frame(self.top, bg=C["bg"])
        body.pack(fill="both", expand=True, padx=(20, 8), pady=(4, 0))
        canvas = tk.Canvas(body, bg=C["bg"], highlightthickness=0, bd=0,
                           yscrollincrement=36)
        self._canvas = canvas
        ysb = ttk.Scrollbar(body, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=ysb.set)
        ysb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        wrap = tk.Frame(canvas, bg=C["bg"])
        holder = canvas.create_window((0, 0), window=wrap, anchor="nw")
        wrap.bind("<Configure>",
                  lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>",
                    lambda e: canvas.itemconfigure(holder, width=e.width))
        canvas.bind("<Enter>", lambda e: self._bind_wheel(True))
        canvas.bind("<Leave>", lambda e: self._bind_wheel(False))

        self._env_card(wrap)

        # 外观
        card = self._section(wrap, "外观")
        inner = tk.Frame(card, bg=C["card"])
        inner.pack(fill="x", padx=14, pady=12)

        tk.Label(inner, text="明暗", bg=C["card"], fg=C["text"],
                 font=(FONT, 10)).pack(side="left", padx=(0, 10))
        self._seg(inner, [(m, theme.MODE_LABEL[m]) for m in theme.MODES],
                  theme.mode(), self._pick_mode).pack(side="left")

        tone = tk.Frame(card, bg=C["card"])
        tone.pack(fill="x", padx=14, pady=(0, 12))
        tk.Label(tone, text="强调色", bg=C["card"], fg=C["text"],
                 font=(FONT, 10)).pack(anchor="w")
        chips = tk.Frame(tone, bg=C["card"])
        chips.pack(fill="x", pady=(8, 0))
        cur = theme.accent()
        for i, (name, spec) in enumerate(theme.ACCENTS.items()):
            sample = spec["dark" if theme.resolved() == "dark" else "light"][0]
            cell = tk.Frame(chips, bg=C["card"])
            cell.grid(row=i // 5, column=i % 5, sticky="w", padx=(0, 12), pady=(0, 8))
            sw = tk.Frame(cell, bg=sample, width=26, height=26, cursor="hand2",
                          highlightthickness=2,
                          highlightbackground=C["primary"] if cur == name else C["card"])
            sw.pack()
            sw.bind("<Button-1>", lambda e, n=name: self._pick_accent(n))
            tk.Label(cell, text=spec["label"], bg=C["card"],
                     fg=C["primary"] if cur == name else C["muted"],
                     font=(FONT, 9)).pack(pady=(4, 0))

        custom = tk.Frame(card, bg=C["card"])
        custom.pack(fill="x", padx=14, pady=(0, 14))
        tk.Label(custom, text="自定义", bg=C["card"], fg=C["text"],
                 font=(FONT, 9)).pack(side="left", padx=(0, 8))
        self.hex_var = tk.StringVar(value=cur if cur.startswith("#") else "")
        ent = ttk.Entry(custom, textvariable=self.hex_var, width=10)
        ent.pack(side="left")
        tk.Button(custom, text="取色", relief="flat", bd=0, bg=C["bg_soft"],
                  fg=C["text"], activebackground=C["bg_soft"],
                  activeforeground=C["text"], font=(FONT, 9), padx=9, pady=3,
                  cursor="hand2", command=self._pick_color).pack(side="left", padx=(8, 0))
        tk.Button(custom, text="应用", relief="flat", bd=0, bg=C["primary"],
                  fg=C["on_primary"], activebackground=C["primary_hover"],
                  activeforeground=C["on_primary"], font=(FONT, 9), padx=10, pady=3,
                  cursor="hand2", command=self._apply_hex).pack(side="left", padx=(6, 0))
        tk.Label(custom, text="任意 #RRGGBB", bg=C["card"], fg=C["sub"],
                 font=(FONT, 8)).pack(side="right")

        # 界面
        card2 = self._section(wrap, "界面")
        row = tk.Frame(card2, bg=C["card"])
        row.pack(fill="x", padx=14, pady=12)
        tk.Label(row, text="表格密度", bg=C["card"], fg=C["text"],
                 font=(FONT, 10)).pack(side="left", padx=(0, 10))
        self._seg(row, [("compact", "紧凑"), ("cozy", "标准"), ("relaxed", "宽松")],
                  theme.density(), self._pick_density).pack(side="left")

        row2 = tk.Frame(card2, bg=C["card"])
        row2.pack(fill="x", padx=14, pady=(0, 12))
        tk.Label(row2, text="侧边栏", bg=C["card"], fg=C["text"],
                 font=(FONT, 10)).pack(side="left", padx=(0, 10))
        self._seg(row2, [("expanded", "展开"), ("collapsed", "收束")],
                  "collapsed" if self.window.collapsed else "expanded",
                  self._pick_sidebar).pack(side="left")

        row3 = tk.Frame(card2, bg=C["card"])
        row3.pack(fill="x", padx=14, pady=(0, 12))
        tk.Label(row3, text="默认视图", bg=C["card"], fg=C["text"],
                 font=(FONT, 10)).pack(side="left", padx=(0, 10))
        views = [(k, lbl, _p) for k, lbl, _p, _i, _g in self.window.NAV]
        cur_view = theme.load_ui("start_view", "dashboard")
        self.view_var = tk.StringVar(
            value=next((lbl for k, lbl, _p in views if k == cur_view), views[0][1]))
        combo = ttk.Combobox(row3, textvariable=self.view_var,
                             values=[lbl for _k, lbl, _p in views], state="readonly", width=14)
        combo.pack(side="left")
        combo.bind("<<ComboboxSelected>>", self._pick_start_view)

        row4 = tk.Frame(card2, bg=C["card"])
        row4.pack(fill="x", padx=14, pady=(0, 12))
        tk.Label(row4, text="申请人学号", bg=C["card"], fg=C["text"],
                 font=(FONT, 10)).pack(side="left", padx=(0, 10))
        self.applicant_var = tk.StringVar(
            value=str(getattr(self.window, "applicant_sid", "") or ""))
        ent = ttk.Entry(row4, textvariable=self.applicant_var, width=16)
        ent.pack(side="left")
        ent.bind("<FocusOut>", self._save_applicant_sid)
        ent.bind("<Return>", self._save_applicant_sid)
        tk.Label(row4, text="用于「申请人」视角只显示本人材料", bg=C["card"],
                 fg=C["sub"], font=(FONT, 8)).pack(side="left", padx=(8, 0))

        # AI 建议：API-only，默认关；未配置时自动走本地规则
        card_ai = self._section(wrap, "AI 建议（API-only）")
        cfg = ai.load_config()
        self.ai_enabled = tk.BooleanVar(value=bool(cfg.get("enabled")))
        airow = tk.Frame(card_ai, bg=C["card"])
        airow.pack(fill="x", padx=14, pady=(10, 2))
        tk.Checkbutton(airow, text="启用 API 分类建议", variable=self.ai_enabled,
                       bg=C["card"], fg=C["text"], selectcolor=C["card"],
                       activebackground=C["card"], activeforeground=C["text"],
                       font=(FONT, 10)).pack(side="left")
        tk.Label(card_ai, text="默认关；未启用或调用失败时自动用本地关键词规则。",
                 bg=C["card"], fg=C["sub"], font=(FONT, 8), anchor="w").pack(
            fill="x", padx=14, pady=(0, 4))
        self.ai_status = tk.Label(card_ai, text="", bg=C["card"], fg=C["muted"],
                                  font=(FONT, 8), anchor="w")
        self.ai_status.pack(fill="x", padx=14, pady=(0, 6))

        self.ai_base_var = tk.StringVar(value=cfg.get("base_url", ""))
        self.ai_model_var = tk.StringVar(value=cfg.get("model", ""))
        self.ai_key_var = tk.StringVar(value=cfg.get("api_key", ""))
        self.ai_timeout_var = tk.StringVar(value=str(cfg.get("timeout", 20)))
        row_base = tk.Frame(card_ai, bg=C["card"])
        row_base.pack(fill="x", padx=14, pady=(0, 2))
        tk.Label(row_base, text="接口地址", bg=C["card"], fg=C["sub"],
                 font=(FONT, 8), width=10, anchor="w").pack(side="left")
        ttk.Entry(row_base, textvariable=self.ai_base_var).pack(
            side="left", fill="x", expand=True)
        tk.Label(card_ai, text="OpenAI 兼容地址，填到 /v1 即可", bg=C["card"],
                 fg=C["sub"], font=(FONT, 8), anchor="w").pack(
            fill="x", padx=(14, 14), pady=(0, 4))

        row_model = tk.Frame(card_ai, bg=C["card"])
        row_model.pack(fill="x", padx=14, pady=(0, 4))
        tk.Label(row_model, text="模型", bg=C["card"], fg=C["sub"],
                 font=(FONT, 8), width=10, anchor="w").pack(side="left")
        ttk.Entry(row_model, textvariable=self.ai_model_var).pack(
            side="left", fill="x", expand=True)

        row_timeout = tk.Frame(card_ai, bg=C["card"])
        row_timeout.pack(fill="x", padx=14, pady=(0, 4))
        tk.Label(row_timeout, text="超时", bg=C["card"], fg=C["sub"],
                 font=(FONT, 8), width=10, anchor="w").pack(side="left")
        ttk.Entry(row_timeout, textvariable=self.ai_timeout_var, width=6).pack(side="left")
        tk.Label(row_timeout, text="秒（5–40）", bg=C["card"], fg=C["sub"],
                 font=(FONT, 8)).pack(side="left", padx=(6, 0))

        row_key = tk.Frame(card_ai, bg=C["card"])
        row_key.pack(fill="x", padx=14, pady=(0, 4))
        tk.Label(row_key, text="API Key", bg=C["card"], fg=C["sub"],
                 font=(FONT, 8), width=10, anchor="w").pack(side="left")
        self.ai_key_entry = ttk.Entry(row_key, textvariable=self.ai_key_var, show="•")
        self.ai_key_entry.pack(side="left", fill="x", expand=True)
        tk.Button(row_key, text="显示", relief="flat", bd=0, bg=C["bg_soft"],
                  fg=C["text"], activebackground=C["bg_soft"],
                  activeforeground=C["text"], font=(FONT, 8), padx=8, pady=2,
                  cursor="hand2", command=self._toggle_ai_key).pack(side="left", padx=(6, 0))

        tk.Label(card_ai, text="只发送文件名与类别列表，不读正文；Key 只存本机 settings.json，不写操作日志。",
                 bg=C["card"], fg=C["sub"], font=(FONT, 8), anchor="w",
                 wraplength=470, justify="left").pack(fill="x", padx=14)
        aibtns = tk.Frame(card_ai, bg=C["card"])
        aibtns.pack(fill="x", padx=14, pady=(8, 12))
        ttk.Button(aibtns, text="保存 AI 设置", style="Accent.TButton",
                   command=self._save_ai).pack(side="left")
        ttk.Button(aibtns, text="用本地规则", command=self._disable_ai).pack(
            side="left", padx=(8, 0))
        self._refresh_ai_status()

        # 归档
        card5 = self._section(wrap, "材料归档")
        apath = str(archive.root())
        tk.Label(card5, text=apath, bg=C["card"], fg=C["muted"], font=(FONT, 9),
                 anchor="w", wraplength=470, justify="left").pack(fill="x", padx=14,
                                                                 pady=(12, 4))
        tk.Label(card5, text="目录规则：类别 / 学号-姓名 / 编号_材料名.pdf",
                 bg=C["card"], fg=C["sub"], font=(FONT, 9), anchor="w").pack(
            fill="x", padx=14)
        abtns = tk.Frame(card5, bg=C["card"])
        abtns.pack(fill="x", padx=14, pady=(10, 6))
        ttk.Button(abtns, text="更换目录", command=self._pick_archive_root).pack(side="left")
        ttk.Button(abtns, text="打开目录", command=self._open_archive).pack(side="left", padx=8)
        ttk.Button(abtns, text="归位全部", command=self._place_all).pack(side="left")
        ttk.Button(abtns, text="完整性检查", style="Ghost.TButton",
                   command=self._check_integrity).pack(side="left", padx=8)
        arow = tk.Frame(card5, bg=C["card"])
        arow.pack(fill="x", padx=14, pady=(0, 12))
        tk.Label(arow, text="归档时", bg=C["card"], fg=C["text"],
                 font=(FONT, 10)).pack(side="left", padx=(0, 10))
        self._seg(arow, [("copy", "复制文件"), ("mkdir", "仅建目录")],
                  "copy" if archive.auto_copy() else "mkdir",
                  self._pick_archive_copy).pack(side="left")

        # 归档规则：目录模板 + 文件名模板 + 类别映射
        rule = archive.load_rule()
        tk.Label(card5, text="规则模板", bg=C["card"], fg=C["text"],
                 font=(FONT, 10, "bold"), anchor="w").pack(fill="x", padx=14, pady=(2, 4))
        self.rule_dir_var = tk.StringVar(value=rule["dir_template"])
        self.rule_file_var = tk.StringVar(value=rule["file_template"])
        self._rule_field(card5, "目录模板", self.rule_dir_var)
        self._rule_field(card5, "文件名模板", self.rule_file_var)
        maprow = tk.Frame(card5, bg=C["card"])
        maprow.pack(fill="x", padx=14, pady=(4, 0))
        tk.Label(maprow, text="类别映射（每行 类别=子目录）", bg=C["card"], fg=C["sub"],
                 font=(FONT, 8)).pack(anchor="w")
        self.rule_map_text = tk.Text(maprow, height=4, wrap="word",
                                     bg=C["surface_alt"], fg=C["text"], insertbackground=C["text"],
                                     relief="flat", highlightthickness=1,
                                     highlightbackground=C["line"], font=(FONT, 9))
        self.rule_map_text.pack(fill="x", pady=(4, 0))
        maps = "\n".join("%s=%s" % (k, v) for k, v in sorted(rule["category_map"].items()))
        if not maps:
            maps = "# 例：团务材料=01-团务/证明材料\n# 例：学分材料=02-学分"
        self.rule_map_text.insert("1.0", maps)
        tk.Label(card5, text="变量：" + "  ".join("{%s}" % k for k in
                 ("category", "student", "code", "name", "cat", "sid", "who", "status", "date", "ext")),
                 bg=C["card"], fg=C["sub"], font=(FONT, 8), wraplength=470,
                 justify="left").pack(fill="x", padx=14, pady=(4, 0))
        rbtns = tk.Frame(card5, bg=C["card"])
        rbtns.pack(fill="x", padx=14, pady=(8, 4))
        ttk.Button(rbtns, text="保存规则", command=self._save_archive_rule,
                   style="Accent.TButton").pack(side="left")
        ttk.Button(rbtns, text="试算路径", command=self._preview_archive_rule).pack(side="left", padx=8)
        ttk.Button(rbtns, text="恢复默认", command=self._reset_archive_rule).pack(side="left")
        self.rule_preview_var = tk.StringVar(value=archive.preview_path(self._sample_doc()))
        tk.Label(card5, textvariable=self.rule_preview_var, bg=C["card"], fg=C["muted"],
                 font=(FONT, 8), wraplength=470, justify="left", anchor="w").pack(
            fill="x", padx=14, pady=(0, 12))

        # 材料模板：内置字段保留，只增删附加字段；弱实现但常驻
        card5b = self._section(wrap, "材料模板")
        can_tpl = self.window.can("template:config")
        toprow = tk.Frame(card5b, bg=C["card"])
        toprow.pack(fill="x", padx=14, pady=(12, 8))
        tk.Label(toprow, text="模板", bg=C["card"], fg=C["text"],
                 font=(FONT, 10)).pack(side="left", padx=(0, 10))
        self.tpl_type_var = tk.StringVar(value=TPL_TYPES[0][1])
        tpl_cb = ttk.Combobox(toprow, textvariable=self.tpl_type_var,
                              values=[label for _k, label in TPL_TYPES],
                              state="readonly", width=14)
        tpl_cb.pack(side="left")
        tpl_cb.bind("<<ComboboxSelected>>", lambda e: self._reload_template_fields())
        tk.Label(toprow, text="内置字段固定保留，仅追加附加字段", bg=C["card"],
                 fg=C["sub"], font=(FONT, 8)).pack(side="left", padx=(8, 0))

        self.tpl_tree = ttk.Treeview(card5b, columns=("label", "kind", "req"),
                                     show="headings", height=4, selectmode="browse")
        for col, title, width in (("label", "字段", 220), ("kind", "类型", 90),
                                  ("req", "必填", 60)):
            self.tpl_tree.heading(col, text=title)
            self.tpl_tree.column(col, width=width, anchor="w" if col == "label" else "center")
        self.tpl_tree.pack(fill="x", padx=14, pady=(0, 8))

        addrow = tk.Frame(card5b, bg=C["card"])
        addrow.pack(fill="x", padx=14, pady=(0, 4))
        tk.Label(addrow, text="字段", bg=C["card"], fg=C["sub"],
                 font=(FONT, 9)).pack(side="left")
        self.tpl_label_var = tk.StringVar()
        self.tpl_kind_var = tk.StringVar(value=TPL_KINDS[0][1])
        self.tpl_req_var = tk.BooleanVar(value=False)
        ttk.Entry(addrow, textvariable=self.tpl_label_var, width=18).pack(
            side="left", padx=(6, 0))
        tk.Label(addrow, text="类型", bg=C["card"], fg=C["sub"],
                 font=(FONT, 9)).pack(side="left", padx=(8, 0))
        ttk.Combobox(addrow, textvariable=self.tpl_kind_var,
                     values=[label for _k, label in TPL_KINDS],
                     state="readonly", width=9).pack(side="left", padx=(6, 0))
        tk.Checkbutton(addrow, text="必填", variable=self.tpl_req_var,
                       bg=C["card"], fg=C["text"], selectcolor=C["card"],
                       activebackground=C["card"], activeforeground=C["text"],
                       font=(FONT, 9)).pack(side="left", padx=(4, 0))
        self.tpl_add_btn = ttk.Button(addrow, text="添加字段",
                                      command=self._add_template_field)
        self.tpl_add_btn.pack(side="right")

        optrow = tk.Frame(card5b, bg=C["card"])
        optrow.pack(fill="x", padx=14, pady=(0, 6))
        tk.Label(optrow, text="下拉选项", bg=C["card"], fg=C["sub"],
                 font=(FONT, 9)).pack(side="left")
        self.tpl_opts_var = tk.StringVar()
        ttk.Entry(optrow, textvariable=self.tpl_opts_var).pack(side="left", fill="x",
                                                              expand=True, padx=(8, 8))
        self.tpl_del_btn = ttk.Button(optrow, text="删除选中",
                                      command=self._remove_template_field)
        self.tpl_del_btn.pack(side="right")
        tk.Label(card5b, text="下拉选项用逗号分隔；仅「下拉」类型使用。", bg=C["card"],
                 fg=C["sub"], font=(FONT, 8), anchor="w").pack(fill="x", padx=14,
                                                               pady=(0, 4))

        tpl_note = ("当前视角只读，需经办人 / 审核者 / 汇总者才能增删。"
                    if not can_tpl else
                    "附加字段会出现在提交表单、台账详情与 CSV 导出；删除只删附加字段。")
        tk.Label(card5b, text=tpl_note, bg=C["card"], fg=C["sub"], font=(FONT, 8),
                 anchor="w").pack(fill="x", padx=14, pady=(0, 12))
        if not can_tpl:
            self.tpl_add_btn.config(state="disabled")
            self.tpl_del_btn.config(state="disabled")
        self._reload_template_fields()

        # 话术模板：催交 / 群催交 / 回执 / 驳回 四类共 11 条，存本机
        card_tpl = self._section(wrap, "话术模板")
        tk.Label(card_tpl, text="共 11 条：催交、群催交、回执、驳回。\n"
                 "默认说法原样留着，改坏了能退回去。",
                 bg=C["card"], fg=C["muted"], font=(FONT, 9), anchor="w",
                 justify="left").pack(fill="x", padx=14, pady=(12, 4))
        vals = templates.load()
        changed = [templates.LABELS.get(k, k) for k in templates.DEFAULTS
                   if not templates.is_default(k, vals)]
        if changed:
            status = "当前 %d 条已改成你自己的说法：%s" % (len(changed),
                                                         "、".join(changed))
        else:
            status = "当前全部是默认说法"
        tk.Label(card_tpl, text=status, bg=C["card"], fg=C["text"], font=(FONT, 9),
                 anchor="w", wraplength=470, justify="left").pack(
                     fill="x", padx=14, pady=(0, 8))
        tbtn = tk.Frame(card_tpl, bg=C["card"])
        tbtn.pack(fill="x", padx=14, pady=(0, 6))
        ttk.Button(tbtn, text="编辑话术模板", command=self._open_templates).pack(
            side="left")
        ttk.Button(tbtn, text="导出话术", command=self._export_templates).pack(
            side="left", padx=8)
        ttk.Button(tbtn, text="导入话术", command=self._import_templates).pack(
            side="left")
        tk.Label(card_tpl, text="存在本机设置文件里，不随备份包走；"
                 "换电脑或交给下一届，用「导出话术 / 导入话术」带走。",
                 bg=C["card"], fg=C["sub"], font=(FONT, 8), anchor="w",
                 wraplength=470, justify="left").pack(fill="x", padx=14,
                                                     pady=(0, 12))

        # 数据
        card3 = self._section(wrap, "数据")
        path = str(app_data_dir())
        tk.Label(card3, text=path, bg=C["card"], fg=C["muted"], font=(FONT, 9),
                 anchor="w", wraplength=470, justify="left").pack(fill="x", padx=14, pady=(12, 8))
        btns = tk.Frame(card3, bg=C["card"])
        btns.pack(fill="x", padx=14, pady=(0, 12))
        ttk.Button(btns, text="打开目录", command=self._open_dir).pack(side="left")
        ttk.Button(btns, text="备份到文件", command=self._backup).pack(side="left", padx=8)
        ttk.Button(btns, text="从文件恢复", style="Danger.TButton",
                   command=self._restore).pack(side="left")
        btns2 = tk.Frame(card3, bg=C["card"])
        btns2.pack(fill="x", padx=14, pady=(0, 4))
        ttk.Button(btns2, text="导出交接包", command=self._export_handover).pack(
            side="left")
        ttk.Button(btns2, text="导入交接包", style="Danger.TButton",
                   command=self._import_handover).pack(side="left", padx=8)
        ttk.Button(btns2, text="导出换班模板", command=self._export_blank).pack(
            side="left")
        tk.Label(card3, text="交接包用于同班换届；换班模板给别的班，"
                 "不带姓名、台账与附件。原始材料文件需连同归档目录一起拷贝。",
                 bg=C["card"], fg=C["sub"], font=(FONT, 8), anchor="w",
                 wraplength=470, justify="left").pack(fill="x", padx=14,
                                                         pady=(0, 12))

        # 关于
        card4 = self._section(wrap, "关于")
        tk.Label(card4, text="班级操作台 v%s %s" % (VERSION, VERSION_LABEL),
                 bg=C["card"], fg=C["text"], font=(FONT, 10),
                 anchor="w").pack(fill="x", padx=14, pady=(12, 2))
        tk.Label(card4, text=REPO_URL, bg=C["card"], fg=C["sub"], font=(FONT, 9),
                 anchor="w").pack(fill="x", padx=14, pady=(0, 4))
        tk.Label(card4, text="数据只存在本机，卸载前请先备份。", bg=C["card"],
                 fg=C["sub"], font=(FONT, 9), anchor="w").pack(fill="x", padx=14,
                                                              pady=(0, 6))
        ttk.Button(card4, text="导出崩溃日志", command=self._export_crash).pack(
            anchor="w", padx=14, pady=(0, 12))

    def _bind_wheel(self, on):
        if on:
            self.top.bind_all("<MouseWheel>", self._on_wheel)
        else:
            self.top.unbind_all("<MouseWheel>")

    def _open_templates(self):
        """打开话术模板编辑器：两个窗口别同时抢滚轮。"""
        import ui_templates
        self._bind_wheel(False)
        try:
            ui_templates.open_templates(self.window, parent=self.top,
                                        on_close=self._templates_closed)
        except Exception as exc:
            self._bind_wheel(True)
            show_error(self.top, "打开话术模板失败", "%s" % exc,
                       "话术模板打不开，催交 / 回执 / 驳回仍是默认说法。",
                       "先照默认说法发；编辑器和设置都在本机，不联网。",
                       "重启应用后再点一次「编辑话术模板」。")

    def _templates_closed(self):
        try:
            self._bind_wheel(True)
            self._redraw()
        except tk.TclError:
            pass

    def _export_templates(self):
        """把改过的说法存成一个文件，换电脑或交给下一届照读。"""
        if not templates.changed():
            messagebox.showinfo(
                "导出话术",
                "当前 11 条全是默认说法，没有可导出的改动。\n\n"
                "先在「编辑话术模板」里改成班级自己的说法，再来导出。",
                parent=self.top)
            return
        path = filedialog.asksaveasfilename(
            parent=self.top, title="导出话术",
            defaultextension=".json",
            initialfile="话术模板.json",
            filetypes=[("话术文件", "*.json"), ("所有文件", "*.*")])
        if not path:
            return
        try:
            n = templates.export_file(path)
        except Exception as exc:
            show_error(self.top, "导出话术失败", "%s" % exc,
                       "文件没写出来，本机的话术没有改动。",
                       "换一个目录再导一次，比如桌面或文档。",
                       "若仍失败，把这段报错发我。")
            return
        if n:
            messagebox.showinfo(
                "导出话术",
                "已导出 %d 条改过的说法。\n\n文件：%s\n\n"
                "到另一台电脑上用「导入话术」读回来即可，"
                "没改过的条目本来就是默认，不用带。" % (n, path),
                parent=self.top)
        else:
            messagebox.showinfo(
                "导出话术",
                "这次没写出任何条目，文件里只有空模板。\n\n"
                "若刚恢复过默认，属正常；否则换一目录再导一次。",
                parent=self.top)

    def _import_templates(self):
        """读回一份话术：坏条目跳过并说清原因，不整份作废。"""
        path = filedialog.askopenfilename(
            parent=self.top, title="导入话术",
            filetypes=[("话术文件", "*.json"), ("所有文件", "*.*")])
        if not path:
            return
        try:
            applied, skipped, ignored = templates.import_file(path)
        except Exception as exc:
            show_error(self.top, "导入话术失败", "%s" % exc,
                       "文件没读进来，本机的话术没有改动。",
                       "确认选的是「导出话术」生成的文件，别用备份包。",
                       "换一份文件再导一次。")
            return
        lines = []
        if applied:
            lines.append("已导入 %d 条：%s" % (len(applied), "、".join(applied)))
        else:
            lines.append("没有导入任何一条。")
        if skipped:
            lines.append("\n跳过 %d 条：" % len(skipped))
            for label, why in skipped[:6]:
                lines.append("· %s：缺 %s" % (label, why))
            if len(skipped) > 6:
                lines.append("· 另有 %d 条同类问题" % (len(skipped) - 6))
        if ignored:
            lines.append("\n另有 %d 个不认识的条目已忽略。" % ignored)
        messagebox.showinfo("导入话术", "\n".join(lines), parent=self.top)
        self._redraw()

    def _on_wheel(self, event):
        for ch in self.top.winfo_children():
            if isinstance(ch, tk.Frame):
                for sub in ch.winfo_children():
                    if isinstance(sub, tk.Canvas):
                        try:
                            sub.yview_scroll(int(-event.delta / 120) or -1, "units")
                        except tk.TclError:
                            pass
                        return

    # ---------- 模板字段 ----------
    def _current_template_key(self):
        label = self.tpl_type_var.get()
        return next((k for k, lbl in TPL_TYPES if lbl == label), "custom")

    def _reload_template_fields(self):
        if not hasattr(self, "tpl_tree"):
            return
        for iid in self.tpl_tree.get_children():
            self.tpl_tree.delete(iid)
        self._tpl_rows = []
        key = self._current_template_key()
        try:
            rows = self.window.repo.template_custom(key)
        except Exception:
            rows = []
        for r in rows:
            self.tpl_tree.insert("", "end", values=(
                r.get("label") or "", TPL_KIND_MAP.get(r.get("type"), r.get("type") or ""),
                "是" if r.get("required") else "否"))
            self._tpl_rows.append(r)

    def _add_template_field(self):
        if not self.window.can("template:config"):
            return
        label = (self.tpl_label_var.get() or "").strip()
        kind = TPL_KIND_REV.get(self.tpl_kind_var.get(), "text")
        opts = [x.strip() for x in (self.tpl_opts_var.get() or "").split(",") if x.strip()]
        try:
            self.window.repo.add_template_field(
                self._current_template_key(), label, kind,
                bool(self.tpl_req_var.get()), opts)
        except Exception as e:
            messagebox.showwarning("模板字段", str(e), parent=self.top)
            return
        self.tpl_label_var.set("")
        self.tpl_opts_var.set("")
        self.tpl_req_var.set(False)
        self._reload_template_fields()
        submit = self.window.views.get("submit")
        if submit is not None and hasattr(submit, "reload_template"):
            submit.reload_template()
        self.window.refresh_all()

    def _remove_template_field(self):
        if not self.window.can("template:config"):
            return
        sel = self.tpl_tree.selection()
        if not sel:
            return
        idx = self.tpl_tree.index(sel[0])
        if idx >= len(self._tpl_rows):
            return
        row = self._tpl_rows[idx]
        if not messagebox.askyesno("删除字段",
                                   "确定删除附加字段「%s」？" % (row.get("label") or ""),
                                   parent=self.top):
            return
        try:
            self.window.repo.remove_template_field(row["id"])
        except Exception as e:
            messagebox.showwarning("模板字段", str(e), parent=self.top)
            return
        self._reload_template_fields()
        submit = self.window.views.get("submit")
        if submit is not None and hasattr(submit, "reload_template"):
            submit.reload_template()
        self.window.refresh_all()

    # ---------- 回调 ----------
    def _redraw(self):
        frac = 0.0
        try:
            frac = self._canvas.yview()[0]
        except (tk.TclError, AttributeError):
            pass
        self._build()
        try:
            self._canvas.yview_moveto(frac)
        except tk.TclError:
            pass

    def _pick_mode(self, mode):
        self.window.apply_appearance(mode=mode)
        self._redraw()

    def _pick_accent(self, name):
        self.window.apply_appearance(accent=name)
        self._redraw()

    def _pick_color(self):
        from tkinter import colorchooser
        cur = self.hex_var.get().strip() or C["primary"]
        rgb, hexval = colorchooser.askcolor(color=cur, parent=self.top,
                                            title="选择强调色")
        if not hexval:
            return
        self.hex_var.set(hexval.upper())
        self.window.apply_appearance(accent=hexval.upper())
        self._redraw()

    def _apply_hex(self):
        val = (self.hex_var.get() or "").strip()
        if len(val) != 7 or not val.startswith("#"):
            messagebox.showwarning("颜色格式", "请输入 6 位十六进制颜色，例如 #2F6FEB", parent=self.top)
            return
        try:
            int(val[1:], 16)
        except ValueError:
            messagebox.showwarning("颜色格式", "颜色值只能包含 0-9 与 A-F", parent=self.top)
            return
        self.window.apply_appearance(accent=val.upper())
        self._redraw()

    def _pick_density(self, value):
        self.window.apply_density(value)
        self._redraw()

    def _pick_sidebar(self, value):
        if (value == "collapsed") != self.window.collapsed:
            self.window.toggle_sidebar()
        self._redraw()

    def _pick_start_view(self, _e=None):
        label = self.view_var.get()
        key = next((k for k, lbl, _p, _i, _g in self.window.NAV if lbl == label), "dashboard")
        theme.save_ui("start_view", key)
        self.window.show_status("下次启动将打开「%s」" % label, temp=True)

    def _save_applicant_sid(self, _e=None):
        val = "".join(c for c in (self.applicant_var.get() or "") if c.isdigit())[:20]
        if val != (self.applicant_var.get() or ""):
            self.applicant_var.set(val)
        if val == str(getattr(self.window, "applicant_sid", "") or ""):
            return
        theme.save_ui("applicant_sid", val)
        self.window.applicant_sid = val
        self.window.refresh_all()
        if val and self.window.role == "applicant":
            self.window.mark_first_run(1)

    # ---------- AI 建议 ----------
    def _toggle_ai_key(self):
        try:
            self.ai_key_entry.config(show="" if self.ai_key_entry.cget("show") else "•")
        except tk.TclError:
            pass

    def _refresh_ai_status(self):
        try:
            text, kind = ai.status_text()
            self.ai_status.config(text=text, fg=C["primary"] if kind == "api" else C["muted"])
        except (tk.TclError, AttributeError):
            pass

    def _ai_form(self):
        return {
            "enabled": bool(self.ai_enabled.get()),
            "base_url": self.ai_base_var.get().strip(),
            "model": self.ai_model_var.get().strip(),
            "api_key": self.ai_key_var.get().strip(),
            "timeout": self.ai_timeout_var.get().strip(),
        }

    def _save_ai(self):
        cfg = self._ai_form()
        if cfg["enabled"]:
            if not cfg["base_url"] or not cfg["model"] or not cfg["api_key"]:
                messagebox.showwarning(
                    "AI 设置不完整",
                    "启用 API 需要填接口地址、模型和 API Key；只想用本地规则就取消勾选。",
                    parent=self.top)
                return
            if not cfg["base_url"].startswith(("http://", "https://")):
                messagebox.showwarning(
                    "接口地址无效", "接口地址需要以 http:// 或 https:// 开头。",
                    parent=self.top)
                return
        if not ai.save_config(cfg):
            messagebox.showwarning(
                "没有保存成功", "本机设置文件不可写，AI 配置没有落盘。",
                parent=self.top)
            return
        self.ai_timeout_var.set(str(ai.load_config().get("timeout", 20)))
        self._refresh_ai_status()
        self.window.toast("AI 设置已保存；下一次生成建议时生效")

    def _disable_ai(self):
        cfg = self._ai_form()
        cfg["enabled"] = False
        self.ai_enabled.set(False)
        if ai.save_config(cfg):
            self._refresh_ai_status()
            self.window.toast("已改为只用本地规则")

    # ---------- 归档 ----------
    def _pick_archive_root(self):
        cur = str(archive.root())
        path = filedialog.askdirectory(parent=self.top, title="选择归档根目录",
                                       initialdir=cur if os.path.isdir(cur) else "")
        if not path:
            return
        archive.save_root(path)
        self._redraw()
        self.window.show_status("归档根目录已切换", temp=True)

    def _open_archive(self):
        base = archive.root()
        try:
            base.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            self._data_error(
                "归档目录暂时打不开",
                "建目录时被系统拒绝（%s）。" % type(e).__name__,
                "已经归档的文件没有被移动或删除；本次只是无法打开目录。",
                "换一个可写的归档位置，或检查当前目录权限后重试。",
                "原文件仍在原位置；可以先导出备份，再调整归档目录。",
                actions=[("重试打开", self._open_archive)])
            return
        try:
            opened = archive.open_folder(base)
        except OSError:
            opened = False
        if not opened:
            self._data_error(
                "归档目录暂时打不开",
                "系统没有成功打开归档文件夹。",
                "文件仍在原位置，台账记录未变。",
                "可以在文件资源管理器里手动进入本机归档目录。",
                "需要时先导出备份，避免继续操作时误判文件位置。",
                actions=[("重试打开", self._open_archive)])

    def _check_integrity(self):
        open_integrity(self.top, self.window.repo, self.window)

    def _place_all(self):
        docs = [d for d in self.window.repo.list_docs() if d.get("status") == "已归档"]
        if not docs:
            messagebox.showinfo("没有可归位材料", "没有已归档材料可归位。", parent=self.top)
            return
        copied = 0
        placed = 0
        failed = []
        for d in docs:
            res = archive.place(d)
            if res.get("copied"):
                copied += 1
            if res.get("ok"):
                placed += 1
            else:
                failed.append("%s（%s）" % (d.get("name") or "未命名",
                                         res.get("note") or "复制失败"))
            if res.get("path"):
                try:
                    self.window.repo.set_arch(d.get("id"), res["path"],
                                              self.window.operator_name,
                                              self.window.role_label())
                except Exception as e:
                    failed.append("%s（台账路径写入失败：%s）"
                                  % (d.get("name") or "未命名",
                                     type(e).__name__))
        index_error = False
        try:
            index_error = not bool(archive.write_index(
                self.window.repo.list_docs()))
        except Exception:
            index_error = True
        self.window.refresh_all()
        msg = "已检查 %d 条，成功归位 %d 条，新复制 %d 个文件" % (
            len(docs), placed, copied)
        if failed:
            msg += "，失败 %d 条" % len(failed)
        if index_error:
            msg += "，归档索引表写入失败"
        self.window.toast(msg[:120])
        if failed:
            self._data_error(
                "部分归档文件没有归位",
                "有 %d 条处理失败：%s。" % (len(failed), "；".join(failed[:2])),
                "台账记录仍在；对应归档目录可能缺少文件，原文件没有被移动或删除。",
                "检查归档目录剩余空间与写入权限，再重新归位。",
                "原文件与备份仍可作为兜底；失败项不会自动删除。",
                actions=[("重新归位", self._place_all),
                         ("打开归档目录", self._open_archive)])

    def _pick_archive_copy(self, value):
        archive.set_auto_copy(value == "copy")
        self._redraw()

    def _sample_doc(self, rules=None):
        rules = rules or archive.load_rule()
        docs = self.window.repo.list_docs()
        mapped = set(rules.get("category_map") or {})
        for d in docs:
            if d.get("cat") in mapped and d.get("sid") and d.get("who") and d.get("code"):
                return d
        for d in docs:
            if d.get("sid") and d.get("who") and d.get("code"):
                return d
        if docs:
            return docs[0]
        return {"name": "体测成绩统计表", "cat": "班级事务", "who": "刘一帆",
                "sid": "250222", "code": "事务-002", "status": "已归档"}

    def _archive_rule_from_form(self):
        raw_map = self.rule_map_text.get("1.0", "end")
        mapping = {}
        for line in raw_map.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                raise ValueError("类别映射格式应为 类别=子目录：%s" % line)
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip()
            if not k or not v:
                raise ValueError("类别映射两侧都不能为空：%s" % line)
            mapping[k] = v
        return {"dir_template": self.rule_dir_var.get().strip(),
                "file_template": self.rule_file_var.get().strip(),
                "category_map": mapping}

    def _save_archive_rule(self):
        try:
            rule = archive.save_rule(self._archive_rule_from_form())
        except ValueError as e:
            messagebox.showwarning("规则不合法", str(e), parent=self.top)
            return
        self._redraw()
        self.window.show_status("归档规则已保存", temp=True)
        self.window.toast("归档规则已保存")

    def _preview_archive_rule(self):
        try:
            rule = archive.validate_rule(self._archive_rule_from_form())
            path = archive.preview_path(self._sample_doc(rule), rules=rule)
        except ValueError as e:
            self.rule_preview_var.set("试算失败：%s" % e)
            return
        self.rule_preview_var.set("试算：" + path)

    def _reset_archive_rule(self):
        if not messagebox.askyesno("恢复默认规则", "目录与文件名模板将恢复为默认，确定吗？",
                                   parent=self.top):
            return
        archive.save_rule(archive.default_rule())
        self._redraw()
        self.window.show_status("归档规则已恢复默认", temp=True)

    def _export_crash(self):
        from main import export_crash_log
        export_crash_log(self.top)

    def _open_dir(self):
        try:
            os.startfile(str(app_data_dir()))
        except Exception as e:
            show_error(
                self.top, "数据目录暂时打不开",
                "系统没有成功打开本机数据目录（%s）。" % type(e).__name__,
                "当前数据仍在原处；设置与台账不会因此丢失。",
                "稍后重试，或在文件资源管理器里手动进入本机应用数据目录。",
                "导出一次备份即可绕开目录问题；备份文件可另存到桌面。",
                actions=[("知道了", lambda: None)])

    def _data_error(self, title, what, impact, next_step, fallback,
                    actions=None):
        show_error(self.top, title, what, impact, next_step, fallback,
                   actions=actions or [("知道了", lambda: None)])

    def _backup(self):
        path = filedialog.asksaveasfilename(
            parent=self.top, title="备份到文件", defaultextension=".json",
            initialfile="class-console-backup.json",
            filetypes=[("JSON 备份", "*.json")])
        if not path:
            return
        try:
            data = self.window.repo.backup()
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            self._data_error(
                "备份没有写出去",
                "生成或写入备份文件时失败（%s）。" % type(e).__name__,
                "本机台账与文件没有变化；这个位置没有生成完整备份。",
                "换一个可写位置（如桌面），确认磁盘空间后重新导出。",
                "数据仍在原库；也可以先打开数据目录，把整个库文件复制留底。",
                actions=[("重新备份", self._backup)])
            return
        self.window.toast("已备份 %d 条材料" % len(data.get("docs", [])))

    def _export_handover(self):
        import datetime
        path = filedialog.asksaveasfilename(
            parent=self.top, title="导出届别交接包", defaultextension=".zip",
            initialfile="班级操作台-届别交接包-%s.zip" %
                        datetime.date.today().strftime("%Y-%m-%d"),
            filetypes=[("交接包 ZIP", "*.zip")])
        if not path:
            return
        try:
            info = handover.export_handover(
                self.window.repo, path, self.window.operator_name,
                self.window.role_label())
        except Exception as e:
            self._data_error(
                "交接包没有导出",
                "打包或写入 ZIP 时失败（%s）。" % type(e).__name__,
                "本机数据没有变化；目标位置没有生成完整交接包。",
                "换一个可写位置并确认磁盘空间，再重新导出。",
                "原台账仍在；可先用“备份到文件”留底，再排查归档目录权限。",
                actions=[("重新导出", self._export_handover)])
            return
        self.window.refresh_all()
        self.window.toast("交接包已导出：%d 条材料，%.1f KB" % (
            info["counts"]["docs"], info["size"] / 1024.0))

    def _export_blank(self):
        import datetime
        path = filedialog.asksaveasfilename(
            parent=self.top, title="导出换班模板", defaultextension=".zip",
            initialfile="班级换班模板-%s.zip" %
                        datetime.date.today().strftime("%Y-%m-%d"),
            filetypes=[("换班模板 ZIP", "*.zip")])
        if not path:
            return
        try:
            info = onboarding.write_template(self.window.repo, path)
        except Exception as e:
            self._data_error(
                "换班模板没有导出",
                "生成空白台账或写入 ZIP 时失败（%s）。" % type(e).__name__,
                "本机数据没有变化；目标位置没有生成完整模板。",
                "换一个可写位置并确认磁盘空间，再重新导出。",
                "原台账仍在；可先用“备份到文件”留底。",
                actions=[("重新导出", self._export_blank)])
            return
        self.window.refresh_all()
        self.window.toast("换班模板已导出：%.1f KB" % (info["size"] / 1024.0))

    def _import_handover(self):
        if not self.window.can("backup:restore"):
            self.window.toast("当前视角无权导入交接包")
            return
        path = filedialog.askopenfilename(
            parent=self.top, title="导入届别交接包",
            filetypes=[("交接包 ZIP", "*.zip")])
        if not path:
            return
        try:
            data = handover.read_handover(path)
        except ValueError as e:
            self._data_error(
                "交接包暂时读不了",
                str(e) + "。",
                "本机数据没有变化；没有覆盖任何材料或名单。",
                "重新选一个完整的交接包；先确认文件没有被占用或改过扩展名。",
                "本机台账仍在；可以先导出当前数据留底，再联系交接人重发。",
                actions=[("重选文件", self._import_handover)])
            return
        preview = audit.backup_preview(data, self.window.repo)
        if not preview["ok"]:
            self._data_error(
                "交接包与当前数据对不上",
                preview["text"],
                "本机数据没有变化；导入没有开始。",
                "让交接人重新导出交接包，或先用普通备份文件恢复。",
                "先导出当前数据留底，必要时逐条核对材料与名单。",
                actions=[("重选文件", self._import_handover)])
            return
        text = handover.handover_summary(data) + "\n\n" + preview["text"]
        if not messagebox.askyesno("导入交接包", text, parent=self.top):
            return
        try:
            self.window.repo.restore(
                data.get("docs", []), data.get("logs", []),
                data.get("roster"), data.get("tasks"),
                data.get("attachments"), data.get("templates"),
                data.get("events", []), data.get("exemptions", []),
                data.get("followups", []),
                data.get("projects", []),
                data.get("project_deliverables", []),
                data.get("project_events", []))
        except Exception as e:
            self._data_error(
                "交接包没有导入完成",
                "写入本机数据库时失败（%s），事务已回滚。" % type(e).__name__,
                "本机台账与名单保持导入前的状态，没有留下半套数据。",
                "先导出当前数据留底，再重试；连续失败时查看崩溃日志。",
                "原数据库仍在；可用普通备份文件恢复，或复制原库留底。",
                actions=[("重试导入", self._import_handover)])
            return
        try:
            self.window.repo.add_log("交接包", "导入 %s" % os.path.basename(path),
                                     self.window.operator_name,
                                     self.window.role_label(), src="本机")
        except Exception:
            self.window.toast("交接包已导入，但操作日志没有写入")
        self.window.refresh_all()
        self.window.toast("交接包已导入，请确认名单与归档目录")

    def _restore(self):
        path = filedialog.askopenfilename(
            parent=self.top, title="从文件恢复",
            filetypes=[("备份或换班模板", "*.json *.zip"),
                       ("JSON 备份", "*.json"), ("换班模板 ZIP", "*.zip")])
        if not path:
            return
        try:
            if path.lower().endswith(".zip"):
                data = onboarding.read_template(path)
            else:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
        except (OSError, json.JSONDecodeError, ValueError):
            self._data_error(
                "备份文件读不出来",
                "文件无法读取，或内容不是有效的 JSON。",
                "本机数据没有变化；恢复没有开始。",
                "重新选择本工作台导出的备份文件；不要手工改扩展名。",
                "先导出当前数据留底；原台账仍在，可继续正常使用。",
                actions=[("重选文件", self._restore)])
            return
        preview = audit.backup_preview(data, self.window.repo)
        if not preview["ok"]:
            self._data_error(
                "备份与当前数据对不上",
                preview["text"],
                "本机数据没有变化；恢复没有开始。",
                "换一份完整备份；确认导出后没有被手工编辑。",
                "先导出当前数据留底，再逐条核对材料与名单。",
                actions=[("重选文件", self._restore)])
            return
        if not messagebox.askyesno("恢复确认", preview["text"], parent=self.top):
            return
        try:
            self.window.repo.restore(data.get("docs", []), data.get("logs", []),
                                     data.get("roster"), data.get("tasks"),
                                     data.get("attachments"), data.get("templates"),
                                     data.get("events", []),
                                     data.get("exemptions", []),
                                     data.get("followups", []),
                                     data.get("projects", []),
                                     data.get("project_deliverables", []),
                                     data.get("project_events", []))
        except Exception as e:
            self._data_error(
                "恢复没有完成",
                "写入本机数据库时失败（%s），事务已回滚。" % type(e).__name__,
                "本机台账与名单保持恢复前的状态，没有留下半套数据。",
                "先导出当前数据留底，再重试；连续失败时查看崩溃日志。",
                "原数据库仍在；可复制原库留底，或换一份更早的备份。",
                actions=[("重试恢复", self._restore)])
            return
        self.window.refresh_all()
        self.window.toast("备份已恢复")

    def close(self):
        self._save_applicant_sid()
        try:
            self.top.grab_release()
        except tk.TclError:
            pass
        self.top.destroy()
