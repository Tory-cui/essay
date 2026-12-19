"""界面主题：深色高科技风格的 CSS 注入与通用渲染组件（标题区、流程步骤、指标卡、徽标）。"""
import html

import streamlit as st

CSS = """<style>
html, body, .stApp { color: #e5e9f2; font-family: "Inter", "PingFang SC", "Microsoft YaHei", sans-serif; }
.stApp { background: radial-gradient(900px 500px at 0% -10%, rgba(34,211,238,.22), transparent 60%),
         radial-gradient(900px 500px at 100% 0%, rgba(139,92,246,.22), transparent 60%),
         linear-gradient(180deg, #0b1020 0%, #0d1226 100%); }
.block-container { max-width: 1180px; padding-top: 2.2rem; padding-bottom: 3rem; }
[data-testid="stSidebar"] { background: rgba(9,13,26,.92); border-right: 1px solid rgba(255,255,255,.08); }
[data-testid="stSidebar"] * { color: #c9d2e6; }
[data-testid="stSidebarContent"] { padding-top: 1.2rem; }
.hero { padding: 6px 4px 18px; }
.hero-eyebrow { font-size: .78rem; letter-spacing: .22em; color: #22d3ee; font-weight: 600; }
.hero-title { font-size: 2.3rem; font-weight: 800; margin: 6px 0; letter-spacing: .02em;
              background: linear-gradient(90deg, #e5e9f2 0%, #22d3ee 55%, #a78bfa 100%);
              -webkit-background-clip: text; background-clip: text; color: transparent; }
.hero-sub { color: #94a0bc; font-size: .98rem; margin: 0; }
.stepper { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin: 6px 0 26px; }
.step { background: rgba(255,255,255,.035); border: 1px solid rgba(255,255,255,.08); border-radius: 14px;
        padding: 12px 14px; position: relative; overflow: hidden; }
.step-no { font-size: .72rem; font-weight: 700; color: #5b6a8c; letter-spacing: .1em; }
.step-name { font-size: 1rem; font-weight: 700; color: #c9d2e6; margin-top: 2px; }
.step-desc { font-size: .78rem; color: #7f8cab; }
.step.active { border-color: rgba(34,211,238,.6); background: linear-gradient(135deg, rgba(34,211,238,.14), rgba(139,92,246,.1));
               box-shadow: 0 0 24px rgba(34,211,238,.15); }
.step.active .step-no, .step.active .step-name { color: #22d3ee; }
.step.done { border-color: rgba(52,211,153,.35); }
.step.done .step-no { color: #34d399; }
[data-testid="stVerticalBlockBorderWrapper"] { background: rgba(255,255,255,.03); border: 1px solid rgba(255,255,255,.1);
                                              border-radius: 18px; padding: 6px 12px 12px; box-shadow: 0 10px 40px rgba(0,0,0,.25); }
h3, h4 { color: #eef2fb; letter-spacing: .01em; }
.stButton > button { border-radius: 10px; font-weight: 600; }
.stButton > button[kind="primary"] { background: linear-gradient(90deg, #0ea5e9, #7c3aed); border: none;
                                     box-shadow: 0 6px 20px rgba(14,165,233,.3); }
.stButton > button[kind="primary"]:hover { background: linear-gradient(90deg, #38bdf8, #8b5cf6); }
.stTextInput input, .stTextArea textarea { background: rgba(255,255,255,.04); border: 1px solid rgba(255,255,255,.12);
                                           border-radius: 10px; color: #eef2fb; }
[data-baseweb="select"] > div { background: rgba(255,255,255,.04); border-color: rgba(255,255,255,.12); border-radius: 10px; color: #eef2fb; }
[data-baseweb="select"] svg { color: #22d3ee; }
.stTabs [data-baseweb="tab-list"] { gap: 4px; background: rgba(255,255,255,.04); border-radius: 12px; padding: 4px; }
.stTabs [data-baseweb="tab"] { border-radius: 10px; font-weight: 600; padding: 6px 14px; }
.stTabs [aria-selected="true"] { background: linear-gradient(90deg, rgba(34,211,238,.22), rgba(139,92,246,.22)); color: #eef2fb; }
.stTabs [aria-selected="true"] svg { color: #22d3ee; }
[data-testid="stMetric"] { background: rgba(255,255,255,.035); border: 1px solid rgba(255,255,255,.08); border-radius: 14px; padding: 12px 16px; }
[data-testid="stMetricLabel"] { color: #8e9ab8; }
[data-testid="stMetricValue"] { color: #eef2fb; font-weight: 700; }
[data-testid="stChatMessage"] { background: rgba(255,255,255,.04); border: 1px solid rgba(255,255,255,.08); border-radius: 14px; padding: 12px 16px; }
[data-testid="stAlert"] { border-radius: 12px; }
.stExpander { border-radius: 12px; }
hr { border-color: rgba(255,255,255,.1); }
.side-brand { display: flex; align-items: center; gap: 10px; margin-bottom: 14px; }
.side-logo { width: 40px; height: 40px; border-radius: 12px; background: linear-gradient(135deg, #22d3ee, #8b5cf6);
             display: flex; align-items: center; justify-content: center; font-weight: 800; color: #0b1020; font-size: .8rem; }
.side-name { font-weight: 700; color: #eef2fb; }
.side-sub { font-size: .75rem; color: #8e9ab8; }
.status-dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 6px; }
.status-on { background: #34d399; box-shadow: 0 0 10px #34d399; }
.status-off { background: #f59e0b; box-shadow: 0 0 10px #f59e0b; }
.verdict { display: flex; align-items: center; gap: 14px; background: rgba(255,255,255,.035); border: 1px solid rgba(255,255,255,.1);
           border-radius: 16px; padding: 14px 18px; margin: 6px 0 10px; flex-wrap: wrap; }
.verdict-text { color: #9aa6c4; font-size: .95rem; }
.verdict-text b { color: #eef2fb; }
.badge { display: inline-block; padding: 4px 14px; border-radius: 999px; font-weight: 800; font-size: .95rem; }
.badge-yes { background: rgba(52,211,153,.15); color: #34d399; border: 1px solid rgba(52,211,153,.4); }
.badge-no { background: rgba(244,114,182,.15); color: #f472b6; border: 1px solid rgba(244,114,182,.4); }
.rpt { border: 1px solid rgba(255,255,255,.14); border-radius: 16px; padding: 18px 22px; background: rgba(255,255,255,.035); margin-bottom: 10px; }
.rpt-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; padding-bottom: 12px; border-bottom: 1px solid rgba(255,255,255,.1); }
.rpt-sub { color: #9aa6c4; font-size: .92rem; margin-left: 8px; }
.rpt-sub b { color: #eef2fb; }
.rpt-sec { margin-top: 14px; }
.rpt-sec-title { font-weight: 800; color: #22d3ee; font-size: 1.02rem; margin-bottom: 8px; letter-spacing: .04em; }
.rpt-problem { display: flex; gap: 12px; padding: 8px 12px; border-left: 3px solid #f472b6; background: rgba(244,114,182,.07); border-radius: 8px; margin-bottom: 6px; }
.rpt-problem b { color: #eef2fb; white-space: nowrap; }
.rpt-problem span { color: #b7c1d8; font-size: .93rem; }
.rpt-table { width: 100%; border-collapse: collapse; font-size: .93rem; }
.rpt-table th { text-align: left; color: #8e9ab8; font-weight: 600; padding: 6px 8px; border-bottom: 1px solid rgba(255,255,255,.14); }
.rpt-table td { padding: 6px 8px; border-bottom: 1px solid rgba(255,255,255,.06); color: #dfe5f1; vertical-align: top; }
.rpt-list { margin: 0 0 6px 20px; padding: 0; }
.rpt-list li { color: #dfe5f1; margin-bottom: 3px; }
.rpt-label { font-weight: 700; color: #cbd3e6; margin-top: 8px; }
.rpt-text { color: #dfe5f1; }
.rpt-core { margin-top: 16px; padding: 12px 16px; border-radius: 12px; font-size: 1.05rem; font-weight: 700; color: #eef2fb;
            background: linear-gradient(90deg, rgba(34,211,238,.16), rgba(139,92,246,.16)); border: 1px solid rgba(34,211,238,.4); }
.rpt-evidence { margin-top: 10px; color: #7f8cab; font-size: .82rem; }
@media (max-width: 900px) { .stepper { grid-template-columns: repeat(2, 1fr); } }
</style>"""

