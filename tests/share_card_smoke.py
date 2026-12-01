# -*- coding: utf-8 -*-
"""进度卡片回归：1080×1440、二维码能扫出只读链接、长链接压缩后可扫。

运行：python3 tests/share_card_smoke.py
依赖 Pillow；二维码解码用 OpenCV，没装就跳过解码断言。
"""
import datetime
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import share_card  # noqa: E402
import share_snapshot as ss  # noqa: E402

today = datetime.date.today()


def sample(n_docs=6, n_tasks=5):
    return {"app": "class-console", "exportedAt": today.isoformat() + "T17:05:00",
            "docs": [{"name": "暑期社会实践证明与个人总结材料第%d份" % i, "cat": "团务材料",
                      "time": "%02d-%02d 09:00" % (today.month, today.day), "status": "待审核"}
                     for i in range(n_docs)],
            "tasks": [{"title": "收集社会实践证明材料并核对名单第%d项" % i, "scope": "全员",
                       "deadline": (today + datetime.timedelta(days=4)).isoformat(),
                       "note": "", "done": False} for i in range(n_tasks)]}


def main():
    data = sample()
    url = ss.share_url(data, packed=True)
    assert "#z=" in url and len(url) < 900, "长链接没压下来：%d" % len(url)
    out = Path(tempfile.mkdtemp()) / "card.png"
    share_card.card_png(data, url, str(out))
    from PIL import Image
    im = Image.open(out)
    assert im.size == (1080, 1440), im.size
    view = share_card.card_view(data)
    assert view["week_new"] == 6 and view["open"] == 5 and view["pending"] == 6
    assert view["total"] == 6 and view["archived"] == 0
    assert "覃祖悦" not in str(view) and "2502001" not in str(view)
    try:
        import cv2
        text, _, _ = cv2.QRCodeDetector().detectAndDecode(cv2.imread(str(out)))
        assert text and "#z=" in text, "二维码没扫出压缩链接"
        assert len(text) == len(url), (len(text), len(url))
    except ImportError:
        pass
    print("SHARE CARD OK  url=%d view=6/6/5 png=%dKB" % (len(url), out.stat().st_size // 1024))


if __name__ == "__main__":
    main()
