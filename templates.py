# -*- coding: utf-8 -*-
"""通知话术模板：把催交 / 回执 / 驳回要说的话存成可编辑的文本。

存本机 settings.json 的 templates 段。读取或渲染出任何问题都退回内置默认，
不允许因为模板写坏导致业务函数抛异常或者干脆不出话。

占位符写法 `%(名字)s`；写成 `%(!名字)s` 表示「这个值为空时整行不出」，
用来处理截止日：没有截止日就不留一句空话。
"""

import re

import theme

TOKEN = re.compile(r"%\((!?)(\w+)\)[sd]")

# (键, 显示名, 用到的占位符说明)
CATALOG = [
    ("chase", "单发催交", "name 称呼 / cats 缺交类别 / deadline 截止 / entry 入口"),
    ("group_head", "群催交 · 首行", "tag 抬头 / ncat 类别数 / nwho 涉及人数"),
    ("group_row", "群催交 · 每类一行", "cat 类别 / n 人数 / names 姓名串"),
    ("group_deadline", "群催交 · 有截止时的末行", "deadline 截止 / entry 入口"),
    ("group_entry", "群催交 · 无截止时的末行", "entry 入口"),
    ("group_tail", "群催交 · 免责行", "（无占位符）"),
    ("receipt_submitted", "回执 · 已提交", "head 称呼 / cat 类别 / entry 入口"),
    ("receipt_outside", "回执 · 校外交", "head 称呼 / cat 类别"),
    ("receipt_later", "回执 · 稍后补", "head 称呼 / cat 类别 / when 期限 / entry 入口"),
    ("reject_reason", "驳回 · 写了原因", "head 称呼 / cat 类别 / reason 原因 / act 动作 / end 结尾"),
    ("reject_plain", "驳回 · 没写原因", "head 称呼 / cat 类别 / act 动作 / end 结尾"),
]

DEFAULTS = {
    "chase": (
        "%(name)s，这项还差你一份材料：%(cats)s。\n"
        "麻烦在 %(!deadline)s 前提交。\n"
        "入口：%(entry)s，网页版不用装软件。\n"
        "如果已经交了，或已在校外提交，回我「已提交」或「校外交」就行。"
    ),
    "group_head": "%(tag)s还差 %(ncat)d 类材料，涉及 %(nwho)d 人，看到请补：",
    "group_row": "· %(cat)s（%(n)d 人）：%(names)s",
    "group_deadline": "请在 %(deadline)s 前提交；入口：%(entry)s，网页版不用装软件。",
    "group_entry": "入口：%(entry)s，网页版不用装软件。",
    "group_tail": "已经交过、已在校外提交、或已登记免交 / 延期的同学，请忽略这条。",
    "receipt_submitted": (
        "%(head)s系统里还没看到「%(cat)s」，麻烦到「%(entry)s」补交一份，"
        "模板选「%(cat)s」，上传文件就行；交完跟我说一声。"
    ),
    "receipt_outside": (
        "%(head)s「%(cat)s」你说是在校外提交的，麻烦把提交凭证（照片或截图）发我；"
        "如果学校认可校外提交，我这边同时登记「免交」并写清原因。"
    ),
    "receipt_later": (
        "%(head)s好的，「%(cat)s」先记着，%(when)s记得在「%(entry)s」提交；"
        "到期没交我会再提醒一次。"
    ),
    "reject_reason": "%(head)s你交的「%(cat)s」这次没过：%(reason)s。%(act)s%(end)s",
    "reject_plain": "%(head)s你交的「%(cat)s」这次没过。%(act)s%(end)s",
}

LABELS = {k: label for k, label, _ in CATALOG}
FIELDS = {k: fields for k, _, fields in CATALOG}


def load():
    """读出模板：默认在前，用户改过的覆盖；写坏或多余项一律忽略。"""
    out = dict(DEFAULTS)
    saved = theme.load_section("templates", {})
    if isinstance(saved, dict):
        for key, val in saved.items():
            if key in DEFAULTS and isinstance(val, str) and val.strip():
                out[key] = val
    return out


