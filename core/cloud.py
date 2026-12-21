"""公网部署适配：访问口令、公网模式识别。

设计原则：本地默认行为完全不变。只有显式开启公网模式（Secrets / 环境变量 / config.yaml）时才生效。

口令来源优先级（与密钥解耦，口令不含任何 API 密钥）：
  1) Streamlit Cloud 的 st.secrets["APP_PASSWORD"]
  2) 环境变量 APP_PASSWORD
  3) config.yaml 的 app.access_password
公网开关同理：PUBLIC_MODE / st.secrets["PUBLIC_MODE"] / app.public_mode
"""
import os

from core.config_loader import CONFIG

_TRUE = {"1", "true", "yes", "on"}


def _secret(key):
    """读 Streamlit secrets；本地未配置时返回空串，不抛异常。"""
    try:
        import streamlit as st
        return str(st.secrets.get(key, "")).strip()
    except Exception:
        return ""


def _pick(key, config_key):
    """按 secrets > 环境变量 > config.yaml 的顺序取值。"""
    for value in (_secret(key), os.environ.get(key, ""), str(CONFIG.get(config_key, "") or "")):
        if value and value.strip():
            return value.strip()
    return ""


def is_public():
    """是否为公网部署模式。"""
    return _pick("PUBLIC_MODE", "app.public_mode").lower() in _TRUE


def access_password():
    """访问口令；返回空串表示不设口令。"""
    return _pick("APP_PASSWORD", "app.access_password")


def check_password(entered):
    """校验口令。未配置口令时永远放行。"""
    expected = access_password()
    if not expected:
        return True
    return str(entered or "") == expected
