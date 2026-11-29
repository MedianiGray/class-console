# -*- coding: utf-8 -*-
"""服务层文案与口径：缺项判断、催交话术、回执与免交状态。

界面只负责展示与确认；这里保持可单测的纯逻辑。
"""

import datetime

from database import CAT_PREFIX, RECEIPT_RESPONSES, date_today


MATRIX_CATS = list(CAT_PREFIX.keys())


def doc_cat_status(docs, sid, cat):
    """按材料记录判该类状态；同一类别有归档记录时以归档为准。"""
    rows = [d for d in docs
            if d.get("sid") == sid and d.get("cat") == cat]
    status = {d.get("status") for d in rows}
    if "已归档" in status:
        return "已交"
    if "待审核" in status:
        return "待审"
    if "已驳回" in status or "待补材料" in status:
        return "补交"
    return ""


def cell_status(docs, sid, cat, exemptions=None, receipts=None):
    """矩阵格子：有材料优先，其次免交 / 延期，再看回执，最后才是无记录。"""
    base = doc_cat_status(docs, sid, cat)
    if base:
        return base
    ex = (exemptions or {}).get((sid, cat))
    if ex and ex.get("active"):
        return ex.get("kind") if ex.get("kind") in ("免交", "延期") else "免交"
    rec = (receipts or {}).get((sid, cat))
    if rec:
        response = rec.get("response")
        if response == "已提交":
            return "回执·已交"
        if response == "校外交":
            return "回执·校外"
        if response == "稍后补":
            return "回执·稍后"
    return "无记录"


def missing_categories(docs, sid, exemptions=None, receipts=None):
    """需要催交的类别：补交、无记录、只承诺稍后补；待审与已交不催。"""
    out = []
    for cat in MATRIX_CATS:
        status = cell_status(docs, sid, cat, exemptions, receipts)
        if status in ("补交", "无记录", "回执·稍后"):
            out.append(cat)
    return out


def chase_message(who, cats, deadline="", entry="班级操作台 → 提交材料"):
    """生成可直接粘贴的话术：说缺哪几类，不说人怎么样。"""
    cats = [c for c in (cats or []) if c]
    if not cats:
        return ""
    name = (who or "").strip()
    prefix = name if not name else (name if name.endswith("同学") else name + "同学")
    if not prefix:
        prefix = "同学"
    cats_text = "、".join(cats)
    lines = ["%s，这项还差你一份材料：%s。" % (prefix, cats_text)]
    if deadline:
        lines.append("麻烦在 %s 前提交。" % deadline)
    lines.append("入口：%s，网页版不用装软件。" % entry)
    lines.append("如果已经交了，或已在校外提交，回我「已提交」或「校外交」就行。")
    return "\n".join(lines)


def group_chase_message(pairs, deadline="", entry="班级操作台 → 提交材料",
                        head="【材料补交】"):
    """群公告话术：按材料类别聚合，只说缺什么、谁缺，不评价人。

    pairs 为 (姓名, 缺交类别列表) 的可迭代对象；返回一段可直接贴群里的纯文本。
    """
    by_cat = {}
    for who, cats in pairs:
        name = (who or "").strip()
        if not name:
            continue
        for cat in (cats or []):
            if cat:
                by_cat.setdefault(cat, [])
                if name not in by_cat[cat]:
                    by_cat[cat].append(name)
    if not by_cat:
        return ""
    total = len({n for names in by_cat.values() for n in names})
    lines = ["%s还差 %d 类材料，涉及 %d 人，看到请补：" % (head, len(by_cat), total)]
    for cat in MATRIX_CATS:
        names = by_cat.get(cat)
        if not names:
            continue
        shown = "、".join(names[:8])
        if len(names) > 8:
            shown += " 等 %d 人" % len(names)
        lines.append("· %s（%d 人）：%s" % (cat, len(names), shown))
    for cat in sorted(set(by_cat) - set(MATRIX_CATS)):
        names = by_cat[cat]
        shown = "、".join(names[:8]) + (" 等 %d 人" % len(names) if len(names) > 8 else "")
        lines.append("· %s（%d 人）：%s" % (cat, len(names), shown))
    if deadline:
        lines.append("请在 %s 前提交；入口：%s，网页版不用装软件。" % (deadline, entry))
    else:
        lines.append("入口：%s，网页版不用装软件。" % entry)
    lines.append("已经交过、已在校外提交、或已登记免交 / 延期的同学，请忽略这条。")
    return "\n".join(lines)


def receipt_suggestion(response):
    """回执后的下一步提示，避免把回执当成已归档。"""
    if response == "已提交":
        return "回执只代表同学说已交，材料仍要在台账里核对或补录。"
    if response == "校外交":
        return "如确认校外已交，可同时登记「免交」，写清原因，之后不再催。"
    if response == "稍后补":
        return "已记下承诺补交；24 小时内不再重复提醒，到期后再看材料。"
    return ""


