"""界面渲染函数。只负责把结果字典画出来，不含业务逻辑，便于以后调整布局或更换界面框架。"""
import html
import re
import time

import streamlit as st

from core import print_report
from core.schema import BRANCH_NAMES
from ui import theme

_TOKEN = re.compile(r"(〔[^〕]+〕)")


def _esc(value):
    return html.escape("" if value is None else str(value))


def highlight_anonymized(text):
    return _TOKEN.sub(r"<mark>\1</mark>", html.escape(text))


def render_desensitize(result):
    replacements = result["replacements"]
    if not replacements:
        st.markdown("未发现姓名、学校、班级、学号等可识别信息。")
        return
    st.write("、".join("%s → %s" % (old, new) for old, new in replacements))
    st.markdown(highlight_anonymized(result["anonymized"]), unsafe_allow_html=True)


def render_photo(info, warnings):
    st.metric("原始分辨率", "%d×%d" % (info["width"], info["height"]))
    st.metric("送识别尺寸", "%d×%d" % (info["sent_width"], info["sent_height"]),
              help="长边已压缩，图片每张最多按 1024 token 计费")
    st.metric("清晰度", "%.0f" % info["sharpness"], help="拉普拉斯方差，越低越模糊")
    st.metric("亮度", "%.0f" % info["brightness"])
    for text in warnings:
        st.warning(text)


def _report_html(result):
    report = result["report"]
    has = report["骨架分类"] == "有骨架"
    kind = "yes" if has else "no"
    head = ("<div class='rpt-head'><div>%s <span class='rpt-sub'>细分判定 <b>%s</b> · 置信度 <b>%.2f</b> · %s</span></div>"
            "<div class='rpt-sub'>%s · %d 字 · %.1f 秒%s</div></div>") % (
        theme.badge(report["骨架分类"], kind), _esc(report["骨架判定"]), report["判定置信度"],
        _esc(BRANCH_NAMES[result["branch"]]), _esc(result["inputs"]["title"]), report["字数"],
        result.get("elapsed", 0.0), "" if not result["degraded"] else " · 离线模拟")
    problems = "".join("<div class='rpt-problem'><b>%s</b><span>%s</span></div>" % (
        _esc(p.get("名称") or "未命名"), _esc(p.get("证据") or "—")) for p in report["问题"]) or \
        "<div class='rpt-problem'><b>无</b><span>—</span></div>"
    if has:
        rows = "".join("<tr><td>%s</td><td>%s</td><td>%s</td></tr>" % tuple(_esc(x) for x in item)
                       for item in report["润色"]) or "<tr><td colspan='3'>无</td></tr>"
        solutions = ("<div class='rpt-sec'><div class='rpt-sec-title'>二、解决方法 · 文笔润色</div>"
                     "<table class='rpt-table'><tr><th>原句</th><th>改句</th><th>理由</th></tr>%s</table></div>" % rows)
    else:
        solutions = ("<div class='rpt-sec'><div class='rpt-sec-title'>二、解决方法 · 骨架重建</div>"
                     "<ol class='rpt-list'>%s</ol>"
                     "<div class='rpt-label'>示范提纲</div><ol class='rpt-list'>%s</ol>"
                     "<div class='rpt-label'>训练任务</div><div class='rpt-text'>%s</div></div>") % (
            "".join("<li>%s</li>" % _esc(x) for x in report["重建方案"]),
            "".join("<li>%s</li>" % _esc(x) for x in report["示范提纲"]),
            _esc(report["训练任务"] or "—"))
    return ("<div class='rpt'>%s"
            "<div class='rpt-sec'><div class='rpt-sec-title'>一、问题</div>%s</div>%s"
            "<div class='rpt-core'>三、核心　%s</div>"
            "<div class='rpt-evidence'>判定依据：%s</div></div>") % (
        head, problems, solutions, _esc(report["核心"] or "—"),
        "；".join(_esc(x) for x in report["判定证据"]) or "—")


def render_report(result):
    if result["degraded"]:
        st.warning("离线模拟：%s" % (result["degrade_reason"] or "大模型不可用"))
    photo = result.get("photo")
    if photo:
        st.caption("照片识别 %d 段，无法辨认占比 %.1f%%" % (photo["paragraphs"], photo["blank_ratio"] * 100))
    st.markdown(_report_html(result), unsafe_allow_html=True)
    if result["fixes"]:
        st.caption("本地校验修正：" + "；".join(result["fixes"]))


def render_print(result, on_print, public=False):
    left, right = st.columns([1, 3])
    if public:
        left.caption("公网环境无法调用本地打印机，请下载报告后用浏览器打印。")
    else:
        left.button("生成并发送到打印机", type="primary", icon=":material/print:", width="stretch", on_click=on_print)
    with right:
        st.download_button("下载报告（HTML）", data=print_report.build_html(result), file_name="作文批改报告.html",
                           mime="text/html", icon=":material/download:")
    path = st.session_state.get("print_path")
    if path and not public:
        st.success("已生成打印文件并打开打印窗口：%s" % path)
    with st.expander("打印预览"):
        preview = print_report.build_html(result)
        if hasattr(st, "iframe"):
            st.iframe(preview, height=700, scrolling=True)
        else:
            st.components.v1.html(preview, height=700, scrolling=True)


def render_chat(history):
    for role, text in history:
        st.chat_message(role).write(text)


def render_review(result, on_confirm, on_change_verdict, on_rerun, on_note):
    review = result["review"]
    st.write("当前状态：**%s**" % review["status"])
    verdicts = ["成立", "勉强成立", "骨架缺失"]
    left, middle, right = st.columns(3)
    with left:
        st.button("确认诊断", type="primary", width="stretch", on_click=on_confirm)
        verdict = st.selectbox("修改诊断", verdicts,
                              index=verdicts.index(result["report"]["骨架判定"]) if result["report"]["骨架判定"] in verdicts else 1,
                              key="verdict_pick")
        st.button("应用修改", on_click=on_change_verdict, args=(verdict,))
    with middle:
        branch = st.selectbox("手动指定分支", list(BRANCH_NAMES),
                              format_func=lambda x: "%s %s" % (x, BRANCH_NAMES[x]),
                              index=list(BRANCH_NAMES).index(result["branch"]), key="branch_pick")
        st.button("按此分支重新批改", on_click=on_rerun, args=(branch,))
    with right:
        note = st.text_area("教师批注", key="teacher_note")
        st.button("保存批注", on_click=on_note, args=(note,))
    if review["history"]:
        st.markdown("**留痕记录**")
        for item in review["history"]:
            st.caption("%s　%s　%s" % (item["time"], item["action"], item["detail"]))


def render_log(log):
    if log.rows:
        st.dataframe(log.rows)
    else:
        st.caption("暂无调用记录")


def now():
    return time.strftime("%H:%M:%S")
