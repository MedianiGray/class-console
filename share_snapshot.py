# -*- coding: utf-8 -*-
"""只读分享页：把本机台账导成一份离线可开的进度快照（单文件 HTML）。

不依赖服务器、不需要对方登录：班委生成后直接发群，学生手机浏览器点开就能看。
与网页版 web/share.html 口径一致：只给进度，不列谁没交。

用法：
    python3 share_snapshot.py --db 台账.db --out 快照.html
    （界面里走「操作日志 → 只读分享页」按钮，不用命令行）
"""
import argparse
import base64
import datetime as _dt
import html
import json
import os
import re
import sys
import zlib

DUE_ORANGE = 3   # 截止前 3 天内标橙


def _now():
    return _dt.datetime.now()


def _today_date():
    return _dt.date.today()


def payload(repo):
    """只取分享需要的字段，名单、日志、附件一律不带出去。"""
    docs = []
    for d in repo.list_docs():
        docs.append({
            "name": d.get("name") or "未命名材料",
            "cat": d.get("cat") or d.get("form_type") or "",
            "time": d.get("time") or "",
            "status": d.get("status") or "",
        })
    tasks = []
    for t in repo.list_tasks():
        tasks.append({
            "title": t.get("title") or "",
            "scope": t.get("scope") or "全员",
            "deadline": t.get("deadline") or "",
            "note": t.get("note") or "",
            "done": bool(t.get("done")),
        })
    return {"app": "class-console", "exportedAt": _now().isoformat(timespec="seconds"),
            "docs": docs, "tasks": tasks}


def counts(data):
    docs = data.get("docs") or []
    tasks = data.get("tasks") or []
    return {
        "total": len(docs),
        "pending": sum(1 for d in docs if d.get("status") == "待审核"),
        "archived": sum(1 for d in docs if d.get("status") == "已归档"),
        "open": sum(1 for t in tasks if not t.get("done")),
    }


def week_range(base=None):
    """返回 base 所在周的周一与周日（date）。"""
    d = base or _today_date()
    monday = d - _dt.timedelta(days=d.weekday())
    return monday, monday + _dt.timedelta(days=6)


def week_counts(data, base=None):
    base_day = base or _today_date()
    monday, sunday = week_range(base_day)
    new_docs = 0
    for d in data.get("docs") or []:
        t = _parse_date(d.get("time"), base_day)
        if t and monday <= t <= sunday:
            new_docs += 1
    due = 0
    for t in data.get("tasks") or []:
        if t.get("done"):
            continue
        dl = _parse_date(t.get("deadline"), base_day)
        if dl and base_day <= dl <= sunday:
            due += 1
    return {"new_docs": new_docs, "due": due}


def message(data, url):
    """一条能直接发群的催交话术：数字按导出当周算，不列名单，末尾带只读链接。"""
    base = _export_date(data)
    wk = week_counts(data, base)
    tasks = data.get("tasks") or []
    open_tasks = [t for t in tasks if not t.get("done")]
    open_tasks.sort(key=lambda t: str(t.get("deadline") or "9999"))
    pending = sum(1 for d in (data.get("docs") or []) if d.get("status") == "待审核")

    line = "【本周进度】本周交了 %d 份" % wk["new_docs"]
    if not tasks:
        line += "，台账里还没记任务。"
    elif not open_tasks:
        line += "，任务都清了。"
    else:
        line += "，还有 %d 件没交。" % len(open_tasks)
    if open_tasks:
        near = []
        for t in open_tasks[:2]:
            dl = _parse_date(t.get("deadline"), base)
            note = ""
            if dl:
                diff = (dl - base).days
                if diff < 0:
                    note = "（已过期 %d 天）" % (-diff)
                elif diff == 0:
                    note = "（今天）"
                elif diff <= 3:
                    note = "（剩 %d 天）" % diff
            if not dl and not t.get("deadline"):
                continue
            date_text = ("%d月%d日" % (dl.month, dl.day)) if dl else str(t.get("deadline"))
            title = re.sub(r"\s+", " ", str(t.get("title") or "未命名任务")).strip()
            if len(title) > 24:
                title = title[:23] + "…"
            near.append(date_text + note + " · " + title)
        if near:
            line += "最近截止：" + "；".join(near) + "。"
    if pending:
        line += "另有 %d 份材料等审核。" % pending
    line += "名单与附件不在群里发，点开看进度：" + (url or "")
    return line


