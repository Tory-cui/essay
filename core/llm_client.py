"""OpenAI 兼容协议的大模型客户端（默认 DeepSeek）。
密钥来源优先级：界面输入 > 环境变量 DEEPSEEK_API_KEY > .env > config.yaml。
任何失败都抛出 LLMError，由流水线决定是否降级，这里不吞异常。"""
import base64
import json
import time

import requests

from core.config_loader import CONFIG, load_env


class LLMError(Exception):
    pass


STEP_LABELS = {"judge": "骨架判定请求", "branch": "分支批改请求", "ocr": "照片识别请求", "chat": "追问请求"}


def parse_json(text):
    """容忍 ``` 代码块、前后闲话、尾逗号。"""
    if not isinstance(text, str):
        raise LLMError("模型返回为空")
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        cleaned = cleaned.split("\n", 1)[-1] if "\n" in cleaned else cleaned
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start < 0 or end <= start:
        raise LLMError("模型返回中没有 JSON 对象")
    body = cleaned[start:end + 1]
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        try:
            return json.loads(body.replace(",}", "}").replace(",]", "]"))
        except json.JSONDecodeError as error:
            raise LLMError("模型返回的 JSON 无法解析：%s" % error)


def _content(prompt, images):
    """无图片时用纯字符串；有图片时按 OpenAI 多模态格式拼成文本块 + base64 图片块。"""
    if not images:
        return prompt
    parts = [{"type": "text", "text": prompt}]
    for image in images:
        parts.append({"type": "image_url",
                      "image_url": {"url": "data:image/jpeg;base64,%s" % base64.b64encode(image).decode("ascii")}})
    return parts


class LLMClient:
    def __init__(self, api_key="", log=None):
        self.api_key = self._resolve_key(api_key)
        self.log = log
        self.model_used = ""

    @staticmethod
    def _resolve_key(api_key):
        env = load_env()
        import os
        for candidate in (api_key, os.environ.get("DEEPSEEK_API_KEY"),
                          env.get("DEEPSEEK_API_KEY"), env.get("LLM_API_KEY"),
                          CONFIG.get("llm.api_key")):
            if candidate and str(candidate).strip():
                return str(candidate).strip()
        return ""

    @property
    def base_url(self):
        return str(CONFIG.get("llm.base_url", "")).rstrip("/")

    def model(self, step):
        name = str(CONFIG.get("llm.%s_model" % step, "") or "")
        if not name and step == "chat":
            name = str(CONFIG.get("llm.branch_model", "") or "")
        return name

    def available(self):
        return bool(self.api_key and self.base_url and self.model("judge"))

    def _settings(self, step):
        """超时、token、温度按步骤读取；追问复用分支批改的参数。"""
        base = "branch" if step == "chat" else "judge"

        def pick(name, default):
            return CONFIG.get("llm.%s_%s" % (step, name), CONFIG.get("llm.%s_%s" % (base, name), default))

        return {"timeout": float(pick("timeout", 30)),
                "max_tokens": int(pick("max_tokens", 1000)),
                "temperature": float(pick("temperature", 0.2))}

    def _payload(self, step, messages, settings):
        return {
            "model": self.model(step),
            "messages": messages,
            "temperature": settings["temperature"],
            "max_tokens": settings["max_tokens"],
            "response_format": {"type": "json_object"},
            "thinking": {"type": "enabled" if CONFIG.get("llm.thinking", False) else "disabled"},
        }

    def chat_json(self, prompt, step, images=None, max_tokens=None):
        """step 取 judge / branch / ocr，超时、token、温度都从 config 读取；max_tokens 可临时压低。"""
        if not self.api_key:
            raise LLMError("未配置 API Key")
        url = "%s/chat/completions" % self.base_url
        settings = self._settings(step)
        if max_tokens:
            settings["max_tokens"] = int(max_tokens)
        payload = self._payload(step, [{"role": "user", "content": _content(prompt, images)}], settings)
        model = payload["model"]
        headers = {"Authorization": "Bearer %s" % self.api_key, "Content-Type": "application/json"}
        label = STEP_LABELS.get(step, step)
        attempts = 1 + int(CONFIG.get("llm.max_retry", 1))
        last_error = None
        attempt = 0
        while attempt < attempts:
            attempt += 1
            started = time.time()
            try:
                response = requests.post(url, headers=headers, json=payload, timeout=settings["timeout"])
                if response.status_code == 400 and "response_format" in payload:
                    # 个别兼容服务不支持 json_object，去掉后不计入重试次数再发一次
                    payload.pop("response_format")
                    attempt -= 1
                    if self.log:
                        self.log.add(label, time.time() - started, model, note="服务不支持 response_format，已去掉重发")
                    continue
                response.raise_for_status()
                choice = response.json()["choices"][0]
                if choice.get("finish_reason") == "length":
                    raise LLMError("输出超过 %d token 上限被截断，可调高 config.yaml 中对应的 max_tokens"
                                   % settings["max_tokens"])
                content = choice["message"]["content"]
                result = parse_json(content)
                self.model_used = model
                return result
            except requests.Timeout:
                last_error = LLMError("调用超时（%.0f 秒）" % settings["timeout"])
            except requests.RequestException as error:
                detail = ""
                if getattr(error, "response", None) is not None:
                    detail = " " + error.response.text[:160]
                last_error = LLMError("接口报错：%s%s" % (error.__class__.__name__, detail))
            except (KeyError, IndexError, TypeError, ValueError) as error:
                last_error = LLMError("返回格式异常：%s" % error)
            except LLMError as error:
                last_error = error
            if self.log:
                self.log.add(label, time.time() - started, model, degraded=True,
                             note="第 %d 次失败：%s" % (attempt, last_error))
        raise last_error

    def chat_stream(self, messages, step="chat"):
        """流式追问：逐段产出回答文本，供界面边生成边显示。"""
        if not self.api_key:
            raise LLMError("未配置 API Key")
        url = "%s/chat/completions" % self.base_url
        settings = self._settings(step)
        payload = self._payload(step, messages, settings)
        payload.pop("response_format")
        payload["stream"] = True
        model = payload["model"]
        headers = {"Authorization": "Bearer %s" % self.api_key, "Content-Type": "application/json"}
        started = time.time()
        try:
            response = requests.post(url, headers=headers, json=payload,
                                     timeout=settings["timeout"], stream=True)
            response.raise_for_status()
            response.encoding = "utf-8"  # 事件流不声明字符集，避免按默认编码解出乱码
            for line in response.iter_lines(decode_unicode=True):
                if not line or not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                delta = json.loads(data)["choices"][0].get("delta", {})
                if delta.get("content"):
                    yield delta["content"]
        except (requests.Timeout, requests.RequestException) as error:
            raise LLMError("追问接口报错：%s" % error.__class__.__name__)
        except (KeyError, IndexError, TypeError, ValueError) as error:
            raise LLMError("追问返回格式异常：%s" % error)
        finally:
            if self.log:
                self.log.add(STEP_LABELS.get(step, step), time.time() - started, model, note="流式实时调用")
