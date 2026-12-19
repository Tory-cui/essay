# 第 1 步 · 整体设计方案（未写代码，待确认后进入第 2 步）

> 项目：中学语文考场作文智能批改 Demo
> 定位：教师主导的教学助教 —— 先骨架后文笔，先考场生存后文学审美。

## 0. 环境实测与选型结论（2026-12-19 本机实测）

| 项 | 结果 | 决定 |
|---|---|---|
| Python | 命令行里的 `python` 是 WorkBuddy 自带的精简 3.13（没装包）；**项目实际使用 `D:\python\python.exe`（3.14.7，即 `py -3.14`）** | 启动脚本用 `py -3.14 -m streamlit run app.py` |
| 已装库（3.14 环境） | streamlit 1.66.1、pillow、numpy、requests、uvicorn | 界面用 Streamlit，图像用 Pillow+NumPy |
| 缺失 | pyyaml / opencv / fastapi | **目前零安装**：配置读取有 pyyaml 就用、没有则走内置解析；opencv 用 Pillow+NumPy 替代；fastapi 不需要（Streamlit 自带服务） |

## 1. 整体架构（四层 + 横切支撑）

```
┌─ 界面层（Streamlit 单页）────────────────────────────┐
│ 入口区 │ 扫描识别区 │ 结果区 │ 教师复核区 │ 日志参数区 │
└──────────────┬───────────────────────────────────┘
┌─ 编排层 ──────▼───────────────────────────────────┐
│ 文本通道流水线 │ 图像通道流水线 │ 状态机·早退出·降级 │ 调用日志留痕 │
└──────────────┬───────────────────────────────────┘
┌─ 能力模块层（纯本地）────────────────────────────────┐
│ 本地脱敏引擎 │ 质检·预处理·版面(Pillow+NumPy)        │
│ 骨架安检·分支批改(prompts.py) │ 多级缓存·Schema校验  │
└──────────────┬───────────────────────────────────┘
┌─ 模型与硬件接入层（全部可降级）──────────────────────┐
│ LLM客户端(OpenAI兼容·两段式) │ 模拟Provider(离线兜底) │
│ OCR可插拔(mock→真实) │ NAPS2扫描桥(真扫/模拟切换)    │
└───────────────────────────────────────────────────┘
横切支撑：config.yaml（全局参数·热生效） + data/（缓存·日志·留痕·一键清空）
```

**关键机制**

- **两段式调用**：第一次 = 骨架判定（judge_model，短提示词、短输出、超时 25s）；解析后按分支加载 prompts.py 中对应提示词做第二次调用（branch_model，超时 40s）。
- **降级链**：无 Key / 超时 / 报错 → 自动切"模拟 Provider"，用内置预设结果继续跑，界面标注"降级模式"；判定置信度 <0.75 → 保守归分支 B。
- **多级缓存**：键 = sha256(内容)+版本号+类型，五级（预处理/版面/OCR 文本/骨架判定/完整报告），页面有"强制不命中缓存"开关。
- **状态机早退出**：质检不合格、低置信识别直接分流，不进后续，不浪费调用。
- **铁律落地**：顺序锁定在 pipeline 编排里写死；分支 C 强制 润色.放行=false 且给示范提纲；所有报告末尾"系统推荐，待教师终审"；硬伤四件套由 Schema 校验强制（缺字段本地补全，严重异常重跑 1 次）。

## 2. 项目目录结构

