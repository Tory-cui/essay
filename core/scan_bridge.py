"""扫描仪桥接：通过 NAPS2 命令行把纸质作文扫成图片。
scan.backend = naps2 时调用 NAPS2.Console.exe；找不到驱动时抛出 ScanError 并说明原因。
scan.backend = mock 时读取 samples/images 下的样例图片，用于没有扫描仪的演示环境。"""
import glob
import os
import subprocess
import time

from core.config_loader import CONFIG, ROOT

NAPS2_PATHS = [r"C:\Program Files\NAPS2\NAPS2.Console.exe",
              r"C:\Program Files (x86)\NAPS2\NAPS2.Console.exe"]


class ScanError(Exception):
    pass


def find_naps2(cfg=CONFIG):
    custom = str(cfg.get("scan.naps2_cli", "") or "")
    if custom and os.path.exists(custom):
        return custom
    for path in NAPS2_PATHS:
        if os.path.exists(path):
            return path
    return ""


def scan(cfg=CONFIG):
    """返回扫描得到的 JPEG 字节；任何失败都抛 ScanError。"""
    if str(cfg.get("scan.backend", "naps2")) == "mock":
        return _mock_scan(cfg)
    cli = find_naps2(cfg)
    if not cli:
        raise ScanError("未找到 NAPS2 扫描驱动。请安装 NAPS2（https://www.naps2.com），"
                        "或在 config.yaml 的 scan.naps2_cli 中指定 NAPS2.Console.exe 的路径。")
    out_dir = str(cfg.get("scan.output_dir", "data/scan") or "data/scan")
    out_dir = out_dir if os.path.isabs(out_dir) else os.path.join(ROOT, out_dir)
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, time.strftime("scan_%Y%m%d_%H%M%S.jpg"))
    cmd = [cli, "-o", out, "--force"]
    profile = str(cfg.get("scan.profile", "") or "")
    device = str(cfg.get("scan.device", "") or "")
    if profile:
        cmd += ["-p", profile]
    elif device:
        cmd += ["--noprofile", "--driver", str(cfg.get("scan.driver", "wia")),
                "--device", device, "--pagesize", "a4", "--dpi", str(int(cfg.get("scan.dpi", 300)))]
    if cfg.get("scan.deskew", True):
        cmd.append("--deskew")
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=float(cfg.get("scan.timeout", 120)))
    except subprocess.TimeoutExpired:
        raise ScanError("扫描超时（%.0f 秒），请检查扫描仪是否卡纸或被占用" % float(cfg.get("scan.timeout", 120)))
    if proc.returncode != 0 or not os.path.exists(out):
        detail = (proc.stderr or proc.stdout or "").strip()
        raise ScanError("扫描失败：%s" % (detail[:200] or "NAPS2 退出码 %d" % proc.returncode))
    with open(out, "rb") as handle:
        return handle.read()


def _mock_scan(cfg):
    folder = os.path.join(ROOT, "samples", "images")
    chosen = str(cfg.get("scan.mock_image", "") or "")
    path = chosen if os.path.isabs(chosen) else os.path.join(ROOT, chosen) if chosen else ""
    if not path or not os.path.exists(path):
        candidates = sorted(glob.glob(os.path.join(folder, "*.jpg")))
        if not candidates:
            raise ScanError("samples/images 下没有样例图片，无法模拟扫描")
        path = candidates[0]
    with open(path, "rb") as handle:
        return handle.read()
