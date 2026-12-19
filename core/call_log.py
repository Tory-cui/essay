"""调用日志：记录每一步的耗时、模型、是否命中缓存、是否降级，供界面展示。"""
import json
import os
import time


class CallLog:
    def __init__(self, directory=""):
        self.directory = directory
        self.rows = []
        if directory:
            os.makedirs(directory, exist_ok=True)

    def add(self, step, elapsed, model="", cache_hit=False, degraded=False, note=""):
        row = {
            "时间": time.strftime("%H:%M:%S"),
            "步骤": step,
            "耗时(s)": round(elapsed, 2),
            "模型/来源": model,
            "命中缓存": cache_hit,
            "降级": degraded,
            "备注": note,
        }
        self.rows.append(row)
        if self.directory:
            with open(os.path.join(self.directory, "calls.jsonl"), "a", encoding="utf-8") as handle:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        return row


class Timer:
    def __enter__(self):
        self.start = time.time()
        return self

    def __exit__(self, *exc):
        self.elapsed = time.time() - self.start
