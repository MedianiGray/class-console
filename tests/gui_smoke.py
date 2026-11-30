# -*- coding: utf-8 -*-
"""GUI 冒烟回归（需要图形界面环境；临时库，不读写本机真实数据）。

运行：
    py -3.14 tests/gui_smoke.py
覆盖：视图切换、角色切换、提交入库、留痕角色跟随、校验拦截、归档驳回、禁用联动、脏记录渲染、申请人学号过滤、文件室目录/预览/缺失反查、日志备份附件恢复。
"""
import sys
import json
import os
import tempfile
import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
# 设置文件走临时目录，避免测试改写本机真实偏好
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="cc-gui-appdata-")
import tkinter as tk  # noqa: E402
from tkinter import ttk  # noqa: E402
import ui_logs  # noqa: E402
import media  # noqa: E402
import docs_tools as dt  # noqa: E402
import competition as cp  # noqa: E402
import products as pp  # noqa: E402
import datalab as dl  # noqa: E402
import events as ev  # noqa: E402
import automation as au  # noqa: E402
from ui_empty import EmptyState  # noqa: E402
from database import LocalRepository  # noqa: E402
from ui_main import MainWindow  # noqa: E402


def main():
    db = Path(tempfile.mkdtemp()) / "smoke.db"
    repo = LocalRepository(db)
    repo.restore(
        [{"who": "脏记录缺名称"},
         {"name": "正常材料", "cat": "学分材料", "who": "张三", "sid": "250201"}],
        [{"act": "提交", "obj": "正常材料"}])

    root = tk.Tk()
    root.geometry("1220x820+30+30")
    app = MainWindow(root, repo)
    app.confirm = lambda title, msg: True
    root.update()

    def workbench_entry(key):
        """专项工作台只剩一行入口；检查入口前先浮出选择面板。"""
        app._open_workbench_pop()
        root.update()
        ok = key in getattr(app, "workbench_cards", {})
        app._close_workbench_pop()
        root.update()
        return ok

    # 首次引导：卡片可收起、可重显、完成前两步自动收起
    dash = app.views["dashboard"]
    assert app.first_run_visible(), "首次引导应默认可见"
    assert dash.first_card.winfo_ismapped(), "首次引导卡未显示"
    assert dash.fr_count.cget("text") == "0 / 3", dash.fr_count.cget("text")
    assert dash.fr_rows[0][1].cget("text") == "录入或收集第一份材料"
    dash.fr_dismiss.invoke(); root.update()
    assert not app.first_run_visible() and not dash.first_card.winfo_ismapped()
    app.reset_first_run(); root.update()
    assert app.first_run_visible() and dash.first_card.winfo_ismapped()
    app.mark_first_run(1); app.mark_first_run(2); root.update()
    assert not app.first_run_visible(), "完成前两步后首导应收起"
    app.reset_first_run(); root.update()
    print("首次引导卡 OK")

    for k in ("dashboard", "projects", "competition", "product", "media", "doctools", "docs", "files", "roster", "tasks", "submit", "logs", "auto"):
        app.switch(k)
        root.update()
        assert app.views[k].winfo_manager() == "pack", (k, app.views[k].winfo_manager())
    print("视图切换 OK")

    # 专项工作台只占一行；点开是浮层选择器，侧栏不被撑高
    app.switch("dashboard"); root.update()
    assert "project" in app._closed_groups, "专项工作台应默认收起"
    assert "auto" not in app.nav_items, "收起时不应平铺工作台子项"
    assert app.group_heads["project"][1].cget("text").startswith("专项工作台")
    nav_height = app.nav_box.winfo_reqheight()
    app._group_toggle("project"); root.update()
    assert app.workbench_pop is not None, "点入口应浮出选择面板"
    assert app.workbench_pop.winfo_ismapped(), "浮层未显示"
    assert len(app.workbench_cards) == 8, "浮层应有八个工作台"
    assert "auto" in app.workbench_cards
    assert app.nav_box.winfo_reqheight() == nav_height, "浮层不应把侧栏撑高"
    assert "auto" not in app.nav_items, "子项不应回到侧栏"
    app._pop_choose("auto"); root.update()
    assert app.current == "auto", app.current
    assert app.workbench_pop is None, "选完应收起浮层"
    assert "自动化" in app.group_heads["project"][1].cget("text")
    app.switch("dashboard"); root.update()
    assert "自动化" not in app.group_heads["project"][1].cget("text")
    app._group_toggle("project"); root.update()
    assert app.workbench_pop is not None
    app._pop_click_away(type("E", (), {"widget": app.views["dashboard"]})())
    root.update()
    assert app.workbench_pop is None, "点空白处应关闭浮层"
    app.switch("auto"); root.update()
    assert "自动化" in app.group_heads["project"][1].cget("text"), \
        "直接切到组内页面时，入口也要显示当前子页"
    print("专项工作台浮层 OK")

    # 项目底座：建项目、套模板、选交付物改状态、进度刷新
    app.switch("projects"); root.update()
    pv = app.views["projects"]
    pid = repo.add_project({"name": "冒烟项目", "kind": "class", "stage": "采集",
                            "owner": "覃祖悦", "due_date": "2099-01-01"})
    repo.apply_project_template(pid)
    pv.refresh(); root.update()
    assert pv.tree.get_children(), "项目未进入列表"
    assert pv.detail_title.cget("text") == "冒烟项目", pv.detail_title.cget("text")
    assert pv.dtree.get_children(), "交付物模板未显示"
    pv.dtree.selection_set(pv.dtree.get_children()[0])
    pv._update_buttons(); root.update()
    pv.mark_deliverable("已通过"); root.update()
    assert repo.project_stats(pid)["done"] == 1
    assert "25%" in pv.detail_stats.cget("text"), pv.detail_stats.cget("text")
    repo.remove_project(pid); pv.refresh(); root.update()
    assert not pv.tree.get_children()
    print("项目视图 OK")

    # 媒体工作台：不弹窗，只核对控件、预设与项目下拉
    app.switch("media"); root.update()
    mv = app.views["media"]
    assert mv.preset_var.get() == media.preset_items()[0][1], mv.preset_var.get()
    assert mv.btn_start.cget("text") == "开始转码"
    assert not mv.tree.get_children(), "空态不该有行"
    mv._set_paths([]); root.update()
    assert "ffmpeg" in mv.summary.cget("text") or not media.available()
    mid = repo.add_project({"name": "媒体冒烟项目", "kind": "media",
                            "stage": "生产", "owner": "覃祖悦"})
    mv.refresh(); root.update()
    assert any("媒体冒烟项目" in str(x) for x in mv.project_cb.cget("values")), \
        mv.project_cb.cget("values")
    assert "ffmpeg" in mv.summary.cget("text") or not media.available()
    repo.remove_project(mid); mv.refresh(); root.update()
    print("媒体视图 OK")

    # 文档工作台：工具切换、参数区、项目下拉，不真的跑文件
    app.switch("doctools"); root.update()
    dv = app.views["doctools"]
    assert dv.tool_var.get() == dt.tool_items()[0][1], dv.tool_var.get()
    assert dv.btn_start.cget("text") == "开始"
    assert not dv.tree.get_children(), "文档空态不该有行"
    assert dt.available("pdf_split")[0], "PDF 工具应可用"
    dv.tool_var.set(dt.tool_items()[5][1]); dv._on_tool_change(); root.update()
    assert "format" in dv.param_vars and "max_edge" in dv.param_vars
    assert dv.param_hint.cget("text"), "参数说明为空"
    did = repo.add_project({"name": "文档冒烟项目", "kind": "class",
                            "stage": "生产", "owner": "覃祖悦"})
    dv.refresh(); root.update()
    assert any("文档冒烟项目" in str(x) for x in dv.project_cb.cget("values")), \
        dv.project_cb.cget("values")
    repo.remove_project(did); dv.refresh(); root.update()
    print("文档视图 OK")

    # 赛事工作台：五个页签、默认赛程与矩阵、报名落表、项目切换
    app.switch("competition"); root.update()
    cv = app.views["competition"]
    assert len(cv.nb.tabs()) == 5, cv.nb.tabs()
    assert cv.ext_var.get() == ".pdf,.zip", cv.ext_var.get()
    cid = repo.add_project({"name": "赛事冒烟项目", "kind": "competition",
                            "stage": "计划", "owner": "覃祖悦",
                            "start_date": "2099-01-01", "due_date": "2099-02-01"})
    repo.apply_project_template(cid)
    cp.seed_project(repo, cid)
    cv.refresh(cid); root.update()
    assert any("赛事冒烟项目" in str(x) for x in cv.project_cb.cget("values")), \
        cv.project_cb.cget("values")
    assert len(cv.cal_tree.get_children()) == 3, "默认赛程未显示"
    assert len(cv.rubric_tree.get_children()) == 5, "默认矩阵未显示"
    repo.add_competition_entry(cid, {"name": "张三", "sid": "250201", "role": "队长",
                                    "confirmed": True})
    cv._load_project(cid); root.update()
    assert len(cv.entry_tree.get_children()) == 1
    assert "报名 1 人" in cv.entry_summary.cget("text"), cv.entry_summary.cget("text")
    assert "赛程 3 项" in cv.summary.cget("text"), cv.summary.cget("text")
    assert cv.btn_new.cget("text") == "新建赛事项目"
    repo.remove_project(cid); cv.refresh(); root.update()
    assert not cv.cal_tree.get_children() and not cv.entry_tree.get_children()
    print("赛事视图 OK")

    # 产品工作台：六个页签、PRD/架构/评审默认小节、BOM 与上线检查联动
    app.switch("product"); root.update()
    pv = app.views["product"]
    assert len(pv.nb.tabs()) == 6, pv.nb.tabs()
    assert workbench_entry("product"), "经办人应能看到产品工作台入口"
    pid2 = repo.add_project({"name": "产品冒烟项目", "kind": "product",
                             "stage": "定义", "owner": "覃祖悦",
                             "start_date": "2099-01-01", "due_date": "2099-02-01"})
    repo.apply_project_template(pid2)
    pp.seed_project(repo, pid2)
    pv.refresh(pid2); root.update()
    assert any("产品冒烟项目" in str(x) for x in pv.project_cb.cget("values")), \
        pv.project_cb.cget("values")
    assert len(pv.prd_tree.get_children()) == 7, "PRD 默认小节未显示"
    assert len(pv.arch_tree.get_children()) == 4, "架构默认小节未显示"
    assert len(pv.review_tree.get_children()) == 4, "评审门未显示"
    assert "需求 0/7" in pv.summary.cget("text"), pv.summary.cget("text")
    assert len(pv.check_tree.get_children()) == 6, "上线检查应有六项"
    repo.add_product_bom(pid2, {"kind": "物料", "name": "传感器",
                                "spec": "RS485", "qty": 2, "unit": "支",
                                "unit_cost": 100, "source": "库存"})
    repo.add_product_test(pid2, {"name": "读数", "method": "标准液",
                                 "expected": "误差 <5%", "result": "通过",
                                 "severity": "高"})
    pv._load_project(pid2); root.update()
    assert "BOM 1 项" in pv.bom_summary.cget("text"), pv.bom_summary.cget("text")
    assert "通过率 100%" in pv.test_summary.cget("text"), pv.test_summary.cget("text")
    repo.remove_project(pid2); pv.refresh(); root.update()
    assert not pv.prd_tree.get_children() and not pv.check_tree.get_children()
    print("产品视图 OK")

    # 数据工作台：双页签、字段画像、口径小节、检查与图表画布
    app.switch("data"); root.update()
    dv = app.views["data"]
    assert len(dv.nb.tabs()) == 2, dv.nb.tabs()
    assert workbench_entry("data"), "经办人应能看到数据工作台入口"
    did = repo.add_project({"name": "数据冒烟项目", "kind": "data",
                            "stage": "采集", "owner": "覃祖悦"})
    repo.apply_project_template(did, "data")
    dl.seed_data(repo, did)
    csv_path = Path(tempfile.mkdtemp()) / "gui.csv"
    csv_path.write_text("姓名,班级,成绩\n甲,2502,80\n乙,2502,90\n甲,2502,80\n丙,2510,85\n",
                        encoding="utf-8-sig")
    loaded = dl.read_table(csv_path)
    prof = dl.profile(loaded["headers"], loaded["rows"])
    repo.set_data_source(did, {"name": "gui.csv", "path": str(csv_path),
                               "encoding": loaded["encoding"],
                               "rows": len(loaded["rows"]), "cols": 3},
                         [{"name": f["name"], "dtype": f["dtype"],
                           "missing": f["missing"], "unique_n": f["unique_n"]}
                          for f in prof["fields"]])
    dv.refresh(did); root.update()
    assert len(dv.field_tree.get_children()) == 3, "字段画像未显示"
    assert len(dv.note_tree.get_children()) == 5, "口径小节未显示"
    assert len(dv.chk_tree.get_children()) == 5, "数据检查应有五项"
    assert dv.cat_var.get() == "班级", dv.cat_var.get()
    assert dv.num_var.get() == "成绩", dv.num_var.get()
    dv.refresh_preview(); root.update()
    assert dv.cat_canvas.find_all(), "分类图未绘制"
    assert dv.num_canvas.find_all(), "数值图未绘制"
    repo.remove_project(did); dv.refresh(); root.update()
    assert not dv.field_tree.get_children() and not dv.note_tree.get_children()
    print("数据视图 OK")

    # 活动工作台：四页签、八小节策划、名单签到、结算与结项检查
    app.switch("event"); root.update()
    evv = app.views["event"]
    assert len(evv.nb.tabs()) == 4, evv.nb.tabs()
    assert workbench_entry("event"), "经办人应能看到活动工作台入口"
    eid = repo.add_project({"name": "活动冒烟项目", "kind": "event",
                            "stage": "定义", "owner": "覃祖悦",
                            "start_date": "2099-01-01"})
    repo.apply_project_template(eid, "event")
    ev.seed_event(repo, eid)
    evv.refresh(eid); root.update()
    assert len(evv.plan_tree.get_children()) == 8, "策划八小节未显示"
    assert len(evv.note_tree.get_children()) == 4, "总结四小节未显示"
    assert len(evv.chk_tree.get_children()) == 6, "活动检查应有六项"
    for p in repo.list_event_plan(eid):
        repo.update_event_plan(p["id"], {"content": "冒烟演练。"})
    repo.add_event_person(eid, {"name": "甲", "status": "已签到"})
    repo.add_event_person(eid, {"name": "乙", "status": "缺席"})
    repo.add_event_expense(eid, {"item": "物料", "budget": 30, "actual": 25})
    evv._load_project(eid); root.update()
    assert len(evv.sign_tree.get_children()) == 2, "签到名单未显示"
    assert "到场率 50.0%" in evv.sign_summary.cget("text"), evv.sign_summary.cget("text")
    assert "预算 30.00" in evv.money_summary.cget("text"), evv.money_summary.cget("text")
    assert "8 / 8 已填" in evv.chk_tree.item(evv.chk_tree.get_children()[0])["values"][2]
    repo.remove_project(eid); evv.refresh(); root.update()
    assert not evv.plan_tree.get_children() and not evv.sign_tree.get_children()
    print("活动视图 OK")

    # 自动化工作台：四页签、规则预演、运行条目与回滚
    app.switch("auto"); root.update()
    av = app.views["auto"]
    assert len(av.nb.tabs()) == 4, av.nb.tabs()
    assert workbench_entry("auto"), "经办人应能看到自动化工作台入口"
    aroot = Path(tempfile.mkdtemp())
    asrc, adst = aroot / "in", aroot / "out"
    asrc.mkdir(); adst.mkdir()
    (asrc / "通知甲.txt").write_text("甲", encoding="utf-8")
    (asrc / "通知乙.txt").write_text("乙", encoding="utf-8")
    (asrc / "截图.png").write_bytes(b"png")
    aid = repo.add_project({"name": "自动化冒烟项目", "kind": "auto",
                            "stage": "定义", "owner": "覃祖悦",
                            "start_date": "2099-01-01"})
    repo.apply_project_template(aid, "auto")
    arid = repo.add_auto_rule(aid, {"name": "收件归档", "source_dir": str(asrc),
                                    "target_dir": str(adst), "extensions": "txt",
                                    "action": "复制", "schedule_kind": "间隔",
                                    "interval_min": 60, "enabled": True})
    av.refresh(aid); root.update()
    assert len(av.rule_tree.get_children()) == 1, "自动化规则未显示"
    assert "1 条规则" in av.summary.cget("text"), av.summary.cget("text")
    iid = av.rule_tree.get_children()[0]
    av.rule_tree.selection_set(iid); av.rule_tree.focus(iid); root.update()
    av.preview_rule(); root.update()
    assert len(av.queue_tree.get_children()) == 2, "预演队列未显示两个 txt"
    assert av.nb.index("current") == 1, "预演后应切到批处理队列"
    r1 = au.run(repo, repo.get_auto_rule(arid), "手动")
    av.refresh_runs(select_id=r1["run_id"]); root.update()
    assert len(av.run_tree.get_children()) >= 1
    assert len(av.item_tree.get_children()) == 2, "运行条目未显示"
    rr = au.rollback(repo, r1["run_id"])
    assert rr["status"] == "已回滚" and not list(adst.iterdir())
    av.refresh_runs(select_id=r1["run_id"]); root.update()
    run_values = av.run_tree.item(av.run_tree.get_children()[0])["values"]
    assert "已回滚" in str(run_values), run_values
    av.preview_next(); root.update()
    assert len(av.next_tree.get_children()) == 8, "未来八次调度未显示"
    assert "每 60 分钟" in av.next_footer.cget("text"), av.next_footer.cget("text")
    repo.remove_project(aid); av.refresh(); root.update()
    assert not av.rule_tree.get_children() and not av.run_tree.get_children()
    print("自动化视图 OK")

    # 名单视图：添加 / 移除
    rv = app.views["roster"]
    repo.add_roster("250210", "孙倩")
    rv.refresh(); root.update()
    assert repo.find_roster_by_sid("250210") is not None
    chk = repo.roster_check()
    assert chk["total"] == 1
    print("名单视图 OK")

    # 任务视图：添加 / 切换完成 / 统计
    tv = app.views["tasks"]
    tid = repo.add_task({"title": "冒烟任务", "deadline": "2099-01-01"})
    tv.refresh(); root.update()
    assert repo.find_task(tid) is not None
    repo.toggle_task(tid)
    assert repo.find_task(tid)["done"] is True
    repo.remove_task(tid)
    print("任务视图 OK")

    sv = app.views["submit"]

    # 申请人视角提交：留痕角色跟随当前视角
    app.role_var.set("applicant"); app._toggle_role(); root.update()
    sv.var_title.set("申请人视角提交"); sv.var_name.set("王五"); sv.var_sid.set("250203")
    sv.var_cat.set("学分材料"); sv.submit(); root.update()
    last = repo.list_logs()[0]
    assert last["role"] == "申请人" and last["who"] == app.operator_name
    print("申请人视角留痕 OK")

    # 审核者视角提交：留痕角色切换为审核者
    app.role_var.set("reviewer"); app._toggle_role(); root.update()
    sv.var_title.set("复测材料"); sv.var_name.set("李四"); sv.var_sid.set("250202")
    sv.var_cat.set("奖助材料"); sv.submit(); root.update()
    last = repo.list_logs()[0]
    assert last["role"] == "审核者" and last["who"] == app.operator_name
    print("提交/角色跟随 OK")

    sv.var_title.set("拦截"); sv.var_name.set(""); sv.var_sid.set("abc"); sv.var_cat.set("")
    sv.submit(); root.update()
    assert sv.err_label.cget("text")
    print("校验 OK")

    dv = app.views["docs"]
    seen = {}

    def stub_dialog(title, prompt, on_copy=None):
        seen["title"] = title
        seen["copy"] = on_copy
        return {"ok": True, "reason": "冒烟备注"}

    dv._reason_dialog = stub_dialog
    first = dv.tree.get_children()[0]
    dv.tree.selection_set(first); dv.archive(); root.update()
    seen.clear()
    pending = next((i for i in dv.tree.get_children()
                    if "待审核" in " ".join(dv.tree.item(i, "values") or ())), None)
    assert pending, "归档后没有待审核材料可驳"
    dv.tree.selection_set(pending); dv.reject(); root.update()
    assert callable(seen.get("copy")), "单条驳回未挂复制补交话术"
    dv.tree.selection_remove(*dv.tree.selection()); dv._update_actions()
    assert str(dv.btn_view.cget("state")) == "disabled"
    print("归档驳回/禁用 OK")

    # 桌面台账 0.14.2：多选批量与右侧审批节点详情
    dv.refresh(); root.update()
    ids_a = repo.add_doc({"name": "批量归档甲", "cat": "学分材料", "who": "甲",
                          "sid": "250211", "status": "待审核"})
    ids_b = repo.add_doc({"name": "批量归档乙", "cat": "奖助材料", "who": "乙",
                          "sid": "250212", "status": "待审核"})
    dv.refresh(); root.update()
    rows = [dv._row_iids[i] for i in (ids_a, ids_b) if i in dv._row_iids]
    assert len(rows) == 2, "批量测试材料未进入台账"
    dv.tree.selection_set(rows)
    dv._update_actions(); root.update()
    assert len(dv._selected_ids()) == 2
    assert "批量归档 (2)" in dv.btn_archive.cget("text")
    detail = dv.detail_text.get("1.0", "end")
    assert "流转时间线" in detail and "提交" in detail and "批量" in detail
    dv.archive(); root.update()
    by_id = {d["id"]: d for d in repo.list_docs()}
    assert all(by_id[i]["status"] == "已归档" for i in (ids_a, ids_b))

    ids_c = repo.add_doc({"name": "批量驳回丙", "cat": "学分材料", "who": "丙",
                          "sid": "250213", "status": "待审核"})
    ids_d = repo.add_doc({"name": "批量驳回丁", "cat": "学分材料", "who": "丁",
                          "sid": "250214", "status": "待审核"})
    dv.refresh(); root.update()
    rows = [dv._row_iids[i] for i in (ids_c, ids_d) if i in dv._row_iids]
    dv.tree.selection_set(rows)
    dv._update_actions()
    assert "批量驳回 (2)" in dv.btn_reject.cget("text")
    dv.reject(); root.update()
    assert seen.get("copy") is None, "批量驳回不该合成群发话术"
    by_id = {d["id"]: d for d in repo.list_docs()}
    assert all(by_id[i]["status"] == "已驳回" for i in (ids_c, ids_d))
    print("多选批量/审批节点 OK")

    # 台账效率层：列宽持久化、表头排序、命名保存视图、命令面板、完成矩阵
    import ui_docs
    dv._widths["name"] = 300
    dv._apply_widths(); dv._save_widths()
    assert dv._load_widths()["name"] == 300, "列宽未持久化"
    dv._sort_key = "time"; dv._sort_dir = "desc"; dv._sync_headings()
    assert "▼" in dv.tree.heading("time")["text"], "表头未显示排序箭头"
    dv.reset_widths(); root.update()
    assert dv._load_widths()["name"] == dv.WIDTHS["name"], "重置列宽未落盘"
    dv.q.set(""); dv.cat.set("全部"); dv.type.set("全部"); dv.status.set("全部")
    dv._widths["name"] = 260; dv._apply_widths()
    dv._sort_key = "name"; dv._sort_dir = "asc"; dv._sync_headings()
    ui_docs.simpledialog.askstring = lambda *a, **k: "冒烟视图"
    dv.save_current_view()
    saved_views = dv._load_views()
    assert saved_views and saved_views[-1]["name"] == "冒烟视图", "保存视图未落库"
    dv.q.set("不存在"); dv._widths["name"] = 180; dv._apply_widths()
    dv._apply_view("冒烟视图"); root.update()
    assert dv.q.get() == "" and dv._widths["name"] == 260, "套用视图未还原筛选或列宽"
    assert dv._sort_key == "name" and dv._sort_dir == "asc", "套用视图未还原排序"
    app.confirm = lambda title, msg: True
    dv._delete_view("冒烟视图")
    assert not any(v["name"] == "冒烟视图" for v in dv._load_views()), "删除视图失败"
    dv.reset_widths(); root.update()

    app.switch("docs"); root.update()
    app._open_cmdk(); root.update()
    pal = app.cmdk
    assert pal.top.winfo_exists(), "Ctrl+K 命令面板未打开"
    pal.entry.delete(0, "end"); pal.entry.insert(0, ">归档")
    pal._load(">归档"); root.update()
    assert pal.items and all(it.get("kind") == "动作" for it in pal.items), ">归档 不应混入材料"
    assert any("归档" in it["title"] for it in pal.items), ">归档 未命中归档动作"
    pal.close(); root.update()

    rv.nb.select(1); root.update()
    assert rv.nb.index(rv.nb.select()) == 1, "完成矩阵标签未选中"
    assert len(rv.matrix.get_children()) == len(repo.list_roster()), "完成矩阵行数与名单不一致"
    assert rv.matrix_summary.cget("text").startswith("已交"), "完成矩阵汇总缺失"
    assert hasattr(rv, "btn_group_chase"), "名单视图应有群催交入口"
    assert rv.btn_group_chase.cget("text") == "群催交文案"
    print("台账效率层/命令面板/完成矩阵 OK")


    # 提醒中心：顶栏常驻入口、角标按待办计数、对话框可打开
    snap = app.reminder_snapshot()
    assert snap["total"] > 0
    assert "receipt_backlog" in snap, "提醒快照应包含回执未落台账"
    assert isinstance(snap["receipt_backlog"], list)
    assert "receipt_overdue" in snap and isinstance(snap["receipt_overdue"], list)
    assert "exempt_expired" in snap and isinstance(snap["exempt_expired"], list)
    app.refresh_reminders(); root.update_idletasks(); root.update()
    assert app.reminder_btn.winfo_ismapped(), "顶栏提醒入口应常驻"
    assert app.reminder_badge.cget("text") == str(snap["total"])
    dlg = app._open_reminders(); root.update()
    assert dlg.top.winfo_exists() and dlg.top.title() == "提醒中心"
    dlg.close(); root.update()
    print("提醒中心 OK")

    # 提醒中心行级「催交」：人员行直接起话术，不用切页、翻矩阵、再点格子
    import ui_reminders
    real_snap = ui_reminders.snapshot
    first = repo.list_roster()[0]
    try:
        ui_reminders.snapshot = lambda r, w: {
            "docs": [], "pending": [], "rejected": [], "task_alerts": [],
            "roster_absent": [],
            "receipt_backlog": [],
            "receipt_overdue": [{"sid": first["sid"], "who": first["who"],
                                "cat": "班会签到表", "response": "稍后补",
                                "time": "11-29", "days": 2}],
            "exempt_expired": [], "total": 1}
        d2 = app._open_reminders(); root.update()
        hits = []

        def walk(w):
            for ch in w.winfo_children():
                if isinstance(ch, tk.Label) and ch.cget("text") == "催交":
                    hits.append(ch)
                walk(ch)
        walk(d2.top)
        assert len(hits) == 1, "提醒中心人员行应各带一个「催交」入口，实际 %d" % len(hits)
        calls = []
        real_chase = rv.chase_for
        rv.chase_for = lambda sid, who=None: calls.append((sid, who))
        try:
            d2._chase_row({"sid": first["sid"], "who": first["who"]})
        finally:
            rv.chase_for = real_chase
        assert calls and calls[0][0] == first["sid"], "行级催交应把学号交给名单页"
        assert calls[0][1] == first["who"], "行级催交应带上姓名，省得再反查"
        d2.close(); root.update()
    finally:
        ui_reminders.snapshot = real_snap
    print("提醒中心行级催交 OK")

    # 模板字段最小配置：设置里增删，提交表单即时重建
    from ui_settings import SettingsDialog
    sd = SettingsDialog(app); root.update()
    assert sd.tpl_tree.winfo_exists(), "设置里应有材料模板分区"
    sd.tpl_type_var.set("自定义材料"); sd._reload_template_fields()
    sd.tpl_label_var.set("抽检备注"); sd.tpl_kind_var.set("下拉")
    sd.tpl_opts_var.set("合格,待补"); sd.tpl_req_var.set(True)
    sd._add_template_field(); root.update()
    assert any(f["label"] == "抽检备注"
               for f in repo.template_custom("custom")), "设置添加字段未入库"
    sv.var_type.set("自定义材料"); sv._on_type(); root.update()
    assert any(k.startswith("cf_") for k in sv.extra_vars), "提交表单未重建附加字段"
    sd.close(); root.update()
    print("模板字段配置 OK")

    # 归档规则：设置页保存、映射生效、恢复默认
    import archive
    import ai
    import ui_settings
    ui_settings.messagebox.showwarning = lambda *a, **k: None
    sd2 = SettingsDialog(app); root.update()
    assert sd2.ai_status.winfo_exists(), "设置里应有 AI 建议分区"
    sd2.ai_enabled.set(False)
    sd2.ai_base_var.set("https://api.siliconflow.cn/v1/")
    sd2.ai_model_var.set("Qwen/Qwen2.5-7B-Instruct")
    sd2.ai_key_var.set("sk-gui-test-not-real")
    sd2.ai_timeout_var.set("60")
    sd2._save_ai(); root.update()
    cfg = ai.load_config()
    assert cfg["enabled"] is False, cfg
    assert cfg["base_url"] == "https://api.siliconflow.cn/v1", cfg
    assert cfg["timeout"] == 40, cfg
    assert cfg["api_key"] == "sk-gui-test-not-real", "AI Key 未落本机临时设置"
    sd2._toggle_ai_key(); root.update()
    assert sd2.ai_key_entry.cget("show") == "", "显示按钮没有切换 Key 掩码"
    sd2._toggle_ai_key(); root.update()
    assert sd2.ai_key_entry.cget("show") == "•", "再次点击没有恢复 Key 掩码"
    sd2.rule_dir_var.set("{category}/{student}")
    sd2.rule_file_var.set("{sid}-{name}")
    sd2.rule_map_text.delete("1.0", "end")
    sd2.rule_map_text.insert("1.0", "学分材料=01-学分")
    sd2._save_archive_rule(); root.update()
    saved = archive.load_rule()
    assert saved["file_template"] == "{sid}-{name}", saved
    assert saved["category_map"].get("学分材料") == "01-学分", saved
    assert "01-学分" in sd2.rule_preview_var.get(), sd2.rule_preview_var.get()
    sd2.rule_dir_var.set("")
    sd2._preview_archive_rule(); root.update()
    assert sd2.rule_preview_var.get().startswith("试算失败"), sd2.rule_preview_var.get()
    archive.save_rule(archive.default_rule())
    sd2.close(); root.update()
    print("归档规则配置 OK")

    # 话术模板编辑器：设置页有入口，11 条能改能存能退回，改完业务话术跟着变
    import service  # noqa: E402
    import templates  # noqa: E402
    import theme  # noqa: E402
    import ui_templates  # noqa: E402
    sd3 = SettingsDialog(app); root.update()

    def _all_buttons(w):
        for ch in w.winfo_children():
            if isinstance(ch, ttk.Button):
                yield ch
            if ch.winfo_children():
                for sub in _all_buttons(ch):
                    yield sub

    labels = [b.cget("text") for b in _all_buttons(sd3.top)]
    assert "编辑话术模板" in labels, labels
    real_open = ui_templates.open_templates
    holder = {}

    def _spy(window, key=None, parent=None, on_close=None):
        dlg = real_open(window, key, parent, on_close)
        holder["dlg"] = dlg
        return dlg

    ui_templates.open_templates = _spy
    ui_templates.messagebox.askyesno = lambda *a, **k: True
    sd3._open_templates(); root.update()
    dlg = holder["dlg"]
    assert dlg.lst.size() == 11, dlg.lst.size()
    assert dlg.editor.get("1.0", "end-1c") == templates.DEFAULTS["chase"], "首条应是默认单发催交"
    new_text = ("%(name)s，班委这边还差你的 %(cats)s。\n麻烦 %(!deadline)s 前交一下。\n"
                "入口还是「%(entry)s」，交完回我一句，我这边给你标上。")
    bad_text = "%(name)s，班委这边还差你的材料。\n麻烦 %(!deadline)s 前交一下。"
    dlg.editor.delete("1.0", "end")
    dlg.editor.insert("1.0", bad_text)
    dlg._on_edit(); dlg._refresh_pv(); root.update()
    pv = dlg.pv.get("1.0", "end-1c")
    assert "少了" in pv and "%(cats)s" in pv, pv
    dlg.editor.delete("1.0", "end")
    dlg.editor.insert("1.0", new_text)
    dlg._on_edit(); dlg._refresh_pv(); root.update()
    assert dlg.draft["chase"] == new_text and dlg.dirty, "编辑应进草稿并标脏"
    pv = dlg.pv.get("1.0", "end-1c")
    assert "班委这边还差你的 团务材料、奖助材料" in pv, pv
    assert "少了" not in pv, pv
    dlg._save(); root.update()
    assert templates.load()["chase"] == new_text, "保存后应落盘"
    assert theme.load_section("templates", {}).get("chase") == new_text
    assert service.chase_message("赵晓", ["团务材料"]).startswith("赵晓同学，班委这边还差你的 团务材料")
    assert "改" in dlg.lst.get(0), dlg.lst.get(0)
    dlg._reset_one(); root.update()
    assert dlg.editor.get("1.0", "end-1c") == templates.DEFAULTS["chase"], "恢复默认应回填默认文本"
    dlg._save(); root.update()
    assert templates.is_default("chase"), "保存默认后应视为未改"
    assert theme.load_section("templates", {}) == {}, theme.load_section("templates", {})
    dlg.close(); root.update()
    assert not dlg.top.winfo_exists(), "关闭后窗口应销毁"
    assert sd3.top.winfo_exists(), "设置页应还在"
    ui_templates.open_templates = real_open
    sd3.close(); root.update()
    print("话术模板编辑器 OK")

    # 话术带走：设置页两个按钮，导出只带改过的，导入后业务话术跟着变
    import os as _os  # noqa: E402
    import json as _json  # noqa: E402
    import tempfile as _tf  # noqa: E402

    def _all_labels(w):
        for ch in w.winfo_children():
            if isinstance(ch, tk.Label):
                yield ch.cget("text")
            if ch.winfo_children():
                for sub in _all_labels(ch):
                    yield sub

    sd4 = SettingsDialog(app); root.update()
    labels = [b.cget("text") for b in _all_buttons(sd4.top)]
    assert "导出话术" in labels and "导入话术" in labels, labels
    assert any("导出话术 / 导入话术" in t for t in _all_labels(sd4.top)), "脚注应说明带走方式"
    tmpdir = _tf.mkdtemp()
    fpath = _os.path.join(tmpdir, "话术.json")
    custom = ("%(name)s，班委这边还差你的 %(cats)s，麻烦 %(!deadline)s 前交，"
              "入口：%(entry)s。")

    real_asksave = ui_settings.filedialog.asksaveasfilename
    real_askopen = ui_settings.filedialog.askopenfilename
    real_info = ui_settings.messagebox.showinfo
    real_error = ui_settings.show_error
    seen, errors = [], []
    ui_settings.filedialog.asksaveasfilename = lambda **k: fpath
    ui_settings.filedialog.askopenfilename = lambda **k: fpath
    ui_settings.messagebox.showinfo = lambda title, msg, **k: seen.append((title, msg))
    ui_settings.show_error = lambda parent, title, *rest, **k: errors.append(title)
    try:
        # 全默认时导不出东西，只给提示
        templates.reset()
        sd4._export_templates(); root.update()
        assert seen and "全是默认说法" in seen[-1][1], seen[-1]
        assert not _os.path.exists(fpath), "无可导出条目时不该落文件"
        # 改一条再导：文件只带这一条
        templates.save({"chase": custom})
        sd4._export_templates(); root.update()
        assert _os.path.exists(fpath), "应写出话术文件"
        with open(fpath, "r", encoding="utf-8") as f:
            disk = _json.load(f)
        assert disk["templates"] == {"chase": custom}, disk
        assert "已导出 1 条" in seen[-1][1], seen[-1]
        # 清空再导入：话术回来
        templates.reset()
        assert templates.is_default("chase")
        sd4._import_templates(); root.update()
        assert templates.load()["chase"] == custom, "导入后应落盘"
        assert "已导入 1 条：单发催交" in seen[-1][1], seen[-1]
        sd4.close(); root.update()
        # 重开设置页，状态行回显改了哪条
        sd4b = SettingsDialog(app); root.update()
        assert any("已改成你自己的说法" in t and "单发催交" in t
                   for t in _all_labels(sd4b.top)), "状态行应回显"
        # 导入坏文件：不炸、原话术不动
        bad = _os.path.join(tmpdir, "坏话术.json")
        with open(bad, "w", encoding="utf-8") as f:
            f.write("{不是 JSON")
        ui_settings.filedialog.askopenfilename = lambda **k: bad
        before = templates.load()["chase"]
        sd4b._import_templates(); root.update()
        assert "导入话术失败" in errors, errors
        assert templates.load()["chase"] == before, "坏文件不该改动本机话术"
        sd4b.close(); root.update()
    finally:
        ui_settings.filedialog.asksaveasfilename = real_asksave
        ui_settings.filedialog.askopenfilename = real_askopen
        ui_settings.messagebox.showinfo = real_info
        ui_settings.show_error = real_error
    templates.reset()
    print("话术导出导入 OK")

    # 看板岗位显隐：申请人隐藏名单/任务 chip 与近期动态，审核者恢复
    dash = app.views["dashboard"]
    app.applicant_sid = "250203"
    app.role_var.set("applicant"); app._toggle_role(); root.update()
    app.switch("dashboard"); root.update_idletasks()
    assert not dash.roster_hint.winfo_ismapped(), "申请人不应显示名单提示"
    assert not dash.task_hint.winfo_ismapped(), "申请人不应显示任务提示"
    assert not dash.log_card.winfo_ismapped(), "申请人不应显示近期动态"
    assert "关注" in dash.bottom_title.cget("text")

    # 申请人只看本人：看板与台账都按学号过滤
    own = [d for d in repo.list_docs() if d.get("sid") == "250203"]
    own_focus = [d for d in own if d.get("status") in ("待审核", "已驳回")]
    assert dash.hero_num.cget("text") == str(len(own_focus))
    assert len(dash.doc_tree.get_children()) == min(len(own_focus), 5)
    dv.refresh(); root.update()
    assert len(dv.tree.get_children()) == len(own), "申请人台账应只显示本人材料"

    # 未填学号：不展示任何人的材料
    app.applicant_sid = ""
    dash.refresh(); root.update()
    assert dash.hero_num.cget("text") == "0"
    assert len(dash.doc_tree.get_children()) == 0
    assert "学号" in dash.hero_hint.cget("text")
    app.applicant_sid = "250203"
    print("申请人学号过滤 OK")

    # 操作日志导入备份：附件必须随记录恢复，不能被清空
    repo.add_doc({"name": "附件恢复测试", "cat": "学分材料", "who": "赵六",
                  "sid": "250204",
                  "attachments": [{"name": "a.pdf", "path": "D:/a.pdf", "kind": "材料"}]})
    backup_path = Path(tempfile.mkdtemp()) / "logs-backup.json"
    with open(backup_path, "w", encoding="utf-8") as f:
        json.dump(repo.backup(), f, ensure_ascii=False)
    ui_logs.filedialog.askopenfilename = lambda **kw: str(backup_path)
    app.views["logs"].import_backup()
    restored = [d for d in repo.list_docs() if d["name"] == "附件恢复测试"][0]
    assert len(restored["attachments"]) == 1, restored
    print("日志备份附件恢复 OK")

    # v0.18 服务层：延期/回执进矩阵、催交限频、服务留痕视图
    import service
    app.role_var.set("handler"); app._toggle_role(); root.update()
    repo.add_roster("269998", "服务测试")
    future = (datetime.date.today() + datetime.timedelta(days=2)).strftime("%Y-%m-%d")
    repo.set_exemption("269998", "服务测试", "奖助材料", "延期", "材料在校外",
                       future, actor="覃祖悦", role="经办人")
    missing = service.missing_categories(repo.list_docs(), "269998")
    msg = service.chase_message("服务测试", missing, future)
    repo.add_followup("269998", "服务测试", "、".join(missing), msg,
                      "微信 / 群公告", "覃祖悦", "经办人")
    assert repo.chase_state("269998")["allowed"] is False, "催交后应进入 24 小时冷却"
    repo.add_receipt("269998", "服务测试", "团务材料", "校外交", "已在校外提交",
                     "覃祖悦", "经办人")
    rv.refresh(); root.update()
    def _mrow(sid):
        for i in rv.matrix.get_children():
            vals = rv.matrix.item(i, "values")
            if vals and vals[0] == sid:
                return i
        return ""
    mid = _mrow("269998")
    assert mid, "矩阵未找到新增同学"
    rv.matrix.selection_set(mid); rv.matrix.focus(mid); rv.svc_cat.set("奖助材料")
    rv._update_matrix_actions(); root.update()
    assert "延期" in rv.matrix_target.cget("text"), rv.matrix_target.cget("text")
    assert str(rv.btn_exempt.cget("state")) == "normal", "延期学生仍可修改登记"
    reply = service.receipt_reply("服务测试", "团务材料", "校外交")
    assert "凭证" in reply and "服务测试" in reply, reply
    app.switch("service"); root.update()
    svc = app.views["service"]
    svc.refresh(); root.update()
    assert len(svc.tree.get_children()) >= 3, "服务留痕条数不足"
    assert svc.summary.cget("text").startswith("共 "), svc.summary.cget("text")
    # 语音朗读入口：只验存在与启用态，不真的发声（避免测试时出声）
    assert svc.btn_speak.cget("text") == "朗读内容", svc.btn_speak.cget("text")
    assert str(svc.btn_speak.cget("state")) == "normal", "有记录时朗读应可用"
    fav = svc.tree.get_children()[0]
    svc.tree.selection_set(fav); svc.tree.focus(fav); root.update()
    assert svc._rows.get(fav), "服务记录映射丢失"
    assert hasattr(app.views["docs"], "btn_speak"), "材料详情缺朗读入口"
    print("服务入口/留痕视图 OK")

    # v0.17 审计界面：日志筛选、证据包入口、完整性弹窗均可构建
    app.role_var.set("handler"); app._toggle_role(); root.update()
    app.switch("logs"); lv = app.views["logs"]; root.update()
    repo.add_log("提交", "筛选命中甲", "甲", "申请人")
    repo.add_log("归档", "筛选命中乙", "乙", "审核人")
    repo.add_log("驳回", "筛选落空丙", "丙", "审核人")
    lv.var_q.set("筛选命中"); lv.refresh(); root.update()
    assert "匹配" in lv.count.cget("text"), lv.count.cget("text")
    lv.var_q.set(""); lv.var_act.set("驳回"); lv.var_who.set("丙")
    lv.refresh(); root.update()
    assert "匹配 1 / 共" in lv.count.cget("text"), lv.count.cget("text")
    lv._clear_filters(); root.update()
    assert lv.btn_evidence.winfo_ismapped(), "管理层应能看到证据包入口"

    import archive
    import audit
    import ui_audit
    archive.save_root(str(Path(tempfile.mkdtemp()) / "archive"))
    ed = ui_audit.EvidenceDialog(lv, repo, app)
    root.update()
    assert "全部" in ed.cat.get() or ed.cat.get() == "全部"
    assert ed.with_files.get() is False
    ed.top.destroy(); root.update()

    iv = ui_audit.IntegrityDialog(lv, repo, app)
    root.update()
    assert "归档根" in iv.summary.cget("text")
    assert iv.text.get("1.0", "end").strip(), "完整性检查应有结果文本"
    iv.top.destroy(); root.update()
    print("审计界面 OK")

    app.role_var.set("reviewer"); app._toggle_role(); root.update()
    app.switch("dashboard"); root.update()
    assert dash.roster_hint.winfo_ismapped(), "审核者应显示名单提示"
    assert dash.task_hint.winfo_ismapped(), "审核者应显示任务提示"
    assert dash.log_card.winfo_ismapped(), "审核者应显示近期动态"
    assert "待处理" in dash.bottom_title.cget("text")
    print("看板岗位显隐 OK")

    # v0.19 文件室：目录树、文件状态、文本预览、缺失反查与登记弹窗
    base = archive.root()
    mate = base / "团务材料" / "250201-张三"
    mate.mkdir(parents=True, exist_ok=True)
    (mate / "文件室材料.txt").write_text("文件室预览内容", encoding="utf-8")
    fid = repo.add_doc({"name": "文件室材料", "cat": "团务材料", "who": "张三",
                        "sid": "250201", "path": str(mate / "文件室材料.txt")})
    repo.archive_doc(fid, "通过", "覃祖悦", "审核人")
    repo.set_arch(fid, str(mate / "文件室材料.txt"), "覃祖悦", "审核人")
    mid2 = repo.add_doc({"name": "文件室缺失", "cat": "奖助材料",
                         "who": "李四", "sid": "250202"})
    repo.archive_doc(mid2, "通过", "覃祖悦", "审核人")
    repo.set_arch(mid2, str(base / "奖助材料" / "250202-李四" / "没有这份.pdf"),
                  "覃祖悦", "审核人")
    audit.rebuild_index(repo.list_docs(), base)
    app.switch("files"); root.update()
    fv = app.views["files"]
    fv.refresh(); root.update()
    assert fv._dir_iids.get("团务材料/250201-张三"), "文件室目录树缺材料目录"
    assert fv.tree_dirs.get_children("root"), "文件室目录树为空"
    fv.rel = "团务材料/250201-张三"
    fv._build_tree(); fv._load_files(); root.update()
    assert fv.files.get_children(), "文件室当前目录未列出文件"
    first_file = fv.files.get_children()[0]
    fv.files.selection_set(first_file); fv.files.focus(first_file)
    fv._on_file(); root.update()
    assert "文件室材料" in fv.preview_title.cget("text"), fv.preview_title.cget("text")
    texts = [w.get("1.0", "end") for w in fv.preview_body.winfo_children()
             if isinstance(w, tk.Text)]
    assert any("文件室预览内容" in t for t in texts), "文本预览未显示文件内容"
    assert len(fv.maps["missing"]) >= 1, "缺失文件未进入反查清单"
    import ui_files
    md = ui_files.MissingDialog(fv, repo, app)
    root.update()
    assert len(md.rows) >= 1 and md.tree.get_children(), "缺失弹窗列表为空"
    md.top.destroy(); root.update()
    rd = ui_files.RegisterDialog(fv, repo, app, [str(mate / "文件室材料.txt")],
                                 current_rel="团务材料/250201-张三")
    root.update()
    assert rd.var_cat.get() == "团务材料" and rd.var_who.get() == "张三"
    assert "落点" in rd.target_var.get()
    rd.top.destroy(); root.update()
    kids = fv.files.get_children()[:2]
    fv.files.selection_set(kids)
    fd = fv.open_filetools()
    root.update()
    assert fd is not None and fd.paths, "批量工具入口没拿到选中文件"
    fd.do_rename_preview(); root.update()
    assert fd.tree.get_children(), "批量改名预览为空"
    fd._switch("convert"); fd.do_convert_preview(); root.update()
    fd._switch("organize"); fd.do_organize_preview(); root.update()
    fd.close(); root.update()
    fv.files.selection_set(first_file); fv.files.focus(first_file); root.update()
    print("文件室视图/预览/缺失反查 OK")
    print("批量文件工具入口/三页预览 OK")

    # Windows 原生拖入：仅 Windows 注册 WM_DROPFILES，其他平台明确跳过
    if sys.platform != "win32":
        print("Windows 原生拖入 SKIP（非 Windows 平台）")
    else:
        # Windows 原生拖入：真实 WM_DROPFILES 消息应触发当前文件室登记回调
        import ctypes
        import time
        from ctypes import wintypes
        import drop_target
        if app._drop_ready in (None, False, "pending"):
            app._install_file_drop()
            root.update()
        assert app._drop_ready is True, "拖入注册失败"
        got = []
        fv.accept_drop = lambda paths: got.extend(paths)
        drop_file = base / "拖入消息.txt"
        drop_file.write_text("drop", encoding="utf-8")
        class DROPFILES(ctypes.Structure):
            _fields_ = [("pFiles", wintypes.DWORD), ("pt", wintypes.POINT),
                        ("fNC", wintypes.BOOL), ("fWide", wintypes.BOOL)]
        text = (str(drop_file) + "\0\0").encode("utf-16-le")
        size = ctypes.sizeof(DROPFILES) + len(text)
        k32 = ctypes.windll.kernel32
        k32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
        k32.GlobalAlloc.restype = wintypes.HGLOBAL
        k32.GlobalLock.argtypes = [wintypes.HGLOBAL]
        k32.GlobalLock.restype = ctypes.c_void_p
        k32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
        hdrop = k32.GlobalAlloc(0x42, size)
        ptr = k32.GlobalLock(hdrop)
        df = DROPFILES()
        df.pFiles = ctypes.sizeof(DROPFILES)
        df.fWide = True
        ctypes.memmove(ptr, ctypes.byref(df), ctypes.sizeof(DROPFILES))
        ctypes.memmove(ptr + ctypes.sizeof(DROPFILES), text, len(text))
        k32.GlobalUnlock(hdrop)
        ctypes.windll.user32.SendMessageW(
            drop_target._state["hwnd"], drop_target.WM_DROPFILES,
            wintypes.WPARAM(hdrop), 0)
        root.update()
        time.sleep(0.1)
        root.update()
        assert got and os.path.normcase(got[0]) == os.path.normcase(str(drop_file)), got
        print("Windows 原生拖入 OK")

    # 主题切换：深色 / 浅色各重建一次，数据与视图保持不变
    import theme
    for m in ("dark", "light"):
        theme.apply(m)
        app._restyle()
        root.update()
        assert theme.resolved() == m, "主题未按预期生效：%s" % m
        assert app.current in app.views, "切主题后当前视图丢失"
        for k in ("dashboard", "docs", "files", "collect", "roster", "tasks", "service", "submit", "logs"):
            app.switch(k)
            root.update()
        assert app.views["docs"].tree.get_children(), "切主题后台账为空"
        assert app.views["dashboard"].card_values["total"].cget("text") != "0", "切主题后看板未刷新"
    theme.apply("light")
    print("主题切换 OK")

    # A2 空态组件：标题 + 说明 + 一个真实主动作；看板内容可滚动到底部
    probe = EmptyState(root, wraplength=320)
    fired = {"n": 0}
    probe.set("还没有测试数据", "这里解释为什么为空，以及下一步能做什么。",
              "去做第一步", lambda: fired.__setitem__("n", fired["n"] + 1))
    probe.show_place()
    root.update()
    assert probe._title.cget("text") == "还没有测试数据"
    assert probe._desc.cget("text").startswith("这里解释为什么为空")
    assert probe.action_text == "去做第一步" and probe._btn.winfo_ismapped()
    probe._btn.invoke()
    root.update()
    assert fired["n"] == 1, "空态主动作未真正执行"
    probe.hide()
    root.update()

    app.switch("dashboard")
    root.update()
    dash = app.views["dashboard"]
    box = dash.canvas.bbox("all")
    assert box and box[3] > dash.canvas.winfo_height(), "看板内容未形成可滚动区域"
    dash.canvas.yview_moveto(1.0)
    root.update()
    assert dash.canvas.yview()[1] >= 0.99, "看板未滚到底部"
    print("空态组件/看板滚动 OK")

    # A3 错误对话框：四段齐全 + 恢复动作，不把堆栈或路径塞进正文
    from ui_error import ErrorDialog
    hit = {"n": 0}
    dlg = ErrorDialog(
        root, "归档文件没有复制完成",
        "台账已标记为已归档，但复制到归档文件夹时失败（权限被拒绝）。",
        "台账记录还在；归档目录里可能缺少文件，原文件没有被移动。",
        "先打开归档目录检查磁盘空间与写入权限，再重新归档。",
        "原文件仍在原位置，失败文件不会自动删除。",
        actions=[("重试归档", lambda: hit.__setitem__("n", hit["n"] + 1))])
    root.update()

    def texts(widget):
        found = []
        for child in widget.winfo_children():
            if isinstance(child, tk.Label):
                found.append(child.cget("text"))
            found.extend(texts(child))
        return found

    body = texts(dlg.top)
    for key in ("发生了什么", "影响范围", "下一步", "兜底"):
        assert key in body, "错误弹窗缺少 %s" % key
    assert any("权限被拒绝" in t for t in body)
    assert not any("Traceback" in t or "C:\\Users" in t for t in body)
    buttons = []

    def walk(widget):
        for child in widget.winfo_children():
            if isinstance(child, ttk.Button):
                buttons.append(child)
            walk(child)

    walk(dlg.top)
    assert any(b.cget("text") == "重试归档" for b in buttons), "错误恢复动作缺失"
    for b in buttons:
        if b.cget("text") == "重试归档":
            b.invoke()
    assert hit["n"] == 1, "错误恢复动作未真正执行"
    dlg.close()
    root.update()
    print("错误四段对话框 OK")

    # A5 能力中心：低频入口收成一级页、卡片分组、权限置灰、折叠仍可达
    if app.collapsed:
        app.toggle_sidebar()
        root.update()
    app.role_var.set("handler"); app._toggle_role(); root.update()
    assert "collect" not in app.nav_items and "logs" not in app.nav_items, \
        "文件夹收集/操作日志不应再平铺在侧栏"
    assert "hub" in app.nav_items, "侧栏缺少能力中心一级入口"
    assert "docs" in app.nav_items and "roster" in app.nav_items
    assert app.more_btn is None, "能力中心上线后不应保留「更多」折叠行"
    nav_texts = texts(app.nav_box)
    for label in ("办理材料", "跟进核对"):
        assert label in nav_texts, "侧栏缺少分组：%s" % label
    assert any("能力中心" in t for t in nav_texts), nav_texts
    assert "更多" not in nav_texts, "旧「更多」分组应下线"

    app.switch("hub"); root.update()
    assert app.current == "hub"
    assert app.nav_items["hub"][0].cget("fg") == theme.C["primary"], "能力中心入口未高亮"
    assert app.eyebrow_label.cget("text") == "工作台 · 能力中心"
    hub = app.views["hub"]
    hub_texts = texts(hub)
    for label in ("智能辅助", "文件与留痕", "实验与重活", "AI 建议", "文件夹收集", "操作日志", "证据包", "文件批量工具"):
        assert label in hub_texts, "能力中心缺少：%s" % label
    assert hub._lab_toggle.cget("text") == "展开", "重活组默认应收起"
    assert not hub._lab_cards[0].winfo_ismapped(), "收起时重活卡不应显示"
    hub._toggle_lab(); root.update()
    assert hub._lab_toggle.cget("text") == "收起", "展开后切换文案未变"
    assert hub._lab_cards[0].winfo_ismapped(), "展开后重活卡应显示"
    hub._toggle_lab(); root.update()

    hub.open_item("filetools"); root.update()
    assert app.current == "files", "重活入口应跳到文件室批量工具所在页"
    dlgs = [w for w in app.views["files"].winfo_children()
            if isinstance(w, tk.Toplevel)]
    assert dlgs, "重活入口应直接拉起文件工具，而不是只换页"
    dlgs[-1].destroy(); root.update()
    app.switch("hub"); root.update()

    hub.open_item("collect"); root.update()
    assert app.current == "collect", "能力中心里的入口未真正跳转"
    app.switch("hub"); root.update()

    hub.open_item("ai"); root.update()
    adv = getattr(app, "ai_dialog", None)
    assert adv is not None and adv.top.winfo_exists(), "AI 建议入口没有打开面板"
    assert adv.top.title() == "AI 建议 · 材料分类"
    adv.close(); root.update()

    hub.var_q.set("不存在的工具"); root.update()
    assert hub.empty_label.winfo_ismapped(), "过滤无结果时应显示空态"
    hub.var_q.set(""); root.update()
    assert not hub.empty_label.winfo_ismapped(), "清空搜索后空态应收回"

    app.role_var.set("manager"); app._toggle_role(); root.update()
    assert "hub" in app.nav_items and "collect" not in app.nav_items
    hub = app.views["hub"]
    assert "当前岗位不可用" not in texts(hub), "汇总者应看到全部能力卡"
    assert not hub.alloff.winfo_ismapped(), "有可用卡片时不应出现全空态"

    app.role_var.set("applicant"); app._toggle_role(); root.update()
    assert "hub" in app.nav_items, "申请人也应能进能力中心（卡片置灰即可）"
    hub = app.views["hub"]
    assert texts(hub).count("当前岗位不可用") >= 2, "申请人应看到置灰卡片"
    assert hub.alloff.winfo_ismapped(), "申请人没有可用卡片时应出现全空态"
    assert any("当前岗位没有可打开的低频能力" in t for t in texts(hub.alloff)), \
        "全空态文案缺失"
    hub.open_item("collect"); root.update()
    assert app.current != "collect", "置灰卡片不应能跳转"

    app.role_var.set("handler"); app._toggle_role(); root.update()
    app.switch("collect"); root.update()
    cv = app.views["collect"]
    folder = tempfile.mkdtemp(prefix="cc-collect-ai-")
    for name in ("250219_团日活动记录.docx", "体测成绩统计表.xlsx",
                 "国家奖学金申请表.pdf"):
        Path(folder, name).write_text("x", encoding="utf-8")
    cv.folder = folder
    cv.scan(); root.update()
    assert len(cv.items) == 3 and all(x["checked"] for x in cv.items)
    cv.suggest_categories(); root.update()
    adv = getattr(app, "ai_dialog", None)
    assert adv is not None and adv.top.winfo_exists()
    import time
    deadline = time.time() + 3
    while time.time() < deadline and not adv.results:
        root.update()
        time.sleep(0.05)
    assert adv.results, "本地规则应在 3 秒内给出建议"
    assert str(adv.btn_copy.cget("state")) == "normal"
    assert str(adv.btn_apply.cget("state")) == "normal"
    adv.apply(); root.update()
    cats = {x["name"]: x["cat"] for x in cv.items}
    assert cats["250219_团日活动记录.docx"] == "团务材料", cats
    assert cats["体测成绩统计表.xlsx"] == "学分材料", cats
    assert cats["国家奖学金申请表.pdf"] == "奖助材料", cats
    for it in cv.items:
        assert cv.tree.set(it["iid"], "cat") == it["cat"], "建议未回填到表格"

    app.toggle_sidebar(); root.update()
    assert app.collapsed
    hub_btn = app.nav_items["hub"][0]
    assert hub_btn.cget("text") == "◇", hub_btn.cget("text")
    assert hub_btn.winfo_ismapped(), "折叠后能力中心入口应常驻"
    print("能力中心/折叠导航 OK")

    # 悬浮助手：顶栏入口 → 展开 → 本地问答 → 切页面 → 收起 → 关闭
    app.assistant_btn.invoke()
    root.update()
    pet = app.assistant_pet
    assert pet is not None and pet.alive(), "顶栏助手入口没有拉起悬浮窗"
    assert pet.expanded and pet.win.winfo_width() >= 300, (
        pet.expanded, pet.win.winfo_width())
    pet._ask("谁还没交材料")
    deadline = time.time() + 4
    while time.time() < deadline and pet.busy:
        root.update()
        time.sleep(0.05)
    assert not pet.busy, "助手问答没有在 4 秒内返回"
    assert pet.last_reply and ("人" in pet.last_reply or "交" in pet.last_reply), pet.last_reply
    assert "你：" in pet.text.get("1.0", "end"), "对话没有落到面板里"
    assert "今天：" in pet.text.get("1.0", "end"), "展开时没有主动给一条今日状态"
    # 上下文显式化 + 入口交代（大厂那套：位置跟人走、上下文看得见、热键说清楚）
    assert pet.follow, "助手默认应跟随主窗口右下角"
    head_texts = [pet.canvas.itemcget(i, "text") for i in pet.canvas.find_all()
                  if pet.canvas.type(i) == "text"]
    assert any(str(t).startswith("当前：") for t in head_texts), head_texts
    assert "唤起：" in pet.assistant.help_text(), pet.assistant.help_text()[:80]
    # 当前材料上下文：切台账、选一行，问「这份」
    app.switch("docs")
    root.update()
    docs_view = (app.views or {}).get("docs")
    rows = docs_view.tree.get_children() if docs_view is not None else ()
    if rows:
        docs_view.tree.selection_set(rows[0])
        root.update()
        pet._ask("这份什么情况")
        deadline = time.time() + 4
        while time.time() < deadline and pet.busy:
            root.update()
            time.sleep(0.05)
        assert "这份：" in pet.last_reply, pet.last_reply
        ctx_texts = [pet.canvas.itemcget(i, "text") for i in pet.canvas.find_all()
                     if pet.canvas.type(i) == "text"]
        assert any("材料台账" in str(t) for t in ctx_texts), ctx_texts
        # 跨轮指代：问完这个人，接着说「他缺什么」
        picked = docs_view._find_doc(docs_view._selected()) or {}
        assert picked.get("sid"), "选中的材料没有学号，无法测指代"
        pet._ask("%s 还缺什么" % picked["sid"])
        deadline = time.time() + 4
        while time.time() < deadline and pet.busy:
            root.update()
            time.sleep(0.05)
        first = pet.last_reply.splitlines()[0] if pet.last_reply else ""
        pet._ask("他缺什么")
        deadline = time.time() + 4
        while time.time() < deadline and pet.busy:
            root.update()
            time.sleep(0.05)
        assert first and pet.last_reply.splitlines()[0] == first, (
            "指代没有落到上一轮的那个人", first, pet.last_reply)
    before = app.current
    pet._ask("打开服务留痕")
    deadline = time.time() + 4
    while time.time() < deadline and pet.busy:
        root.update()
        time.sleep(0.05)
    assert app.current == "service", (before, app.current)
    pet.collapse()
    root.update()
    assert not pet.expanded and pet.win.winfo_height() <= 90, (
        pet.expanded, pet.win.winfo_height())
    texts = [pet.canvas.itemcget(i, "text") for i in pet.canvas.find_all()
             if pet.canvas.type(i) == "text"]
    assert any(pet.last_reply[:6] in t for t in texts), (pet.last_reply[:6], texts)

    # 嵌进右栏：窗口够宽就让位，别压住详情；窄了退回浮层
    root.geometry("1360x820+30+30")
    root.update()
    for _ in range(8):
        root.update()
        time.sleep(0.05)
    wide = app.content.winfo_width()
    pet.expand()
    root.update()
    for _ in range(8):
        root.update()
        time.sleep(0.05)
    assert pet._docked, "1360 宽时助手应嵌进右栏"
    assert app.content.winfo_width() <= wide - 300, (wide, app.content.winfo_width())
    assert app.content.pack_info().get("padx") == (0, 322), app.content.pack_info().get("padx")
    pet.collapse()
    root.update()
    for _ in range(8):
        root.update()
        time.sleep(0.05)
    assert not pet._docked and app.content.winfo_width() >= wide, (
        pet._docked, app.content.winfo_width(), wide)
    root.geometry("1220x820+30+30")
    root.update()
    for _ in range(8):
        root.update()
        time.sleep(0.05)
    pet.expand()
    root.update()
    for _ in range(8):
        root.update()
        time.sleep(0.05)
    assert not pet._docked, "窗口窄回去后应退回浮层"
    pet.collapse()
    root.update()
    pet.destroy()
    root.update()
    assert getattr(app, "assistant_pet", None) is pet and not pet.alive()
    print("悬浮助手问答/切页/收起 OK")

    root.destroy()
    print("GUI SMOKE OK")


if __name__ == "__main__":
    main()