def summary_line(data, base=None):
    """用规则拼一句能直接念出来的话；不接模型，断网也能算。"""
    base = base or _export_date(data)
    wk = week_counts(data, base)
    tasks = [t for t in (data.get("tasks") or []) if not t.get("done")]
    docs = data.get("docs") or []
    pending = sum(1 for d in docs if d.get("status") == "待审核")
    total_tasks = len(data.get("tasks") or [])

    if not total_tasks:
        head = "导出当周交了 <b>%d</b> 份，台账里还没记任务。" % wk["new_docs"]
    elif not tasks:
        head = "导出当周交了 <b>%d</b> 份，任务都清了。" % wk["new_docs"]
    else:
        head = "导出当周交了 <b>%d</b> 份，还有 <b>%d</b> 件没交。" % (wk["new_docs"], len(tasks))
        overdue = []
        today_due = 0
        for t in tasks:
            dl = _parse_date(t.get("deadline"), base)
            if not dl:
                continue
            if dl < base:
                overdue.append((base - dl).days)
            elif dl == base:
                today_due += 1
        if overdue:
            head += "其中 <b>%d</b> 件已经过期（最多 %d 天），先催这几件。" % (
                len(overdue), max(overdue))
        elif today_due:
            head += "今天有 <b>%d</b> 件到期。" % today_due
        elif wk["due"]:
            head += "当周还有 <b>%d</b> 件要交。" % wk["due"]
    if pending:
        head += "另有 <b>%d</b> 份材料等审核。" % pending
    return head + '<span class="whisper">按提交与截止日期拼出来的，不带评价；名单与附件仍在班委本机。</span>'


def summary_plain(data, base=None, subject="本周"):
    """同一句结论的纯文本版：给桌面 Tk 标签用，去掉 HTML 与说明尾巴。"""
    text = summary_line(data, base)
    text = re.sub(r'<span class="whisper">.*?</span>', '', text)
    text = re.sub(r'</?b>', '', text)
    return text.replace("导出当周", subject).strip()


def _parse_date(s, base=None):
    """接受完整日期，也接受旧台账里的“MM-DD HH:MM”；月日按 base 就近补年。"""
    if not s:
        return None
    text = str(s).strip()
    try:
        return _dt.date.fromisoformat(text[:10])
    except ValueError:
        pass
    m = re.match(r"^(\d{1,2})-(\d{1,2})(?:[ T]|$)", text)
    if not m:
        return None
    ref = base or _today_date()
    month, day = int(m.group(1)), int(m.group(2))
    candidates = []
    for year in (ref.year - 1, ref.year, ref.year + 1):
        try:
            candidates.append(_dt.date(year, month, day))
        except ValueError:
            continue
    if not candidates:
        return None
    return min(candidates, key=lambda d: abs((d - ref).days))


def days_left(deadline, today=None):
    if not deadline:
        return None
    try:
        d = _dt.date.fromisoformat(str(deadline)[:10])
    except ValueError:
        return None
    return (d - (today or _today_date())).days


def esc(v):
    return html.escape(str(v if v is not None else ""), quote=True)


def status_tag(s):
    cls = {"已归档": "ok", "已通过": "ok", "已驳回": "bad", "待审核": "wait"}.get(s, "mut")
    return '<span class="tag %s">%s</span>' % (cls, esc(s or "未填"))


def due_cell(deadline, today=None):
    if not deadline:
        return "未设截止"
    n = days_left(deadline, today)
    text = esc(str(deadline)[:10])
    if n is None:
        return text
    if n < 0:
        return '<span class="due over">%s（逾期 %d 天）</span>' % (text, -n)
    if n == 0:
        return '<span class="due soon">%s（今天）</span>' % text
    if n <= DUE_ORANGE:
        return '<span class="due soon">%s（剩 %d 天）</span>' % (text, n)
    return '<span class="due">%s</span>' % text


def _fmt_stamp(iso):
    if not iso:
        return "—"
    try:
        d = _dt.datetime.fromisoformat(str(iso)[:19])
        return d.strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return str(iso)[:16]


