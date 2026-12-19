"""本地脱敏：送模型之前把姓名、学校、班级、学号替换为匿名标记。
返回（脱敏后文本，替换记录列表）。替换记录用于页面高亮对比。"""
import re

# 新增脱敏规则时在此追加：(标记名, 正则)。带分组时只替换分组内容。
PATTERNS = [
    ("学号", re.compile(r"(?:学号|考号)\s*[:：]?\s*[A-Za-z0-9\-]{3,}")),
    ("班级", re.compile(r"(?:初|高)[一二三四五六七八九\d]{1,2}\s*[（(]?\s*\d{1,2}\s*[)）]?\s*班")),
    ("学校", re.compile(
        r"[\u4e00-\u9fa5A-Za-z0-9]{1,10}(?:第[一二三四五六七八九十]+中学|实验中学|外国语学校|"
        r"附属中学|高级中学|初级中学|中学|一中|二中|三中)(?![生时岁活期])")),
    ("姓名", re.compile(r"(?:我叫|姓名\s*[:：]?|作者\s*[:：]?|署名\s*[:：]?)\s*([\u4e00-\u9fa5]{2,4})")),
]

# 这些前缀加“中学”是普通词组（如“我的中学生活”），不是校名。
GENERIC_PREFIX = {"我的", "走进", "回忆", "那年", "难忘", "回到", "离开"}


def desensitize(text):
    counters = {}
    replacements = []
    result = text
    for label, pattern in PATTERNS:
        result = pattern.sub(_make_swap(label, counters, replacements), result)
    return result, replacements


def _make_swap(label, counters, replacements):
    def swap(match):
        if label == "学校":
            prefix = match.group(0)[:-2]
            if prefix in GENERIC_PREFIX:
                return match.group(0)
        span = match.span(1) if match.lastindex else match.span()
        if span[1] == span[0]:
            return match.group(0)
        original = match.string[span[0]:span[1]]
        counters[label] = counters.get(label, 0) + 1
        token = "〔%s%d〕" % (label, counters[label])
        replacements.append((original, token))
        return match.string[match.start():span[0]] + token + match.string[span[1]:match.end()]

    return swap
