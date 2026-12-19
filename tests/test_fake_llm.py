"""不依赖网络和密钥的回归测试：用一个本地假的大模型服务（OpenAI 兼容格式）验证调用链。
运行：python tests/test_fake_llm.py
"""
import json
import os
import shutil
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from core import mock_provider
from core.call_log import CallLog
from core.config_loader import CONFIG
from core.image_prep import prepare_image, quality_warnings
from core.pipeline import ask_followup, grade, recognize, run_branch
from core.print_report import build_html
from core.schema import empty_report

STATE = {"fail_times": 0, "calls": [], "sleep": 0}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        content = body["messages"][0]["content"]
        parts = content if isinstance(content, list) else [{"type": "text", "text": content}]
        STATE["calls"].append({
            "path": self.path, "model": body.get("model"),
            "has_json_mode": "response_format" in body,
            "thinking": body.get("thinking"),
            "max_tokens": body.get("max_tokens"),
            "images": sum(1 for p in parts if p.get("type") == "image_url"),
            "image_is_data_url": all(p["image_url"]["url"].startswith("data:image/jpeg;base64,")
                                     for p in parts if p.get("type") == "image_url"),
            "stream": bool(body.get("stream")),
            "roles": [m["role"] for m in body["messages"]],
        })
        prompt = "".join(p.get("text", "") for p in parts)
        if STATE["sleep"]:
            time.sleep(STATE["sleep"])
        if STATE["fail_times"] > 0:
            STATE["fail_times"] -= 1
            self._send(500, {"error": "boom"})
            return
        if body.get("stream"):
            self._send_stream(["第一段", "第二段"])
            return
        if any(p.get("type") == "image_url" for p in parts):
            text = json.dumps({"题目": "慢", "段落": ["第一段正文。", "第二段正文，有一个□字。"], "备注": ""},
                              ensure_ascii=False)
        elif "骨架判定专家" in prompt:
            payload = {"骨架判定结果": "成立", "判定置信度": 0.9, "判定证据": ["第1段点题"]}
            text = "以下是结果：\n```json\n%s\n```" % json.dumps(payload, ensure_ascii=False)
        else:
            report = empty_report()
            report["问题"] = [{"名称": n} for n in ["用词空泛", "句式单调", "细节缺失", "病句", "重复啰嗦"]]
            report["润色"] = ["很好→十分好→更具体", {"原句": "甲", "改句": "乙", "理由": "丙"}]
            report["重建方案"] = ["第1段：点题"]
            report["示范提纲"] = ["立意：围绕题目亮出判断"]
            report["训练任务"] = "重列提纲"
            report["核心"] = "核心一句"
            report["教师复核"] = "AI 定论"
            text = json.dumps(report, ensure_ascii=False)
        self._send(200, {"choices": [{"message": {"content": text}}]})

    def _send(self, code, payload):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionAbortedError):
            pass  # 客户端已超时断开，属于超时测试的预期现象

    def _send_stream(self, chunks):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for chunk in chunks:
            line = "data: %s\n\n" % json.dumps({"choices": [{"delta": {"content": chunk}}]}, ensure_ascii=False)
            self.wfile.write(line.encode("utf-8"))
        self.wfile.write(b"data: [DONE]\n\n")


def check(name, condition):
    print(("PASS " if condition else "FAIL ") + name)
    return bool(condition)