def save(values):
    """只存和默认不同的条目，避免设置文件里堆一份全文。"""
    clean = {}
    for key, val in (values or {}).items():
        if key not in DEFAULTS or not isinstance(val, str):
            continue
        val = val.strip("\n")
        if val.strip() and val != DEFAULTS[key]:
            clean[key] = val
    theme.save_section("templates", clean)
    return True


def reset(key=None):
    """恢复默认：给 key 只清这一条，不给就整段清掉。"""
    if key is None:
        theme.save_section("templates", {})
        return True
    saved = theme.load_section("templates", {})
    if isinstance(saved, dict) and key in saved:
        saved = dict(saved)
        saved.pop(key, None)
        theme.save_section("templates", saved or {})
    return True


def is_default(key, values=None):
    vals = values if values is not None else load()
    return (vals.get(key) or "") == DEFAULTS.get(key, "")


def tokens(text):
    return {m.group(2) for m in TOKEN.finditer(text or "")}


def missing_tokens(key, text):
    """默认版本里有、改写版本里删掉的占位符——删了就等于那句话发不全。"""
    return sorted(tokens(DEFAULTS.get(key, "")) - tokens(text))


KIND = "class-console-templates"


def changed(values=None):
    """和默认不一样的那几条，导出只带这些，文件才看得懂。"""
    vals = values if values is not None else load()
    return {k: vals[k] for k in DEFAULTS
            if k in vals and (vals[k] or "") != DEFAULTS[k]}


def export_payload(values=None):
    body = changed(values)
    return {"kind": KIND, "format": 1, "count": len(body), "templates": body}


def export_file(path):
    """写成一个 JSON 文件，换电脑或交给下一届照原样读回来。"""
    import json
    payload = export_payload()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return payload["count"]


def import_payload(data):
    """读回一份话术：只认 11 个键，删了必填占位符的不收。

    返回 (改了哪几条的显示名, 跳过哪几条及原因, 不认识的键数量)。
    """
    if not isinstance(data, dict):
        raise ValueError("不是话术文件")
    body = data.get("templates")
    if not isinstance(body, dict):
        if data.get("kind") == KIND or not data:
            raise ValueError("文件里没有话术")
        body = data  # 允许手写一份 键: 说法 的简表
    applied, skipped, ignored = [], [], 0
    saved = theme.load_section("templates", {})
    saved = dict(saved) if isinstance(saved, dict) else {}
    for key, val in body.items():
        if key not in DEFAULTS:
            ignored += 1
            continue
        if not isinstance(val, str) or not val.strip():
            skipped.append((key, "空的"))
            continue
        text = val.strip("\n")
        gone = missing_tokens(key, text)
        if gone:
            skipped.append((key, "、".join("%%(%s)s" % t for t in gone)))
            continue
        if text == DEFAULTS[key]:
            saved.pop(key, None)
        else:
            saved[key] = text
        applied.append(key)
    theme.save_section("templates", saved)
    return ([LABELS.get(k, k) for k in applied],
            [(LABELS.get(k, k), why) for k, why in skipped], ignored)


def import_file(path):
    import json
    with open(path, "r", encoding="utf-8-sig") as f:
        data = json.load(f)
    return import_payload(data)


def render(text, **vals):
    """逐行填充占位符；`%(!x)s` 所在行在 x 为空时整行略去。"""
    lines = []
    for line in (text or "").splitlines():
        drop = False
        for m in TOKEN.finditer(line):
            if m.group(1) == "!" and not str(vals.get(m.group(2), "")):
                drop = True
                break
        if drop:
            continue
        line = TOKEN.sub(lambda m: str(vals.get(m.group(2), m.group(0))), line)
        lines.append(line.rstrip())
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines)
