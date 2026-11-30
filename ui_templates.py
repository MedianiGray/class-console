# -*- coding: utf-8 -*-
"""通知话术模板编辑器：左边选一条，右边改文字，下面看效果。

改的是本机 settings.json 的 templates 段，不动代码、不用重打包。
默认版本原样保留，改坏了随时能退回去。
"""

import tkinter as tk
from tkinter import ttk, messagebox

import templates
import theme
from theme import FONT, C

ENTRY = "班级操作台 → 提交材料"

# 预览用的示例值：都标成"示例"，真发的时候走实际数据
SAMPLE = {
    "chase": dict(name="覃祖悦同学", cats="团务材料、奖助材料",
                  deadline="12-05 18:00", entry=ENTRY),
    "group_head": dict(tag="【材料补交】", ncat=2, nwho=3),
    "group_row": dict(cat="奖助材料", n=2, names="覃祖悦、韦小满"),
    "group_deadline": dict(deadline="12-05 18:00", entry=ENTRY),
    "group_entry": dict(entry=ENTRY),
    "group_tail": {},
    "receipt_submitted": dict(head="覃祖悦，", cat="团务材料", entry=ENTRY),
    "receipt_outside": dict(head="覃祖悦，", cat="团务材料"),
    "receipt_later": dict(head="覃祖悦，", cat="团务材料",
                          when="12-05 18:00 前", entry=ENTRY),
    "reject_reason": dict(head="覃祖悦，", cat="团务材料", reason="缺盖章页",
                          act="麻烦按这个改一下，重新到「%s」提交" % ENTRY,
                          entry=ENTRY, deadline="", end="，交完跟我说一声。"),
    "reject_plain": dict(head="覃祖悦，", cat="团务材料",
                         act="麻烦按材料要求核对一遍，重新到「%s」提交" % ENTRY,
                         entry=ENTRY, deadline="", end="，交完跟我说一声。"),
}


def open_templates(window, key=None, parent=None, on_close=None):
    return TemplateDialog(window, key, parent, on_close)


