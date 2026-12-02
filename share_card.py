# -*- coding: utf-8 -*-
"""把本周进度画成一张可直接发群的 PNG 卡片：只出数字与截止，不列名单。

卡片右下角带二维码，扫码打开同一个只读进度链接；二维码内容就是
`share_snapshot.share_url()` 生成的链接，不上传、不依赖第三方短链。
"""
import datetime as _dt
import os
import re
import sys

from PIL import Image, ImageDraw, ImageFont

import share_snapshot as ss
from vendor import qrcodegen

W, H = 1080, 1440
INK = (31, 35, 40)
MUTED = (108, 112, 118)
LINE = (224, 219, 210)
CARD = (255, 253, 248)
BG = (247, 244, 237)
GREEN = (47, 107, 79)
ORANGE = (194, 106, 46)
RED = (170, 62, 52)
WHITE = (255, 255, 255)

_FONT_CANDIDATES = {
    False: ["msyh.ttc", "simhei.ttf", "NotoSansCJK-Regular.ttc", "NotoSansCJK.ttc"],
    True: ["msyhbd.ttc", "simhei.ttf", "NotoSansCJK-Bold.ttc", "NotoSansCJK.ttc"],
}
_FONT_ROOT = ["C:\\Windows\\Fonts", "/usr/share/fonts/opentype/noto",
              "/usr/share/fonts/truetype", "/System/Library/Fonts"]


def _font(size, bold=False):
    names = _FONT_CANDIDATES[bool(bold)]
    for root in _FONT_ROOT:
        for name in names:
            path = os.path.join(root, name)
            if os.path.exists(path):
                try:
                    return ImageFont.truetype(path, size, index=0)
                except OSError:
                    pass
    return ImageFont.load_default()


def _short(text, limit):
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _export_label(data):
    raw = str(data.get("exportedAt") or "")
    try:
        dt = _dt.datetime.fromisoformat(raw)
        return "%d月%d日 %02d:%02d" % (dt.month, dt.day, dt.hour, dt.minute)
    except ValueError:
        return raw[:16]


def card_view(data):
    base = ss._export_date(data)
    wk = ss.week_counts(data, base)
    c = ss.counts(data)
    tasks = [t for t in (data.get("tasks") or []) if not t.get("done")]
    tasks.sort(key=lambda t: ss._parse_date(t.get("deadline"), base) or _dt.date.max)
    near = []
    for t in tasks[:2]:
        dl = ss._parse_date(t.get("deadline"), base)
        if dl:
            diff = (dl - base).days
            if diff < 0:
                note, tone = "已过期 %d 天" % (-diff), "red"
            elif diff == 0:
                note, tone = "今天", "orange"
            elif diff <= 3:
                note, tone = "剩 %d 天" % diff, "orange"
            else:
                note, tone = "剩 %d 天" % diff, "plain"
            label = "%d月%d日" % (dl.month, dl.day)
        else:
            note, tone = "未定日期", "plain"
            label = _short(t.get("deadline") or "待定", 12)
        near.append({"date": label, "note": note, "tone": tone,
                     "title": _short(t.get("title") or "未命名任务", 14)})
    if tasks:
        tail = "还有 %d 件没交" % len(tasks)
    else:
        tail = "任务都清了"
    if c["pending"]:
        tail += " · 另有 %d 份等审核" % c["pending"]
    return {
        "week_new": wk["new_docs"], "week_due": wk["due"],
        "total": c["total"], "pending": c["pending"], "archived": c["archived"],
        "open": c["open"], "tail": tail, "near": near,
        "exported": _export_label(data),
    }


def _qr_image(url, px=470):
    if not url:
        return None
    try:
        qr = qrcodegen.QrCode.encode_text(url, qrcodegen.QrCode.Ecc.LOW)
    except ValueError:
        return None
    n = qr.get_size()
    quiet = 4
    unit = px // (n + quiet * 2)
    side = unit * (n + quiet * 2)
    img = Image.new("RGB", (side, side), WHITE)
    draw = ImageDraw.Draw(img)
    for y in range(n):
        for x in range(n):
            if qr.get_module(x, y):
                draw.rectangle([(quiet + x) * unit, (quiet + y) * unit,
                                (quiet + x + 1) * unit - 1, (quiet + y + 1) * unit - 1], fill=INK)
    return img