```
essay_grader/
├── app.py                  # Streamlit 入口（五区布局 + 状态进度条 + 一键清空）
├── run.bat                 # Windows 启动脚本
├── requirements.txt
├── .env.example            # LLM_API_KEY=（真实密钥放 .env，绝不写死在代码）
├── config.yaml             # 全部阈值/开关/超时集中在此，可现场改
├── prompts.py              # 判定 + 分支A/B/C + 质检复核提示词（可单独修改）
├── core/
│   ├── config_loader.py    # 配置加载 + 热生效（mtime 检测）
│   ├── llm_client.py       # OpenAI 兼容调用：超时/重试(≤1)/降级开关
│   ├── mock_provider.py    # 离线模拟结果（三分支各一份预设 + 3 篇样例报告）
│   ├── desensitizer.py     # 本地脱敏（正则替换姓名/学校/学号/班级，留前后对照）
│   ├── schema.py           # 报告 JSON Schema 校验 + 轻度瑕疵本地补全
│   ├── cache.py            # 五级缓存（内容哈希+版本号+开关+强制不命中）
│   ├── judge.py            # 两段式第一段：骨架判定
│   ├── branches.py         # 两段式第二段：A/B/C 分支批改
│   ├── pipeline.py         # 文本通道编排 + 状态机推进
│   └── statemachine.py     # 状态枚举与流转记录（供日志区展示）
├── image_pipeline/
│   ├── quality.py          # 质检：拉普拉斯方差(模糊)/亮度/倾斜/空白（Pillow+NumPy）
│   ├── preprocess.py       # 三档预处理：轻量/标准/增强；低置信自动升档重跑一次
│   ├── layout.py           # 简易版面解析：投影切分行块 → 文本块 bbox
│   ├── ocr_base.py         # OCR 可插拔接口（抽象基类）
│   ├── mock_ocr.py         # 内置模拟识别（带置信度与 bbox）
│   ├── http_ocr.py         # 真实 OCR（OpenAI 兼容视觉接口，预留）
│   ├── naps2_bridge.py     # NAPS2 命令行桥接 + 模拟扫描开关
│   └── image_flow.py       # 图像通道编排 + 置信度分流
├── ui/
│   ├── tabs_text.py        # 入口区：粘贴文本一键批改
│   ├── tabs_image.py       # 扫描识别区 + 人工校对台（原图/预处理图/文本块/置信度）
│   ├── tabs_report.py      # 结果区：骨架安检五问/硬伤/重建/润色/迁移骨架，分支C加提纲
│   ├── tabs_review.py      # 教师复核区：确认/修改/指定分支/批注 + 留痕日志
│   ├── tabs_log.py         # 日志与参数区：耗时/模型/缓存命中/阈值面板
│   └── diag_card.py        # 《作文范式诊断卡》可打印 HTML（脱敏水印+待终审字样）
├── samples/
│   ├── essays/             # 骨架成立/勉强成立/缺失 各1篇 + 备用手卡2篇
│   └── reports/            # 三篇对应完整预设报告（降级模式直接用）
├── data/                   # 运行时数据（缓存/日志/上传件），一键清空的目标
└── docs/
    ├── STEP1_设计方案.md
    ├── 演示脚本.md          # 第 6 步
    ├── 降级说明.md          # 第 6 步
    └── 故障排练清单.md      # 第 6 步
```

## 3. config.yaml 全部字段（含注释）

