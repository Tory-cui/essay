"""报告结构与本地校验：所有输出先过这里，再做轻度补全。"""
VERDICTS = {"成立": "成立", "骨架成立": "成立",
            "勉强成立": "勉强成立", "勉强": "勉强成立",
            "缺失": "骨架缺失", "骨架缺失": "骨架缺失"}
BRANCH_OF = {"成立": "A", "勉强成立": "A", "骨架缺失": "C"}
BRANCH_NAMES = {"A": "文笔润色", "C": "骨架解析"}
VERDICT_OF_BRANCH = {"A": "成立", "C": "骨架缺失"}
MAX_PROBLEMS, MAX_POLISH, MAX_STEPS, MAX_OUTLINE = 3, 5, 6, 8


def classify(verdict):
    """二分类：成立与勉强成立都算有骨架，只有缺失算无骨架。"""
    return "无骨架" if VERDICTS.get(verdict, verdict) == "骨架缺失" else "有骨架"


def empty_report():
    return {
        "文体": "",
        "字数": 0,
        "骨架分类": "",
        "骨架判定": "",
        "判定置信度": 0.0,
        "判定证据": [],
        "问题": [],
        "润色": [],
        "重建方案": [],
        "示范提纲": [],
        "训练任务": "",
        "核心": "",
        "教师复核": "系统推荐，待教师终审",
    }


def report_schema(branch):
    """给模型看的精简结构：润色分支不带结构字段，结构分支不带润色字段，省输出 token。"""
    schema = {"问题": [{"名称": "", "证据": ""}]}
    if branch == "A":
        schema["润色"] = [{"原句": "", "改句": "", "理由": ""}]
    else:
        schema.update({"重建方案": [""], "示范提纲": [""], "训练任务": ""})
    schema["核心"] = ""
    return schema


def _text(value):
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (list, dict)):
        import json
        return json.dumps(value, ensure_ascii=False)
    return "" if value is None else str(value)


def _as_list(value):
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def normalize_judge(raw):
    raw = raw if isinstance(raw, dict) else {}
    verdict = VERDICTS.get(_text(raw.get("骨架判定结果")), "勉强成立")
    try:
        confidence = max(0.0, min(1.0, float(raw.get("判定置信度"))))
    except (TypeError, ValueError):
        confidence = 0.0
    return {
        "骨架分类": classify(verdict),
        "骨架判定": verdict,
        "判定置信度": round(confidence, 2),
        "判定证据": [_text(x).rstrip("。；; ") for x in _as_list(raw.get("判定证据"))[:3] if _text(x).strip()],
        "分支": BRANCH_OF[verdict],
    }


def _triple(item):
    if isinstance(item, dict):
        return _text(item.get("原句")), _text(item.get("改句")), _text(item.get("理由"))
    parts = [p.strip() for p in _text(item).replace("->", "→").split("→")]
    while len(parts) < 3:
        parts.append("")
    return tuple(parts[:3])


def _problems(items):
    problems = []
    for item in items:
        if isinstance(item, dict):
            problems.append({"名称": _text(item.get("名称"))[:8], "证据": _text(item.get("证据"))})
        else:
            problems.append({"名称": _text(item)[:8], "证据": ""})
    return problems


def validate_report(raw, branch):
    """返回（补全后的报告，修正说明列表）。轻度瑕疵本地补全，不触发重跑。"""
    raw = raw if isinstance(raw, dict) else {}
    report = empty_report()
    fixes = []
    items = _as_list(raw.get("问题"))
    report["问题"] = _problems(items[:MAX_PROBLEMS])
    if len(items) > MAX_PROBLEMS:
        fixes.append("问题超过 %d 条，已保留前 %d 条" % (MAX_PROBLEMS, MAX_PROBLEMS))
    report["核心"] = _text(raw.get("核心"))
    if branch == "A":
        polish = _as_list(raw.get("润色"))
        report["润色"] = [_triple(x) for x in polish[:MAX_POLISH]]
        if len(polish) > MAX_POLISH:
            fixes.append("润色超过 %d 条，已保留前 %d 条" % (MAX_POLISH, MAX_POLISH))
    else:
        report["重建方案"] = _as_list(raw.get("重建方案"))[:MAX_STEPS]
        report["示范提纲"] = _as_list(raw.get("示范提纲"))[:MAX_OUTLINE]
        report["训练任务"] = _text(raw.get("训练任务"))
        if not report["示范提纲"]:
            report["示范提纲"] = ["（模型未给出示范提纲，待教师补充）"]
            fixes.append("缺示范提纲，已占位提示")
        if not report["训练任务"]:
            report["训练任务"] = "请你依据示范提纲重新列一份提纲，并标注立意与每段功能。"
            fixes.append("缺训练任务，已补默认任务")
    report["教师复核"] = "系统推荐，待教师终审"
    return report, fixes
