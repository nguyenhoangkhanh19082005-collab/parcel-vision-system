"""Build the README figures/GIFs from a recorded automatic run (logs/runs/, ui/run_recorder.py).

Usage:
    python scripts/make_readme_media.py logs/runs/20261125_152136/p01 --out docs/media

Outputs (all from real camera frames of the 2026-11-25 conveyor runs):
* arrival_detection.gif  camera view + background-difference mask while the parcel rides in,
                         until the detector fires STOP (ArrivalDetector, current config).
* inspection_steps.png   burst sharpness -> QR found -> label rectified on the QR -> result.
* inspection_steps.gif   the same four panels one after another.

Privacy: label text (sender/recipient blocks) is pixelated on every image; only the QR
and the routing code area stay readable. Arrival frames are shown downscaled (640 px).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "src"))

from machine_vision.app import build_pipeline  # noqa: E402
from machine_vision.config import load_config  # noqa: E402
from machine_vision.imaging.perspective import (  # noqa: E402
    order_quad,
    similarity_transform,
    square_qr_target,
)
from machine_vision.services.arrival import ArrivalDetector, ArrivalSettings  # noqa: E402

INK = (40, 35, 30)
GREEN = (80, 200, 120)
AMBER = (40, 170, 240)
RED = (60, 60, 230)
WHITE = (255, 255, 255)
FONT = cv2.FONT_HERSHEY_SIMPLEX


def text(img, s, org, scale=0.55, color=WHITE, thick=1):
    cv2.putText(img, s, org, FONT, scale, (0, 0, 0), thick + 2, cv2.LINE_AA)
    cv2.putText(img, s, org, FONT, scale, color, thick, cv2.LINE_AA)


def pixelate(img, mask, block=14):
    small = cv2.resize(img, (max(1, img.shape[1] // block), max(1, img.shape[0] // block)),
                       interpolation=cv2.INTER_AREA)
    mosaic = cv2.resize(small, (img.shape[1], img.shape[0]), interpolation=cv2.INTER_NEAREST)
    out = img.copy()
    out[mask > 0] = mosaic[mask > 0]
    return out


def save_gif(frames_bgr, path, fps, colors=96):
    images = [Image.fromarray(cv2.cvtColor(f, cv2.COLOR_BGR2RGB)) for f in frames_bgr]
    picks = [images[0], images[len(images) // 2], images[-1]]
    montage = Image.new("RGB", (picks[0].width, picks[0].height * 3))
    for i, im in enumerate(picks):
        montage.paste(im, (0, i * picks[0].height))
    palette = montage.quantize(colors=colors, method=Image.Quantize.MEDIANCUT)
    images = [im.quantize(palette=palette, dither=Image.Dither.NONE) for im in images]
    durations = fps if isinstance(fps, list) else [int(1000 / fps)] * len(images)
    images[0].save(path, save_all=True, append_images=images[1:], duration=durations, loop=0,
                   optimize=True, disposal=1)


# --------------------------------------------------------------------------- arrival GIF
def arrival_gif(folder: Path, config: dict, out: Path, show_from: int = 0) -> None:
    settings = ArrivalSettings.from_config(config["station_cycle"]["arrival"])
    stamps = json.loads((folder / "arrival" / "stamps.json").read_text(encoding="utf-8"))
    names = sorted(stamps)
    first = cv2.imread(str(folder / "arrival" / names[0]))
    h, w = first.shape[:2]
    background = cv2.imread(str(folder.parent / "background.png"))
    background = cv2.resize(background, (w, h), interpolation=cv2.INTER_AREA)
    det = ArrivalDetector(background, settings)
    rx, ry, rw, rh = settings.roi
    x0, x1, y0, y1 = int(rx * w), int((rx + rw) * w), int(ry * h), int((ry + rh) * h)

    W, H = 640, 360
    sx = W / w
    frames, durations, fired_at = [], [], None
    for k, name in enumerate(names):
        frame = cv2.imread(str(folder / "arrival" / name))
        _, difference, texture = det._difference(frame)           # same maths as update()
        fired = det.update(frame, stamps[name])
        st = det.state
        if fired and fired_at is None:
            fired_at = k
        if (k % 2 or k < show_from) and not fired and fired_at is None:
            continue                                               # hand placing the parcel: skip                                               # 15 fps GIF from ~30 fps
        view = cv2.resize(frame, (W, H), interpolation=cv2.INTER_AREA)
        bx0, bx1 = int(0.18 * W), int(0.78 * W)
        view[:, bx0:bx1] = cv2.GaussianBlur(view[:, bx0:bx1], (0, 0), 1.8)
        cv2.rectangle(view, (int(x0 * sx), int(y0 * sx)), (int(x1 * sx) - 1, int(y1 * sx) - 1), AMBER, 1)
        cy = int((y0 + 0.5 * (y1 - y0)) * sx)
        cv2.line(view, (int(x0 * sx) - 12, cy), (int(x1 * sx) + 12, cy), (180, 180, 180), 1, cv2.LINE_AA)
        stopped = fired_at is not None
        if st.blob is not None:
            by0 = int((y0 + st.blob.start * (y1 - y0)) * sx)
            by1 = int((y0 + st.blob.end * (y1 - y0)) * sx)
            color = RED if stopped else (GREEN if st.inside else AMBER)
            cv2.rectangle(view, (int(x0 * sx) + 3, by0), (int(x1 * sx) - 4, by1), color, 2)
        text(view, "ROI", (int(x0 * sx) + 4, 16), 0.45, AMBER)
        text(view, "centre", (int(x1 * sx) + 14, cy + 5), 0.42, (200, 200, 200))
        if stopped:
            cv2.rectangle(view, (0, H - 44), (W, H), (30, 30, 170), -1)
            text(view, "STOP sent: parcel fully inside, centred", (int(0.15 * W) + 10, H - 16), 0.55)
        # right panel: what the detector "sees" (Lab difference inside the ROI)
        mask = (difference > settings.difference_threshold).astype(np.uint8) * 255
        ph = H
        pw = int(mask.shape[1] * ph / mask.shape[0])
        panel = cv2.resize(cv2.applyColorMap(mask, cv2.COLORMAP_BONE), (pw, ph), interpolation=cv2.INTER_NEAREST)
        side = np.full((H, 400, 3), (34, 30, 28), np.uint8)
        side[:, :pw] = panel
        tx = pw + 12
        text(side, "difference vs", (tx, 28), 0.5)
        text(side, "empty belt (Lab)", (tx, 48), 0.5)
        state = "STOP" if stopped else ("inside" if st.inside else ("moving" if st.moved else
                                                                  ("present" if st.present else "empty")))
        rows = [("state", state), ("speed", f"{st.velocity:+.2f} ROI/s"), ("gain", f"x{det.last_gain:.2f}"),
                ("frame", f"{st.frame_interval * 1000:.0f} ms")]
        for i, (key, val) in enumerate(rows):
            text(side, key, (tx, 100 + i * 44), 0.45, (170, 170, 170))
            text(side, val, (tx, 120 + i * 44), 0.55, RED if val == "STOP" else WHITE)
        frames.append(np.hstack([view[:, int(0.15 * W):int(0.85 * W)], side]))
        durations.append(66)
        if fired_at is not None and len(frames) > 2 and k >= fired_at + 14:
            break
    durations[-1] = 1800
    save_gif(frames, out / "arrival_detection.gif", durations, colors=64)
    print("arrival_detection.gif", len(frames), "frames")


# --------------------------------------------------------------------------- inspection
def label_mask_in_frame(corners, label_cfg, shape):
    """Pixels of the label (minus QR + routing code band) in frame coordinates."""
    rect = label_cfg["rectification"]
    W, H = int(label_cfg.get("rectify_width", 1050)), int(label_cfg.get("rectify_height", 1480))
    x, y, w, h = square_qr_target(rect["qr_target_roi"], W, H)
    dst = np.float32([[x * W, y * H], [(x + w) * W, y * H], [(x + w) * W, (y + h) * H], [x * W, (y + h) * H]])
    M = similarity_transform(order_quad(corners), dst)
    canvas = np.full((H, W), 255, np.uint8)
    pad = 0.03
    canvas[int((y - pad) * H):int((y + h + pad) * H), int((x - pad) * W):int((x + w + pad) * W)] = 0
    inv = cv2.invertAffineTransform(M)
    return cv2.warpAffine(canvas, inv, (shape[1], shape[0]), flags=cv2.INTER_NEAREST, borderValue=0), M


def label_mask_canvas(label_cfg):
    rect = label_cfg["rectification"]
    W, H = int(label_cfg.get("rectify_width", 1050)), int(label_cfg.get("rectify_height", 1480))
    x, y, w, h = square_qr_target(rect["qr_target_roi"], W, H)
    canvas = np.full((H, W), 255, np.uint8)
    pad = 0.03
    canvas[int((y - pad) * H):int((y + h + pad) * H), int((x - pad) * W):int((x + w + pad) * W)] = 0
    return canvas


def panel(img, title, sub, size=(420, 520)):
    pw, ph = size
    out = np.full((ph, pw, 3), (34, 30, 28), np.uint8)
    scale = min((pw - 20) / img.shape[1], (ph - 90) / img.shape[0])
    im = cv2.resize(img, (int(img.shape[1] * scale), int(img.shape[0] * scale)), interpolation=cv2.INTER_AREA)
    ox = (pw - im.shape[1]) // 2
    out[70:70 + im.shape[0], ox:ox + im.shape[1]] = im
    text(out, title, (12, 30), 0.62, WHITE, 2)
    text(out, sub, (12, 56), 0.45, (190, 190, 190))
    return out


def inspection_media(folder: Path, config: dict, out: Path) -> None:
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    burst = [cv2.imread(str(folder / "burst" / n)) for n in meta["bursts"][0]]
    pipeline, _ = build_pipeline(config, PROJECT, PROJECT)
    pipeline.set_bench_mode(False)
    best, metrics = pipeline.choose_best_frame(burst)
    qr = pipeline.qr_reader.read(best)
    if qr is None or qr.corners is None:
        raise SystemExit("QR not found on the best frame")
    label_cfg = config["label"]
    mask, _ = label_mask_in_frame(qr.corners, label_cfg, best.shape)
    safe = pixelate(best, mask, block=22)

    # 1. burst sharpness
    from machine_vision.imaging.focus import assess_focus  # noqa: E402
    scores = []
    for f in burst:
        m = assess_focus(f)
        scores.append(m.laplacian + 0.02 * m.tenengrad)
    chart = np.full((300, 520, 3), (34, 30, 28), np.uint8)
    top = max(scores) or 1
    same = [i for i, f in enumerate(burst) if f.shape == best.shape and np.array_equal(f, best)]
    ib = same[0] if same else int(np.argmax(scores))
    for i, s in enumerate(scores):
        bh = int(220 * s / top)
        x = 20 + i * 33
        cv2.rectangle(chart, (x, 260 - bh), (x + 24, 260), GREEN if i == ib else (120, 120, 120), -1)
        text(chart, f"{i}", (x + 5, 285), 0.4, (180, 180, 180))
    text(chart, "score = Laplacian var + 0.02 * Tenengrad", (20, 24), 0.48)
    p1 = panel(chart, "1. Burst of 15 frames", "pick the sharpest (green)")

    # 2. QR found (crop around label)
    ys, xs = np.where(mask > 0)
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    padx, pady = int(0.25 * (x1 - x0)), int(0.15 * (y1 - y0))
    crop_box = (max(0, x0 - padx), max(0, y0 - pady), min(best.shape[1], x1 + padx), min(best.shape[0], y1 + pady))
    view = safe.copy()
    quad = order_quad(qr.corners).astype(np.int32)
    cv2.polylines(view, [quad], True, GREEN, 6, cv2.LINE_AA)
    for c in quad:
        cv2.circle(view, tuple(int(v) for v in c), 14, AMBER, -1)
    cx0, cy0, cx1, cy1 = crop_box
    p2 = panel(view[cy0:cy1, cx0:cx1], "2. QR found by finder patterns", f"ZXing-C++: {qr.text}")

    # 3. rectified label
    label, _, _ = pipeline._prepare_label(best, qr)
    label_safe = pixelate(label, label_mask_canvas(label_cfg), block=26)
    p3 = panel(label_safe, "3. Label rectified on the QR", "4-DOF similarity -> 1050 x 1480 canvas")

    # 4. result
    result = (meta.get("results") or [{}])[0]
    card = np.full((420, 520, 3), (34, 30, 28), np.uint8)
    decision = result.get("decision", "?")
    text(card, decision, (30, 110), 2.2, GREEN if decision == "PASS" else RED, 4)
    lines = [f"waybill  {result.get('qr_text', '')}",
             f"QR read on {result.get('qr_ratio', 0) * 100:.0f}% of burst" if result.get("qr_ratio") else "QR read on the burst",
             "lookup orders -> destination bin",
             "upload sorting_logs (outbox if offline)"]
    for i, s in enumerate(lines):
        text(card, s, (30, 190 + i * 48), 0.62)
    p4 = panel(card, "4. Decision", "PASS -> robot pick point, else reject bin")

    strip = np.hstack([p1, p2, p3, p4])
    cv2.imwrite(str(out / "inspection_steps.png"), strip)
    save_gif([p1, p2, p3, p4], out / "inspection_steps.gif", [1600, 1600, 1600, 2200], colors=128)
    print("inspection_steps", strip.shape, "best frame", ib)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("parcel", type=Path, help="logs/runs/<run>/pNN")
    parser.add_argument("--from-frame", type=int, default=0, help="first arrival frame shown")
    parser.add_argument("--out", type=Path, default=PROJECT / "docs" / "media")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    config = load_config(PROJECT / "config" / "default.yaml").raw
    arrival_gif(args.parcel, config, args.out, args.from_frame)
    inspection_media(args.parcel, config, args.out)


if __name__ == "__main__":
    main()