def _tasks_html(data, today=None):
    rows = [t for t in (data.get("tasks") or []) if not t.get("done")]
    rows.sort(key=lambda t: str(t.get("deadline") or ""))
    if not rows:
        return '<div class="empty">没有未完成任务，或者这份台账里还没记任务。</div>'
    body = []
    for t in rows[:20]:
        note = ('<div class="note">%s</div>' % esc(t.get("note"))) if t.get("note") else ""
        body.append("<tr><td>%s%s</td><td>%s</td><td>%s</td></tr>" % (
            esc(t.get("title")), note, esc(t.get("scope") or "全员"),
            due_cell(t.get("deadline"), today)))
    return ('<table><thead><tr><th>任务</th><th>范围</th><th>截止</th></tr></thead>'
            "<tbody>%s</tbody></table>" % "".join(body))


def _docs_html(data):
    docs = data.get("docs") or []
    if not docs:
        return '<div class="empty">还没有材料记录。</div>'
    docs = sorted(docs, key=lambda d: str(d.get("time") or ""), reverse=True)[:12]
    body = []
    for d in docs:
        body.append("<tr><td>%s<div class=\"note\">%s</div></td><td>%s</td><td>%s</td></tr>" % (
            esc(d.get("name")), esc(str(d.get("time") or "")[:16]),
            esc(d.get("cat") or "—"), status_tag(d.get("status"))))
    return ('<table><thead><tr><th>材料</th><th>类别</th><th>状态</th></tr></thead>'
            "<tbody>%s</tbody></table>" % "".join(body))


CSS = """
*{box-sizing:border-box}
body{margin:0;background:#F1F4F9;color:#151C28;
 font:14px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif}
.wrap{max-width:860px;margin:0 auto;padding:26px 18px 48px}
.eyebrow{font-size:11px;letter-spacing:.08em;color:#8B96A6;font-weight:600}
h1{font-size:22px;margin:6px 0 4px;letter-spacing:-.02em}
.meta{color:#5F6B7B;font-size:12.5px}
.note-b{background:#EDF0FE;border:1px solid #D5DDFA;color:#3A48A8;border-radius:10px;
 padding:9px 12px;font-size:12.5px;margin:14px 0}
.sum{background:#fff;border:1px solid #E3E8F0;border-left:4px solid #4F63EE;border-radius:12px;
 padding:12px 14px;margin:14px 0 0;font-size:14px;line-height:1.65}
.sum b{color:#4F63EE}
.sum .whisper{display:block;font-size:12px;color:#8B96A6;margin-top:4px}
.week{font-size:12.5px;color:#5F6B7B;margin:-8px 0 16px}
.week b{color:#151C28;font-variant-numeric:tabular-nums}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:18px 0}
.stat{background:#fff;border:1px solid #E3E8F0;border-radius:12px;padding:14px 15px}
.stat .n{font-size:22px;font-weight:700;letter-spacing:-.02em}
.stat .k{font-size:12px;color:#5F6B7B;margin-top:2px}
.stat.warn .n{color:#C87A08}.stat.good .n{color:#128B4C}.stat.bad .n{color:#D23235}
section{background:#fff;border:1px solid #E3E8F0;border-radius:12px;padding:16px 17px;margin-bottom:14px}
section h2{font-size:14px;margin:0 0 4px}
section .hint{font-size:12px;color:#8B96A6;margin:0 0 10px}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{text-align:left;padding:9px 8px;border-bottom:1px solid #E3E8F0;vertical-align:top}
th{font-size:12px;color:#8B96A6;font-weight:600;background:#F7F9FC}
tr:last-child td{border-bottom:0}
.tag{display:inline-block;padding:1px 8px;border-radius:8px;font-size:11.5px;white-space:nowrap}
.tag.wait{background:#FDF2E1;color:#C87A08}.tag.ok{background:#E8F6EE;color:#128B4C}
.tag.bad{background:#FDEDED;color:#D23235}.tag.mut{background:#F0F2F6;color:#5F6B7B}
.due{font-variant-numeric:tabular-nums}
.due.soon{color:#C87A08;font-weight:600}.due.over{color:#D23235;font-weight:600}
.note{font-size:12px;color:#8B96A6;margin-top:2px}
.empty{color:#8B96A6;font-size:13px;padding:12px 2px}
footer{margin-top:8px;color:#8B96A6;font-size:12px;line-height:1.8}
footer b{color:#5F6B7B;font-weight:600}
@media (max-width:640px){.wrap{padding:18px 12px 36px}.stats{grid-template-columns:repeat(2,1fr)}
 th:nth-child(2),td:nth-child(2){display:none}h1{font-size:19px}}
@media print{body{background:#fff}section{border-color:#ddd;break-inside:avoid}.wrap{padding:0}}
"""