STEPS = [("01", "录入", "扫描 / 拍摄 / 文件"), ("02", "判定", "有骨架 / 无骨架"),
         ("03", "分析", "润色文笔 / 解析结构"), ("04", "报告", "问题 → 方法 → 核心")]


def inject():
    st.markdown(CSS, unsafe_allow_html=True)


def render_hero():
    st.markdown("""<div class="hero">
  <div class="hero-eyebrow">AI GRADING ENGINE · 高中议论文 / 记叙文</div>
  <h1 class="hero-title">考场作文智能批改系统</h1>
</div>""", unsafe_allow_html=True)


def render_stepper(active):
    cells = []
    for i, (no, name, desc) in enumerate(STEPS):
        state = "active" if i == active else "done" if i < active else ""
        cells.append('<div class="step %s"><div class="step-no">%s</div><div class="step-name">%s</div>'
                     '<div class="step-desc">%s</div></div>' % (state, no, name, desc))
    st.markdown('<div class="stepper">%s</div>' % "".join(cells), unsafe_allow_html=True)


def badge(text, kind="yes"):
    return '<span class="badge badge-%s">%s</span>' % (kind, html.escape(str(text)))


def verdict_banner(kind, detail_html):
    st.markdown('<div class="verdict">%s<span class="verdict-text">%s</span></div>'
                % (badge("有骨架" if kind == "yes" else "无骨架", kind), detail_html), unsafe_allow_html=True)


def render_sidebar_brand(subtitle):
    st.markdown("""<div class="side-brand"><div class="side-logo">AI</div>
<div><div class="side-name">智评 · 批改引擎</div><div class="side-sub">%s</div></div></div>"""
                % html.escape(subtitle), unsafe_allow_html=True)


def status_line(ok, ok_text, bad_text):
    st.markdown('<span class="status-dot %s"></span>%s' % ("on" if ok else "off", ok_text if ok else bad_text),
                unsafe_allow_html=True)
