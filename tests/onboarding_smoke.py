# -*- coding: utf-8 -*-
"""换班模板与名单 CSV 导入回归。

运行：python3 tests/onboarding_smoke.py
通过打印 ONBOARDING OK。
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
import audit  # noqa: E402


def main():
    # 新库默认带示例数据；空白模板必须把这批示例全部清掉。
    repo = LocalRepository(Path(tempfile.mkdtemp()) / "src.db")
    assert repo.list_roster(), "示例名单没写进去，测试前提不成立"
    repo.add_template_field("meeting", "指导老师", "text")

    blank = onboarding.blank_backup(repo)
    assert blank["roster"] == [] and blank["tasks"] == []
    assert blank["docs"] == [] and blank["logs"] == []
    assert blank["templates"], "模板附加字段应保留"
    assert blank["counts"]["templates"] == len(blank["templates"])
    for key, value in blank["counts"].items():
        if key != "templates":
            assert value == 0, "空白模板计数归零失败：%s=%s" % (key, value)

    out = Path(tempfile.mkdtemp()) / "换班模板.zip"
    result = onboarding.write_template(repo, out)
    assert out.exists() and result["size"] > 0
    with zipfile.ZipFile(out) as z:
        names = z.namelist()
        assert onboarding.BLANK_NAME in names
        assert onboarding.ROSTER_NAME in names
        assert onboarding.README_NAME in names
        assert onboarding.MANIFEST_NAME in names
        raw = b"".join(z.read(n) for n in names)
        assert "覃祖悦" not in raw.decode("utf-8", "ignore")
        assert "250201" not in raw.decode("utf-8", "ignore")
        packed = json.loads(z.read(onboarding.BLANK_NAME).decode("utf-8"))
        assert packed["counts"]["roster"] == 0
        assert packed["counts"]["templates"] == 1
    assert onboarding.read_template(out)["counts"]["roster"] == 0
    assert audit.backup_preview(packed, repo)["ok"], "空白模板过不了恢复预览"

    # 空白台账可以直接走现有“从文件恢复”
    dst = LocalRepository(Path(tempfile.mkdtemp()) / "dst.db")
    dst.restore(packed["docs"], packed["logs"], packed.get("roster"),
                packed.get("tasks"), packed.get("attachments"),
                packed.get("templates"))
    assert dst.list_roster() == [] and dst.list_tasks() == []
    assert len(dst.template_custom("meeting")) == 1, "模板字段没恢复"

    # 名单 CSV：表头顺序不限，BOM/多余空格/重复/坏学号都要能处理
    csv_path = Path(tempfile.mkdtemp()) / "名单.csv"
    csv_path.write_text("姓名, 学号\n张三, 250301\n李四,250302\n张三,250301\n王五,abc\n",
                        encoding="utf-8-sig")
    parsed = onboarding.read_roster_csv(csv_path)
    assert len(parsed["rows"]) == 2
    assert any("不是纯数字" in x for x in parsed["issues"])
    assert any("重复" in x for x in parsed["issues"])
    imported = onboarding.import_roster_csv(dst, csv_path)
    assert imported["added"] == 2, imported
    assert imported["skipped"] == 2, imported
    assert [r["sid"] for r in dst.list_roster()] == ["250301", "250302"]

    again = onboarding.import_roster_csv(dst, csv_path)
    assert again["added"] == 0 and again["skipped"] == 4

    bad = Path(tempfile.mkdtemp()) / "bad.csv"
    bad.write_text("姓名,班级\n张三,2502\n", encoding="utf-8")
    try:
        onboarding.read_roster_csv(bad)
    except ValueError as e:
        assert "找不到" in str(e)
    else:
        raise AssertionError("缺表头的 CSV 应报错")

    print("ONBOARDING OK  blank=%d bytes  roster=%d  templates=%d"
          % (result["size"], len(dst.list_roster()), len(dst.template_custom("meeting"))))


if __name__ == "__main__":
    main()
