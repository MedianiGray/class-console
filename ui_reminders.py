# -*- coding: utf-8 -*-
"""提醒中心：顶栏入口 + 分组清单；弱实现但常驻，不依赖后台推送。"""

import tkinter as tk
from tkinter import ttk

import service
from database import days_until
from theme import FONT, C


def snapshot(repo, window):
    """按当前岗位与申请人学号汇总待办；只读，不写库。"""
    docs = repo.list_docs()
    if getattr(window, "role", "") == "applicant":
        sid = str(getattr(window, "applicant_sid", "") or "").strip()
        docs = [d for d in docs if sid and d.get("sid") == sid]
    pending = [d for d in docs if d.get("status") == "待审核"]
    rejected = [d for d in docs if d.get("status") == "已驳回"]

    task_alerts = []
    if window.can("task:manage"):
        for t in repo.list_tasks():
            if t.get("done"):
                continue
            left = days_until(t.get("deadline"))
            if left is not None and left <= 2:
                task_alerts.append((t, left))

    roster_absent = []
    if window.can("roster:manage"):
        try:
            roster_absent = repo.roster_check()["absent"]
        except Exception:
            roster_absent = []

    backlog = []
    overdue = []
    expired = []
    if window.can("docs:archive"):
        try:
            backlog = service.receipt_backlog(docs, repo.latest_receipts(),
                                              repo.list_roster())
            overdue = service.receipt_overdue(docs, repo.latest_receipts(),
                                              repo.list_roster())
        except Exception:
            backlog, overdue = [], []
    if window.can("roster:manage"):
        try:
            expired = service.expired_exemptions(repo.list_exemptions())
        except Exception:
            expired = []

    total = len(pending) + len(rejected) + len(task_alerts) + len(backlog) + len(overdue)
    if window.can("roster:manage"):
        total += len(roster_absent) + len(expired)
    return {"docs": docs, "pending": pending, "rejected": rejected,
            "task_alerts": task_alerts, "roster_absent": roster_absent,
            "receipt_backlog": backlog, "receipt_overdue": overdue,
            "exempt_expired": expired, "total": total}


def _fmt_doc(d):
    return (d.get("name") or "未命名",
            "%s · %s" % (d.get("who") or "—", d.get("time") or "—"))


def _fmt_task(pair):
    t, left = pair
    if left < 0:
        tail = "逾期 %d 天" % abs(left)
    elif left == 0:
        tail = "今天截止"
    else:
        tail = "剩 %d 天" % left
    return (t.get("title") or "未命名任务",
            "%s · %s" % (t.get("deadline") or "—", tail))


