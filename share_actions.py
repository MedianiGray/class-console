# -*- coding: utf-8 -*-
"""进度出口的桌面动作：复制链接、存只读页、存投屏大屏。

顶栏「分享」菜单与操作日志底部按钮都走这里，避免两套实现出现两种口径。
"""

import os
import webbrowser
from tkinter import filedialog, messagebox

import share_card
import share_snapshot


def build_url(repo):
    """当前台账的白名单进度链接；不写文件、不上传服务器。"""
    return share_snapshot.share_url(share_snapshot.payload(repo))


def copy_url(window, repo):
    """把链接写进剪贴板；过长时提示改发快照文件。返回是否复制成功。"""
    try:
        url = build_url(repo)
    except OSError as e:
        messagebox.showerror("生成失败", str(e), parent=window)
        return False
    if len(url) > 16000:
        messagebox.showwarning(
            "链接太长",
            "材料和任务较多，链接超过 16000 字，微信可能截断。请改用「只读分享页」发文件。",
            parent=window)
        return False
    window.clipboard_clear()
    window.clipboard_append(url)
    window.update()
    window.toast("进度链接已复制（%d 字），微信粘贴即可" % len(url))
    return True


def build_message(repo):
    """一句话进度 + 只读链接；直接粘群里，不列名单、不带学号。"""
    data = share_snapshot.payload(repo)
    return share_snapshot.message(data, share_snapshot.share_url(data))


def copy_message(window, repo):
    """把催交话术写进剪贴板；数字按导出当周算。"""
    try:
        text = build_message(repo)
    except OSError as e:
        messagebox.showerror("生成失败", str(e), parent=window)
        return False
    if len(text) > 16000:
        messagebox.showwarning(
            "话术太长",
            "材料和任务较多，话术里的链接超过 16000 字，微信可能截断。请改用「只读分享页」发文件。",
            parent=window)
        return False
    window.clipboard_clear()
    window.clipboard_append(text)
    window.update()
    window.toast("催交话术已复制（%d 字），直接发群" % len(text))
    return True


def save_card(window, repo):
    """生成一张 1080×1440 的进度卡片 PNG：数字 + 最近截止 + 二维码，不列名单。"""
    try:
        data = share_snapshot.payload(repo)
        url = share_snapshot.share_url(data, packed=True)
    except OSError as e:
        messagebox.showerror("生成失败", str(e), parent=window)
        return None
    if len(url) > 2800:
        messagebox.showwarning(
            "链接太长", "材料与任务较多，二维码装不下；请改用「只读分享页」发文件。",
            parent=window)
        return None
    path = filedialog.asksaveasfilename(
        parent=window, title="进度卡片（PNG，带二维码）",
        initialfile=share_card.default_card_name(data),
        defaultextension=".png", filetypes=[("PNG 图片", "*.png")])
    if not path:
        return None
    try:
        share_card.card_png(data, url, path)
    except (OSError, ValueError) as e:
        messagebox.showerror("生成失败", str(e), parent=window)
        return None
    window.toast("进度卡片已生成，发群不用截图打码")
    try:
        webbrowser.open("file://" + os.path.abspath(path))
    except OSError:
        pass
    return path


def save_page(window, repo):
    """生成只读分享页（单文件 HTML），不列名单与学号。"""
    path = filedialog.asksaveasfilename(
        parent=window, title="只读分享页（离线快照）",
        initialfile=share_snapshot.default_name(),
        defaultextension=".html", filetypes=[("网页快照", "*.html")])
    if not path:
        return None
    try:
        share_snapshot.write(repo, path)
    except OSError as e:
        messagebox.showerror("生成失败", str(e), parent=window)
        return None
    window.toast("快照已生成，可直接发群")
    try:
        webbrowser.open("file://" + os.path.abspath(path))
    except OSError:
        pass
    return path


def save_screen(window, repo):
    """生成投屏大屏快照（单文件 HTML，数据已嵌入）。"""
    path = filedialog.asksaveasfilename(
        parent=window, title="投屏大屏（离线快照）",
        initialfile=share_snapshot.default_screen_name(),
        defaultextension=".html", filetypes=[("网页快照", "*.html")])
    if not path:
        return None
    try:
        share_snapshot.write_screen(repo, path)
    except OSError as e:
        messagebox.showerror("生成失败", str(e), parent=window)
        return None
    window.toast("大屏快照已生成，拷到投影电脑双击即可")
    try:
        webbrowser.open("file://" + os.path.abspath(path))
    except OSError:
        pass
    return path
