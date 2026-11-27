"""Thử bộ phát hiện kiện (ArrivalDetector) khi cảnh thật khác ảnh nền đã lưu (26/11/2026).

Phát lại khung ảnh thật của các phiên 25/11 (logs/runs/<run>/pNN/arrival/) qua bộ phát hiện
với cấu hình hiện tại, nhưng biến đổi KHUNG ẢNH để mô phỏng việc bê trạm đi chỗ khác mà
không chụp nền lại: đèn sáng/tối hơn, có vật lạ đứng yên trong khung, camera xê dịch/xoay.
Ảnh nền giữ nguyên (ảnh cũ). In ra mỗi kịch bản: số kiện dừng được, vị trí dừng, lỗi đèn,
lỗi lệch nền.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import cv2
import numpy as np

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "src"))

from machine_vision.config import load_config  # noqa: E402
from machine_vision.services.arrival import ArrivalDetector, ArrivalSettings  # noqa: E402

RUNS = ["20261125_123942", "20261125_152136"]


def shift(img, dx, dy):
    m = np.float32([[1, 0, dx], [0, 1, dy]])
    return cv2.warpAffine(img, m, (img.shape[1], img.shape[0]), borderMode=cv2.BORDER_REPLICATE)


def rotate(img, deg):
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), deg, 1.0)
    return cv2.warpAffine(img, m, (w, h), borderMode=cv2.BORDER_REPLICATE)


def patch(img, kind):
    out = img.copy()
    h, w = out.shape[:2]
    # Vật lạ đứng yên trong vùng ROI (ROI x 0.35..0.65): mép băng phía trên khung.
    x0, x1, y0, y1 = int(0.36 * w), int(0.44 * w), int(0.05 * h), int(0.20 * h)
    if kind == "bright":   # mẩu giấy trắng / băng keo sáng
        out[y0:y1, x0:x1] = (235, 235, 235)
    else:                  # vật tối (bút, dây điện)
        out[y0:y1, x0:x1] = (20, 20, 20)
    return out


SCENARIOS = {
    "goc (khong doi)": lambda f: f,
    "phong sang hon x1.3": lambda f: np.clip(f.astype(np.float32) * 1.3, 0, 255).astype(np.uint8),
    "phong toi hon x0.7": lambda f: np.clip(f.astype(np.float32) * 0.7, 0, 255).astype(np.uint8),
    "den gan tat x0.4": lambda f: np.clip(f.astype(np.float32) * 0.4, 0, 255).astype(np.uint8),
    "vat la sang dung yen": lambda f: patch(f, "bright"),
    "vat la toi dung yen": lambda f: patch(f, "dark"),
    "camera lech 1% (~13 px)": lambda f: shift(f, 0.01 * f.shape[1], 0.01 * f.shape[0]),
    "camera lech 3%": lambda f: shift(f, 0.03 * f.shape[1], 0.03 * f.shape[0]),
    "camera xoay 2 do": lambda f: rotate(f, 2.0),
    "camera lech 10%": lambda f: shift(f, 0.10 * f.shape[1], 0.0),
}


def replay(folder: Path, settings: ArrivalSettings, change, warmup_s: float = 0.0):
    stamps = json.loads((folder / "arrival" / "stamps.json").read_text(encoding="utf-8"))
    names = sorted(stamps)
    first = cv2.imread(str(folder / "arrival" / names[0]))
    bg = cv2.imread(str(folder.parent / "background.png"))
    bg = cv2.resize(bg, (first.shape[1], first.shape[0]), interpolation=cv2.INTER_AREA)
    det = ArrivalDetector(bg, settings)
    fires, light, mismatch = [], False, False
    # Khởi động: băng chạy trống vài giây ở cảnh MỚI (ảnh nền cũ đã biến đổi) trước khi kiện tới.
    t0 = stamps[names[0]]
    for k in range(int(warmup_s * 12)):
        det.update(change(bg), t0 - warmup_s + k / 12)
    for name in names:
        frame = change(cv2.imread(str(folder / "arrival" / name)))
        t = stamps[name]
        if det.update(frame, t):
            b = det.state.blob
            fires.append((round(b.start, 2), round(b.end, 2), det.state.overlong))
        light = light or det.light_fault(t)
        mismatch = mismatch or det.background_mismatch(t, hold_s=6.0)
    return fires, light, mismatch, len(names), stamps[names[-1]] - stamps[names[0]]


def main() -> None:
    config = load_config(PROJECT / "config" / "default.yaml").raw
    settings = ArrivalSettings.from_config(config["station_cycle"].get("arrival"))
    folders = []
    for run in RUNS:
        for p in sorted((Path(os.environ.get("RUNS_ROOT", PROJECT / "logs" / "runs")) / run).glob("p*")):
            meta = json.loads((p / "meta.json").read_text(encoding="utf-8"))
            if (p / "arrival" / "stamps.json").exists() and meta.get("fired_frame") is not None:
                folders.append(p)
    print(f"{len(folders)} kien co khung anh luc den (live da dung)")
    import os
    warm = float(os.environ.get("WARMUP_S", "0"))
    print(f"khoi dong bang trong {warm} s truoc moi kien")
    for label, change in SCENARIOS.items():
        ok = inside = light_n = mis_n = 0
        detail = []
        for p in folders:
            fires, light, mis, n, dur = replay(p, settings, change, warm)
            ok += bool(fires)
            inside += bool(fires) and fires[0][0] >= 0.0 and fires[0][1] <= 1.0 and not fires[0][2]
            light_n += light
            mis_n += mis
            detail.append(f"{p.parent.name[-6:]}/{p.name}:{fires[0][:2] if fires else '-'}")
        print(f"{label:26s} dung {ok}/{len(folders)} | nam tron {inside} | loi den {light_n} | loi lech nen {mis_n}")
        if label.startswith("goc") or ok < len(folders):
            print("    " + "  ".join(detail))


if __name__ == "__main__":
    main()
