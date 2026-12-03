# -*- coding: utf-8 -*-
"""实机点击证据模式（`--ui-evidence DIR`）。

解决一件事：打包出来的 exe 在真实 Windows 上，按钮到底能不能点到、点下去
界面有没有变。做法不碰业务逻辑，只做两件只读的事：

1. 把当前窗口里可点的目标（导航项、批量工具、文件工具页签与关闭）的真实
   屏幕坐标写进 `targets.json`；
2. 把当前界面状态（哪一页、开着哪些对话框、文件工具停在哪一页签）写进
   `state.json`。

外部 `tools/ui_click_evidence.py` 用 Windows 真实鼠标事件按坐标点击，再读
`state.json` 核对结果并截图。程序本身不代替点击，也不写操作日志。
"""

import json
import os
import tempfile
import time
import tkinter as tk

POLL_MS = 200

# 这些导航页按顺序暴露；没有权限或未登记的页自动跳过。
NAV_TARGETS = ("dashboard", "projects", "competition", "product", "data", "event",
               "auto", "media", "doctools", "docs", "files", "roster", "hub")


def _atomic_write(path, text):
    """先写临时文件再替换，外部轮询不会读到半截 JSON。"""
    folder = os.path.dirname(path) or "."
    fd, tmp = tempfile.mkstemp(prefix=".ev-", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except OSError:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def _center(widget):
    """控件中心点的屏幕坐标；不可见或太小时返回 None。"""
    try:
        if not widget.winfo_ismapped():
            return None
        w, h = widget.winfo_width(), widget.winfo_height()
        if w <= 2 or h <= 2:
            return None
        return [widget.winfo_rootx() + w // 2, widget.winfo_rooty() + h // 2]
    except (tk.TclError, AttributeError):
        return None


def _target(name, widget, expect, note=""):
    point = _center(widget)
    if point is None:
        return None
    return {"name": name, "x": point[0], "y": point[1],
            "expect": expect, "note": note}


def _is_toplevel(widget):
    """判断是不是独立窗口。

    用 winfo_class 而不是 isinstance：Tk 的 Toplevel 子类多，
    按类型判会漏；类名是 Tk 自己的说法，最稳。
    """
    try:
        return widget.winfo_class() == "Toplevel"
    except (tk.TclError, AttributeError):
        return isinstance(widget, tk.Toplevel)


def _toplevels(widget, depth=0):
    """递归找出所有 Toplevel。

    Tk 的 Toplevel 挂在创建它时的 master 下面，不一定直接挂主窗口；
    「文件工具」是从文件室视图里拉起来的，所以在 root 的一级子节点里
    永远找不到。只扫一层就会漏掉对话框，证据会误判成“没打开”。
    """
    found = []
    if depth > 8:
        return found
    try:
        children = widget.winfo_children()
    except (tk.TclError, AttributeError):
        return found
    for child in children:
        try:
            if _is_toplevel(child):
                if child.winfo_exists():
                    found.append(child)
                continue
        except tk.TclError:
            continue
        found.extend(_toplevels(child, depth + 1))
    return found


def _dialogs(win):
    """所有对话框：既扫 App 自己这棵树，也扫它所在的顶层窗口。

    设置对话框是用 `window.winfo_toplevel()` 建的，挂在真正的 Tk 根上，
    和 App 是兄弟节点；只从 App 往下扫永远看不到它，证据就会误判成
    「设置没打开」。
    """
    found = _toplevels(win)
    try:
        top = win.winfo_toplevel()
    except (tk.TclError, AttributeError):
        return found
    if top is not win:
        for dlg in _toplevels(top):
            if dlg not in found:
                found.append(dlg)
    return found


def _filetools_dialogs(root):
    """当前打开的「文件工具」对话框。"""
    found = []
    for child in _dialogs(root):
        try:
            if child.title() == "文件工具":
                found.append(child)
        except tk.TclError:
            continue
    return found


# 各视图只要按约定留了同名引用，就自动纳入可点目标，不用逐个改视图。
VIEW_ACTIONS = (("btn_new", "new"), ("btn_pre", "preflight"))

CLOSE_LABELS = ("取消", "关闭", "Cancel", "Close")


def _current_view(win):
    views = getattr(win, "views", None)
    if views is None:
        return None
    # 用 dict.get 避开 LazyViews.get 的“访问即构建”
    return dict.get(views, getattr(win, "current", ""))


def _descendants(widget, depth=0):
    out = []
    if depth > 9:
        return out
    try:
        children = widget.winfo_children()
    except (tk.TclError, AttributeError):
        return out
    for child in children:
        out.append(child)
        out.extend(_descendants(child, depth + 1))
    return out


def _widget_text(widget):
    for opt in ("text",):
        try:
            value = widget.cget(opt)
        except (tk.TclError, AttributeError):
            continue
        if isinstance(value, str):
            return value.strip()
    return ""


def _close_target(dialog, title):
    """对话框上那个「取消 / 关闭」按钮。

    对话框各不相同，但关掉它们的按钮文案是统一的；按文案找，
    比给每个对话框都加一条引用省事，也不依赖具体布局。
    """
    for child in _descendants(dialog):
        try:
            cls = child.winfo_class()
        except (tk.TclError, AttributeError):
            continue
        if cls not in ("Button", "TButton"):
            continue
        if _widget_text(child) in CLOSE_LABELS:
            return _target("dialog:close", child, {"no_dialog": title},
                           "「%s」的关闭按钮" % title)
    return None


def collect_targets(win):
    """当前这一步能点的目标。"""
    out = []
    # 八个专项工作台不在侧栏里铺开，而是「专项工作台」一行点开浮层再选；
    # 所以要暴露组头与浮层里的卡片，不能只找 nav_items。
    heads = getattr(win, "group_heads", {}) or {}
    head = (heads.get("project") or (None,))[0]
    if head is not None:
        row = _target("group:project", head, {"pop": True}, "侧栏「专项工作台」入口")
        if row:
            out.append(row)
    if getattr(win, "workbench_pop", None) is not None:
        for key, cell in (getattr(win, "workbench_cards", {}) or {}).items():
            row = _target("pop:%s" % key, cell, {"page": key}, "浮层里的「%s」" % key)
            if row:
                out.append(row)

    # 顶栏齿轮：设置对话框唯一的入口，点它才谈得上「在界面上自检」
    gear = getattr(win, "gear_btn", None)
    if gear is not None:
        row = _target("nav:settings", gear, {"dialog": "设置"}, "顶栏「设置」")
        if row:
            out.append(row)

    nav = getattr(win, "nav_items", {}) or {}
    for key in NAV_TARGETS:
        item = nav.get(key)
        widget = item[0] if item else None
        if widget is None:
            continue
        row = _target("nav:%s" % key, widget, {"page": key},
                      "侧栏「%s」入口" % key)
        if row:
            out.append(row)

    # 用 dict.get 而不是 LazyViews.get：没建过的视图不要为了取证去建，
    # 否则证据模式会把「按需构建」的启动路径改掉。
    try:
        files = dict.get(win.views, "files") if win.views is not None else None
    except Exception:
        files = None
    btn_tools = getattr(files, "btn_tools", None)
    if btn_tools is not None:
        row = _target("files:tools", btn_tools,
                      {"dialog": "文件工具"}, "文件室「批量工具」")
        if row:
            out.append(row)

    view = _current_view(win)
    if view is not None:
        for attr, suffix in VIEW_ACTIONS:
            widget = getattr(view, attr, None)
            if widget is None:
                continue
            row = _target("%s:%s" % (getattr(win, "current", ""), suffix), widget,
                          {}, "当前工作台主按钮 %s" % attr)
            if row:
                out.append(row)

    # 视图可以自己补目标（对话框里的输入框、保存键这类只在开窗时存在的控件）
    extra = getattr(view, "evidence_targets", None) if view is not None else None
    if callable(extra):
        try:
            items = dict(extra() or {})
        except Exception:
            items = {}
        for key, widget in items.items():
            row = _target(key, widget, {}, "视图自报目标 %s" % key)
            if row:
                out.append(row)

    for dialog in _dialogs(win):
        try:
            title = dialog.title()
        except tk.TclError:
            continue
        if not dialog.winfo_ismapped():
            continue
        row = _close_target(dialog, title)
        if row:
            out.append(row)

    for dialog in _dialogs(win):
        owner = getattr(dialog, "evidence_owner", None)
        btn = getattr(owner, "btn_envcheck", None) if owner is not None else None
        if btn is None:
            continue
        row = _target("settings:envcheck", btn, {}, "设置里的「开始自检」")
        if row:
            out.append(row)

    for dialog in _filetools_dialogs(win):
        owner = getattr(dialog, "evidence_owner", None)
        if owner is None:
            continue
        tabs = getattr(owner, "_tab_buttons", {}) or {}
        for key, btn in tabs.items():
            row = _target("filetools:tab:%s" % key, btn,
                          {"filetools_tab": key}, "文件工具页签 %s" % key)
            if row:
                out.append(row)
        row = _target("filetools:close", getattr(owner, "btn_close", None),
                      {"no_dialog": "文件工具"}, "文件工具「关闭」")
        if row:
            out.append(row)
    return out


def collect_state(root, win):
    dialogs = []
    for child in _toplevels(root):
        try:
            if child.winfo_ismapped():
                dialogs.append(child.title())
        except tk.TclError:
            continue
    tools = _filetools_dialogs(root)
    owner = getattr(tools[0], "evidence_owner", None) if tools else None
    tab = getattr(owner, "tab", "") if owner is not None else ""
    try:
        rect = [root.winfo_rootx(), root.winfo_rooty(),
                root.winfo_width(), root.winfo_height()]
        title = root.title()
    except tk.TclError:
        rect, title = [0, 0, 0, 0], ""
    status = ""
    view = _current_view(win)
    if view is not None:
        widget = getattr(view, "status", None)
        if widget is not None:
            try:
                status = widget.cget("text") or ""
            except (tk.TclError, AttributeError):
                status = ""
    env = ""
    for child in _toplevels(root):
        owner = getattr(child, "evidence_owner", None)
        label = getattr(owner, "env_result", None) if owner is not None else None
        if label is None:
            continue
        try:
            env = label.cget("text") or ""
        except (tk.TclError, AttributeError):
            env = ""

    counters = {}
    if view is not None:
        hook = getattr(view, "evidence_counters", None)
        if callable(hook):
            try:
                counters = dict(hook() or {})
            except Exception:
                counters = {}
    dbg = {}
    try:
        v = _current_view(win)
        dbg["view"] = type(v).__name__ if v is not None else ""
        if v is not None:
            try:
                dbg["view_geo"] = "mapped=%s %sx%s children=%d" % (
                    v.winfo_ismapped(), v.winfo_width(), v.winfo_height(),
                    len(v.winfo_children()))
            except tk.TclError:
                dbg["view_geo"] = "gone"
        for attr in ("summary", "hint", "status"):
            w = getattr(v, attr, None) if v is not None else None
            if w is not None:
                try:
                    dbg[attr] = (w.cget("text") or "")[:60]
                except (tk.TclError, AttributeError):
                    pass
        for attr in ("status_left", "sub_label"):
            w = getattr(win, attr, None)
            if w is not None:
                try:
                    dbg[attr] = (w.cget("text") or "")[:60]
                except (tk.TclError, AttributeError):
                    pass
        for attr in ("btn_new", "btn_pre"):
            w = getattr(v, attr, None) if v is not None else None
            if w is None:
                dbg[attr] = "missing"
                continue
            try:
                parent = w.master
                dbg[attr] = "%s %sx%s parent=%s mapped=%s %sx%s" % (
                    w.winfo_ismapped(), w.winfo_width(), w.winfo_height(),
                    parent.winfo_class(), parent.winfo_ismapped(),
                    parent.winfo_width(), parent.winfo_height())
            except tk.TclError:
                dbg[attr] = "gone"
    except Exception as exc:
        dbg["error"] = "%s: %s" % (type(exc).__name__, exc)
    return {"page": getattr(win, "current", ""), "title": title, "dbg": dbg,
            "pop": getattr(win, "workbench_pop", None) is not None,
            "dialogs": dialogs, "filetools_tab": tab, "rect": rect,
            "status": status, "counters": counters, "env": env,
            "ts": round(time.time(), 3)}


def start(root, win, outdir):
    """在事件循环里挂一个轻量轮询，持续刷新 targets.json 与 state.json。"""
    os.makedirs(outdir, exist_ok=True)
    state_path = os.path.join(outdir, "state.json")
    targets_path = os.path.join(outdir, "targets.json")
    info_path = os.path.join(outdir, "info.json")

    _atomic_write(info_path, json.dumps(
        {"pid": os.getpid(), "version_file": True}, ensure_ascii=False))

    def tick():
        try:
            state = collect_state(root, win)
            state["ready"] = bool(getattr(win, "_content_ready", False))
            _atomic_write(state_path, json.dumps(state, ensure_ascii=False))
            _atomic_write(targets_path, json.dumps(
                {"ts": round(time.time(), 3), "targets": collect_targets(win)},
                ensure_ascii=False))
        except Exception as exc:  # 证据模式出错不能拖垮正常打开
            try:
                _atomic_write(state_path, json.dumps(
                    {"error": "%s: %s" % (type(exc).__name__, exc)},
                    ensure_ascii=False))
            except OSError:
                pass
        root.after(POLL_MS, tick)

    root.after(POLL_MS, tick)
    return state_path