def main():
    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    CONFIG.get("llm")  # 触发首次加载，之后的测试改写只在本次进程内有效
    CONFIG._data["llm"]["base_url"] = "http://127.0.0.1:%d/v1" % server.server_port
    CONFIG._data["cache"]["directory"] = "data/cache_test"
    CONFIG._data["cache"]["enabled"] = False
    sample = {"题目": "慢", "essay": open(
        os.path.join(ROOT, "samples", "essays", "A_骨架成立_慢.txt"), encoding="utf-8").read().split("\n\n", 1)[1]}

    ok = True
    log = CallLog()
    result = grade(sample["题目"], sample["essay"], "议论文", CONFIG, api_key="test-key", log=log)
    report = result["report"]
    ok &= check("实时调用不降级", not result["degraded"] and result["source"] == "deepseek-flash")
    ok &= check("判定归一化（成立→A 润色）", result["branch"] == "A" and report["骨架判定"] == "成立")
    ok &= check("代码块与闲话中的 JSON 可解析", bool(report["判定证据"]))
    ok &= check("问题截断为 3 条", len(report["问题"]) == 3)
    ok &= check("缺证据的问题被本地补全", all(set(p) == {"名称", "证据"} for p in report["问题"]))
    ok &= check("润色字符串条目转为三件组", report["润色"][0] == ("很好", "十分好", "更具体"))
    ok &= check("有骨架报告不带结构字段", not report["重建方案"] and not report["示范提纲"] and not report["训练任务"])
    ok &= check("教师终审水印不被模型覆盖", report["教师复核"] == "系统推荐，待教师终审")
    ok &= check("脱敏后文本不等于原文时才替换", isinstance(result["anonymized"], str))
    ok &= check("带 response_format 与鉴权请求", STATE["calls"][0]["has_json_mode"] and STATE["calls"][0]["path"] == "/v1/chat/completions")
    ok &= check("两段式调用（判定+分析）", len(STATE["calls"]) == 2)
    ok &= check("模型名为 deepseek-flash 且默认关闭思考模式", all(
        c["model"] == "deepseek-flash" and c["thinking"] == {"type": "disabled"} for c in STATE["calls"]))
    ok &= check("润色分支使用润色 token 上限", STATE["calls"][1]["max_tokens"] == CONFIG.get("llm.polish_max_tokens"))
    ok &= check("有骨架作文分类为「有骨架」", report["骨架分类"] == "有骨架")

    STATE["fail_times"] = 1
    log = CallLog()
    retry = grade(sample["题目"], sample["essay"] + "\n（重试测试）", "议论文", CONFIG, api_key="test-key", log=log)
    ok &= check("首次 500 后重试一次成功", not retry["degraded"] and any("失败" in r["备注"] for r in log.rows))

    STATE["sleep"] = 1.0
    CONFIG._data["llm"]["judge_timeout"] = 0.3
    log = CallLog()
    slow = grade(sample["题目"], sample["essay"] + "\n（超时测试）", "议论文", CONFIG, api_key="test-key", log=log)
    ok &= check("超时后降级为离线模拟且不中断", slow["degraded"] and "超时" in slow["degrade_reason"] and bool(slow["report"]["问题"]))
    CONFIG._data["llm"]["judge_timeout"] = 25
    STATE["sleep"] = 0

    STATE["fail_times"] = 99
    manual = run_branch(sample["题目"], sample["essay"], "记叙文", "C", CONFIG, api_key="test-key")
    ok &= check("手动指定分支 C：不润色，只给骨架重建与训练任务", not manual["report"]["润色"]
                and manual["report"]["重建方案"] and manual["report"]["示范提纲"] and manual["report"]["训练任务"])

    STATE["fail_times"] = 0
    calls_before = len(STATE["calls"])
    manual = run_branch(sample["题目"], sample["essay"], "记叙文", "C", CONFIG, api_key="test-key")
    c_call = STATE["calls"][-1]
    ok &= check("无骨架分支实时调用：使用结构 token 上限且不带润色", not manual["degraded"] and len(STATE["calls"]) == calls_before + 1
                and c_call["max_tokens"] == CONFIG.get("llm.skeleton_max_tokens")
                and manual["report"]["骨架分类"] == "无骨架" and not manual["report"]["润色"])

    CONFIG._data["cache"]["enabled"] = True
    shutil.rmtree(os.path.join(ROOT, "data", "cache_test"), ignore_errors=True)
    ocr = recognize(_jpeg(), CONFIG, api_key="test-key", log=CallLog())
    ocr_call = STATE["calls"][-1]
    ok &= check("照片识别：图片以 base64 data URL 发送并按段落拼回正文", not ocr["degraded"] and ocr["title"] == "慢"
                and ocr["essay"] == "第一段正文。\n\n第二段正文，有一个□字。" and ocr["paragraphs"] == 2
                and ocr["blank_ratio"] > 0 and ocr_call["images"] == 1 and ocr_call["image_is_data_url"])
    calls_before = len(STATE["calls"])
    ok &= check("照片识别命中缓存不重复调用", recognize(_jpeg(), CONFIG, api_key="test-key", log=CallLog())["essay"] == ocr["essay"]
                and len(STATE["calls"]) == calls_before)
    CONFIG._data["cache"]["enabled"] = False
    offline_ocr = without_key(lambda: recognize(_jpeg(), CONFIG, api_key=""))
    ok &= check("无密钥时照片识别降级并说明原因", offline_ocr["degraded"] and "未配置 API Key" in offline_ocr["reason"] and not offline_ocr["essay"])

    followup = ask_followup(retry, "为什么第2段被判为跑题？", CONFIG, api_key="test-key", log=CallLog(),
                            history=[("user", "先前问题"), ("assistant", "先前回答")])
    answer = "".join(followup)
    ok &= check("追问流式返回并携带历史对话", answer == "第一段第二段" and STATE["calls"][-1]["stream"]
                and STATE["calls"][-1]["roles"] == ["system", "user", "assistant", "user"])

    skeleton_result = {**retry, "report": manual["report"], "branch": "C"}
    html_text = build_html(skeleton_result)
    ok &= check("打印报告：无骨架只含骨架重建，不含润色", "无骨架" in html_text and "示范提纲" in html_text
                and "润色" not in html_text and "核心" in html_text)
    ok &= check("打印报告：有骨架只含润色，不含结构重建", "润色" in build_html(retry) and "示范提纲" not in build_html(retry))

    offline = without_key(lambda: grade(sample["题目"], sample["essay"], "议论文", CONFIG, api_key=""))
    ok &= check("无密钥自动进入离线模拟", offline["degraded"] and "未配置 API Key" in offline["degrade_reason"])
    ok &= check("三篇样例在离线模式分别落入 有骨架 / 有骨架 / 无骨架", without_key(lambda: [
        grade(s["题目"], s["essay"], "议论文", CONFIG)["report"]["骨架分类"] for s in _samples()])
        == ["有骨架", "有骨架", "无骨架"])
    ok &= check("离线模式按判定路由到润色 / 结构分支", without_key(lambda: [
        grade(s["题目"], s["essay"], "议论文", CONFIG)["branch"] for s in _samples()]) == ["A", "A", "C"])
    narrative = without_key(lambda: grade(_samples()[2]["题目"], _samples()[2]["essay"], "记叙文", CONFIG))
    ok &= check("记叙文离线报告按叙事骨架重建", "事件" in "".join(narrative["report"]["重建方案"]))

    sharp_jpeg, sharp_info = prepare_image(_jpeg(noisy=True), CONFIG)
    flat_jpeg, flat_info = prepare_image(_jpeg(), CONFIG)
    ok &= check("照片预处理：长边压到 1600 且输出 JPEG", sharp_jpeg[:2] == b"\xff\xd8"
                and max(sharp_info["sent_width"], sharp_info["sent_height"]) == 1600
                and sharp_info["size_kb"] > 0)
    ok &= check("照片质检：清晰照片无提示，空白/模糊照片提示重拍", not quality_warnings(sharp_info, CONFIG)
                and quality_warnings(flat_info, CONFIG))

    from core import scan_bridge
    CONFIG._data["scan"] = {"backend": "mock"}
    ok &= check("扫描桥接：mock 模式返回样例 JPEG 图片", scan_bridge.scan(CONFIG)[:2] == b"\xff\xd8")
    CONFIG._data["scan"] = {"backend": "naps2"}
    original_finder = scan_bridge.find_naps2
    scan_bridge.find_naps2 = lambda cfg: ""
    try:
        scan_bridge.scan(CONFIG)
        missing_ok = False
    except scan_bridge.ScanError as error:
        missing_ok = "NAPS2" in str(error)
    finally:
        scan_bridge.find_naps2 = original_finder
    ok &= check("扫描桥接：未安装 NAPS2 时给出安装提示而不是崩溃", missing_ok)

    server.shutdown()
    print("\n全部通过" if ok else "\n存在失败项")
    sys.exit(0 if ok else 1)


def _samples():
    from core.samples import list_samples
    return list_samples()


def without_key(fn):
    """临时屏蔽 .env 中的真实密钥，模拟无密钥环境。"""
    from core.llm_client import LLMClient
    original = LLMClient._resolve_key
    LLMClient._resolve_key = staticmethod(lambda api_key: "")
    try:
        return fn()
    finally:
        LLMClient._resolve_key = staticmethod(original)


def _jpeg(noisy=False):
    import io
    import numpy as np
    from PIL import Image
    if noisy:
        pixels = np.random.default_rng(0).integers(0, 256, (2400, 1800, 3), dtype=np.uint8)
        img = Image.fromarray(pixels)
    else:
        img = Image.new("RGB", (2400, 1800), "white")
    buffer = io.BytesIO()
    img.save(buffer, "JPEG")
    return buffer.getvalue()


if __name__ == "__main__":
    main()
