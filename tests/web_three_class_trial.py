# -*- coding: utf-8 -*-
"""三个模拟班的换班试跑：同一份空白模板，三个班各自跑完整链路。

不依赖真实班级名单。三个班用编号 91/92/93 开头、姓名“甲一/乙一/丙一”等
明显可辨的测试数据；重点验证四件事：
1. 同一份空白模板能被三个互不相干的浏览器上下文分别载入，且都从零开始；
2. 每个班只看到自己的名单、材料、任务，导出的进度卡片也只带本班数据；
3. 卡片二维码解出的只读页，数据条数与本班一致，不出现别班姓名/学号；
4. 390 宽下名单页不横向溢出。

运行：python3 tests/web_three_class_trial.py
通过打印 THREE CLASS OK 与每个班的卡片路径。
"""
import hashlib
import json
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import zxingcpp
from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
OUT = Path("/tmp/cc-three-class")
OUT.mkdir(exist_ok=True)

CLASSES = [
    {
        "key": "甲班",
        "roster": [("910101", "甲一"), ("910102", "甲二"), ("910103", "甲三")],
        "docs": ["甲班·第一次团务材料"],
        "tasks": ["甲班·交团费"],
    },
    {
        "key": "乙班",
        "roster": [("920201", "乙一"), ("920202", "乙二")],
        "docs": [],
        "tasks": [],
    },
    {
        "key": "丙班",
        "roster": [
            ("930301", "丙一"), ("930302", "丙二"),
            ("930303", "丙三"), ("930304", "丙四"),
        ],
        "docs": ["丙班·第一次团务材料", "丙班·活动签到表"],
        "tasks": ["丙班·交团费"],
    },
]


def serve():
    handler = partial(SimpleHTTPRequestHandler, directory=str(WEB))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, "http://127.0.0.1:%d" % httpd.server_port


def csv_text(rows):
    # 故意带 UTF-8 BOM 与表头，模拟 Excel 另存的“CSV UTF-8”
    return "\ufeff" + "\n".join(["学号,姓名"] + ["%s,%s" % r for r in rows]) + "\n"


def open_fresh(browser, base, tag):
    ctx = browser.new_context(viewport={"width": 390, "height": 844},
                             accept_downloads=True)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(base + "/index.html?v=three-" + tag, wait_until="load")
    page.wait_for_timeout(450)
    return ctx, page, errors


def import_blank(page, blank_path):
    page.evaluate("switchView('logs')")
    page.wait_for_timeout(150)
    page.click("#btnImport")
    page.set_input_files("#importFile", str(blank_path))
    page.wait_for_timeout(200)
    assert page.inner_text("#modalTitle") == "导入预览"
    page.get_by_role("button", name="覆盖并导入", exact=True).click()
    page.wait_for_timeout(350)
    assert page.evaluate("store.demo") is False
    assert page.evaluate("store.docs.length") == 0
    assert page.evaluate("store.roster.length") == 0


def import_roster(page, rows):
    page.evaluate("switchView('roster')")
    page.wait_for_timeout(200)
    page.click("#rbImport")
    page.wait_for_timeout(100)
    page.fill("#roImportText", csv_text(rows))
    page.get_by_role("button", name="导入", exact=True).click()
    page.wait_for_timeout(300)
    assert page.evaluate("store.roster.length") == len(rows)
    got = page.evaluate("store.roster.map(r => r.sid + ':' + r.who)")
    assert got == ["%s:%s" % r for r in rows], got


def add_doc(page, title, row):
    page.evaluate("switchView('submit')")
    page.wait_for_timeout(200)
    page.select_option("#sCat", index=1)
    page.fill("#sName", title)
    page.fill("#sWho", row[1])
    page.fill("#sSid", row[0])
    page.click("#btnSubmit")
    page.wait_for_timeout(250)
    assert title in page.evaluate("store.docs.map(d => d.name)"), page.evaluate("store.docs")


def add_task(page, title):
    page.evaluate("switchView('tasks')")
    page.wait_for_timeout(200)
    page.click("#taskAdd")
    page.fill("#tkTitle", title)
    page.fill("#tkDeadline", "2026-12-20")
    page.get_by_role("button", name="保存", exact=True).click()
    page.wait_for_timeout(250)
    assert title in page.evaluate("store.tasks.map(t => t.title)"), page.evaluate("store.tasks")


