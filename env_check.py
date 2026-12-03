# -*- coding: utf-8 -*-
"""环境自检：换一台电脑、换一个班，先看这台机器能不能顺利跑。

为什么要有：exe 是绿色单文件，别人拿到就直接双击，没有人知道
「归档目录在不在」「备份多久没做」「OCR 语言包缺不缺」。这些事在
出问题之前问，答案是有用的；出问题之后再问，就只能救火。

三类结论：
- ok   通过；
- todo 能跑，但还差一步才会好用（例如还没选归档目录、还没备份）；
- bad  现在就会挡路（例如数据目录不可写、磁盘快满）。

本模块不碰界面，任何系统都能跑，方便在没有桌面的机器上测。
"""

import datetime
import os
import shutil
import sqlite3
from pathlib import Path

MIN_FREE_MB = 500          # 低于这个剩余空间，写归档会开始变危险
BACKUP_STALE_DAYS = 30     # 超过这么多天没备份，提醒一次

LEVEL_LABEL = {"ok": "通过", "todo": "待办", "bad": "会挡路"}


def _item(key, name, level, detail, hint=""):
    return {"key": key, "name": name, "level": level,
            "detail": detail, "hint": hint}


def check_data_dir(appdata):
    """数据目录可写：库、设置、证据都落在这里。"""
    try:
        p = Path(appdata)
        p.mkdir(parents=True, exist_ok=True)
        probe = p / ".write-probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except Exception as exc:
        return _item("data_dir", "数据目录", "bad",
                     "写不进去：%s" % exc,
                     "换一个可写的位置启动，或把目录权限放开；数据目录默认在 "
                     "%APPDATA%\\ClassConsole。")
    return _item("data_dir", "数据目录", "ok", str(p))


def check_db(db_path):
    """库能不能打开、有没有明显损坏。"""
    p = Path(db_path)
    if not p.exists():
        return _item("db", "台账库", "ok", "还没有库，首次保存时自动创建")
    try:
        con = sqlite3.connect(str(p))
        try:
            row = con.execute("PRAGMA quick_check").fetchone()
        finally:
            con.close()
    except Exception as exc:
        return _item("db", "台账库", "bad", "打不开：%s" % exc,
                     "把 console.db 改名留底，重启会建新库；旧库可发给维护者排查。")
    state = (row or ["?"])[0]
    if state != "ok":
        return _item("db", "台账库", "bad", "完整性检查返回 %s" % state,
                     "先做一次备份导出，再考虑重建库。")
    return _item("db", "台账库", "ok", "%s（完整性检查通过）" % p.name)


def check_archive(root, probe=True):
    """归档根：没选是待办，不可写是会挡路。"""
    if not root:
        return _item("archive", "归档目录", "todo", "还没选归档目录",
                     "在设置 → 归档里指向本届材料所在文件夹；不选就只能看台账、不能归位。")
    p = Path(root)
    if not p.exists():
        return _item("archive", "归档目录", "todo", "目录还不存在：%s" % p,
                     "新建这个文件夹，或在设置里改成本届材料所在目录。")
    if not probe:
        return _item("archive", "归档目录", "ok", str(p))
    try:
        f = p / ".write-probe"
        f.write_text("ok", encoding="utf-8")
        f.unlink()
    except Exception as exc:
        return _item("archive", "归档目录", "bad", "写不进去：%s" % exc,
                     "换一个有写权限的目录；只读盘、共享盘上归位会失败。")
    return _item("archive", "归档目录", "ok", str(p))


def check_space(path):
    try:
        usage = shutil.disk_usage(str(path))
    except Exception as exc:
        return _item("space", "剩余空间", "todo", "读不到：%s" % exc)
    free_mb = usage.free / (1024 * 1024)
    if free_mb < MIN_FREE_MB:
        return _item("space", "剩余空间", "bad", "只剩 %.0f MB" % free_mb,
                     "清出空间再收材料；空间不足时归位会写到一半失败。")
    return _item("space", "剩余空间", "ok", "%.1f GB 可用" % (free_mb / 1024))


