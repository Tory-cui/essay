"""打印报告：把批改结果渲染成 A4 版式的 HTML，版式固定为「问题 → 解决方法 → 核心」三段。
打印走系统默认浏览器：打开文件时自动弹出打印窗口，用户选择已连接的打印机即可。"""
import html
import os
import time
import webbrowser

from core.config_loader import CONFIG
from core.schema import BRANCH_NAMES

CSS = """
@page { size: A4; margin: 18mm 16mm; }
body { font-family: "Microsoft YaHei", "PingFang SC", SimSun, serif; color: #111; font-size: 12.5px; line-height: 1.7; max-width: 180mm; margin: 0 auto; }
.sheet { border: 2px solid #111; padding: 14px 18px; }
h1 { font-size: 20px; text-align: center; margin: 0 0 4px; }
.meta { text-align: center; color: #555; margin-bottom: 12px; }
.banner { display: flex; gap: 10px; align-items: center; border: 1px solid #111; padding: 6px 10px; margin-bottom: 12px; }
.badge { font-size: 16px; font-weight: bold; padding: 2px 10px; background: #111; color: #fff; }
h2 { font-size: 14px; border-left: 4px solid #111; padding-left: 8px; margin: 14px 0 6px; }
table { width: 100%; border-collapse: collapse; margin: 4px 0; }
td, th { border: 1px solid #999; padding: 4px 6px; vertical-align: top; text-align: left; }
ol, ul { margin: 4px 0 4px 18px; padding: 0; }
.core { border: 2px solid #111; padding: 10px 14px; font-size: 15px; font-weight: bold; margin-top: 14px; }
.evidence { color: #555; font-size: 11.5px; margin-top: 10px; }
.footer { margin-top: 16px; border-top: 1px dashed #999; padding-top: 6px; color: #555; font-size: 11px; }
.toolbar { text-align: center; margin: 0 0 12px; }
.toolbar button { padding: 8px 18px; font-size: 14px; cursor: pointer; }
@media print { .toolbar { display: none; } }
"""


def _esc(value):
    return html.escape("" if value is None else str(value))


def _list(items):
    return "<ol>%s</ol>" % "".join("<li>%s</li>" % _esc(x) for x in items) if items else "<p>—</p>"


def _problems(report):
    rows = "".join("<tr><td style='width:18%%'><b>%s</b></td><td>%s</td></tr>" % (
        _esc(p.get("名称") or "未命名"), _esc(p.get("证据") or "—")) for p in report["问题"])
    return "<h2>一、问题</h2><table>%s</table>" % (rows or "<tr><td>无</td></tr>")


def _solutions(report):
    if report["骨架分类"] == "有骨架":
        rows = "".join("<tr><td>%s</td><td>%s</td><td>%s</td></tr>" % tuple(_esc(x) for x in item)
                       for item in report["润色"])
        return ("<h2>二、解决方法（文笔润色）</h2>"
                "<table><tr><th style='width:34%%'>原句</th><th style='width:34%%'>改句</th><th>理由</th></tr>%s</table>"
                % (rows or "<tr><td colspan='3'>无</td></tr>"))
    return "".join([
        "<h2>二、解决方法（骨架重建）</h2><ol>%s</ol>" % "".join("<li>%s</li>" % _esc(x) for x in report["重建方案"]),
        "<p><b>示范提纲</b></p>%s" % _list(report["示范提纲"]),
        "<p><b>训练任务</b>：%s</p>" % _esc(report["训练任务"] or "—"),
    ])


def build_html(result, toolbar=True):
    report, review = result["report"], result["review"]
    banner = ("<div class='banner'><span class='badge'>%s</span><span>%s · 置信度 %.2f · %s</span></div>" % (
        _esc(report["骨架分类"]), _esc(report["骨架判定"]), report["判定置信度"],
        _esc(BRANCH_NAMES[result["branch"]])))
    header = "<h1>考场作文批改报告</h1><div class='meta'>%s</div>" % "　".join(filter(None, [
        "题目：%s" % _esc(result["inputs"]["title"]), _esc(report["文体"]),
        "%d 字" % report["字数"], "生成时间：%s" % time.strftime("%Y-%m-%d %H:%M")]))
    evidence = "<div class='evidence'>判定依据：%s</div>" % "；".join(_esc(x) for x in report["判定证据"]) if report["判定证据"] else ""
    core = "<div class='core'>三、核心：%s</div>" % _esc(report["核心"] or "—")
    footer = "<div class='footer'>教师复核：%s%s<br>%s</div>" % (
        _esc(review["status"]), ("　批注：" + _esc(review["note"])) if review.get("note") else "",
        _esc(report["教师复核"]))
    button = "<div class='toolbar'><button onclick='window.print()'>打印报告</button></div>" if toolbar else ""
    script = "" if toolbar else "<script>window.addEventListener('load', function () { setTimeout(window.print, 300); });</script>"
    return ("<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'><title>%s 批改报告</title>"
            "<style>%s</style>%s</head><body>%s<div class='sheet'>%s%s%s%s%s%s%s</div></body></html>") % (
        _esc(result["inputs"]["title"]), CSS, script, button, header, banner, _problems(report),
        _solutions(report), core, evidence, footer)


def open_print_dialog(result, cfg=CONFIG):
    """落盘后用系统默认浏览器打开，页面加载完自动弹出打印窗口。返回文件路径。"""
    directory = cfg.path_of("printing.directory") or os.path.join("data", "reports")
    os.makedirs(directory, exist_ok=True)
    safe = "".join(ch for ch in result["inputs"]["title"] if ch not in '\\/:*?"<>|').strip() or "作文"
    path = os.path.join(directory, "%s_批改报告_%s.html" % (safe[:20], time.strftime("%Y%m%d_%H%M%S")))
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(build_html(result, toolbar=False))
    webbrowser.open("file://" + path.replace("\\", "/"))
    return path
