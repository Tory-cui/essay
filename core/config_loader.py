"""配置加载：有 pyyaml 则用 pyyaml，没有则用内置的简易解析（支持两层嵌套的键值）。
保存 config.yaml 后无需重启，下一次读取自动生效（按文件修改时间判断）。"""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(ROOT, "config.yaml")
ENV_PATH = os.path.join(ROOT, ".env")

_TRUE = {"true", "yes", "on"}
_FALSE = {"false", "no", "off"}


def _scalar(raw):
    text = raw.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        return text[1:-1]
    low = text.lower()
    if low in _TRUE:
        return True
    if low in _FALSE:
        return False
    if low in ("null", "~", ""):
        return None
    for cast in (int, float):
        try:
            return cast(text)
        except ValueError:
            pass
    return text


def parse_simple_yaml(text):
    """只支持「键: 值」与「键:」后缩进一层，不支持列表。"""
    root = {}
    stack = [(-1, root)]
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        match = re.match(r"^(\s*)([A-Za-z_][\w]*)\s*:\s*(.*)$", raw)
        if not match:
            continue
        indent, key, value = len(match.group(1)), match.group(2), match.group(3).strip()
        if value[:1] and value[0] in "\"'":
            closing = value.find(value[0], 1)
            if closing > 0:
                value = value[:closing + 1]
        elif " #" in value:
            value = value.split(" #", 1)[0].strip()
        while stack and stack[-1][0] >= indent:
            stack.pop()
        parent = stack[-1][1]
        if value == "":
            child = {}
            parent[key] = child
            stack.append((indent, child))
        else:
            parent[key] = _scalar(value)
    return root


def load_env(path=ENV_PATH):
    """读取 .env 里的 KEY=VALUE，不依赖 python-dotenv。"""
    data = {}
    if not os.path.exists(path):
        return data
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            data[key.strip()] = value.strip().strip("\"'")
    return data


class Config:
    def __init__(self, path=CONFIG_PATH):
        self.path = path
        self._mtime = None
        self._data = {}

    def _reload(self):
        mtime = os.path.getmtime(self.path)
        if mtime != self._mtime:
            with open(self.path, encoding="utf-8") as handle:
                text = handle.read()
            try:
                import yaml  # 可选依赖
                self._data = yaml.safe_load(text) or {}
            except ImportError:
                self._data = parse_simple_yaml(text)
            self._mtime = mtime

    def get(self, dotted, default=None):
        self._reload()
        node = self._data
        for key in dotted.split("."):
            if not isinstance(node, dict) or key not in node:
                return default
            node = node[key]
        return node

    def path_of(self, dotted):
        value = self.get(dotted, "")
        if not value:
            return ""
        return value if os.path.isabs(value) else os.path.join(ROOT, value)


CONFIG = Config()
