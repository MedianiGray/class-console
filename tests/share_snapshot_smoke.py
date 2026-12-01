# -*- coding: utf-8 -*-
"""只读分享页回归：离线快照口径（只给进度、不列名单）。

运行：python3 tests/share_snapshot_smoke.py
通过打印 SHARE SNAPSHOT OK。
"""
import datetime
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="cc-appdata-")
from database import LocalRepository  # noqa: E402
import share_snapshot as ss  # noqa: E402

today = datetime.date.today()


def day(n):
    return (today + datetime.timedelta(days=n)).isoformat()


def main():
    repo = LocalRepository(Path(tempfile.mkdtemp()) / "snap.db")
    repo.add_task({"title": "收社会实践证明", "cat": "材料", "scope": "全员",
                   "deadline": day(-2), "note": "纸质交学委"})
    repo.add_task({"title": "确认团员评议名单", "cat": "名单", "scope": "团支委",
                   "deadline": day(0)})
    repo.add_task({"title": "汇总助学金认定", "cat": "资助", "scope": "班委",
                   "deadline": day(4), "done": True})

    # 旧台账里的“MM-DD HH:MM”也要能算进本周；跨年按就近补年
    short = f"{today.month:02d}-{today.day:02d} 09:00"
    assert ss._parse_date(short, today) == today
    assert ss._parse_date("12-31 09:00", datetime.date(2027, 1, 2)) == datetime.date(2026, 12, 31)
    legacy = {"exportedAt": today.isoformat() + "T12:00:00",
              "docs": [{"name": "旧格式材料", "time": short, "status": "待审核"}],
              "tasks": []}
    assert ss.week_counts(legacy, today)["new_docs"] == 1, "旧短日期没算进本周"

    data = ss.payload(repo)
    for d in data["docs"]:
        assert set(d) == {"name", "cat", "time", "status"}, "材料字段越界：%s" % d
    for t in data["tasks"]:
        assert "who" not in t and "sid" not in t

    out = Path(tempfile.mkdtemp()) / "snap.html"
    ss.write(repo, str(out))
    text = out.read_text(encoding="utf-8")

    c = ss.counts(data)
    assert '<div class="n">%d</div><div class="k">材料总数</div>' % c["total"] in text
    assert '<div class="n">%d</div><div class="k">未完成任务</div>' % c["open"] in text
    assert "逾期 2 天" in text and "今天" in text
    assert '<div class="sum">' in text and "导出当周交了" in text, "缺一句话结论"
    wk = ss.week_counts(data)
    assert "本周新增提交 <b>%d</b> 份" % wk["new_docs"] in text, "本周新增口径不对：%s" % wk
    assert "本周到期 <b>%d</b> 项" % wk["due"] in text, "本周到期口径不对：%s" % wk
    assert "收社会实践证明" in text and "纸质交学委" in text
    assert "done" not in text  # 已完成任务不进快照
    assert "单一文件、离线可开" not in text

    # 名单不外带：台账里的提交人姓名不应出现在快照里
    names = {d.get("who") for d in repo.list_docs() if d.get("who")}
    for n in names:
        assert n not in text, "快照泄露了提交人姓名：%s" % n

    # 空台账也要能出页，不报错
    empty = LocalRepository(Path(tempfile.mkdtemp()) / "empty.db")
    blank = ss.render(ss.payload(empty))
    assert "材料总数" in blank and "<table>" in blank
    # 投屏大屏单文件版：数据焊进页面，file:// 双击即投，不依赖 localStorage
    screen_path = Path(tempfile.mkdtemp()) / "screen.html"
    ss.write_screen(repo, str(screen_path))
    stext = screen_path.read_text(encoding="utf-8")
    assert 'id="snapshot-data"' in stext and "window.SNAPSHOT_DATA" in stext, "大屏没嵌入数据"
    assert "离线快照 · 导出于" in stext and "不会自动变" in stext
    assert '<div class="sumline" id="sumLine">' in stext
    assert "收社会实践证明" in stext and "纸质交学委" in stext
    for n in names:
        assert n not in stext, "大屏快照泄露了提交人姓名：%s" % n
    # 进度链接：白名单字段压进 URL，长度可控，不泄露姓名/学号
    url = ss.share_url(data)
    assert url.startswith("https://medianigray.github.io/class-console/web/share.html#d=")
    assert len(url) < 16000, "链接过长：%d" % len(url)
    import base64 as _b64, json as _json
    frag = url.split("#d=", 1)[1]
    frag += "=" * (-len(frag) % 4)
    linked = _json.loads(_b64.urlsafe_b64decode(frag.encode()).decode("utf-8"))
    assert list(linked["docs"][0]) == ["name", "cat", "time", "status"]
    assert all("who" not in d and "sid" not in d for d in linked["docs"])
    assert linked["tasks"] and "deadline" in linked["tasks"][0]

    blank_screen = ss.screen_html(ss.payload(empty))
    assert "台账里还没记任务" in blank_screen

    print("SHARE SNAPSHOT OK  total=%d pending=%d archived=%d open=%d week=%d/%d size=%dKB"
          % (c["total"], c["pending"], c["archived"], c["open"], wk["new_docs"], wk["due"],
             len(text) // 1024))


if __name__ == "__main__":
    main()
