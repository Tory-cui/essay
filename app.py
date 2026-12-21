"""Streamlit 入口：单页界面 = 录入（扫描 / 拍摄 / 文件）→ 判定 → 分析 → 报告 → 教师复核 → 追问 → 打印。业务逻辑全部在 core/ 中。"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

import streamlit as st

from core.call_log import CallLog
from core.cloud import access_password, check_password, is_public
from core.config_loader import CONFIG
from core.image_prep import prepare_image, quality_warnings
from core.llm_client import LLMClient, LLMError
from core.pipeline import ask_followup, grade, recognize, run_branch
from core.print_report import open_print_dialog
from core.samples import list_samples
from core.scan_bridge import ScanError, find_naps2, scan
from core.schema import classify
from ui import theme, views

st.set_page_config(page_title="考场作文智能批改", page_icon=":material/auto_awesome:", layout="wide")
GENRES = ["议论文", "记叙文"]
METHODS = ["扫描", "拍摄", "文件"]


def _log():
    if "log" not in st.session_state:
        st.session_state.log = CallLog(CONFIG.path_of("logging.directory"))
    return st.session_state.log


def _review_path():
    directory = CONFIG.path_of("logging.directory")
    os.makedirs(directory, exist_ok=True)
    return os.path.join(directory, "review.jsonl")


def _record(result, action, detail):
    entry = {"time": views.now(), "action": action, "detail": detail}
    result["review"]["history"].append(entry)
    with open(_review_path(), "a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def clear_all():
    for sub in ("cache", "logs", "reports", "scan"):
        directory = os.path.join(ROOT, "data", sub)
        if os.path.isdir(directory):
            for name in os.listdir(directory):
                path = os.path.join(directory, name)
                if os.path.isfile(path):
                    os.remove(path)
    st.session_state.clear()


def load_sample(sample):
    st.session_state.title = sample.get("题目", "")
    st.session_state.essay = sample["essay"]
    st.session_state.ocr = None
    st.session_state.photo = None


def recognize_photo(jpeg, api_key, force_miss):
    ocr = recognize(jpeg, CONFIG, api_key=api_key, force_miss=force_miss, log=_log())
    st.session_state.ocr = ocr
    if ocr["essay"]:
        st.session_state.essay = ocr["essay"]
        if ocr["title"]:
            st.session_state.title = ocr["title"]


def do_scan():
    try:
        raw = scan(CONFIG)
    except ScanError as error:
        st.session_state.scan_error = str(error)
        return
    jpeg, info = prepare_image(raw, CONFIG)
    st.session_state.photo = {"jpeg": jpeg, "info": info, "source": "扫描"}
    st.session_state.ocr = None
    st.session_state.scan_error = ""


theme.inject()

PUBLIC = is_public()

# 公网访问口令门：未配置口令或本地模式直接放行
if access_password() and not st.session_state.get("authenticated"):
    st.markdown("### 访问验证")
    pwd = st.text_input("请输入访问口令", type="password", key="gate_pwd")
    if st.button("进入", type="primary"):
        if check_password(pwd):
            st.session_state.authenticated = True
            st.rerun()
        else:
            st.error("口令不正确，请重试。")
    st.stop()

with st.sidebar:
    theme.render_sidebar_brand("DeepSeek · %s" % CONFIG.get("llm.judge_model", ""))
    key_help = ("公网演示：请填入你自己的 DeepSeek API Key（仅本次会话使用，不写入服务器）"
                if PUBLIC else "留空则读取 .env 或环境变量 DEEPSEEK_API_KEY")
    api_key = st.text_input("DeepSeek API Key", type="password", help=key_help)
    client = LLMClient(api_key)
    if client.available():
        theme.status_line(True, "密钥已配置 · %s" % client.base_url, "")
    else:
        theme.status_line(False, "", "未配置密钥 · 离线模拟，照片无法识别")
    force_miss = st.toggle("强制不命中缓存", value=False)
    if st.button("清空本次会话全部数据", width="stretch"):
        st.session_state.confirm_clear = True
    if st.session_state.get("confirm_clear"):
        st.warning("将清除报告、日志、缓存、扫描件与打印文件，不可撤销。")
        if st.button("确认清空", type="primary"):
            clear_all()
            st.rerun()

theme.render_hero()
result = st.session_state.get("result")
has_photo = bool(st.session_state.get("photo"))
theme.render_stepper(3 if result else 1 if has_photo else 0)

with st.container(border=True):
    method = st.segmented_control("录入方式", METHODS, default=METHODS[0], label_visibility="collapsed",
                                  key="input_method", width="stretch")
    raw = None
    if method == "扫描":
        if PUBLIC:
            st.info("公网环境无法连接本机扫描仪，请改用「拍摄」或「文件」上传作文照片。")
        elif str(CONFIG.get("scan.backend", "naps2")) == "mock":
            st.caption("演示模式：扫描读取内置样例图片")
        elif find_naps2(CONFIG):
            st.caption("已检测到 NAPS2：%s" % find_naps2(CONFIG))
        else:
            st.warning("未检测到 NAPS2，请安装后使用扫描，或改用「拍摄 / 文件」。")
        if not PUBLIC:
            st.button("开始扫描", type="primary", icon=":material/print:", width="stretch", on_click=do_scan)
        if st.session_state.get("scan_error"):
            st.error(st.session_state.scan_error)
    elif method == "拍摄":
        camera = st.camera_input("对准作文纸拍摄", key="camera")
        if camera is not None:
            raw = camera.getvalue()
    else:
        uploaded = st.file_uploader("上传作文照片 / 扫描件（JPG / PNG / WebP）", type=["jpg", "jpeg", "png", "webp"])
        if uploaded is not None:
            raw = uploaded.getvalue()
    if raw is not None:
        jpeg, info = prepare_image(raw, CONFIG)
        st.session_state.photo = {"jpeg": jpeg, "info": info, "source": method}
        st.session_state.ocr = None

    photo = st.session_state.get("photo")
    if photo:
        left, right = st.columns([3, 2])
        with left:
            st.image(photo["jpeg"], caption="来源：%s" % photo["source"])
        with right:
            views.render_photo(photo["info"], quality_warnings(photo["info"], CONFIG))
            st.button("识别照片中的作文", type="primary", icon=":material/document_scanner:", width="stretch",
                      on_click=recognize_photo, args=(photo["jpeg"], api_key, force_miss))
            ocr = st.session_state.get("ocr")
            if ocr and ocr["degraded"]:
                st.error("照片识别失败：%s" % ocr["reason"])
                for sample in list_samples():
                    st.button("改用样例：%s" % sample.get("题目", ""), width="stretch", on_click=load_sample, args=(sample,))
            elif ocr:
                st.success("识别出 %d 段，请在下方校对" % ocr["paragraphs"])

with st.container(border=True):
    left, right = st.columns([1, 3])
    genre = left.selectbox("文体", GENRES, key="genre")
    title = right.text_input("作文题目", key="title", placeholder="例如：慢")
    ocr = st.session_state.get("ocr")
    if not (ocr and ocr["essay"]):
        ocr = None
    essay = st.text_area("识别结果（请校对，段落之间空一行）" if ocr else "作文正文（段落之间空一行）",
                         height=240, key="essay")
    if ocr and ocr["blank_ratio"] > 0.1:
        st.warning("识别结果中 %.0f%% 的字无法辨认，建议重拍或手动补全。" % (ocr["blank_ratio"] * 100))

    col_a, col_b = st.columns([1, 3])
    start = col_a.button("开始批改", type="primary", icon=":material/bolt:", width="stretch")
    with col_b:
        with st.popover("加载样例作文"):
            for sample in list_samples():
                st.button(sample.get("题目", ""), width="stretch", on_click=load_sample, args=(sample,))

if start:
    if not title.strip() or not essay.strip():
        st.error("请先填写作文题目与正文。")
    else:
        with st.status("批改中", expanded=True) as status:
            result = grade(title, essay, genre, CONFIG, api_key=api_key,
                           force_miss=force_miss, log=_log(), progress=status.write)
            status.update(label="批改完成", state="complete", expanded=False)
        result["photo"] = ocr
        st.session_state.result = result
        st.session_state.chat = []
        st.session_state.print_path = None

if result:
    views.render_report(result)
    with st.expander("脱敏对比"):
        views.render_desensitize(result)

    with st.container(border=True):
        st.markdown("#### 教师复核")
        inputs = result["inputs"]

        def on_confirm():
            result["review"]["status"] = "教师已确认"
            _record(result, "确认诊断", "教师确认系统推荐")

        def on_change_verdict(verdict):
            result["report"]["骨架判定"] = verdict
            result["report"]["骨架分类"] = classify(verdict)
            result["review"]["status"] = "教师已修改诊断"
            _record(result, "修改诊断", "骨架判定改为：%s" % verdict)

        def on_rerun(branch):
            outcome = run_branch(inputs["title"], inputs["essay"], inputs["genre"], branch,
                                 CONFIG, api_key=api_key, force_miss=force_miss, log=_log(),
                                 judge=result["judge"])
            result["report"] = outcome["report"]
            result["branch"] = branch
            result["degraded"] = outcome["degraded"]
            result["degrade_reason"] = outcome["degrade_reason"]
            result["source"] = outcome["source"]
            result["review"]["status"] = "教师已指定分支"
            _record(result, "指定分支", "按分支 %s 重新批改" % branch)

        def on_note(note):
            if note.strip():
                result["review"]["note"] = note
                _record(result, "批注", note)

        views.render_review(result, on_confirm, on_change_verdict, on_rerun, on_note)

    with st.container(border=True):
        st.markdown("#### 追问")
        views.render_chat(st.session_state.get("chat", []))
        question = st.chat_input("例如：为什么判定第 3 段跑题？")
        if question:
            st.chat_message("user").write(question)
            st.session_state.chat.append(("user", question))
            with st.chat_message("assistant"):
                try:
                    answer = st.write_stream(ask_followup(
                        result, question, CONFIG, api_key=api_key, log=_log(),
                        history=st.session_state.chat[:-1]))
                except LLMError as error:
                    st.error(str(error))
                    answer = ""
            st.session_state.chat.append(("assistant", answer))

    with st.container(border=True):
        views.render_print(result, lambda: st.session_state.update(
            print_path=open_print_dialog(result, CONFIG)), public=PUBLIC)

    with st.expander("调用日志"):
        views.render_log(_log())
