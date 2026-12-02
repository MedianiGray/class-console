# -*- coding: utf-8 -*-
"""网页换班模板回归：下载空白 JSON、导入后清零、模板字段保留。

运行：python3 tests/web_blank_smoke.py
需要 playwright 与 chromium；通过打印 WEB BLANK OK。
"""
import json
import threading
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from functools import partial

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"


def serve():
    handler = partial(SimpleHTTPRequestHandler, directory=str(WEB))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, "http://127.0.0.1:%d" % httpd.server_port


def make_store():
    return {
        "docs": [{"code": "事务-001", "name": "团员评议表", "cat": "评议",
                   "who": "覃祖悦", "sid": "2502001", "time": "2026-11-30 10:20",
                   "status": "已归档"}],
        "tasks": [{"title": "收社会实践证明", "cat": "材料", "scope": "全员",
                    "deadline": "2026-12-05", "note": "", "done": False}],
        "roster": [{"sid": "2502001", "who": "覃祖悦"}],
        "logs": [{"time": "2026-11-30 10:21", "who": "覃祖悦", "role": "经办人",
                   "act": "归档", "obj": "团员评议表", "src": "本机"}],
        "templates": {"meeting": [{"key": "cf_demo", "label": "指导老师",
                                    "type": "text", "required": False, "options": []}]},
        "demo": False,
    }


def main():
    store = make_store()
    httpd, base = serve()
    errors = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                executable_path="/usr/local/bin/chromium",
                args=["--no-sandbox", "--disable-dev-shm-usage"])
            ctx = browser.new_context(viewport={"width": 1280, "height": 900},
                                      accept_downloads=True)
            ctx.add_init_script("localStorage.setItem('classconsole_web_v1', %s);" %
                                json.dumps(json.dumps(store, ensure_ascii=False)))
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(base + "/index.html?v=0307", wait_until="load")
            page.wait_for_timeout(500)
            page.evaluate("state.role='manager'; refreshAll(); switchView('logs')")
            page.wait_for_timeout(300)
            assert page.is_visible("#btnBlank"), "备份面板缺换班模板入口"

            with page.expect_download(timeout=20000) as dl:
                page.click("#btnBlank")
            path = Path("/tmp/cc-web-blank.json")
            dl.value.save_as(str(path))
            data = json.loads(path.read_text(encoding="utf-8"))
            assert data["docs"] == [] and data["logs"] == []
            assert data["roster"] == [] and data["tasks"] == []
            assert data["counts"] == {"docs": 0, "logs": 0, "roster": 0, "tasks": 0}
            assert data["templates"]["meeting"][0]["label"] == "指导老师"
            raw = path.read_text(encoding="utf-8")
            assert "覃祖悦" not in raw and "2502001" not in raw

            # 把刚下载的模板直接走「导入备份」，预览后覆盖
            page.set_input_files("#importFile", str(path))
            page.wait_for_timeout(300)
            assert page.is_visible("text=导入预览"), "没弹导入预览"
            page.get_by_role("button", name="覆盖并导入").click()
            page.wait_for_timeout(500)
            assert page.evaluate("store.docs.length") == 0
            assert page.evaluate("store.logs.length") == 0
            assert page.evaluate("store.roster.length") == 0
            assert page.evaluate("store.tasks.length") == 0
            assert page.evaluate("store.templates.meeting.length") == 1
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")

            # 空白班直接导入带表头的名单 CSV：表头不能当人，坏学号跳过
            page.evaluate("switchView('roster')")
            page.wait_for_timeout(300)
            assert page.is_visible("#rbImport"), "名单页缺导入名单"
            page.click("#rbImport")
            page.wait_for_timeout(100)
            page.fill("#roImportText", "学号,姓名\n250241,张三\n250242,李四\nabc,王五\n")
            page.get_by_role("button", name="导入", exact=True).click()
            page.wait_for_timeout(300)
            assert page.evaluate("store.roster.length") == 2, page.evaluate("store.roster")
            assert page.evaluate("store.roster.every(r => /^\\d+$/.test(r.sid))")
            assert "学号" not in page.evaluate("store.roster.map(r => r.who).join(',')")
            assert not errors, errors
            print("WEB BLANK OK  size=%d" % len(raw))
    finally:
        httpd.shutdown()


if __name__ == "__main__":
    main()