def receipt_backlog(docs, receipts, roster=None):
    """回执已登记、台账还没落地的类别：最容易被当成已交而漏核。

    只收入「已提交 / 校外交」这类自称已交的回执；「稍后补」不算已交，
    放在 receipt_overdue 里按承诺期限回收，免得同一件事在清单里出现两遍。
    receipts 为 latest_receipts() 的 {(sid, cat): row}；roster 可选，用来补姓名。
    返回 [{sid, who, cat, response, time}]，按回执时间倒序。
    """
    names = {}
    for r in (roster or []):
        sid = str(r.get("sid") or "")
        if sid:
            names[sid] = r.get("who") or sid
    out = []
    for (sid, cat), rec in (receipts or {}).items():
        if not sid or not cat:
            continue
        if doc_cat_status(docs, sid, cat):
            continue
        response = rec.get("response")
        if response not in ("已提交", "校外交"):
            continue
        out.append({"sid": sid, "who": names.get(sid) or rec.get("who") or sid,
                    "cat": cat, "response": response,
                    "time": rec.get("time") or rec.get("at") or ""})
    out.sort(key=lambda x: x.get("time") or "", reverse=True)
    return out


def wait_text(minutes):
    minutes = max(0, int(minutes or 0))
    if minutes < 60:
        return "%d 分钟" % minutes
    hours, mins = divmod(minutes, 60)
    if mins:
        return "%d 小时 %d 分钟" % (hours, mins)
    return "%d 小时" % hours


def valid_receipt(response):
    return response in RECEIPT_RESPONSES


def receipt_reply(who, cat, response, entry="班级操作台 → 提交材料",
                  deadline=""):
    """回执后的回话：把「下一步该他做什么」写成能直接发给同学的一段。"""
    who = (who or "").strip()
    cat = (cat or "").strip()
    if not cat or response not in RECEIPT_RESPONSES:
        return ""
    head = "%s，" % who if who else ""
    if response == "已提交":
        return ("%s系统里还没看到「%s」，麻烦到「%s」补交一份，模板选「%s」，"
                "上传文件就行；交完跟我说一声。" % (head, cat, entry, cat))
    if response == "校外交":
        return ("%s「%s」你说是在校外提交的，麻烦把提交凭证（照片或截图）发我；"
                "如果学校认可校外提交，我这边同时登记「免交」并写清原因。" % (head, cat))
    when = ("%s 前" % deadline) if deadline else "三天内"
    return ("%s好的，「%s」先记着，%s记得在「%s」提交；到期没交我会再提醒一次。"
            % (head, cat, when, entry))


RECEIPT_GRACE_HOURS = 72


def reject_reply(who, cat, reason="", entry="班级操作台 → 提交材料",
                 deadline=""):
    """驳回后的回话：说清哪份没过、差在哪、去哪儿重交，省得学生反复问。"""
    who = (who or "").strip()
    cat = (cat or "").strip()
    if not cat:
        return ""
    head = "%s，" % who if who else ""
    reason = (reason or "").strip().rstrip("。；")
    act = "麻烦%s，重新到「%s」提交" % (
        "按这个改一下" if reason else "按材料要求核对一遍", entry)
    end = ("，%s 前交完就行。" % deadline) if deadline else "，交完跟我说一声。"
    if reason:
        return "%s你交的「%s」这次没过：%s。%s%s" % (head, cat, reason, act, end)
    return "%s你交的「%s」这次没过。%s%s" % (head, cat, act, end)


def _parse_time(text):
    """回执时间只有月日时分时，按当下年份补全；跨年往前推一年。"""
    text = (text or "").strip()
    for fmt in ("%Y-%m-%d %H:%M", "%m-%d %H:%M"):
        try:
            t = datetime.datetime.strptime(text, fmt)
        except ValueError:
            continue
        if fmt.startswith("%m"):
            now = datetime.datetime.now()
            t = t.replace(year=now.year)
            if t - now > datetime.timedelta(days=1):
                t = t.replace(year=now.year - 1)
        return t
    return None


def receipt_overdue(docs, receipts, roster=None, now=None,
                    hours=RECEIPT_GRACE_HOURS):
    """承诺「稍后补」但过了给定期限仍没归档：到期回收，别让承诺一直挂着。"""
    now = now or datetime.datetime.now()
    names = {}
    for r in (roster or []):
        sid = str(r.get("sid") or "")
        if sid:
            names[sid] = r.get("who") or sid
    out = []
    for (sid, cat), rec in (receipts or {}).items():
        if not sid or not cat or rec.get("response") != "稍后补":
            continue
        if doc_cat_status(docs, sid, cat):
            continue
        t = _parse_time(rec.get("time") or rec.get("at"))
        if t is None:
            continue
        gap = now - t
        if gap < datetime.timedelta(hours=hours):
            continue
        out.append({"sid": sid, "who": names.get(sid) or rec.get("who") or sid,
                    "cat": cat, "response": "稍后补",
                    "time": rec.get("time") or rec.get("at") or "",
                    "days": max(1, gap.days)})
    out.sort(key=lambda x: x.get("time") or "")
    return out


def expired_exemptions(exemptions, today=None):
    """延期已过期的记录：到期后自动回到未交，提醒里单列一条，避免以为还免着。"""
    today = today or date_today()
    out = []
    for ex in (exemptions or []):
        if (ex.get("kind") or "") != "延期":
            continue
        until = (ex.get("until") or "").strip()
        if not until or until >= today:
            continue
        out.append({"sid": str(ex.get("sid") or ""),
                    "who": ex.get("who") or str(ex.get("sid") or ""),
                    "cat": ex.get("cat") or "", "until": until})
    out.sort(key=lambda x: x.get("until") or "")
    return out
