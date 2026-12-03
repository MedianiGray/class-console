# -*- coding: utf-8 -*-
"""打包 exe 的真实鼠标点击证据（仅 Windows）。

用法（在 Windows 上，exe 已构建好）：

    python tools/ui_click_evidence.py --exe dist/class-console-v0.42.7.exe --out evidence

它做四件事：

1. 用 `--ui-evidence <dir>` 启动真实 exe；
2. 读 exe 自己写出的 `targets.json`，拿到按钮的真实屏幕坐标；
3. 用 Windows 真实鼠标事件（SetCursorPos + mouse_event）按坐标点击；
4. 读 exe 写出的 `state.json` 核对界面变化，并逐步截图。

结果写 `report.json` 并在控制台打印；任何一步没达到预期就退出码 1。
这不是源码内调用（那样绕过了布局与命中测试），点击走的是操作系统输入队列。
"""

import argparse
import ctypes
import ctypes.wintypes as wintypes
import json
import os
import sqlite3
import subprocess
import sys
import time

if sys.platform != "win32":
    print("ui_click_evidence 只能在 Windows 上跑真实点击。")
    raise SystemExit(2)

user32 = ctypes.windll.user32

MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
WM_CLOSE = 0x0010
SW_RESTORE = 9

from ui_click_logic import STEPS, PROBE_NAME, build_ok  # noqa: E402  纯逻辑，可在任何系统上测


def find_window(title_part="班级操作台"):
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def _cb(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        if title_part in buf.value:
            found.append((hwnd, buf.value))
        return True

    user32.EnumWindows(_cb, 0)
    return found


VK_MENU = 0x12
KEYEVENTF_UNICODE = 0x0004
INPUT_KEYBOARD = 1


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_void_p)]


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.c_void_p)]


class _UNION(ctypes.Union):
    _fields_ = [("mi", _MOUSEINPUT), ("ki", _KEYBDINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _UNION)]


def type_text(text):
    """用真实键盘事件打字。

    走 SendInput + KEYEVENTF_UNICODE，落进当前焦点控件；不是往控件属性里塞字符串，
    所以输入框的校验、联动、回车绑定都会真的跑到。
    """
    sent = 0
    for ch in text:
        for flags in (KEYEVENTF_UNICODE, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP):
            ev = _INPUT(type=INPUT_KEYBOARD)
            ev.u.ki = _KEYBDINPUT(wVk=0, wScan=ord(ch), dwFlags=flags, time=0,
                                  dwExtraInfo=None)
            user32.SendInput(1, ctypes.byref(ev), ctypes.sizeof(_INPUT))
            time.sleep(0.01)
        sent += 1
    time.sleep(0.2)
    return sent


def db_check(appdata, name):
    """去库里点名：保存动作是不是真写进 SQLite 了。"""
    path = os.path.join(appdata, "ClassConsole", "console.db")
    if not os.path.exists(path):
        return {"ok": False, "why": "没找到 console.db", "db": path}
    try:
        con = sqlite3.connect(path)
        names = [row[0] for row in con.execute("select name from projects")]
        con.close()
    except Exception as exc:
        return {"ok": False, "why": "%s: %s" % (type(exc).__name__, exc), "db": path}
    return {"ok": name in names, "db": path, "count": len(names), "names": names[-5:]}
KEYEVENTF_KEYUP = 0x0002


def focus(hwnd):
    user32.ShowWindow(hwnd, SW_RESTORE)
    user32.SetForegroundWindow(hwnd)
    try:
        user32.BringWindowToTop(hwnd)
    except Exception:
        pass


def ensure_foreground(hwnd):
    """抢到前台再点。

    Windows 只允许前台进程改前台窗口，CI 里脚本不是前台进程时
    SetForegroundWindow 会静默失败，点击就落到别的窗口上。按一下 Alt
    可以解锁这条限制，这是系统给的合法路径。
    """
    focus(hwnd)
    time.sleep(0.2)
    if user32.GetForegroundWindow() == hwnd:
        return True
    user32.keybd_event(VK_MENU, 0, 0, 0)
    time.sleep(0.05)
    user32.keybd_event(VK_MENU, 0, KEYEVENTF_KEYUP, 0)
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.4)
    return user32.GetForegroundWindow() == hwnd


def fit_window(hwnd, width, height):
    """把窗口摆到屏幕左上角并缩到能整窗看见。

    GitHub Actions 的 Windows 机器是 1024x768，应用默认窗口比它大，
    右下角的控件会跑到屏幕外，按坐标点就等于点到桌面。先把窗口收进屏幕。
    """
    screen_w = user32.GetSystemMetrics(0)
    screen_h = user32.GetSystemMetrics(1)
    width = max(640, min(int(width), screen_w - 40))
    height = max(480, min(int(height), screen_h - 80))
    user32.MoveWindow(hwnd, 10, 10, width, height, True)
    time.sleep(0.6)
    return [screen_w, screen_h, width, height]


GA_ROOT = 2


def probe(x, y):
    """看这个点到底落在谁身上：外窗口是否是主窗口，能排除点错位置。"""
    try:
        pt = wintypes.POINT(int(x), int(y))
        h = user32.WindowFromPoint(pt)
        if not h:
            return {"hwnd": 0, "class": "", "in_main": False}
        root = user32.GetAncestor(h, GA_ROOT)
        cls = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(h, cls, 256)
        return {"hwnd": int(h), "root": int(root), "class": cls.value}
    except Exception as exc:
        return {"error": "%s: %s" % (type(exc).__name__, exc)}


def click(x, y):
    user32.SetCursorPos(int(x), int(y))
    time.sleep(0.12)
    user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    time.sleep(0.06)
    user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)