class TemplateDialog:
    def __init__(self, window, key=None, parent=None, on_close=None):
        self.window = window
        self.on_close = on_close
        self.draft = templates.load()
        self.key = None
        self.dirty = False
        self._after = None
        self.parent = parent or window.winfo_toplevel()
        self.top = tk.Toplevel(self.parent)
        self.top.title("通知话术模板")
        self.top.transient(self.parent)
        self.top.minsize(820, 560)
        self._center(880, 640)
        self._build()
        self._fill_list()
        self._select(key or templates.CATALOG[0][0])
        self.top.bind("<Escape>", lambda e: self.close())
        try:
            self.top.grab_set()
        except tk.TclError:
            pass

    def _center(self, w, h):
        top = self.parent
        top.update_idletasks()
        base_w = top.winfo_width() or 1100
        base_h = top.winfo_height() or 700
        x = top.winfo_rootx() + max(0, (base_w - w) // 2)
        y = top.winfo_rooty() + max(0, (base_h - h) // 3)
        self.top.geometry("%dx%d+%d+%d" % (w, h, x, y))

    # ---------- 构件 ----------
    def _build(self):
        self.top.configure(bg=C["bg"])
        theme.apply_tk_defaults(self.top)

        head = tk.Frame(self.top, bg=C["bg"])
        head.pack(fill="x", padx=20, pady=(16, 6))
        tk.Label(head, text="通知话术模板", bg=C["bg"], fg=C["text"],
                 font=(FONT, 14, "bold"), anchor="w").pack(fill="x")
        tk.Label(head, text="催交、群催交、回执、驳回要说的话都存在这里。"
                 "改措辞不用改代码，保存后下一次生成就用新说法。",
                 bg=C["bg"], fg=C["muted"], font=(FONT, 9), anchor="w",
                 wraplength=800, justify="left").pack(fill="x", pady=(2, 0))

        footer = tk.Frame(self.top, bg=C["bg"])
        footer.pack(side="bottom", fill="x", padx=20, pady=(8, 14))
        ttk.Button(footer, text="关闭", style="Ghost.TButton",
                   command=self.close).pack(side="right")
        ttk.Button(footer, text="恢复默认", style="Ghost.TButton",
                   command=self._reset_one).pack(side="right", padx=8)
        ttk.Button(footer, text="保存", style="Accent.TButton",
                   command=self._save).pack(side="right")
        tk.Label(footer, text="占位符写成 %(名字)s；写成 %(!名字)s 表示该项为空时整行不出",
                 bg=C["bg"], fg=C["sub"], font=(FONT, 8), anchor="w").pack(
                     side="left")

        body = tk.Frame(self.top, bg=C["bg"])
        body.pack(fill="both", expand=True, padx=20, pady=(6, 0))

        left = tk.Frame(body, bg=C["card"], width=216, highlightthickness=1,
                        highlightbackground=C["line"])
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        tk.Label(left, text="11 条话术", bg=C["card"], fg=C["muted"],
                 font=(FONT, 8), anchor="w").pack(fill="x", padx=12, pady=(10, 4))
        self.lst = tk.Listbox(left, bg=C["card"], fg=C["text"], bd=0,
                              highlightthickness=0, activestyle="none",
                              font=(FONT, 10), selectbackground=C["primary_soft"],
                              selectforeground=C["primary"], exportselection=False)
        self.lst.pack(fill="both", expand=True, padx=(6, 6), pady=(0, 10))
        self.lst.bind("<<ListboxSelect>>", self._on_pick)

        right = tk.Frame(body, bg=C["bg"])
        right.pack(side="left", fill="both", expand=True, padx=(14, 0))

        self.name_lb = tk.Label(right, text="", bg=C["bg"], fg=C["text"],
                                font=(FONT, 11, "bold"), anchor="w")
        self.name_lb.pack(fill="x")
        self.fields_lb = tk.Label(right, text="", bg=C["bg"], fg=C["muted"],
                                  font=(FONT, 8), anchor="w", wraplength=580,
                                  justify="left")
        self.fields_lb.pack(fill="x", pady=(2, 8))

        box = tk.Frame(right, bg=C["card"], highlightthickness=1,
                       highlightbackground=C["line"])
        box.pack(fill="both", expand=True)
        self.editor = tk.Text(box, wrap="word", bd=0, relief="flat", height=9,
                              bg=C["card"], fg=C["text"], insertbackground=C["text"],
                              font=(FONT, 10), padx=12, pady=10, undo=True)
        self.editor.pack(fill="both", expand=True, padx=1, pady=1)
        self.editor.bind("<KeyRelease>", self._on_edit)
        self.editor.bind("<<Paste>>", self._on_edit)

        pv_head = tk.Frame(right, bg=C["bg"])
        pv_head.pack(fill="x", pady=(12, 4))
        tk.Label(pv_head, text="预览", bg=C["bg"], fg=C["text"],
                 font=(FONT, 9, "bold"), anchor="w").pack(side="left")
        tk.Label(pv_head, text="示例数据：覃祖悦 / 团务材料 / 12-05 18:00，"
                 "真发时换成实际值", bg=C["bg"], fg=C["sub"],
                 font=(FONT, 8), anchor="w").pack(side="left", padx=8)

        self.pv = tk.Text(right, wrap="word", bd=0, relief="flat", height=7,
                          bg=C["card"], fg=C["text"], font=(FONT, 10),
                          padx=12, pady=10, highlightthickness=1,
                          highlightbackground=C["line"], cursor="arrow")
        self.pv.pack(fill="both")
        self.pv.configure(state="disabled")

    # ---------- 列表与选中 ----------
    def _fill_list(self):
        self.lst.delete(0, "end")
        self.keys = [k for k, _l, _f in templates.CATALOG]
        for key, label, _fields in templates.CATALOG:
            mark = "" if templates.is_default(key, self.draft) else "  改"
            self.lst.insert("end", "%s%s" % (label, mark))

    def _select(self, key):
        if key not in self.keys:
            key = self.keys[0]
        idx = self.keys.index(key)
        self.lst.selection_clear(0, "end")
        self.lst.selection_set(idx)
        self.lst.see(idx)
        self._load_key(key)

    def _on_pick(self, _e=None):
        sel = self.lst.curselection()
        if not sel:
            return
        key = self.keys[sel[0]]
        if key == self.key:
            return
        self._commit()
        self._load_key(key)

    def _load_key(self, key):
        self.key = key
        label = templates.LABELS.get(key, key)
        self.name_lb.config(text=label)
        info = templates.FIELDS.get(key, "")
        self.fields_lb.config(text="可用占位符：" + info if info else "这一条不含占位符")
        self.editor.delete("1.0", "end")
        self.editor.insert("1.0", self.draft.get(key, ""))
        self._refresh_pv()

    def _commit(self):
        if not self.key:
            return
        text = self.editor.get("1.0", "end-1c")
        if text != self.draft.get(self.key):
            self.draft[self.key] = text
            self.dirty = True

    # ---------- 编辑与预览 ----------
    def _on_edit(self, _e=None):
        self._commit()
        if self._after:
            try:
                self.top.after_cancel(self._after)
            except Exception:
                pass
        self._after = self.top.after(160, self._refresh_pv)

    def _refresh_pv(self):
        self._after = None
        if not self.key:
            return
        vals = SAMPLE.get(self.key, {})
        try:
            out = templates.render(self.draft.get(self.key, ""), **vals)
        except Exception as exc:
            out = "这条模板渲染不成话：%s" % exc
        missing = templates.missing_tokens(self.key, self.draft.get(self.key, ""))
        if missing:
            out += "\n\n（提醒：这条少了 %s，发出去会缺内容）" % "、".join(
                "%%(%s)s" % m for m in missing)
        self.pv.configure(state="normal")
        self.pv.delete("1.0", "end")
        self.pv.insert("1.0", out.strip() or "（空）")
        self.pv.configure(state="disabled")

    # ---------- 动作 ----------
    def _reset_one(self):
        if not self.key:
            return
        label = templates.LABELS.get(self.key, self.key)
        if not messagebox.askyesno(
                "恢复默认", "把「%s」改回出厂说法？\n\n点保存后才真正生效。" % label,
                parent=self.top):
            return
        self.editor.delete("1.0", "end")
        self.editor.insert("1.0", templates.DEFAULTS.get(self.key, ""))
        self._commit()
        self._refresh_pv()

    def _save(self):
        self._commit()
        warn = []
        for key in self.keys:
            miss = templates.missing_tokens(key, self.draft.get(key, ""))
            if miss and not templates.is_default(key, self.draft):
                warn.append("「%s」少了 %s" % (templates.LABELS.get(key, key),
                                             "、".join("%%(%s)s" % m for m in miss)))
        if warn:
            if not messagebox.askyesno(
                    "这几条缺占位符", "\n".join(warn) + "\n\n少了这些，发出去的信息会缺"
                    "关键内容（比如缺哪类材料）。仍然保存吗？", parent=self.top):
                return
        templates.save(self.draft)
        self.draft = templates.load()
        self.dirty = False
        self._fill_list()
        self._select(self.key)
        try:
            self.window.toast("话术模板已保存，下次催交 / 回执 / 驳回就用新说法")
        except Exception:
            pass

    def close(self):
        if self.dirty:
            self._commit()
            changed = [k for k in self.keys
                       if self.draft.get(k, "") != templates.load().get(k, "")]
            if changed and not messagebox.askyesno(
                    "还没保存", "有 %d 条改过还没保存，关掉就丢了。确定关闭？"
                    % len(changed), parent=self.top):
                return
        try:
            self.top.grab_release()
        except Exception:
            pass
        self.top.destroy()
        if self.on_close:
            try:
                self.on_close()
            except Exception:
                pass

