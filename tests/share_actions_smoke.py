# -*- coding: utf-8 -*-
"""进度出口桌面动作回归：复制链接、过长拦截、存只读页、存投屏大屏。

运行：python3 tests/share_actions_smoke.py
不创建 Tk 窗口，用假窗口验证剪贴板与提示；通过打印 SHARE ACTIONS OK。
"""
import base64
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import share_actions  # noqa: E402
import share_card  # noqa: E402
import share_snapshot  # noqa: E402


class FakeRepo:
    def __init__(self, docs, tasks):
        self._docs = docs
        self._tasks = tasks

    def list_docs(self):
        return self._docs

    def list_tasks(self):
        return self._tasks


class FakeWindow:
    def __init__(self):
        self.clip = ""
        self.msgs = []

    def clipboard_clear(self):
        self.clip = ""

    def clipboard_append(self, value):
        self.clip += value

    def update(self):
        pass

    def toast(self, message):
        self.msgs.append(message)


def docs(n=3, who="覃祖悦", sid="2502001"):
    return [{"id": str(i), "name": "材料%d" % i, "cat": "团务",
             "who": who, "sid": sid, "time": "2026-12-02 09:00",
             "status": "待审核"} for i in range(n)]


def tasks(n=2):
    return [{"id": str(i), "title": "任务%d" % i, "scope": "全员",
             "deadline": "2026-12-05", "note": "", "done": False} for i in range(n)]


def main():
    warnings = []
    old_warn = share_actions.messagebox.showwarning
    share_actions.messagebox.showwarning = lambda *a, **k: warnings.append(a)

    # 正常：链接写进剪贴板，提示带字数；白名单不带姓名学号
    win = FakeWindow()
    repo = FakeRepo(docs(), tasks())
    assert share_actions.copy_url(win, repo)
    assert win.clip.startswith("https://medianigray.github.io/class-console/web/share.html#d=")
    assert "进度链接已复制" in win.msgs[-1]
    frag = win.clip.split("#d=", 1)[1]
    raw = json.loads(base64.urlsafe_b64decode(frag + "=" * (-len(frag) % 4)))
    assert {k for k in raw} == {"app", "exportedAt", "docs", "tasks"}
    assert all(set(d) == {"name", "cat", "time", "status"} for d in raw["docs"])
    assert all(set(t) == {"title", "scope", "deadline", "note", "done"} for t in raw["tasks"])
    assert "who" not in win.clip and "2502001" not in win.clip

    # 催交话术：一句进度 + 链接；数字对得上、不出现姓名学号
    win_msg = FakeWindow()
    assert share_actions.copy_message(win_msg, repo)
    assert win_msg.clip.startswith("【本周进度】本周交了 3 份，还有 2 件没交。")
    assert "最近截止：12月5日 · 任务0" in win_msg.clip
    assert "另有 3 份材料等审核" in win_msg.clip
    assert "名单与附件不在群里发，点开看进度：https://medianigray.github.io/class-console/web/share.html#d=" in win_msg.clip
    assert "覃祖悦" not in win_msg.clip and "2502001" not in win_msg.clip
    assert "催交话术已复制" in win_msg.msgs[-1]

    # 过长：不覆盖剪贴板，弹提示
    big = FakeRepo(docs(120), tasks(150))
    win2 = FakeWindow()
    assert not share_actions.copy_url(win2, big)
    assert win2.clip == "" and warnings, "过长链接不应写剪贴板"
    win_msg_big = FakeWindow()
    assert not share_actions.copy_message(win_msg_big, big)
    assert win_msg_big.clip == "", "过长话术不应写剪贴板"
    assert "16000" in warnings[-1][1]

    # 存页 / 存大屏：文件落盘，大屏必须嵌入 SNAPSHOT_DATA 与冻结口径
    out = Path(tempfile.mkdtemp())
    saved = iter([str(out / "share.html"), str(out / "screen.html"), str(out / "card.png")])
    old_dialog = share_actions.filedialog.asksaveasfilename
    old_open = share_actions.webbrowser.open
    share_actions.filedialog.asksaveasfilename = lambda *a, **k: next(saved)
    share_actions.webbrowser.open = lambda *a, **k: True
    win3 = FakeWindow()
    page = share_actions.save_page(win3, FakeRepo(docs(), tasks()))
    screen = share_actions.save_screen(win3, FakeRepo(docs(), tasks()))
    card = share_actions.save_card(win3, FakeRepo(docs(), tasks()))
    text = Path(page).read_text(encoding="utf-8")
    big_text = Path(screen).read_text(encoding="utf-8")
    assert "材料1" in text
    assert "覃祖悦" not in text and "2502001" not in text
    assert '<script id="snapshot-data"' in big_text
    assert "导出当周" in big_text, "大屏模板缺冻结口径"
    assert "SNAPSHOT_DATA" in big_text
    from PIL import Image
    im = Image.open(card)
    assert im.size == (1080, 1440), im.size
    v = share_card.card_view(share_snapshot.payload(FakeRepo(docs(), tasks())))
    assert v["week_new"] == 3 and v["open"] == 2 and v["pending"] == 3

    share_actions.filedialog.asksaveasfilename = old_dialog
    share_actions.webbrowser.open = old_open
    share_actions.messagebox.showwarning = old_warn
    print("SHARE ACTIONS OK")


if __name__ == "__main__":
    main()
