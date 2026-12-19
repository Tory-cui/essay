"""离线模拟 Provider：没有 API Key、超时或报错时用它顶上，保证演示不中断。
它是基于规则的本地启发式，只用于跑通流程，界面会明确标注"离线模拟"。"""
import re

CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩"


def _paragraphs(essay):
    return [p.strip() for p in re.split(r"\n+", essay.strip()) if p.strip()]


def _grams(text):
    clean = re.sub(r"[\s\W]+", "", text)
    return {clean[i:i + 2] for i in range(len(clean) - 1)}


def _overlap(a, b):
    left, right = _grams(a), _grams(b)
    return len(left & right) / max(1, len(left | right))


def _core_title(title):
    return re.sub(r"[《》「」“”\"\s，,。！？!?]", "", title or "")


def _topic_word(title):
    """扣题统计用的话题词：短标题用全称，长标题取末两字（如“那一次我读懂了坚持”→“坚持”）。"""
    core = _core_title(title)
    return core if len(core) <= 3 else core[-2:]


def _echo(first, last):
    """首尾咬合度：尾段用字中有多少在首段出现过。"""
    if not last:
        return 0.0
    return len(set(last) & set(first)) / len(set(last))


def _clip(paragraph, size=28):
    return paragraph if len(paragraph) <= size else paragraph[:size] + "……"


def _stats(title, essay):
    paragraphs = _paragraphs(essay)
    topic = _topic_word(title)
    return {
        "paragraphs": paragraphs,
        "count": len(re.sub(r"\s", "", essay)),
        "topic": topic,
        "hits": essay.count(topic) if topic else 0,
        "cohesive": sum(topic in p for p in paragraphs) if topic else 0,
        "echo": _echo(paragraphs[0], paragraphs[-1]) if len(paragraphs) > 1 else 0.0,
    }


def _verdict_of(stats):
    if len(stats["paragraphs"]) < 3 or stats["count"] < 150 or stats["cohesive"] <= 1:
        return "骨架缺失", 0.82
    if len(stats["paragraphs"]) >= 5 and stats["hits"] >= 5 and stats["cohesive"] >= 4:
        return "成立", 0.84
    return "勉强成立", 0.80


def judge_heuristic(title, essay):
    """规则判定：段落太少/太短/只有末段提到话题 → 缺失；多处扣题且段落充足 → 成立；其余勉强成立。"""
    stats = _stats(title, essay)
    verdict, confidence = _verdict_of(stats)
    evidence = [
        "全文 %d 段、约 %d 字（模拟统计）" % (len(stats["paragraphs"]), stats["count"]),
        "话题词“%s”在正文出现 %d 次，覆盖 %d/%d 段（模拟统计）" % (
            stats["topic"], stats["hits"], stats["cohesive"], len(stats["paragraphs"])),
        "尾段用字有 %.0f%% 在首段出现过（模拟统计）" % (stats["echo"] * 100),
    ]
    return {"骨架判定结果": verdict, "判定置信度": confidence, "判定证据": evidence}


def report_heuristic(title, essay, genre, verdict):
    stats = _stats(title, essay)
    paragraphs, total = stats["paragraphs"], len(stats["paragraphs"])
    topic = stats["topic"]

    if verdict == "骨架缺失":
        problems = [{"名称": "立意不明", "证据": "话题词“%s”只覆盖 %d/%d 段（模拟）" % (topic, stats["cohesive"], total)}]
        if total < 3:
            problems.append({"名称": "推进断裂", "证据": "全文只有 %d 段（模拟）" % total})
        narrative = genre == "记叙文"
        outline = (["立意：通过一件事写出一个明确的感受或道理", "第1段 开头：交代事件与感受", "第2段 起因：事情怎么开始",
                    "第3段 经过：具体动作、对话细节", "第4段 转折：事情出现变化", "第5段 结尾：回到事件本身，不强行升华"]
                   if narrative else
                   ["立意：围绕题目亮出一个明确判断", "第1段 点题：一句话亮出中心论点", "第2段 分论点一：事例 + 分析",
                    "第3段 分论点二：比前者更深一层", "第4段 辨析：回应可能的反例", "第5段 收束：回到中心，不另起新话题"])
        rebuild = (["第1段：用一句话交代事件和你的感受", "第2段：写清事情的起因", "第3段：用动作和对话把经过写具体",
                    "第4段：写出转折", "第5段：回到事件本身收尾，不喊口号"] if narrative else
                   ["第1段：段首一句话亮出中心论点", "第2段：分论点一 + 事例 + 分析", "第3段：分论点二，比第一层更深",
                    "第4段：回应一个反例", "第5段：回到开头论点收束"])
        return {
            "文体": genre,
            "问题": problems,
            "重建方案": rebuild,
            "示范提纲": outline,
            "训练任务": "请你依据示范提纲重新列一份提纲，并标注立意与每段功能。",
            "核心": "先补立意和每段功能，再谈文笔。",
            "教师复核": "系统推荐，待教师终审",
        }

    problems = [{"名称": "用词空泛", "证据": "第%d段：“%s”（模拟）" % (min(2, total), _clip(paragraphs[min(1, total - 1)], 20))}]
    polish = []
    swap = {"很": "十分", "非常": "格外", "许多": "不少", "特别": "尤其"}
    for paragraph in paragraphs:
        for old, new in swap.items():
            if old in paragraph and len(polish) < 3:
                sentence = re.split(r"[。！？]", paragraph)[0]
                polish.append("%s→%s→换一个更具体的程度词" % (sentence, sentence.replace(old, new, 1)))
                break
    for paragraph in paragraphs:
        for sentence in re.split(r"(?<=[。！？])", paragraph):
            if sentence.count("，") >= 3 and len(polish) < 5:
                polish.append("%s→%s→拆长句，让阅卷老师一眼读完" % (sentence.strip(), sentence.replace("，", "。", 1).strip()))
    if len(polish) < 5:
        polish.append("%s→（补一个具体的时间、动作或对话）→化抽象为具体，只给示范不代写"
                      % _clip(paragraphs[min(1, total - 1)], 16))
    return {
        "文体": genre,
        "问题": problems,
        "润色": polish,
        "核心": "结构已过关，把空泛的词换成具体的画面。",
        "教师复核": "系统推荐，待教师终审",
    }
