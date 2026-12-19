"""全部提示词集中在此，可单独修改，不影响其他代码。"""
import json

from core.schema import report_schema

GENRE_RULES = {
    "议论文": "本文是高中议论文：看观点—材料—分析—结论是否咬合，有无只叙不议、分论点同层重复。",
    "记叙文": "本文是高中记叙文：看事件推进是否完整、细节是否真实、结尾是否强行升华。",
}

JUDGE_PROMPT = """你是高中作文骨架判定专家。输入作文题目与正文，只能输出合法 JSON，不要任何额外文字。
三选一：成立 / 勉强成立 / 缺失。
判据：成立=立意明确且扣题、结构清晰、段落各有功能、首尾呼应（允许小瑕疵）；勉强=立意有但摇摆、某段跑偏或重复、段间衔接弱；缺失=无清晰立意或严重偏题、看不出推进结构、段落大多没有功能。
{genre_rule}
输出 JSON 键固定为：骨架判定结果、判定置信度、判定证据。
骨架判定结果只能取：成立 / 勉强成立 / 缺失。判定置信度为 0~1 的小数。判定证据为不超过 3 条的字符串数组，每条引用原文并注明段号。
题目：{title}
正文：
{essay}"""

COMMON_RULES = """通用规则：
- 只输出一个合法 JSON 对象，键名与下方结构完全一致，不要增减顶层键，不要输出 JSON 以外的文字。
- 输出紧凑的单行 JSON：不要缩进、不要换行、不要空格。
- 问题最多 3 条，按重要程度排序。每条包含：名称（四字以内、可训练的具体毛病，如 用词空泛 / 句式单调 / 立意不明 / 推进断裂）、证据（引用原文并注明段号）。
- 禁止"语言平淡""内容空洞""需要多读多写"这类没有落点的空话；禁止长段赏析与抒情。
- 核心为一句话（40 字以内），直接点明这篇作文最该改的一件事。
{genre_rule}

输出结构如下（把空值填满，数组按需增减条目）：
{schema}"""

BRANCH_PROMPTS = {
    "A": """已知：这篇作文有骨架，结构不需要动。你是考场作文润色专家，只处理文笔：禁止分析结构、禁止估档、禁止新增论点或调换段落。
依次输出：
① 问题：文笔层面最值得改的 2~3 处。
② 润色：针对上述问题给出 3~5 条改法，每条"原句→改句→理由"，只动表皮，保留学生语言个性。
③ 核心：一句话。
{common}

题目：{title}
正文：
{essay}""",
    "C": """已知：这篇作文无骨架。你是作文结构教学专家，只诊断和重建结构：禁止润色、禁止辞藻赏析、禁止估档。
依次输出：
① 问题：最核心的 1~2 个骨架病根。
② 重建方案：按段给出可操作步骤（字符串数组，每条"第N段：做什么"）；示范提纲：适配本题的提纲（字符串数组：立意 + 每段功能）；训练任务：一句话，让学生自己重列提纲。
③ 核心：一句话。
{common}

题目：{title}
正文：
{essay}""",
}

OCR_PROMPT = """你是一名严谨的中文手写稿录入员。图片是一篇中学生考场作文的照片，可能是手写稿，也可能有多页或裁切不完整。请逐字识别，只输出合法 JSON，不要任何额外文字。
规则：
- 忠于原文：不改错别字、不润色、不补写、不调整语序；原文的标点照抄。
- 段落：按原文自然段顺序，每个自然段一个字符串元素；不要合并、拆分或调换段落。
- 看不清的字用"□"占位；整行看不清就写一整行"□"。
- 忽略页码、姓名、学校、分数、教师批注和红笔痕迹，不要录入。
- 图片里找不到作文时，段落返回空数组，并在备注里说明原因。
输出 JSON 键固定为：题目（字符串，看不出时为空字符串）、段落（字符串数组）、备注（字符串）。"""

FOLLOWUP_SYSTEM = """你是高中作文批改助手，正在与老师或学生围绕同一篇作文的批改结果对话。
只能依据作文原文和批改结果回答，不得编造原文没有的内容；引用原文时注明段号。
回答用中文，控制在 200 字以内，直接给出判断和依据，不要重复整份报告。
文体：{genre}
题目：{title}
作文原文：
{essay}
批改结果（JSON）：
{report}"""


def _rule(genre):
    return GENRE_RULES.get(genre, GENRE_RULES["议论文"])


def build_judge_prompt(title, essay, genre):
    return JUDGE_PROMPT.format(genre_rule=_rule(genre), title=title.strip(), essay=essay.strip())


def build_branch_prompt(branch, title, essay, genre):
    schema = json.dumps(report_schema(branch), ensure_ascii=False, separators=(",", ":"))
    return BRANCH_PROMPTS[branch].format(
        common=COMMON_RULES.format(genre_rule=_rule(genre), schema=schema),
        title=title.strip(), essay=essay.strip())


def build_followup_prompt(result):
    return FOLLOWUP_SYSTEM.format(
        genre=result["inputs"]["genre"], title=result["inputs"]["title"],
        essay=result["anonymized"], report=json.dumps(result["report"], ensure_ascii=False))
