# -*- coding: utf-8 -*-
"""点击证据的纯逻辑：点哪些、点完算不算通过。

单独放一个模块，是为了让「点的顺序与判定」能在没有 Windows、没有桌面的
机器上跑测试；真实点击仍在 tools/ui_click_evidence.py 里用系统鼠标事件做。
"""

# 这一串字由真实键盘输入写进「项目名称」，保存后要能在库里查到
PROBE_NAME = "证据项目-自动"

STEPS = [
    # 六个项目型工作台：侧栏「专项工作台」→ 浮层选工作台 → 点主按钮 → 关对话框
    ("group:project", "点侧栏「专项工作台」", {"pop": True}),
    ("pop:projects", "浮层里选「项目工作台」", {"page": "projects", "pop": False}),
    ("projects:new", "点「新建项目」", {"dialog": "新建项目"}),
    # 真写一次：点输入框、打名字、点保存。只打开对话框证明不了「能用」，
    # 落库才算——所以这里要求对话框消失且项目条数 +1，事后还去库里查名字。
    ("projects:name", "点「项目名称」并输入", {"dialog": "新建项目", "type": PROBE_NAME}),
    ("projects:save", "点「保存」", {"no_dialog": "新建项目", "counter": ("projects", 1)}),
    ("group:project", "再点「专项工作台」", {"pop": True}),
    ("pop:competition", "浮层里选「赛事工作台」", {"page": "competition"}),
    ("competition:new", "点「新建赛事项目」", {"dialog": "新建赛事项目"}),
    ("dialog:close", "关掉「新建赛事项目」", {"no_dialog": "新建赛事项目"}),
    ("group:project", "再点「专项工作台」", {"pop": True}),
    ("pop:product", "浮层里选「产品工作台」", {"page": "product"}),
    ("product:new", "点「新建产品项目」", {"dialog": "新建产品项目"}),
    ("dialog:close", "关掉「新建产品项目」", {"no_dialog": "新建产品项目"}),
    ("group:project", "再点「专项工作台」", {"pop": True}),
    ("pop:data", "浮层里选「数据工作台」", {"page": "data"}),
    ("data:new", "点「新建数据项目」", {"dialog": "新建数据项目"}),
    ("dialog:close", "关掉「新建数据项目」", {"no_dialog": "新建数据项目"}),
    ("group:project", "再点「专项工作台」", {"pop": True}),
    ("pop:event", "浮层里选「活动工作台」", {"page": "event"}),
    ("event:new", "点「新建活动项目」", {"dialog": "新建活动项目"}),
    ("dialog:close", "关掉「新建活动项目」", {"no_dialog": "新建活动项目"}),
    ("group:project", "再点「专项工作台」", {"pop": True}),
    ("pop:auto", "浮层里选「自动化工作台」", {"page": "auto"}),
    ("auto:new", "点「新建项目」", {"dialog": "新建自动化项目"}),
    ("dialog:close", "关掉「新建自动化项目」", {"no_dialog": "新建自动化项目"}),
    # 两个批处理工作台：没有输入时点「预检」，状态栏要给提示
    ("group:project", "再点「专项工作台」", {"pop": True}),
    ("pop:media", "浮层里选「媒体工作台」", {"page": "media"}),
    ("media:preflight", "点「预检」", {"changed": "status"}),
    ("group:project", "再点「专项工作台」", {"pop": True}),
    ("pop:doctools", "浮层里选「文档工作台」", {"page": "doctools"}),
    ("doctools:preflight", "点「预检」", {"changed": "status"}),
    # 文件室与批量工具：整条主路径
    ("nav:files", "点侧栏「文件室」", {"page": "files"}),
    ("files:tools", "点文件室「批量工具」", {"dialog": "文件工具"}),
    ("filetools:tab:convert", "点文件工具「图片转换」页签", {"filetools_tab": "convert"}),
    ("filetools:tab:organize", "点文件工具「按类别归位」页签", {"filetools_tab": "organize"}),
    ("filetools:close", "点文件工具「关闭」", {"no_dialog": "文件工具"}),
    ("nav:dashboard", "点侧栏「工作台」回到首屏", {"page": "dashboard"}),
    # 换电脑、换班的第一件事：在界面里点一下自检，看这台机器缺什么
    ("nav:settings", "点顶栏「设置」", {"dialog": "设置"}),
    ("settings:envcheck", "点「开始自检」", {"env": "自检：", "changed": "env"}),
    # 设置窗的关闭键按文案「关闭」暴露成通用目标 dialog:close
    ("dialog:close", "关掉「设置」", {"no_dialog": "设置"}),
]

def build_ok(state, expect, before=None):
    """这一步点完，界面算不算按预期变了。"""
    if not state:
        return False, "没有读到 state.json"
    if "error" in state:
        return False, "state 报错：%s" % state["error"]
    if "page" in expect and state.get("page") != expect["page"]:
        return False, "页面仍是 %s，期望 %s" % (state.get("page"), expect["page"])
    if "dialog" in expect and expect["dialog"] not in (state.get("dialogs") or []):
        return False, "没看到「%s」，当前对话框 %s" % (expect["dialog"], state.get("dialogs"))
    if "no_dialog" in expect and expect["no_dialog"] in (state.get("dialogs") or []):
        return False, "「%s」没有关掉" % expect["no_dialog"]
    if "filetools_tab" in expect and state.get("filetools_tab") != expect["filetools_tab"]:
        return False, "页签是 %s，期望 %s" % (state.get("filetools_tab"),
                                            expect["filetools_tab"])
    if "pop" in expect and bool(state.get("pop")) != bool(expect["pop"]):
        return False, "浮层状态是 %s，期望 %s" % (state.get("pop"), expect["pop"])
    counter = expect.get("counter")
    if counter:
        field, delta = counter
        if before is None:
            return False, "缺少点击前的状态，无法判断 %s 的增减" % field
        was = (before.get("counters") or {}).get(field)
        now = (state.get("counters") or {}).get(field)
        if not isinstance(was, int) or not isinstance(now, int):
            return False, "计数 %s 读不到（点前 %r / 点后 %r）" % (field, was, now)
        if now - was != delta:
            return False, "%s 变化 %d，期望 %+d（点前 %d、点后 %d）" % (
                field, now - was, delta, was, now)
    prefix = expect.get("env")
    if prefix:
        text = str(state.get("env") or "")
        if not text.startswith(prefix):
            return False, "自检结论没出现（当前 %r，期望以 %r 开头）" % (text, prefix)
        if "项" not in text:
            return False, "自检结论不完整：%r" % text
    changed = expect.get("changed")
    if changed:
        # “点了要有点反应”：和点之前比，这个字段得变；预先不知道文案也能判
        if before is None:
            return False, "缺少点击前的状态，无法判断 %s 是否变化" % changed
        if state.get(changed) == before.get(changed):
            return False, "%s 点了没变化（仍是 %r）" % (changed, state.get(changed))
    return True, "ok"