def read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def wait_for(pred, timeout, interval=0.25):
    end = time.time() + timeout
    while time.time() < end:
        value = pred()
        if value:
            return value
        time.sleep(interval)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", required=True)
    ap.add_argument("--out", default="evidence-ui-clicks")
    ap.add_argument("--width", type=int, default=1000, help="窗口宽度，收进屏幕内")
    ap.add_argument("--height", type=int, default=720, help="窗口高度，收进屏幕内")
    ap.add_argument("--step-timeout", type=float, default=15.0, help="每一步等界面变化的上限秒数")
    args = ap.parse_args()

    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    for name in ("state.json", "targets.json", "report.json"):
        try:
            os.remove(os.path.join(out, name))
        except OSError:
            pass

    exe = os.path.abspath(args.exe)
    # 用一次性数据目录：不碰验收机上的真实班级数据，每次证据都是干净首启
    appdata = os.path.join(out, "appdata")
    os.makedirs(appdata, exist_ok=True)
    env = os.environ.copy()
    env["APPDATA"] = appdata
    proc = subprocess.Popen([exe, "--ui-evidence", out], env=env)
    report = {"exe": exe, "steps": [], "ok": False}
    try:
        state = wait_for(lambda: read_json(os.path.join(out, "state.json")), 120)
        if not state or not state.get("ready"):
            raise RuntimeError("exe 120 秒内没写出可用的 state.json：%s" % state)

        wins = wait_for(lambda: find_window(), 30)
        if not wins:
            raise RuntimeError("没找到标题含「班级操作台」的窗口")
        hwnd, title = wins[0]
        report["window"] = {"hwnd": int(hwnd), "title": title}
        report["foreground"] = ensure_foreground(hwnd)
        report["window_after"] = fit_window(hwnd, args.width, args.height)
        ensure_foreground(hwnd)

        state_path = os.path.join(out, "state.json")
        targets_path = os.path.join(out, "targets.json")

        def wait_target(name, timeout=8.0):
            """等目标出现。

            targets.json 是每 200ms 整体替换的，读到一次空文件或读的瞬间正好在
            替换，都会让「找不到目标」变成假失败；这里给一个短窗口重读。
            """
            end = time.time() + timeout
            last = []
            while time.time() < end:
                items = (read_json(targets_path) or {}).get("targets") or []
                if items:
                    last = items
                hit = next((t for t in items if t.get("name") == name), None)
                if hit is not None:
                    return hit
                time.sleep(0.25)
            names = ", ".join(t.get("name", "?") for t in last) or "（没有目标）"
            raise RuntimeError("界面上找不到可点目标 %s；此刻可点：%s" % (name, names))

        for name, label, expect in STEPS:
            target = wait_target(name)
            ensure_foreground(hwnd)
            before = read_json(state_path) or {}
            spot = probe(target["x"], target["y"])
            spot["in_main"] = spot.get("root") == int(hwnd)
            click(target["x"], target["y"])
            typed = None
            if expect.get("type"):
                time.sleep(0.3)
                typed = type_text(expect["type"])
            cursor = wintypes.POINT()
            user32.GetCursorPos(ctypes.byref(cursor))
            spot["cursor"] = [cursor.x, cursor.y]

            def check():
                st = read_json(state_path)
                good, _why = build_ok(st, expect, before)
                return (st,) if good else None

            hit = wait_for(check, args.step_timeout)
            shot = os.path.join(out, "step-%02d-%s.png" % (len(report["steps"]) + 1,
                                                           name.replace(":", "-")))
            try:
                from PIL import ImageGrab
                st = read_json(state_path) or {}
                x, y, w, h = st.get("rect") or [0, 0, 0, 0]
                if w > 0 and h > 0:
                    ImageGrab.grab(bbox=(x, y, x + w, y + h)).save(shot)
            except Exception:
                shot = ""
            entry = {"step": name, "label": label, "click": [target["x"], target["y"]],
                     "expect": expect, "ok": hit is not None, "point": spot,
                     "typed": typed,
                     "state": read_json(state_path), "shot": shot}
            report["steps"].append(entry)
            print("%s %s（%s）" % ("OK  " if hit else "FAIL", label,
                                  "界面已按预期变化" if hit else "界面没按预期变化"))
            if hit is None:
                report["error"] = "步骤 %s 没通过：%s" % (
                    name, build_ok(read_json(state_path), expect, before)[1])
                raise RuntimeError(report["error"])
            time.sleep(0.4)

        # 收尾一：去库里点名，确认「保存」不是只把界面刷了一下
        report["db_check"] = db_check(appdata, PROBE_NAME)
        print("%s 库中查「%s」：%s" % ("OK  " if report["db_check"]["ok"] else "FAIL",
                                     PROBE_NAME, report["db_check"]))
        if not report["db_check"]["ok"]:
            raise RuntimeError("保存后库里没有「%s」：%s" % (PROBE_NAME, report["db_check"]))

        # 收尾二：真实关闭主窗口，确认进程自己退出
        user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
        closed = wait_for(lambda: proc.poll() is not None, 20)
        if not closed:
            raise RuntimeError("关闭窗口后 exe 20 秒内没有退出")
        report["exit_code"] = proc.returncode
        report["ok"] = True
        print("OK   关闭窗口，exe 退出码 %s" % proc.returncode)
    except Exception as exc:
        report["error"] = "%s: %s" % (type(exc).__name__, exc)
        print("FAIL %s" % report["error"], file=sys.stderr)
        try:
            proc.kill()
        except Exception:
            pass
    finally:
        with open(os.path.join(out, "report.json"), "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        if not report["ok"] and proc.poll() is None:
            try:
                proc.kill()
            except Exception:
                pass
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