class ReminderDialog:
    def __init__(self, window, anchor=None):
        self.window = window
        # 班委视角分区多，行数收到 2，免得面板高过小屏
        self._row_limit = 2 if window.can("docs:archive") else 3
        self.top = tk.Toplevel(window.winfo_toplevel())
        self.top.title("提醒中心")
        self.top.transient(window.winfo_toplevel())
        self.top.resizable(False, False)
        self.top.configure(bg=C["bg"])
        self.top.bind("<Escape>", lambda e: self.close())
        self._build()
        self._place(anchor)
        try:
            self.top.focus_set()
        except tk.TclError:
            pass

    def _place(self, anchor):
        top = self.window.winfo_toplevel()
        top.update_idletasks()
        self.top.update_idletasks()
        w = 440
        # 内容超过这个高度就交给画布滚动，面板本身不再无限长
        sh = self.top.winfo_screenheight()
        h = max(420, min(672, sh - 96))
        if anchor is not None:
            x = anchor.winfo_rootx() - w + anchor.winfo_width() + 10
            y = anchor.winfo_rooty() + anchor.winfo_height() + 8
        else:
            x = top.winfo_rootx() + top.winfo_width() - w - 40
            y = top.winfo_rooty() + 70
        sw = self.top.winfo_screenwidth()
        sh = self.top.winfo_screenheight()
        x = max(8, min(x, sw - w - 8))
        y = max(8, min(y, sh - h - 48))
        self.top.geometry("%dx%d+%d+%d" % (w, h, x, y))

    @staticmethod
    def _norm_rows(rows):
        """行统一成 (主文, 次文, 记录)：老调用只给两段时记录留空。"""
        out = []
        for r in rows:
            if len(r) >= 3:
                out.append((r[0], r[1], r[2]))
            else:
                out.append((r[0], r[1], None))
        return out

    def _chase_row(self, rec):
        """提醒里直接给这个人起一段催交话术：省得切页、翻矩阵、再点格子。"""
        rv = self.window.views.get("roster")
        if rv is None or not hasattr(rv, "chase_for"):
            self.window.switch("roster")
            return
        rv.chase_for(rec.get("sid"), rec.get("who"))

    def _section(self, parent, title, count, rows, empty, action, action_text,
                 limit=None, row_link=None):
        limit = limit or getattr(self, "_row_limit", 3)
        if not rows:
            # 空分区收成一行：区块多时不再各占一张卡，把高度留给有内容的
            line = tk.Frame(parent, bg=C["bg"])
            line.pack(fill="x", pady=(0, 8))
            tk.Label(line, text=title, bg=C["bg"], fg=C["text"],
                     font=(FONT, 9, "bold")).pack(side="left")
            tk.Label(line, text="· " + empty, bg=C["bg"], fg=C["sub"],
                     font=(FONT, 8)).pack(side="left", padx=(6, 0))
            if action:
                link = tk.Label(line, text=action_text + " →", bg=C["bg"],
                                fg=C["primary"], font=(FONT, 8), cursor="hand2")
                link.pack(side="right")
                link.bind("<Button-1>", lambda e: (self.close(), action()))
            return line
        card = tk.Frame(parent, bg=C["card"], highlightthickness=1,
                        highlightbackground=C["line"])
        card.pack(fill="x", pady=(0, 10))
        head = tk.Frame(card, bg=C["card"])
        head.pack(fill="x", padx=14, pady=(11, 4))
        tk.Label(head, text=title, bg=C["card"], fg=C["text"],
                 font=(FONT, 10, "bold")).pack(side="left")
        tk.Label(head, text=str(count), bg=C["card"],
                 fg=C["primary"] if count else C["sub"],
                 font=(FONT, 9, "bold")).pack(side="left", padx=(6, 0))
        if action:
            link = tk.Label(head, text=action_text + " →", bg=C["card"], fg=C["primary"],
                            font=(FONT, 9), cursor="hand2")
            link.pack(side="right")
            link.bind("<Button-1>", lambda e: (self.close(), action()))
        for primary, secondary, payload in self._norm_rows(rows)[:limit]:
            row = tk.Frame(card, bg=C["card"])
            row.pack(fill="x", padx=14, pady=(0, 5))
            tk.Label(row, text=primary, bg=C["card"], fg=C["text"], font=(FONT, 9),
                     anchor="w").pack(side="left", fill="x", expand=True)
            if row_link and payload:
                link = tk.Label(row, text=row_link[0], bg=C["card"],
                                fg=C["primary"], font=(FONT, 8), cursor="hand2")
                link.pack(side="right", padx=(8, 0))
                link.bind("<Button-1>",
                          lambda e, rec=payload: (self.close(), row_link[1](rec)))
            tk.Label(row, text=secondary, bg=C["card"], fg=C["sub"], font=(FONT, 8),
                     anchor="e").pack(side="right")
        more = count - min(count, limit)
        if more > 0:
            tk.Label(card, text="还有 %d 条" % more, bg=C["card"], fg=C["sub"],
                     font=(FONT, 8), anchor="w").pack(fill="x", padx=14, pady=(0, 4))
        tk.Frame(card, bg=C["bg"]).pack(fill="x", pady=(0, 6))
        return card

    def _build(self):
        snap = snapshot(self.window.repo, self.window)
        head = tk.Frame(self.top, bg=C["bg"])
        head.pack(fill="x", padx=18, pady=(16, 10))
        tk.Label(head, text="提醒中心", bg=C["bg"], fg=C["text"],
                 font=(FONT, 15, "bold")).pack(side="left")
        tk.Label(head, text="%d 项待处理" % snap["total"], bg=C["bg"], fg=C["sub"],
                 font=(FONT, 9)).pack(side="right", pady=(4, 0))

        footer = tk.Frame(self.top, bg=C["bg"])
        footer.pack(side="bottom", fill="x", padx=18, pady=(6, 14))
        self._hint = tk.Label(footer, text="按当前岗位与申请人学号汇总；本机模式，不做推送。",
                              bg=C["bg"], fg=C["sub"], font=(FONT, 8))
        self._hint.pack(side="left")
        ttk.Button(footer, text="关闭", command=self.close).pack(side="right")

        # 分区多了会超出小屏：内容放进画布，滚轮翻，不留亮白滚动条
        wrap = tk.Frame(self.top, bg=C["bg"])
        wrap.pack(fill="both", expand=True, padx=(18, 8))
        self._canvas = tk.Canvas(wrap, bg=C["bg"], highlightthickness=0, bd=0)
        self._canvas.configure(yscrollcommand=self._on_scroll)
        self._canvas.pack(side="left", fill="both", expand=True)

        body = tk.Frame(self._canvas, bg=C["bg"])
        self._inner = self._canvas.create_window((0, 0), window=body, anchor="nw")
        body.bind("<Configure>", self._sync_scroll)
        self._canvas.bind("<Configure>",
                          lambda e: self._canvas.itemconfigure(self._inner, width=e.width))
        self._canvas.bind("<MouseWheel>", self._wheel)

        def go_docs(status):
            def _go():
                dv = self.window.views.get("docs")
                if dv is not None:
                    dv.status.set(status)
                    dv.refresh()
                self.window.switch("docs")
            return _go

        if self.window.can("docs:archive"):
            self._section(body, "待审材料", len(snap["pending"]),
                          [_fmt_doc(d) for d in snap["pending"]],
                          "没有待审材料", go_docs("待审核"), "去台账")
            self._section(body, "已驳回 · 待补交", len(snap["rejected"]),
                          [_fmt_doc(d) for d in snap["rejected"]],
                          "没有需补交的材料", go_docs("已驳回"), "去台账")
            self._section(body, "回执未落台账", len(snap["receipt_backlog"]),
                          [("%s · %s · %s" % (b["who"], b["cat"], b["response"]),
                            b.get("time") or "", b) for b in snap["receipt_backlog"]],
                          "回执都已核对入账", go_docs("全部"), "去台账",
                          row_link=("催交", self._chase_row))
            self._section(body, "承诺到期未补", len(snap["receipt_overdue"]),
                          [("%s · %s" % (b["who"], b["cat"]),
                            "承诺 %s · 逾 %d 天" % (b.get("time") or "—", b.get("days") or 0),
                            b)
                           for b in snap["receipt_overdue"]],
                          "没有到期未补的承诺",
                          lambda: self.window.switch("roster"), "去名单",
                          row_link=("催交", self._chase_row))
        else:
            self._section(body, "我的材料", len(snap["pending"]) + len(snap["rejected"]),
                          [_fmt_doc(d) for d in (snap["pending"] + snap["rejected"])],
                          "没有需要关注的材料", go_docs("全部"), "去台账")

        if self.window.can("task:manage"):
            self._section(body, "任务临期 / 逾期", len(snap["task_alerts"]),
                          [_fmt_task(x) for x in snap["task_alerts"]],
                          "没有临期或逾期任务",
                          lambda: self.window.switch("tasks"), "去任务")
        else:
            self._section(body, "任务提醒", 0, [], "当前视角不显示任务提醒", None, "")

        if self.window.can("roster:manage"):
            self._section(body, "延期已到期", len(snap["exempt_expired"]),
                          [("%s · %s" % (b["who"], b["cat"]), "至 %s" % b["until"], b)
                           for b in snap["exempt_expired"]],
                          "没有到期的延期",
                          lambda: self.window.switch("roster"), "去名单",
                          row_link=("催交", self._chase_row))
            self._section(body, "名单未交", len(snap["roster_absent"]),
                          [("%s · %s" % (r.get("sid") or "—", r.get("who") or "—"), "",
                            r)
                           for r in snap["roster_absent"]],
                          "名单没有未交人员",
                          lambda: self.window.switch("roster"), "去名单",
                          row_link=("催交", self._chase_row))
        else:
            self._section(body, "名单提醒", 0, [], "当前视角不显示名单提醒", None, "")

        self._bind_wheel(body)
        self.top.after_idle(self._sync_scroll)

    def _sync_scroll(self, _event=None):
        box = self._canvas.bbox("all")
        if not box:
            return
        self._canvas.configure(scrollregion=box)
        tall = (box[3] - box[1]) > self._canvas.winfo_height() + 2
        self._hint.configure(
            text=("按当前岗位汇总 · 还有内容，滚轮往下翻" if tall
                  else "按当前岗位与申请人学号汇总；本机模式，不做推送。"))
        if not tall:
            self._canvas.yview_moveto(0)

    def _on_scroll(self, first, last):
        pass

    def _wheel(self, event):
        box = self._canvas.bbox("all") or (0, 0, 0, 0)
        if (box[3] - box[1]) > self._canvas.winfo_height():
            self._canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")
            return "break"

    def _bind_wheel(self, widget):
        """滚轮绑到每个子控件上：Tk 的画布不会自动把滚轮事件转给内层 Frame。"""
        widget.bind("<MouseWheel>", self._wheel)
        for child in widget.winfo_children():
            self._bind_wheel(child)

    def close(self):
        try:
            self.top.destroy()
        except tk.TclError:
            pass


def open_reminders(window, anchor=None):
    return ReminderDialog(window, anchor)