```yaml
app:
  title: "中学语文考场作文智能批改 Demo"
  host: "localhost"
  port: 8501

llm:
  base_url: "https://api.deepseek.com/v1"   # OpenAI 兼容
  api_key: ""                               # 留空=自动进入离线模拟模式；建议用 .env 覆盖
  judge_model: "deepseek-chat"              # 第一段：骨架判定（快、便宜）
  branch_model: "deepseek-chat"             # 第二段：分支批改（可换更强模型）
  temperature: { judge: 0.2, branch: 0.4 }
  max_tokens:   { judge: 600, branch: 2500 }
  timeout_seconds: { judge: 25, branch: 40 }
  max_retry: 1                              # 严重异常最多重跑 1 次
  mode: "quick"                             # quick | fine（精批，按需点击触发）
  enable_full_analysis: true                # 是否启用全文分析（省 token 开关）

privacy:
  anonymize_before_llm: true                # 送模型前强制脱敏
  show_before_after: true                   # 页面展示脱敏前/后高亮对比
  collect_student_samples: false            # 入库采集，默认关闭，需单独授权
  session_data_dir: "data/session"

image:
  acquisition:
    allow_upload: true
    scan_backend: "mock"                    # real | mock（扫描仪故障一键切换）
    naps2_cli: "naps2"                      # NAPS2 CLI 可执行文件路径
    naps2_profile: "作文扫描"
    scan_output_dir: "data/scan"
    scan_timeout_seconds: 30
  quality:                                  # 质检快速粗筛（本地亚秒级）
    blur_lap_var_min: 60.0                  # 拉普拉斯方差低于此=模糊
    brightness_min: 70
    brightness_max: 220
    tilt_max_deg: 6.0
    content_ratio_min: 0.02                 # 有效内容占比，低于=空白页
  preprocess:
    default_tier: "light"                   # light | standard | enhanced
    upgrade_on_low_confidence: true         # 轻量置信度差→自动升档重跑一次
  ocr:
    provider: "mock"                        # mock | http（真实接口可插拔）
    http_base_url: ""
    http_api_key: ""
    http_model: ""
    timeout_seconds: 20
  confidence:                               # 置信度分流（阈值滑块可现场调）
    auto_pass: 0.82                         # ≥0.82 自动放行
    manual_review: 0.60                     # 0.60~0.81 人工校对；<0.60 人工录入

cache:
  enabled: true
  directory: "data/cache"
  versions: { preprocess: "v1", layout: "v1", ocr: "v1", judge: "v1", report: "v1" }
  ttl_hours: 72
  force_miss: false                         # 页面【强制不命中缓存】按钮可临时置 true

pipeline:
  stage_timeouts:                           # 分层超时（实测后调整）
    quality: 10
    preprocess: 10
    recognize: 20
    judge: 25
    branch: 40
  degrade_on_timeout: true                  # 超时不卡死，转降级分支

ui:
  panel: { mode: "realtime", preprocess_tier: "light", quick_mode: true }
  show_logs: true
  watermark: "系统推荐，待教师终审"

samples:
  preload_warmup: true                      # 启动用样例跑一遍，防冷启动
  backup_essay_count: 2                     # 备用手卡篇数

logging:
  call_log: true                            # 记录耗时/模型/缓存命中/是否降级
  file: "data/logs/calls.jsonl"
```

## 4. 状态机说明

状态全集（枚举定义在 `core/statemachine.py`，每次流转写入留痕日志）：

```
待输入 → 已采集 → 质检通过 / 质检退回 → 预处理中 → 版面解析中 → 识别完成
  ├─ 高置信(≥0.82) ────────────────→ 待脱敏
  ├─ 中置信(0.60~0.81) → 待人工校对 → 校对完成 → 待脱敏
  └─ 低置信(<0.60)     → 待人工录入 → 录入完成 → 待脱敏
待脱敏 → 脱敏完成 → 骨架判定中 → 分支路由
  ├─ A 深度批改中（骨架成立）
  ├─ B 骨架修复+批改中（勉强成立，含置信度<0.75 的保守归入）
  └─ C 骨架学习与提纲训练中（缺失，润色.放行=false）
→ 待教师复核 → 已完成；任一环节超时/报错 → 走降级路径 → 已降级（界面标注"降级模式"）
```

要点：

1. **文本通道旁路**：粘贴文本直达"待脱敏"，跳过采集/质检/预处理/版面/识别五步，状态机同套枚举。
2. **早退出**：质检退回 → 提示重扫/重传并回到"已采集"，不进后续；低置信 → 人工录入，不进自动批改。
3. **降级不是失败态**：任何环节超时/无 Key/报错，状态机把当前产物交给模拟 Provider 接力，最终仍走到"待教师复核"，只是标注"已降级"。
4. **教师复核是唯一终审**：复核动作（确认/修改诊断/手动指定分支/批注）全部写入留痕日志后才能进入"已完成"。

## 5. 需要你确认的事项

1. 选型确认：Streamlit + Pillow/NumPy，补装 `pip install pyyaml`（第 2 步开工前执行，我可代跑）。
2. DeepSeek 配置是否现在就填？（不填也能全程演示——自动走离线模拟模式）
3. 以上目录与 config 字段有无要增删？确认后进入第 2 步【文本通道全链路】。