def check_backup(last_ts, now=None):
    """备份新鲜度：新机器没备份过是正常的，但要说清楚。"""
    now = now or datetime.datetime.now()
    if not last_ts:
        return _item("backup", "备份", "todo", "还没有备份记录",
                     "设置 → 数据 → 备份到文件，把 json 存到 U 盘或网盘；"
                     "换班前一定做一次。")
    try:
        ts = last_ts if isinstance(last_ts, datetime.datetime) else datetime.datetime.fromisoformat(str(last_ts))
    except Exception:
        return _item("backup", "备份", "todo", "备份时间读不懂：%r" % (last_ts,),
                     "重新做一次备份，时间会被重新记录。")
    days = (now - ts).days
    if days > BACKUP_STALE_DAYS:
        return _item("backup", "备份", "todo", "%d 天没备份了" % days,
                     "现在做一次备份；越久没备份，一次误删就越难补回。")
    return _item("backup", "备份", "ok", "%d 天前备份过" % max(days, 0))


def check_deps():
    """打包版该带的依赖在不在这台机器上（单文件包内已内置）。"""
    miss = []
    for mod, label in (("PIL", "图像处理"), ("pypdf", "PDF 读取"),
                       ("reportlab", "PDF 生成")):
        try:
            __import__(mod)
        except Exception:
            miss.append("%s（%s）" % (label, mod))
    if miss:
        return _item("deps", "内置依赖", "bad", "缺：" + "、".join(miss),
                     "换一个完整的发布包；用源码跑就先 pip install 对应依赖。")
    return _item("deps", "内置依赖", "ok", "图像处理 / PDF 读写齐全")


def check_font(font_probe=None):
    """中文字体：缺字体会让界面出现方块，Windows 一般都自带。"""
    if font_probe is None:
        return _item("font", "中文字体", "todo", "没检查（当前环境没有界面）")
    try:
        families = font_probe() or []
    except Exception as exc:
        return _item("font", "中文字体", "todo", "检查失败：%s" % exc)
    wanted = ("Microsoft YaHei", "微软雅黑", "SimHei", "黑体", "SimSun", "宋体")
    hit = next((w for w in wanted if w in families), "")
    if not hit:
        return _item("font", "中文字体", "todo", "没找到常见中文字体",
                     "装一个中文字体（微软雅黑 / 黑体），否则界面文字会变方块。")
    return _item("font", "中文字体", "ok", hit)


def run(appdata, db_path=None, archive_root=None, last_backup=None,
        font_probe=None, now=None):
    """跑全套自检，返回可直接展示的报告。"""
    appdata = Path(appdata)
    items = [
        check_data_dir(appdata),
        check_db(db_path or (appdata / "console.db")),
        check_archive(archive_root),
        check_space(appdata),
        check_backup(last_backup, now=now),
        check_deps(),
        check_font(font_probe),
    ]
    counts = {"ok": 0, "todo": 0, "bad": 0}
    for it in items:
        counts[it["level"]] = counts.get(it["level"], 0) + 1
    return {"items": items, "counts": counts, "summary": summary(counts)}


def summary(counts):
    parts = ["%d 项通过" % counts.get("ok", 0)]
    if counts.get("todo"):
        parts.append("%d 项待办" % counts["todo"])
    if counts.get("bad"):
        parts.append("%d 项会挡路" % counts["bad"])
    return "，".join(parts)


def todo_lines(report, limit=5):
    """挑出要说的话：先会挡路的，再待办。"""
    order = {"bad": 0, "todo": 1, "ok": 2}
    picked = [i for i in report["items"] if i["level"] != "ok"]
    picked.sort(key=lambda i: order.get(i["level"], 3))
    lines = []
    for it in picked[:limit]:
        line = "[%s] %s：%s" % (LEVEL_LABEL[it["level"]], it["name"], it["detail"])
        if it["hint"]:
            line += " —— " + it["hint"]
        lines.append(line)
    return lines


def as_text(report):
    lines = ["环境自检：" + report["summary"]]
    for it in report["items"]:
        lines.append("[%s] %s：%s" % (LEVEL_LABEL[it["level"]], it["name"], it["detail"]))
    counts = report.get("counts") or {}
    if not counts.get("todo") and not counts.get("bad"):
        lines.append("全部通过，可以放心收材料。")
    return "\n".join(lines)