def _export_date(data):
    try:
        return _dt.datetime.fromisoformat(str(data.get("exportedAt"))[:19]).date()
    except (ValueError, TypeError):
        return _today_date()


def render(data, today=None):
    c = counts(data)
    base_day = _export_date(data)
    wk = week_counts(data, base_day)
    summary = summary_line(data, base_day)
    body = _tasks_html(data, today)
    docs = _docs_html(data)
    stamp = _fmt_stamp(data.get("exportedAt"))
    title = "班级进度"
    return """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#4F63EE">
<title>{title} · 只读快照</title>
<style>{css}</style>
</head>
<body>
<div class="wrap">
  <div class="eyebrow">班级操作台 · 只读快照</div>
  <h1>{title}</h1>
  <div class="meta">导出时间：{stamp}　数据来自桌面操作台本机台账</div>
  <div class="note-b">这是一份离线快照，只能看、不能改。只给进度，不列谁没交；名单与附件都在班委本机。</div>
  <div class="sum">{summary}</div>
  <div class="stats">
    <div class="stat"><div class="n">{total}</div><div class="k">材料总数</div></div>
    <div class="stat warn"><div class="n">{pending}</div><div class="k">待审核</div></div>
    <div class="stat good"><div class="n">{archived}</div><div class="k">已归档</div></div>
    <div class="stat bad"><div class="n">{open}</div><div class="k">未完成任务</div></div>
  </div>
  <div class="week">本周新增提交 <b>{new_docs}</b> 份　本周到期 <b>{due}</b> 项</div>
  <section>
    <h2>未完成任务</h2>
    <p class="hint">按截止日期排；今天与 3 天内标橙，逾期标红并写清逾期几天。</p>
    {body}
  </section>
  <section>
    <h2>材料最近动态</h2>
    <p class="hint">按提交时间倒序，最多 12 条。</p>
    {docs}
  </section>
  <footer>
    <div>这份页面可以离线打开、直接发群；要改数据请回班级操作台，不要在这份快照上改。</div>
  </footer>
</div>
</body>
</html>
""".format(title=esc(title), css=CSS, stamp=esc(stamp), total=c["total"],
           pending=c["pending"], archived=c["archived"], open=c["open"],
           new_docs=wk["new_docs"], due=wk["due"], summary=summary,
           body=body, docs=docs)


def write(repo, path):
    data = payload(repo)
    text = render(data)
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


def screen_html(data):
    """投屏大屏的单文件版：拿 web/bigscreen.html 当模板，把数据焊进页面。

    教室投影电脑往往不是班委那台，file:// 下没有 localStorage；
    直接把数据嵌进页面，双击就能投，断网也能用。
    """
    # onefile exe 会把数据解到 sys._MEIPASS；源码运行则在本文件旁边找。
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    tpl_path = os.path.join(base, "web", "bigscreen.html")
    if not os.path.exists(tpl_path):
        raise RuntimeError("缺少投屏大屏模板：%s" % tpl_path)
    with open(tpl_path, encoding="utf-8") as f:
        tpl = f.read()
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    inject = ('<script id="snapshot-data" type="application/json">%s</script>\n'
              '<script>window.SNAPSHOT_DATA = JSON.parse('
              'document.getElementById("snapshot-data").textContent);</script>\n'
              '<script>\nvar STORE_KEY' % blob)
    tpl = tpl.replace("<script>\nvar STORE_KEY", inject, 1)
    stamp = _fmt_stamp(data.get("exportedAt"))
    tpl = tpl.replace("数据来自 <b>班级操作台</b> 本机台账",
                      "离线快照 · 导出于 %s" % esc(stamp), 1)
    tpl = tpl.replace("按 F 全屏 / 按 R 立即刷新　·　每 20 秒自动刷新",
                      "按 F 全屏　·　这是导出时刻的快照，不会自动变", 1)
    tpl = tpl.replace("<title>班级进度 · 投屏大屏</title>",
                      "<title>班级进度 · 投屏快照</title>", 1)
    return tpl


