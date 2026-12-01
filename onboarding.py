# -*- coding: utf-8 -*-
"""换班：空白模板包 + 名单 CSV 导入。

空白模板只带模板附加字段与结构，不带学生名单、台账、日志、附件和本机路径；
别的班导入后从零开始，不需要逐条删示例数据。
"""

import csv
import datetime
import hashlib
import io
import json
import os
import zipfile
from pathlib import Path

from version import VERSION, VERSION_LABEL


BLANK_NAME = "空白台账.json"
ROSTER_NAME = "名单模板.csv"
README_NAME = "换班说明.txt"
MANIFEST_NAME = "manifest.json"

# backup() 里所有“班级业务数据”段；空白模板一律清空。
BLANK_KEYS = [
    "docs", "logs", "roster", "tasks", "attachments", "events",
    "exemptions", "followups",
    "projects", "project_deliverables", "project_events",
    "competition_events", "competition_entries", "competition_rubric",
    "product_specs", "product_bom", "product_protos", "product_tests",
    "product_reviews",
    "data_sources", "data_fields", "data_notes",
    "event_plan", "event_people", "event_expenses", "event_notes",
    "auto_rules", "auto_runs", "auto_items", "auto_seen",
]

COUNT_KEYS = [
    "docs", "logs", "roster", "tasks", "attachments", "templates",
    "projects", "project_deliverables", "project_events",
    "competition_events", "competition_entries", "competition_rubric",
    "product_specs", "product_bom", "product_protos", "product_tests",
    "product_reviews",
    "data_sources", "data_fields", "data_notes",
    "event_plan", "event_people", "event_expenses", "event_notes",
    "auto_rules", "auto_runs", "auto_items", "auto_seen",
]


def _now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M")


def _sha256(payload: bytes):
    return hashlib.sha256(payload).hexdigest().upper()


def blank_backup(repo):
    """生成可直接恢复的空白备份：清业务数据，留模板附加字段。"""
    data = repo.backup()
    templates = data.get("templates") if isinstance(data.get("templates"), list) else []
    for key in BLANK_KEYS:
        data[key] = []
    data["templates"] = templates
    data["counts"] = {key: 0 for key in COUNT_KEYS}
    data["counts"]["templates"] = len(templates)
    data["template"] = "blank-class"
    data["note"] = "换班模板：不含学生名单、台账、日志、附件与本机路径。"
    data["exportedAt"] = datetime.datetime.now().isoformat(timespec="seconds")
    return data


def write_template(repo, dest):
    """把空白台账、名单模板、换班说明和 manifest 打成一个 zip。"""
    dest = Path(dest)
    data = blank_backup(repo)
    payload = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
    digest = _sha256(payload)
    roster = "学号,姓名\n"
    readme = """班级操作台 · 换班模板

这个包给“另一个班”从零开始用，不带原班学生名单、台账、日志、附件和本机路径。

包内文件：
1. 空白台账.json：班级业务数据全空；材料模板的附加字段只是表单配置，按新班需要保留或删改。
2. 名单模板.csv：只有表头「学号,姓名」，填好后再导入。
3. manifest.json：版本、生成时间、条数与空白台账哈希，用来核对包是否完整。

换班步骤：
1. 在新电脑打开同版本或更新版本的班级操作台。
2. 设置 → 数据 → 从文件恢复，直接选这个 ZIP（或解压后的「空白台账.json」），确认预览里的材料、名单、任务都为 0。
3. 名单页 → 导入名单，选择填好的「名单模板.csv」；学号须为纯数字，重名行会跳过。
4. 设置 → 归档，把归档目录指向新班自己的材料文件夹。
5. 建任务、收材料，再在分享菜单生成进度卡片或只读链接。

注意：
- 空白模板不覆盖本机设置；归档目录、窗口外观仍要在新电脑上重设。
- 名单 CSV 用 UTF-8 保存；Excel 另存为「CSV UTF-8（逗号分隔）」，学号列先设为文本，别让 Excel 吃掉前导 0。
- 原班的备份与交接包仍按原流程走，不要拿这个模板当换届交接包。
"""
    manifest = {
        "app": "班级操作台",
        "version": VERSION,
        "label": VERSION_LABEL,
        "created_at": _now(),
        "blank_sha256": digest,
        "counts": data["counts"],
        "note": "换班模板不含学生名单、台账、日志、附件与本机路径。",
    }
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".tmp")
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(BLANK_NAME, payload)
            z.writestr(ROSTER_NAME, roster.encode("utf-8-sig"))
            z.writestr(README_NAME, readme.encode("utf-8"))
            z.writestr(MANIFEST_NAME, json.dumps(
                manifest, ensure_ascii=False, indent=2).encode("utf-8"))
        os.replace(tmp, dest)
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass
    return {"path": str(dest), "size": dest.stat().st_size,
            "sha256": _sha256(dest.read_bytes()), "counts": data["counts"]}


