"""批改流水线：照片识别（可选）→ 本地脱敏 → 骨架判定 → 有骨架只润色 / 无骨架只解析结构 → 本地校验。
每一步都先试大模型，失败则改用离线模拟并记录降级原因，保证流程跑完。"""
import hashlib
import json
import os
import re
import time

from core import mock_provider
from core.call_log import Timer
from core.desensitizer import desensitize
from core.llm_client import LLMClient, LLMError
from core.schema import BRANCH_NAMES, VERDICT_OF_BRANCH, classify, empty_report, normalize_judge, validate_report
from prompts import build_branch_prompt, build_followup_prompt, build_judge_prompt, OCR_PROMPT

CACHE_VERSION = "v1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class _NullLog:
    def add(self, *args, **kwargs):
        pass


def count_words(text):
    return len(re.sub(r"\s", "", text))


class _Cache:
    """按内容哈希落盘的缓存，键包含版本号、步骤、模型和完整提示词。"""

    def __init__(self, cfg, enabled):
        self.enabled = enabled
        self.directory = os.path.join(ROOT, str(cfg.get("cache.directory", "data/cache")))

    def _path(self, kind, prompt, model):
        digest = hashlib.sha256("|".join([CACHE_VERSION, kind, model, prompt]).encode("utf-8")).hexdigest()
        return os.path.join(self.directory, "%s.json" % digest)

    def load(self, kind, prompt, model):
        if not self.enabled:
            return None, False
        path = self._path(kind, prompt, model)
        if os.path.exists(path):
            with open(path, encoding="utf-8") as handle:
                return json.load(handle), True
        return None, False

    def save(self, kind, prompt, model, data):
        if not self.enabled:
            return
        os.makedirs(self.directory, exist_ok=True)
        with open(self._path(kind, prompt, model), "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False)


def _cache_dir(cfg):
    return os.path.join(ROOT, str(cfg.get("cache.directory", "data/cache")))


def _judge(cfg, title, essay, genre, client, log, cache):
    prompt = build_judge_prompt(title, essay, genre)
    model = client.model("judge")
    cached, hit = cache.load("judge", prompt, model)
    if hit:
        log.add("骨架判定", 0.0, model, cache_hit=True, note="命中缓存")
        return normalize_judge(cached), model, False, ""
    reason = "未配置 API Key"
    if client.available():
        try:
            with Timer() as timer:
                raw = client.chat_json(prompt, "judge")
            cache.save("judge", prompt, model, raw)
            log.add("骨架判定", timer.elapsed, model, note="实时调用")
            return normalize_judge(raw), model, False, ""
        except LLMError as error:
            reason = str(error)
    with Timer() as timer:
        result = normalize_judge(mock_provider.judge_heuristic(title, essay))
    log.add("骨架判定", timer.elapsed, "离线模拟", degraded=True, note="降级：%s" % reason)
    return result, "离线模拟", True, reason


def _branch(cfg, title, essay, genre, branch, client, log, cache):
    prompt = build_branch_prompt(branch, title, essay, genre)
    model = client.model("branch")
    cached, hit = cache.load("report", prompt, model)
    if hit:
        report, fixes = validate_report(cached, branch)
        log.add("分支批改", 0.0, model, cache_hit=True, note="命中缓存 " + "；".join(fixes))
        return report, model, False, "", fixes
    reason = "未配置 API Key"
    budget = int(cfg.get("llm.skeleton_max_tokens", 1200) if branch == "C" else cfg.get("llm.polish_max_tokens", 1200))
    if client.available():
        try:
            with Timer() as timer:
                raw = client.chat_json(prompt, "branch", max_tokens=budget)
            cache.save("report", prompt, model, raw)
            report, fixes = validate_report(raw, branch)
            log.add("分支批改", timer.elapsed, model, note="实时调用 " + "；".join(fixes))
            return report, model, False, "", fixes
        except LLMError as error:
            reason = str(error)
    report = mock_provider.report_heuristic(title, essay, genre, VERDICT_OF_BRANCH[branch])
    report, fixes = validate_report(report, branch)
    log.add("分支批改", 0.0, "离线模拟", degraded=True, note="降级：%s" % reason)
    return report, "离线模拟", True, reason, fixes


def _stamp(cfg, report, essay, genre, judge, branch):
    base = empty_report()
    for key in ("问题", "润色", "重建方案", "示范提纲", "训练任务", "核心"):
        base[key] = report.get(key, base[key]) if isinstance(report, dict) else base[key]
    base["文体"] = genre
    base["字数"] = count_words(essay)
    base["骨架分类"] = classify(judge.get("骨架判定", VERDICT_OF_BRANCH[branch]))
    base["骨架判定"] = judge.get("骨架判定", VERDICT_OF_BRANCH[branch])
    base["判定置信度"] = judge.get("判定置信度", 0.0)
    base["判定证据"] = judge.get("判定证据", [])
    base["教师复核"] = cfg.get("review.watermark", "系统推荐，待教师终审")
    return base


def _anonymize(cfg, essay):
    if cfg.get("privacy.anonymize", True):
        return desensitize(essay)
    return essay, []


def grade(title, essay, genre, cfg, api_key="", force_miss=False, log=None, progress=None):
    """粘贴文本后调用。返回报告、脱敏结果、降级信息等，供界面渲染。"""
    started = time.time()
    log = log or _NullLog()
    client = LLMClient(api_key, log)
    cache = _Cache(cfg, bool(cfg.get("cache.enabled", True)) and not force_miss)

    def say(message):
        if progress:
            progress(message)

    say("1/3 脱敏与骨架判定")
    anonymized, replacements = _anonymize(cfg, essay)
    judge, judge_source, judge_degraded, judge_reason = _judge(cfg, title, anonymized, genre, client, log, cache)
    branch = judge["分支"]

    say("2/3 %s" % BRANCH_NAMES[branch])
    report, source, degraded, reason, fixes = _branch(
        cfg, title, anonymized, genre, branch, client, log, cache)

    say("3/3 本地校验")
    report = _stamp(cfg, report, essay, genre, judge, branch)
    return {
        "report": report,
        "judge": judge,
        "branch": branch,
        "anonymized": anonymized,
        "replacements": replacements,
        "degraded": degraded or judge_degraded,
        "degrade_reason": "；".join(dict.fromkeys(filter(None, [judge_reason if judge_degraded else "", reason]))),
        "source": source,
        "judge_source": judge_source,
        "fixes": fixes,
        "elapsed": round(time.time() - started, 2),
        "inputs": {"title": title, "essay": essay, "genre": genre},
        "review": {"status": "待教师复核", "note": "", "history": []},
    }


def run_branch(title, essay, genre, branch, cfg, api_key="", force_miss=False,
               log=None, judge=None):
    """教师手动指定分支时调用：按给定分支重新批改，不重做判定。"""
    log = log or _NullLog()
    client = LLMClient(api_key, log)
    cache = _Cache(cfg, bool(cfg.get("cache.enabled", True)) and not force_miss)
    anonymized, _ = _anonymize(cfg, essay)
    report, source, degraded, reason, fixes = _branch(
        cfg, title, anonymized, genre, branch, client, log, cache)
    return {
        "report": _stamp(cfg, report, essay, genre, judge or {}, branch),
        "source": source,
        "degraded": degraded,
        "degrade_reason": reason,
        "fixes": fixes,
    }


def _ocr_result(raw, source, degraded, reason):
    raw = raw if isinstance(raw, dict) else {}
    items = raw.get("段落") if isinstance(raw.get("段落"), list) else []
    paragraphs = [str(p).strip() for p in items if str(p).strip()]
    essay = "\n\n".join(paragraphs)
    blanks = essay.count("□")
    return {
        "title": str(raw.get("题目") or "").strip(),
        "essay": essay,
        "note": str(raw.get("备注") or "").strip(),
        "paragraphs": len(paragraphs),
        "blank_ratio": blanks / max(1, count_words(essay)),
        "source": source,
        "degraded": degraded,
        "reason": reason,
    }


def recognize(image, cfg, api_key="", force_miss=False, log=None, progress=None):
    """照片通道第一步：把压缩后的图片交给支持视觉的模型逐段转录。
    没有模型可调时返回空文本并说明原因，由界面提示改为手动录入或加载样例。"""
    log = log or _NullLog()
    client = LLMClient(api_key, log)
    cache = _Cache(cfg, bool(cfg.get("cache.enabled", True)) and not force_miss)
    model = client.model("ocr")
    key = "%s|%s" % (hashlib.sha256(image).hexdigest(), hashlib.sha256(OCR_PROMPT.encode("utf-8")).hexdigest())
    if progress:
        progress("识别照片中的文字：%s" % model)
    cached, hit = cache.load("ocr", key, model)
    if hit:
        log.add("照片识别", 0.0, model, cache_hit=True, note="命中缓存")
        return _ocr_result(cached, model, False, "")
    if not client.available():
        reason = "未配置 API Key，无法识别照片"
        log.add("照片识别", 0.0, "离线模拟", degraded=True, note="降级：%s" % reason)
        return _ocr_result(None, "离线模拟", True, reason)
    try:
        with Timer() as timer:
            raw = client.chat_json(OCR_PROMPT, "ocr", images=[image])
        cache.save("ocr", key, model, raw)
        log.add("照片识别", timer.elapsed, model, note="实时调用")
        return _ocr_result(raw, model, False, "")
    except LLMError as error:
        log.add("照片识别", 0.0, "离线模拟", degraded=True, note="降级：%s" % error)
        return _ocr_result(None, "离线模拟", True, str(error))


def ask_followup(result, question, cfg, api_key="", log=None, history=()):
    """交互式追问：以脱敏后的作文和批改结果为上下文，流式返回回答。history 为此前的 (角色, 文本)。"""
    client = LLMClient(api_key, log or _NullLog())
    messages = [{"role": "system", "content": build_followup_prompt(result)}]
    messages.extend({"role": role, "content": text} for role, text in list(history)[-6:])
    messages.append({"role": "user", "content": question.strip()})
    return client.chat_stream(messages)
