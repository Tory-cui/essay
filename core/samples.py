"""样例作文加载。每个 txt 文件开头三行依次是：学段、类型、题目，空一行后是正文。"""
import os

SAMPLE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "samples", "essays")
FIELDS = ("学段", "类型", "题目")


def list_samples():
    samples = []
    if not os.path.isdir(SAMPLE_DIR):
        return samples
    for name in sorted(os.listdir(SAMPLE_DIR)):
        if not name.endswith(".txt"):
            continue
        with open(os.path.join(SAMPLE_DIR, name), encoding="utf-8") as handle:
            lines = handle.read().split("\n")
        meta = {}
        for line in lines[:5]:
            if "：" in line:
                key, value = line.split("：", 1)
                if key in FIELDS:
                    meta[key] = value.strip()
        body_start = 0
        for index, line in enumerate(lines):
            if line.strip() == "" and index > 0:
                body_start = index + 1
                break
        meta["essay"] = "\n".join(lines[body_start:]).strip()
        meta["file"] = name
        samples.append(meta)
    return samples
