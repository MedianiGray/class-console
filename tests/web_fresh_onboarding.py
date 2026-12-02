# -*- coding: utf-8 -*-
"""新班开箱回归：首次打开 → 清示例 → 下载名单模板 → 导入名单。

运行：python3 tests/web_fresh_onboarding.py
需要 playwright 与 chromium；通过打印 WEB FRESH OK。
"""
import json
import threading
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"


def serve():
    handler = partial(SimpleHTTPRequestHandler, directory=str(WEB))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, "http://127.0.0.1:%d" % httpd.server_port


def main():
    httpd, base = serve()
    errors = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                executable_path="/usr/local/bin/chromium",
                args=["--no-sandbox", "--disable-dev-shm-usage"])
            ctx = browser.new_context(viewport={"width": 390, "height": 844},
                                      accept_downloads=True)
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(base + "/index.html?v=0307fresh", wait_until="load")
            page.wait_for_timeout(500)

            # 首次打开：默认学委岗位能看到“开自己的班”
            assert page.evaluate("state.role") == "handler"
            assert page.evaluate("store.demo") is True
            assert page.evaluate("store.docs.length") > 0
            assert "开自己的班" in page.inner_text("body")
            page.locator('button:has-text("开自己的班")').first.click()
            page.wait_for_timeout(150)
            assert page.inner_text("#modalTitle") == "清空示例数据"
            page.get_by_role("button", name="确定", exact=True).click()
            page.wait_for_timeout(300)
            assert page.evaluate("store.docs.length") == 0
            assert page.evaluate("store.roster.length") == 0
            assert page.evaluate("store.demo") is False
            assert "开自己的班" not in page.inner_text("body")

            # 名单页：下载模板 + 带表头 CSV 导入
            page.evaluate("switchView('roster')")
            page.wait_for_timeout(250)
            page.click("#rbImport")
            page.wait_for_timeout(100)
            with page.expect_download(timeout=20000) as dl:
                page.click("#roTplCsv")
            csv_path = Path("/tmp/cc-roster-template.csv")
            dl.value.save_as(str(csv_path))
            raw = csv_path.read_text(encoding="utf-8-sig")
            assert raw.strip() == "学号,姓名", repr(raw)
            page.fill("#roImportText", "\n".join(["学号,姓名", "250241,张三", "250242,李四", "abc,王五"]))
            page.get_by_role("button", name="导入", exact=True).click()
            page.wait_for_timeout(300)
            assert page.evaluate("store.roster.length") == 2
            assert page.evaluate("store.roster.every(r => /^\\d+$/.test(r.sid))")
            assert page.evaluate("store.roster.map(r => r.who).join(',')") == "张三,李四"
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
            assert not errors, errors
            page.screenshot(path="/tmp/web-fresh-390.png", full_page=True)
            print("WEB FRESH OK  roster=%d" % page.evaluate("store.roster.length"))
            ctx.close()
            browser.close()
    finally:
        httpd.shutdown()


if __name__ == "__main__":
    main()
