# -*- coding: utf-8 -*-
"""进度链接网页回归：能力中心入口、链接解码、链接大屏、窄屏口径。

运行：python3 tests/web_share_link_smoke.py
需要 playwright 与 chromium；通过打印 WEB SHARE LINK OK。
"""
import datetime
import json
import threading
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from functools import partial

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
OUT = Path("/home/user/Doubao/chats/38452794891175170/交付")
TODAY = datetime.date.today()

CASES = [
    (390, "进度链接-390.png"),
    (1280, "进度链接-1280.png"),
]


def serve():
    handler = partial(SimpleHTTPRequestHandler, directory=str(WEB))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, "http://127.0.0.1:%d" % httpd.server_port


def d(n):
    return (TODAY + datetime.timedelta(days=n)).isoformat()


def monday():
    return (TODAY - datetime.timedelta(days=TODAY.weekday())).isoformat()


def make_store():
    return {
        "docs": [
            {"code": "事务-001", "name": "团员评议表", "cat": "评议", "who": "覃祖悦",
             "sid": "2502001", "time": d(-10) + " 10:20", "status": "已归档"},
            {"code": "事务-002", "name": "助学金认定材料", "cat": "资助", "who": "林同学",
             "sid": "2502002", "time": d(-5) + " 09:10", "status": "已驳回"},
            {"code": "事务-003", "name": "11月主题班会记录", "cat": "班会", "who": "周同学",
             "sid": "2502003", "time": d(-20) + " 15:40", "status": "已归档"},
            {"code": "事务-004", "name": "社会实践证明", "cat": "实践", "who": "黄同学",
             "sid": "2502004", "time": monday() + " 19:05", "status": "待审核"},
            {"code": "事务-005", "name": "青年大学习截图", "cat": "团务", "who": "韦同学",
             "sid": "2502005", "time": d(0) + " 09:00", "status": "待审核"},
            {"code": "事务-006", "name": "志愿服务时长表", "cat": "实践", "who": "覃祖悦",
             "sid": "2502001", "time": d(0) + " 11:00", "status": "已归档"},
        ],
        "tasks": [
            {"title": "收社会实践证明", "cat": "材料", "scope": "全员", "deadline": d(-3),
             "note": "纸质交学委", "done": False},
            {"title": "确认团员评议名单", "cat": "名单", "scope": "团支委", "deadline": d(0),
             "note": "", "done": False},
            {"title": "汇总助学金认定", "cat": "资助", "scope": "班委", "deadline": d(4),
             "note": "", "done": False},
            {"title": "收青年大学习截图", "cat": "团务", "scope": "团员", "deadline": d(9),
             "note": "", "done": False},
            {"title": "志愿服务时长核对", "cat": "实践", "scope": "全员", "deadline": d(14),
             "note": "", "done": False},
            {"title": "已完成的旧任务", "cat": "事务", "scope": "全员", "deadline": d(-8),
             "note": "", "done": True},
        ],
        "roster": [],
        "logs": [],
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
                args=["--no-sandbox", "--disable-dev-shm-usage"],
            )
            ctx = browser.new_context(viewport={"width": 1280, "height": 900})
            ctx.add_init_script("localStorage.setItem('classconsole_web_v1', %s);" %
                                json.dumps(json.dumps(store, ensure_ascii=False)))
            ctx.add_init_script("window.__clip=''; try{navigator.clipboard.writeText=function(t){window.__clip=t;return Promise.resolve();};}catch(e){}")
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text)
                    if m.type == "error" and "favicon.ico" not in (m.location or {}).get("url", "")
                    else None)
            page.goto(base + "/index.html?v=0302", wait_until="load")
            page.wait_for_timeout(600)

            url = page.evaluate("progressShareUrl()")
            assert url.startswith(base + "/share.html#d="), url[:80]
            assert len(url) < 16000, len(url)

            # 分享页 390：四卡与结论必须和台账一致
            page.set_viewport_size({"width": 390, "height": 900})
            page.goto(url, wait_until="load")
            page.wait_for_timeout(400)
            nums = page.eval_on_selector_all(".stat .n", "els => els.map(e => e.textContent.trim())")
            assert nums == ["6", "2", "3", "5"], nums
            summary = page.inner_text("#summary")
            assert "导出当周：交 3 份" in summary and "1 件逾期 3 天" in summary, summary
            assert "2502001" not in page.content()
            assert "覃祖悦" not in page.inner_text("body")
            assert page.is_visible("#focusBox"), "首屏缺最近截止"
            focus_text = page.inner_text("#focusBox")
            assert "逾期" in focus_text and "收社会实践证明" in focus_text, focus_text
            assert "覃祖悦" not in focus_text
            assert page.evaluate("document.querySelector('.focus').getBoundingClientRect().top < document.querySelector('.toolbar').getBoundingClientRect().top"), "最近截止应在操作按钮之前"
            # 首屏只留结论、最近两件、数字与操作；完整表格折叠在下方
            assert page.evaluate("document.querySelector('#tasksFold').getBoundingClientRect().top < 600"), "首屏仍被长表格占用"
            assert not page.is_visible("#tasksBox"), "完整任务表应默认折叠"
            page.click("#tasksFold > summary")
            page.wait_for_timeout(150)
            assert page.is_visible("#tasksBox"), "展开后应看到完整任务表"
            page.click("#btnMore")
            page.wait_for_timeout(100)
            page.click("#btnMsg")
            page.wait_for_timeout(150)
            msg = page.evaluate("window.__clip")
            assert msg.startswith("【本周进度】本周交了 3 份，还有 5 件没交。"), msg
            assert "名单与附件不在群里发，点开看进度：http" in msg
            assert "覃祖悦" not in msg and "2502001" not in msg
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
            OUT.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(OUT / CASES[0][1]), full_page=True)

            # 分享页的「投屏大屏」在链接模式下不能消失，且把同一份链接带过去
            assert page.eval_on_selector("#btnBig", "e => getComputedStyle(e).display") != "none"
            with page.expect_popup() as pop:
                page.click("#btnBig")
            big = pop.value
            big.wait_for_load_state("load")
            assert "#d=" in big.url, big.url
            assert big.eval_on_selector_all("#nTotal,#nPending,#nArchived,#nOpen",
                                            "els => els.map(e => e.textContent.trim())") == ["6","2","3","5"]
            assert big.eval_on_selector("#pick", "e => getComputedStyle(e).display") == "none"
            assert "链接快照" in big.inner_text("footer")
            assert "导出当周交了 3 份" in big.inner_text("#sumLine"), big.inner_text("#sumLine")
            assert "导出当周新增提交 3 份" in big.inner_text("#wDocsLab")
            big.set_viewport_size({"width": 1920, "height": 1080})
            big.screenshot(path=str(OUT / "进度链接-大屏1920.png"))
            big.set_viewport_size({"width": 1024, "height": 768})
            big.screenshot(path=str(OUT / "进度链接-大屏1024.png"))
            assert big.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), "大屏横溢"

            # 能力中心按钮存在且可点
            page.set_viewport_size({"width": 1280, "height": 900})
            page.goto(base + "/index.html?v=0302", wait_until="load")
            page.wait_for_timeout(500)
            page.evaluate("switchView('hub')")
            page.wait_for_timeout(300)
            assert page.is_visible("#hubShareLink"), "能力中心缺进度链接按钮"
            assert page.is_visible("#hubShareMsg"), "能力中心缺催交话术按钮"
            assert page.is_visible("#hubShareCard"), "能力中心缺进度卡片按钮"
            with page.expect_download(timeout=20000) as hub_dl:
                page.click("#hubShareCard")
            hub_card = Path("/tmp/cc-web-hub-card.png")
            hub_dl.value.save_as(str(hub_card))
            from PIL import Image as PILImage
            assert PILImage.open(hub_card).size == (1080, 1440), "能力中心卡片尺寸不对"
            page.click("#hubShareMsg")
            page.wait_for_timeout(150)
            hub_msg = page.evaluate("window.__clip")
            assert hub_msg.startswith("【本周进度】本周交了 3 份"), hub_msg
            assert "#d=" in hub_msg and "覃祖悦" not in hub_msg
            page.screenshot(path=str(OUT / "分享链接入口.png"), full_page=False)
            page.set_viewport_size({"width": 390, "height": 900})
            page.evaluate("switchView('hub')")
            page.wait_for_timeout(200)
            assert page.is_visible("#hubShareCard"), "390 宽看不到卡片按钮"
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), "能力中心 390 横溢"
            page.set_viewport_size({"width": 1280, "height": 900})

            # 桌面端旧格式（带空格 JSON）也必须解出来
            desktop = '{"app": "class-console", "exportedAt": "2026-12-01T10:00:00", ' \
                      '"docs": [{"name": "测试材料", "cat": "团务", "time": "2026-12-01 09:00", "status": "待审核"}], ' \
                      '"tasks": [{"title": "测试任务", "scope": "全员", "deadline": "2026-12-02", "note": "", "done": false}]}'
            import base64
            frag = base64.urlsafe_b64encode(desktop.encode()).decode().rstrip("=")
            page.goto(base + "/share.html#d=" + frag, wait_until="load")
            page.wait_for_timeout(300)
            assert page.inner_text("#stTotal") == "1", page.inner_text("#stTotal")
            page.click("#docsFold > summary")
            page.wait_for_timeout(150)
            assert "测试材料" in page.inner_text("#docsBox")

            # 旧台账短日期（MM-DD）必须算进本周：链接话术与分享页同一口径
            today_s = TODAY.strftime("%m-%d")
            legacy = {"app": "class-console", "exportedAt": TODAY.isoformat() + "T12:00:00",
                      "docs": [{"name": "旧格式材料A", "cat": "团务", "time": today_s + " 09:00", "status": "待审核"},
                               {"name": "旧格式材料B", "cat": "班会", "time": today_s + " 10:00", "status": "已归档"}],
                      "tasks": [{"title": "旧格式任务", "scope": "全员", "deadline": today_s,
                                 "note": "", "done": False}]}
            msg2 = page.evaluate("d => CCShareLink.message(d, 'u', d.exportedAt)", legacy)
            assert "本周交了 2 份" in msg2, msg2
            assert "（今天） · 旧格式任务" in msg2, msg2
            frag2 = page.evaluate("d => CCShareLink.encode(JSON.stringify(d))", legacy)
            lp = ctx.new_page()
            lp.on("pageerror", lambda e: errors.append(str(e)))
            lp.goto(base + "/share.html#d=" + frag2, wait_until="load")
            lp.wait_for_timeout(300)
            lsum = lp.inner_text("#summary")
            assert "交 2 份" in lsum and "1 件今天到期" in lsum, lsum
            lp.close()

            # 压缩链接（#z=）与进度卡片：二维码要能扫出同一条链接，卡片只出数字
            pfrag = page.evaluate("d => CCShareLink.buildPacked('', d, d.exportedAt).split('#z=')[1]", legacy)
            cp = ctx.new_page()
            cp.on("pageerror", lambda e: errors.append(str(e)))
            cp.goto(base + "/share.html#z=" + pfrag, wait_until="load")
            cp.wait_for_timeout(300)
            csum = cp.inner_text("#summary")
            assert "交 2 份" in csum and "1 件今天到期" in csum, csum
            with cp.expect_download(timeout=15000) as dl:
                cp.click("#btnCard")
            card = dl.value
            card_path = Path("/tmp/cc-web-card.png")
            card.save_as(str(card_path))
            from PIL import Image
            assert Image.open(card_path).size == (1080, 1440)
            try:
                import cv2
                text, _, _ = cv2.QRCodeDetector().detectAndDecode(cv2.imread(str(card_path)))
                assert text and "#z=" in text, "卡片二维码没扫出压缩链接"
            except ImportError:
                pass
            cp.close()

            ctx.close()
            browser.close()
    finally:
        httpd.shutdown()

    assert not errors, errors[:5]
    print("WEB SHARE LINK OK")


if __name__ == "__main__":
    main()