def write_screen(repo, path):
    data = payload(repo)
    text = screen_html(data)
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


_STATUS_CODE = {"": 0, "待审核": 1, "已归档": 2, "已驳回": 3, "已通过": 4}


def _time_minutes(s, base):
    """把材料时间压成“相对导出日零点”的分钟数；认不出就原样保留。"""
    text = str(s or "").strip()
    if not text:
        return None
    day = _parse_date(text, base)
    if not day:
        return text
    m = re.search(r"[ T](\d{1,2}):(\d{2})", text)
    hour, minute = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
    return (day - base).days * 1440 + hour * 60 + minute


def compact_payload(data):
    """二维码专用的短字段：文档与任务用数组，日期转相对天数/分钟。

    只压传输层，不改页面看到的内容；解压后由 share-link.js 还原成 docs/tasks。
    这样 7 份材料、5 件任务的链接能从 650 多字降到 430 字左右，二维码模块更疏。
    """
    base = _export_date(data)
    docs = []
    for d in data.get("docs") or []:
        status = d.get("status") or ""
        docs.append([
            d.get("name") or "未命名材料",
            d.get("cat") or d.get("form_type") or "",
            _time_minutes(d.get("time"), base),
            _STATUS_CODE.get(status, status),
        ])
    tasks = []
    for t in data.get("tasks") or []:
        dl = _parse_date(t.get("deadline"), base)
        offset = (dl - base).days if dl else None
        raw_dl = t.get("deadline") or ""
        tasks.append([
            t.get("title") or "",
            t.get("scope") or "全员",
            offset if dl else (raw_dl if raw_dl else None),
            t.get("note") or "",
            1 if t.get("done") else 0,
        ])
    return {"v": 3, "e": data.get("exportedAt") or "", "d": docs, "t": tasks}


def share_url(data, base="https://medianigray.github.io/class-console/web/share.html", packed=False):
    """把白名单进度压进 URL 片段：班委复制链接发群，学生点开即看。

    packed=True 时用短字段 + raw deflate + base64url（#z=），给二维码用：
    7 份材料、5 件任务的真实台账能压到 430 字左右，420px 二维码才不挤。
    数据只在链接里，不上传服务器、不依赖对方浏览器缓存；名单与附件不进去。
    """
    payload_obj = compact_payload(data) if packed else data
    raw = json.dumps(payload_obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if packed:
        comp = zlib.compressobj(9, zlib.DEFLATED, -15)
        blob = comp.compress(raw) + comp.flush()
        return base + "#z=" + base64.urlsafe_b64encode(blob).decode("ascii").rstrip("=")
    return base + "#d=" + base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def default_name():
    return "班级进度快照-%s.html" % _now().strftime("%Y%m%d-%H%M")


def default_screen_name():
    return "班级大屏快照-%s.html" % _now().strftime("%Y%m%d-%H%M")


def main(argv=None):
    ap = argparse.ArgumentParser(description="导出只读进度快照（单文件 HTML）")
    ap.add_argument("--db", help="台账数据库文件；不传则用默认位置")
    ap.add_argument("--out", help="输出 HTML 路径；不传则写当前目录")
    ap.add_argument("--screen", action="store_true", help="导出投屏大屏版（16:9 铺满）")
    ap.add_argument("--url", action="store_true", help="只打印进度链接（含数据），不写文件")
    args = ap.parse_args(argv)
    from database import LocalRepository  # 延迟导入，命令行与界面共用
    repo = LocalRepository(args.db) if args.db else LocalRepository()
    if args.url:
        print(share_url(payload(repo)))
        return 0
    if args.screen:
        path = write_screen(repo, args.out or default_screen_name())
    else:
        path = write(repo, args.out or default_name())
    print("已生成：", os.path.abspath(path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
