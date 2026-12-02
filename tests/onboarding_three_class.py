# -*- coding: utf-8 -*-
"""桌面端三个模拟班的换班试跑：一份换班模板，三个独立库分别导入。

运行：python3 tests/onboarding_three_class.py
通过打印 DESKTOP THREE CLASS OK。
"""
import json
import os
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="cc-appdata-")
from database import LocalRepository  # noqa: E402
import onboarding  # noqa: E402

CLASSES = [
    ("甲班", [("910101", "甲一"), ("910102", "甲二"), ("910103", "甲三")], "甲班·团务材料"),
    ("乙班", [("920201", "乙一"), ("920202", "乙二")], ""),
    ("丙班", [("930301", "丙一"), ("930302", "丙二"), ("930303", "丙三"), ("930304", "丙四")], "丙班·活动签到"),
]


def main():
    src = LocalRepository(Path(tempfile.mkdtemp()) / "src.db")
    src.add_template_field("meeting", "指导老师", "text")
    out = Path(tempfile.mkdtemp()) / "换班模板.zip"
    result = onboarding.write_template(src, out)
    with zipfile.ZipFile(out) as z:
        raw = b"".join(z.read(n) for n in z.namelist()).decode("utf-8", "ignore")
        for _, rows, _ in CLASSES:
            for sid, who in rows:
                assert sid not in raw and who not in raw
        blank = json.loads(z.read(onboarding.BLANK_NAME).decode("utf-8"))
        assert blank["counts"]["roster"] == 0

    for key, rows, doc_name in CLASSES:
        repo = LocalRepository(Path(tempfile.mkdtemp()) / (key + ".db"))
        repo.restore(blank["docs"], blank["logs"], blank.get("roster"),
                     blank.get("tasks"), blank.get("attachments"),
                     blank.get("templates"))
        csv_path = Path(tempfile.mkdtemp()) / (key + "-名单.csv")
        csv_path.write_text("\ufeff" + "学号,姓名\n" + "".join(
            "%s,%s\n" % r for r in rows), encoding="utf-8")
        imported = onboarding.import_roster_csv(repo, csv_path)
        assert imported["added"] == len(rows), imported
        got = [(r["sid"], r["who"]) for r in repo.list_roster()]
        assert got == rows, (key, got)
        if doc_name:
            repo.add_doc({"name": doc_name, "cat": "团务", "who": rows[0][1],
                          "sid": rows[0][0]})
        docs = repo.list_docs()
        assert len(docs) == (1 if doc_name else 0), (key, len(docs))
        if doc_name:
            assert docs[0]["name"] == doc_name and docs[0]["sid"] == rows[0][0]
        for other_key, other_rows, other_doc in CLASSES:
            if other_key == key:
                continue
            for sid, who in other_rows:
                assert not any(r["sid"] == sid and r["who"] == who for r in repo.list_roster())
            assert not any(d["name"] == other_doc for d in docs if other_doc)
        print("DESKTOP CLASS OK  %s  roster=%d docs=%d" % (key, len(rows), len(docs)))

    print("DESKTOP THREE CLASS OK  template=%d bytes" % result["size"])


if __name__ == "__main__":
    main()