def save_card(page, key):
    page.evaluate("switchView('hub')")
    page.wait_for_timeout(250)
    with page.expect_download(timeout=30000) as dl:
        page.click("#hubShareCard")
    path = OUT / ("card-%s.png" % key)
    dl.value.save_as(str(path))
    assert path.stat().st_size > 30000, path.stat().st_size
    qr = zxingcpp.read_barcodes(Image.open(path))
    assert qr, "卡片里没解出二维码"
    return path, qr[0].text


def main():
    httpd, base = serve()
    blank_path = OUT / "blank-class.json"
    cards = {}
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                executable_path="/usr/local/bin/chromium",
                args=["--no-sandbox", "--disable-dev-shm-usage"])

            # 1) 只做一次空白模板，三个班共用这一份
            ctx, page, errors = open_fresh(browser, base, "blank")
            page.evaluate("switchView('logs')")
            page.wait_for_timeout(150)
            with page.expect_download(timeout=20000) as dl:
                page.click("#btnBlank")
            dl.value.save_as(str(blank_path))
            blank = json.loads(blank_path.read_text(encoding="utf-8"))
            assert blank["counts"] == {"docs": 0, "logs": 0, "roster": 0, "tasks": 0}
            raw = blank_path.read_text(encoding="utf-8")
            for c in CLASSES:
                for sid, who in c["roster"]:
                    assert sid not in raw and who not in raw
            assert not errors, errors
            ctx.close()
            blank_sha = hashlib.sha256(blank_path.read_bytes()).hexdigest()
            print("BLANK OK  %s  %d bytes" % (blank_sha[:16], blank_path.stat().st_size))

            # 2) 三个班各自独立跑：空白模板 -> 名单 -> 材料 -> 任务 -> 卡片
            for c in CLASSES:
                ctx, page, errors = open_fresh(browser, base, c["key"])
                import_blank(page, blank_path)
                import_roster(page, c["roster"])

                for i, title in enumerate(c["docs"]):
                    add_doc(page, title, c["roster"][i % len(c["roster"])])
                for title in c["tasks"]:
                    add_task(page, title)

                assert page.evaluate("store.docs.length") == len(c["docs"])
                assert page.evaluate("store.tasks.length") == len(c["tasks"])
                own = json.dumps(page.evaluate(
                    "({docs: store.docs, tasks: store.tasks, roster: store.roster})"),
                    ensure_ascii=False)
                for other in CLASSES:
                    if other["key"] == c["key"]:
                        continue
                    for sid, who in other["roster"]:
                        assert sid not in own and who not in own, (c["key"], sid)
                    for title in other["docs"] + other["tasks"]:
                        assert title not in own, (c["key"], title)
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
                assert not errors, errors

                card, url = save_card(page, c["key"])
                assert url.startswith(base + "/share.html#z="), url[:80]
                assert len(url) < 2800
                cards[c["key"]] = (card, url)
                page.screenshot(path=str(OUT / ("roster-%s.png" % c["key"])), full_page=True)
                print("CLASS OK  %s  roster=%d docs=%d tasks=%d qr=%d"
                      % (c["key"], len(c["roster"]), len(c["docs"]), len(c["tasks"]), len(url)))
                ctx.close()

            # 3) 每张卡片解出的只读页只含本班材料与任务
            for c in CLASSES:
                card, url = cards[c["key"]]
                ctx = browser.new_context(viewport={"width": 390, "height": 844})
                sp = ctx.new_page()
                sp.goto(url, wait_until="load")
                sp.wait_for_timeout(450)
                data = sp.evaluate("current")
                assert data and data["docs"] is not None
                assert len(data["docs"]) == len(c["docs"]), (c["key"], len(data["docs"]))
                assert len(data["tasks"]) == len(c["tasks"])
                dumped = json.dumps(data, ensure_ascii=False)
                for other in CLASSES:
                    if other["key"] == c["key"]:
                        continue
                    for sid, who in other["roster"]:
                        assert sid not in dumped and who not in dumped, (c["key"], sid)
                    for title in other["docs"] + other["tasks"]:
                        assert title not in dumped, (c["key"], title)
                assigned = set(d["name"] for d in data["docs"])
                assert assigned == set(c["docs"]), assigned
                sp.screenshot(path=str(OUT / ("share-%s.png" % c["key"])), full_page=True)
                ctx.close()
                print("SHARE OK  %s  docs=%d tasks=%d"
                      % (c["key"], len(data["docs"]), len(data["tasks"])))

            browser.close()
        print("THREE CLASS OK  blank=%s  cards=%s"
              % (blank_sha[:16], ", ".join(str(cards[k][0]) for k in cards)))
    finally:
        httpd.shutdown()


if __name__ == "__main__":
    main()