def card_png(data, url, path):
    """画 1080×1440 进度卡片；只写数字、截止与二维码，不写姓名学号。"""
    view = card_view(data)
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([48, 48, W - 48, H - 48], radius=36, fill=CARD, outline=LINE, width=2)

    # 页眉
    d.text((96, 98), "班级操作台", font=_font(34, True), fill=INK)
    d.text((96, 146), "本周进度 · 只读分享", font=_font(26), fill=MUTED)
    d.rounded_rectangle([W - 294, 100, W - 96, 154], radius=27, fill=(238, 243, 238))
    d.text(((W - 294 + W - 96) // 2, 127), "发群 / 投屏", font=_font(22, True), fill=GREEN, anchor="mm")

    # 主数字
    d.text((96, 238), "本周交了", font=_font(34), fill=MUTED)
    num = str(view["week_new"])
    num_size = 150 if len(num) <= 2 else 108
    num_font = _font(num_size, True)
    d.text((96, 292), num, font=num_font, fill=GREEN)
    unit_w = d.textlength(num, font=num_font)
    d.text((108 + unit_w, 292 + num_size * 0.58), "份", font=_font(46, True), fill=GREEN)
    d.text((96, 474), view["tail"], font=_font(38), fill=INK)

    # 四格数字
    boxes = [("材料总数", view["total"], INK), ("待审核", view["pending"], ORANGE),
             ("已归档", view["archived"], INK), ("未完成", view["open"], GREEN)]
    bx0, by0, bw, bh, gap = 96, 540, 426, 170, 15
    for i, (label, value, color) in enumerate(boxes):
        x = bx0 + (i % 2) * (bw + gap)
        y = by0 + (i // 2) * (bh + gap)
        d.rounded_rectangle([x, y, x + bw, y + bh], radius=22, fill=(251, 249, 244), outline=LINE, width=2)
        d.text((x + 28, y + 30), label, font=_font(26), fill=MUTED)
        d.text((x + 28, y + 82), str(value), font=_font(70, True), fill=color)

    # 最近截止
    d.text((96, 998), "最近截止", font=_font(28, True), fill=INK)
    d.text((300, 1004), "本周到期 %d 件" % view["week_due"], font=_font(22), fill=MUTED)
    rows = view["near"]
    if not rows:
        d.text((96, 1052), "台账里没有未完成任务", font=_font(28), fill=MUTED)
        d.text((96, 1086), "暂时不用催", font=_font(28), fill=MUTED)
    for i, row in enumerate(rows[:2]):
        y = 1048 + i * 102
        tone = {"red": RED, "orange": ORANGE}.get(row["tone"], INK)
        d.text((96, y), row["date"], font=_font(30, True), fill=tone)
        d.text((236, y + 4), row["note"], font=_font(22, True), fill=tone)
        d.text((96, y + 40), row["title"], font=_font(27), fill=INK)

    # 二维码：右下角 470 方框，实际码按整数像素铺满；短字段后 5px/模块
    box = 470
    qx, qy = W - 96 - box, 910
    qr = _qr_image(url, box)
    if qr:
        img.paste(qr, (qx + (box - qr.width) // 2, qy + (box - qr.height) // 2))
        d.rounded_rectangle([qx - 8, qy - 8, qx + box + 8, qy + box + 8], radius=12, outline=LINE, width=2)
    else:
        d.rounded_rectangle([qx, qy, qx + box, qy + box], radius=18, fill=(245, 242, 235), outline=LINE)
        d.text((qx + box // 2, qy + box // 2), "链接过长\n请改用快照", font=_font(26), fill=MUTED, anchor="mm", align="center")
    d.text((96, 1244), "扫码或长按识别", font=_font(38, True), fill=INK)
    d.text((96, 1300), "名单与附件不在卡片里", font=_font(23), fill=MUTED)
    d.text((96, 1342), "导出于 " + view["exported"], font=_font(20), fill=MUTED)

    out_dir = os.path.dirname(os.path.abspath(path))
    if out_dir and not os.path.isdir(out_dir):
        os.makedirs(out_dir, exist_ok=True)
    img.save(path, "PNG", optimize=True)
    return path


def default_card_name(data=None):
    raw = str((data or {}).get("exportedAt") or "")
    try:
        dt = _dt.datetime.fromisoformat(raw)
        stamp = dt.strftime("%Y%m%d-%H%M")
    except ValueError:
        stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M")
    return "班级进度卡片-%s.png" % stamp


def main(argv=None):
    import argparse
    from pathlib import Path
    ap = argparse.ArgumentParser(description="生成可直接发群的进度卡片 PNG")
    ap.add_argument("--db", required=True)
    ap.add_argument("--out", default="")
    ap.add_argument("--url", default="")
    args = ap.parse_args(argv)
    os.environ.setdefault("APPDATA", os.path.expanduser("~"))
    from database import LocalRepository
    repo = LocalRepository(Path(args.db))
    data = ss.payload(repo)
    url = args.url or ss.share_url(data, packed=True)
    out = args.out or default_card_name(data)
    card_png(data, url, out)
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