def read_template(path):
    """读取换班模板 ZIP 里的空白台账；也允许直接给 JSON。"""
    path = Path(path)
    if path.suffix.lower() != ".zip":
        return json.loads(path.read_text(encoding="utf-8"))
    try:
        with zipfile.ZipFile(path) as z:
            if BLANK_NAME not in z.namelist():
                raise ValueError("这个 ZIP 里没有「%s」，不是换班模板。" % BLANK_NAME)
            return json.loads(z.read(BLANK_NAME).decode("utf-8"))
    except zipfile.BadZipFile:
        raise ValueError("这个文件不是有效的换班模板 ZIP。")
    except (UnicodeError, json.JSONDecodeError):
        raise ValueError("换班模板里的空白台账读不出来。")


def _read_csv_text(path):
    raw = Path(path).read_bytes()
    for enc in ("utf-8-sig", "gb18030"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValueError("名单文件读不出来；请用 Excel 另存为「CSV UTF-8」后再导入。")


def read_roster_csv(path):
    """读名单 CSV：认「学号」「姓名」两列表头，顺序不限。"""
    text = _read_csv_text(path)
    rows = list(csv.reader(io.StringIO(text)))
    header_at = None
    sid_col = who_col = None
    for i, row in enumerate(rows):
        cells = [str(c).strip().lstrip("\ufeff") for c in row]
        if "学号" in cells and "姓名" in cells:
            header_at = i
            sid_col = cells.index("学号")
            who_col = cells.index("姓名")
            break
    if header_at is None:
        raise ValueError("CSV 里找不到「学号」和「姓名」两列表头。")
    out = []
    issues = []
    seen = set()
    for i, row in enumerate(rows[header_at + 1:], start=header_at + 2):
        if not any(str(c).strip() for c in row):
            continue
        sid = str(row[sid_col]).strip() if sid_col < len(row) else ""
        who = str(row[who_col]).strip() if who_col < len(row) else ""
        if not sid and not who:
            continue
        if not sid.isdigit():
            issues.append("第 %d 行：学号「%s」不是纯数字，已跳过。" % (i, sid))
            continue
        if not who:
            issues.append("第 %d 行：姓名为空，已跳过。" % i)
            continue
        if sid in seen:
            issues.append("第 %d 行：学号 %s 在文件里重复，已跳过。" % (i, sid))
            continue
        seen.add(sid)
        out.append((sid, who))
    return {"rows": out, "issues": issues}


def import_roster_csv(repo, path):
    """把 CSV 名单逐条加进本机名单；重复或格式不对的条目跳过并计数。"""
    parsed = read_roster_csv(path)
    added = 0
    skipped = len(parsed["issues"])
    issues = list(parsed["issues"])
    for sid, who in parsed["rows"]:
        try:
            repo.add_roster(sid, who)
            added += 1
        except Exception as exc:
            skipped += 1
            issues.append("学号 %s：%s" % (sid, exc))
    if added:
        try:
            repo.add_log("导入名单", "CSV 导入 %d 人" % added,
                         "系统", "名单维护", src="本机")
        except Exception:
            pass
    return {"added": added, "skipped": skipped, "issues": issues}
