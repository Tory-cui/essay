"""照片预处理：按 EXIF 校正方向、压缩体积，并用 Pillow+NumPy 做本地清晰度/亮度粗检。
全部在本地完成，不花 token；识别失败前先把明显不合格的照片拦下来提示重拍。"""
import io

import numpy as np
from PIL import Image, ImageOps

from core.config_loader import CONFIG


def prepare_image(data, cfg=CONFIG):
    """返回（JPEG 字节, 信息字典）。JPEG 字节可直接 base64 后送模型。"""
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    width, height = img.size
    max_side = int(cfg.get("image.max_side", 1600))
    scale = min(1.0, max_side / max(width, height))
    if scale < 1.0:
        img = img.resize((max(1, round(width * scale)), max(1, round(height * scale))), Image.LANCZOS)

    gray = np.asarray(img.convert("L"), dtype=np.float32)
    inner = gray[1:-1, 1:-1]
    sharpness = 0.0
    if inner.size:
        laplacian = 4 * inner - gray[:-2, 1:-1] - gray[2:, 1:-1] - gray[1:-1, :-2] - gray[1:-1, 2:]
        sharpness = float(laplacian.var())

    info = {
        "width": width,
        "height": height,
        "sent_width": img.size[0],
        "sent_height": img.size[1],
        "sharpness": round(sharpness, 1),
        "brightness": round(float(gray.mean()), 1) if gray.size else 0.0,
    }
    buffer = io.BytesIO()
    img.save(buffer, "JPEG", quality=int(cfg.get("image.jpeg_quality", 85)))
    info["size_kb"] = round(len(buffer.getvalue()) / 1024)
    return buffer.getvalue(), info


def quality_warnings(info, cfg=CONFIG):
    """返回提示列表；为空表示照片质量合格。只提示不拦截，避免误伤。"""
    warnings = []
    if info["sharpness"] < float(cfg.get("image.sharpness_min", 40)):
        warnings.append("照片偏模糊，识别可能出错，建议重拍")
    if info["brightness"] < float(cfg.get("image.brightness_min", 50)):
        warnings.append("照片偏暗，建议增加光照重拍")
    return warnings
