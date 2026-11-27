"""Figures for docs/vi/QUY_TRINH_XAY_DUNG.md and docs/how-it-was-built.md.

Usage:
    python scripts/make_algorithm_figures.py logs/runs/20261125_152136/p01 --out docs/media/algorithm

Every figure comes from real frames of the 2026-11-25 conveyor runs (logs/runs/, recorded
by ui/run_recorder.py) and runs the same code as the station (ArrivalDetector, QrReader,
similarity_transform). Label text is pixelated; only the QR stays readable.

Outputs:
    camera_distance.png    sharpness of the label vs camera height (2026-09-22 study)
    arrival_stages.png     one frame through the arrival detector, step by step
    brightness_gain.png    histogram of current/background ratio -> lighting gain
    stop_timing.png        parcel ends and predicted centre vs time, STOP instant
    burst_focus.png        focus score of the 15-frame burst
    qr_finder.png          finder pattern scan line, the 1:1:3:1:1 run lengths
    qr_variants.png        the image variants tried by the QR reader
    similarity_vs_homography.png  2 px corner noise: homography vs similarity rectification
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import matplotlib
import matplotlib.ticker

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "src"))
sys.path.insert(0, str(PROJECT / "scripts"))

from machine_vision.app import build_pipeline  # noqa: E402
from machine_vision.config import load_config  # noqa: E402
from machine_vision.imaging.enhancement import qr_variants  # noqa: E402
from machine_vision.imaging.focus import assess_focus  # noqa: E402
from machine_vision.imaging.perspective import order_quad, similarity_transform, square_qr_target  # noqa: E402
from machine_vision.services.arrival import ArrivalDetector, ArrivalSettings  # noqa: E402
from make_readme_media import label_mask_canvas, label_mask_in_frame, pixelate  # noqa: E402

GREEN, AMBER, RED, GREY, INK = "#2E8B57", "#E0A000", "#C0392B", "#8A9196", "#202427"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.spines.top": False,
                     "axes.spines.right": False, "figure.dpi": 110})


def rgb(img):
    return cv2.cvtColor(img, cv2.COLOR_BGR2RGB) if img.ndim == 3 else img


def save(fig, out: Path, name: str) -> None:
    fig.savefig(out / name, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(name)


# --------------------------------------------------------------------- camera height
def camera_distance(out: Path) -> None:
    """Numbers from docs/capture_analysis_2026-09-22.md (70 photos, QR read 70/70)."""
    cm = [15, 20, 25, 30, 35, 40]
    label = [9.40, 11.25, 17.46, 19.57, 25.28, 26.07]
    logo = [12.95, 14.95, 18.87, 18.53, 19.94, 24.15]
    fig, ax = plt.subplots(figsize=(6.4, 3.2))
    ax.plot(cm, label, "o-", color=GREEN, label="whole label")
    ax.plot(cm, logo, "s--", color=GREY, label="logo area")
    ax.axvspan(35, 40.5, color=AMBER, alpha=0.15)
    ax.text(37.5, 10, "chosen\n40 cm", ha="center", color=INK)
    ax.set_xlabel("camera height above the label (cm)")
    ax.set_ylabel("sharpness after rectification")
    ax.set_title("Camera height study, 70 photos (QR decoded on all 70)", loc="left")
    ax.legend(frameon=False, loc="upper left")
    save(fig, out, "camera_distance.png")


# --------------------------------------------------------------------- arrival
def load_arrival(folder: Path, config: dict):
    settings = ArrivalSettings.from_config(config["station_cycle"]["arrival"])
    stamps = json.loads((folder / "arrival" / "stamps.json").read_text(encoding="utf-8"))
    names = sorted(stamps)
    first = cv2.imread(str(folder / "arrival" / names[0]))
    h, w = first.shape[:2]
    background = cv2.imread(str(folder.parent / "background.png"))
    background = cv2.resize(background, (w, h), interpolation=cv2.INTER_AREA)
    return settings, stamps, names, background


def run_detector(folder: Path, config: dict):
    settings, stamps, names, background = load_arrival(folder, config)
    det = ArrivalDetector(background, settings)
    rows, fired_at = [], None
    for k, name in enumerate(names):
        frame = cv2.imread(str(folder / "arrival" / name))
        fired = det.update(frame, stamps[name])
        st = det.state
        rows.append(dict(k=k, name=name, t=stamps[name], blob=st.blob, v=st.velocity, inside=st.inside,
                         moved=st.moved, gain=det.last_gain))
        if fired and fired_at is None:
            fired_at = k
            break
    return rows, fired_at, settings, background


def arrival_stages(folder: Path, config: dict, out: Path, rows, fired_at) -> None:
    settings, stamps, names, background = load_arrival(folder, config)
    det = ArrivalDetector(background, settings)
    # warm the detector exactly as on the station, stop at the STOP frame
    for name in names[:fired_at + 1]:
        frame = cv2.imread(str(folder / "arrival" / name))
        det.update(frame, stamps[name])
    current, difference, texture = det._difference(frame)
    s = settings
    lightness = current[:, :, 0]
    changed = difference > s.difference_threshold
    glare = (lightness < s.glare_max_lightness) & (texture < s.glare_max_texture)
    mask = np.uint8(changed & ~glare) * 255
    kernel = np.ones((5, 5), np.uint8)
    clean = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    clean = cv2.morphologyEx(clean, cv2.MORPH_CLOSE, kernel, iterations=2)
    blob = det.state.blob

    ref_small = det._small(background)
    cur_small = det._small(frame)
    blurred = lambda im: cv2.GaussianBlur(im, (0, 0), 2.0)   # label text unreadable at this size anyway
    panels = [
        (blurred(ref_small), "1. empty belt\n(background)"),
        (blurred(cur_small), "2. current frame\n(ROI, 320 px wide)"),
        (np.clip(difference, 0, 80), "3. Lab difference\n(brighter = more)"),
        (np.uint8(changed) * 255, f"4. changed\n(diff > {s.difference_threshold:g})"),
        (np.uint8(glare & changed) * 255, "5. glare: dark (L<80)\nand smooth"),
        (clean, "6. minus glare,\nopen + close"),
    ]
    fig, axes = plt.subplots(1, 7, figsize=(13, 4.6))
    for ax, (img, title) in zip(axes, panels):
        ax.imshow(rgb(img) if img.ndim == 3 else img, cmap="magma" if "Lab" in title else "gray")
        ax.set_title(title, fontsize=9, loc="left")
        ax.axis("off")
    ax = axes[-1]
    view = rgb(blurred(cur_small)).copy()
    hgt = view.shape[0]
    if blob is not None:
        y0, y1 = int(blob.start * hgt), int(blob.end * hgt)
        cv2.rectangle(view, (2, y0), (view.shape[1] - 3, y1), (190, 40, 30), 2)
    m = int(s.edge_margin * hgt)
    for y in (m, hgt - m):
        cv2.line(view, (0, y), (view.shape[1], y), (240, 190, 20), 1)
    cv2.line(view, (0, hgt // 2), (view.shape[1], hgt // 2), (255, 255, 255), 1)
    ax.imshow(view)
    ax.set_title("7. largest moving blob\nfully inside: STOP", fontsize=9, loc="left")
    ax.axis("off")
    fig.suptitle("Arrival detector on one real frame (the frame where STOP was sent)", x=0.01, ha="left")
    save(fig, out, "arrival_stages.png")


def brightness_gain(folder: Path, config: dict, out: Path, rows) -> None:
    """Empty-belt frame (before the parcel) with the room made darker/brighter."""
    settings, stamps, names, background = load_arrival(folder, config)
    det = ArrivalDetector(background, settings)
    empty = [r["name"] for r in rows if r["blob"] is None] or [names[0]]
    frame = cv2.imread(str(folder / "arrival" / empty[0]))
    ref = cv2.cvtColor(det._small(background), cv2.COLOR_BGR2GRAY).astype(np.float32)
    fig, ax = plt.subplots(figsize=(6.6, 3.2))
    for factor, color in ((0.6, GREY), (1.0, GREEN), (1.5, AMBER)):
        scaled = np.clip(frame.astype(np.float32) * factor, 0, 255).astype(np.uint8)
        gray = cv2.cvtColor(det._small(scaled), cv2.COLOR_BGR2GRAY).astype(np.float32)
        ratio = np.log((gray + 4.0) / (ref + 4.0))
        hist, edges = np.histogram(ratio, bins=120, range=(-1.5, 1.5))
        centres = np.exp(0.5 * (edges[1:] + edges[:-1]))
        peak = centres[int(np.argmax(hist))]
        ax.plot(centres, hist / hist.max(), color=color, label=(f"recorded frame: gain {peak:.2f}" if factor == 1 else f"same frame x{factor:g}: gain {peak:.2f}"))
        ax.axvline(peak, color=color, lw=0.8, ls=":")
    ax.set_xscale("log")
    ax.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
    ax.set_xticks([0.4, 0.6, 1, 1.5, 2.5])
    ax.set_xticklabels(["0.4", "0.6", "1", "1.5", "2.5"])
    ax.set_xlim(0.3, 3)
    ax.set_xlabel("brightness ratio, current / empty-belt reference (per pixel)")
    ax.set_ylabel("pixels (normalised)")
    ax.set_title("Empty belt vs reference: the histogram peak is the lighting gain", loc="left")
    ax.legend(frameon=False, fontsize=9)
    save(fig, out, "brightness_gain.png")


def stop_timing(out: Path, rows, fired_at, settings) -> None:
    rows = [r for r in rows if r["blob"] is not None]
    t0 = rows[0]["t"]
    t = np.array([r["t"] - t0 for r in rows])
    start = np.array([r["blob"].start for r in rows])
    end = np.array([r["blob"].end for r in rows])
    centre = np.array([r["blob"].centre for r in rows])
    v = np.array([r["v"] for r in rows])
    predicted = centre + v * settings.latency_s
    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    ax.fill_between(t, start, end, color=GREEN, alpha=0.18, label="parcel (start..end)")
    ax.plot(t, centre, color=GREEN, label="centre")
    ax.plot(t, predicted, color=RED, ls="--", label=f"centre predicted {settings.latency_s:.2f} s ahead")
    ax.axhline(settings.center_line, color=INK, lw=0.8)
    for y in (settings.edge_margin, 1 - settings.edge_margin):
        ax.axhline(y, color=AMBER, lw=0.8, ls=":")
    ax.text(t[0], settings.center_line + 0.02, "centre line", fontsize=8)
    ax.text(t[-1] * 0.55, 1 - settings.edge_margin - 0.015, "ROI edge margin", fontsize=8, color="#8C5B00")
    ax.text(1.2, 0.2, "parcel placed by hand,\nbelt starts later", fontsize=8, color=GREY, ha="center")
    ax.axvline(t[-1], color=RED, lw=1.2)
    ax.text(t[-1], 0.05, " STOP", color=RED, fontweight="bold")
    ax.set_ylim(-0.02, 1.05)
    ax.invert_yaxis()
    ax.set_xlabel("time since the parcel entered the view (s)")
    ax.set_ylabel("position along the ROI (0 = top)")
    ax.set_title("When to stop: fully inside, and the predicted centre reached the line", loc="left")
    ax.legend(frameon=False, fontsize=8, loc="upper left", bbox_to_anchor=(1.0, 1.0))
    save(fig, out, "stop_timing.png")


# --------------------------------------------------------------------- inspection
def burst_focus(burst, best_index: int, out: Path) -> None:
    lap, ten, motion = [], [], []
    prev = None
    for f in burst:
        m = assess_focus(f, prev)
        lap.append(m.laplacian)
        ten.append(m.tenengrad)
        motion.append(m.motion)
        prev = f
    score = np.array(lap) + 0.02 * np.array(ten)
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(6.6, 4.2), sharex=True, height_ratios=[3, 1.3])
    colors = [GREEN if i == best_index else GREY for i in range(len(burst))]
    a1.bar(range(len(burst)), score, color=colors)
    spread = max(float(score.max() - score.min()), 1e-6)
    a1.set_ylim(score.min() - 0.6 * spread, score.max() + 0.3 * spread)
    a1.set_ylabel("Laplacian var\n+ 0.02 Tenengrad")
    a1.set_title("Burst of 15 frames after the belt stopped: the sharpest one is used", loc="left")
    a2.plot(range(len(burst)), motion, "o-", color=INK, ms=3)
    a2.set_ylabel("motion")
    a2.set_xlabel("frame in the burst")
    a2.set_xticks(range(len(burst)))
    save(fig, out, "burst_focus.png")


def qr_finder(out: Path) -> None:
    encoder = cv2.QRCodeEncoder.create()
    code = encoder.encode("SPXVN000000000 demo")
    module = 12
    img = cv2.resize(code, None, fx=module, fy=module, interpolation=cv2.INTER_NEAREST)
    img = cv2.copyMakeBorder(img, 2 * module, 2 * module, 2 * module, 2 * module, cv2.BORDER_CONSTANT, value=255)
    ys, xs = np.where(img < 128)
    bx, by = int(xs.min()), int(ys.min())           # top-left corner of the top-left finder
    row = by + int(3.5 * module)                    # through its centre
    profile = img[row, bx - 2 * module: bx + 9 * module]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9.5, 3.8), width_ratios=[1, 1.4])
    a1.imshow(img, cmap="gray")
    a1.plot([bx - 2 * module, bx + 9 * module], [row, row], color=RED, lw=2)
    a1.set_title("Finder patterns: 3 corners, one scan line", loc="left", fontsize=10)
    a1.axis("off")
    x = np.arange(profile.size) / module - 2
    a2.step(x, profile < 128, where="post", color=INK)
    edges = [0, 1, 2, 5, 6, 7]
    for a, b, lab in zip(edges, edges[1:], ["1", "1", "3", "1", "1"]):
        a2.annotate("", (a, 1.15), (b, 1.15), arrowprops=dict(arrowstyle="<->", color=RED))
        a2.text(0.5 * (a + b), 1.22, lab, ha="center", color=RED, fontweight="bold")
    a2.set_xlim(-2, 9)
    a2.set_ylim(-0.1, 1.4)
    a2.set_yticks([0, 1])
    a2.set_yticklabels(["white", "black"])
    a2.set_xlabel("position along the line (modules)")
    a2.set_title("dark:light:dark:light:dark = 1:1:3:1:1, at any angle or size", loc="left", fontsize=10)
    save(fig, out, "qr_finder.png")


def qr_crop(best, corners, grow=0.6):
    quad = order_quad(corners)
    x0, y0 = quad.min(axis=0)
    x1, y1 = quad.max(axis=0)
    px, py = grow * (x1 - x0), grow * (y1 - y0)
    xa, ya = int(max(0, x0 - px)), int(max(0, y0 - py))
    xb, yb = int(min(best.shape[1], x1 + px)), int(min(best.shape[0], y1 + py))
    return best[ya:yb, xa:xb], (xa, ya)


def qr_variants_figure(safe_best, corners, out: Path) -> None:
    crop, _ = qr_crop(safe_best, corners, grow=0.25)
    names = ["grey", "CLAHE", "unsharp", "upscaled x2", "Otsu", "adaptive Gauss",
             "inverted upscaled", "inverted Otsu", "inverted adaptive"]
    variants = qr_variants(crop)
    fig, axes = plt.subplots(1, len(variants), figsize=(14, 2.2))
    for ax, img, name in zip(axes, variants, names):
        ax.imshow(img, cmap="gray")
        ax.set_title(name, fontsize=8)
        ax.axis("off")
    fig.suptitle("Variants tried in order until one decodes (ZXing-C++, OpenCV last)", x=0.01, ha="left", y=1.08)
    save(fig, out, "qr_variants.png")


def similarity_vs_homography(best, corners, label_cfg, out: Path, trials: int = 400) -> None:
    """Monte Carlo: jitter the 4 QR corners by up to 2 px, see where the far end of the label lands."""
    rect = label_cfg["rectification"]
    W, H = int(label_cfg.get("rectify_width", 1050)), int(label_cfg.get("rectify_height", 1480))
    x, y, w, h = square_qr_target(rect["qr_target_roi"], W, H)
    dst = np.float32([[x * W, y * H], [(x + w) * W, y * H], [(x + w) * W, (y + h) * H], [x * W, (y + h) * H]])
    src = order_quad(corners).astype(np.float32)
    sim0 = similarity_transform(src, dst)
    label = cv2.warpAffine(best, sim0, (W, H), flags=cv2.INTER_CUBIC)
    label = pixelate(label, label_mask_canvas(label_cfg), 26)
    # probe points on the canvas, far from the QR (QR sits bottom-right on this label)
    probes = np.float32([[0.08 * W, 0.06 * H], [0.5 * W, 0.06 * H], [0.08 * W, 0.5 * H]])
    inv = cv2.invertAffineTransform(sim0)
    probes_src = (inv[:, :2] @ probes.T).T + inv[:, 2]
    rng = np.random.default_rng(0)
    err = {"homography": [], "similarity": []}
    for _ in range(trials):
        noisy = src + rng.uniform(-2, 2, src.shape).astype(np.float32)
        hm = cv2.getPerspectiveTransform(noisy, dst)
        ph = cv2.perspectiveTransform(probes_src[None], hm)[0]
        sm = similarity_transform(noisy, dst)
        ps = (sm[:, :2] @ probes_src.T).T + sm[:, 2]
        err["homography"].append(ph - probes)
        err["similarity"].append(ps - probes)
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 4.6), width_ratios=[1, 1.5])
    a1.imshow(rgb(label))
    a1.add_patch(plt.Rectangle((x * W, y * H), w * W, h * H, fill=False, ec=GREEN, lw=1.5))
    a1.scatter(probes[:, 0], probes[:, 1], s=60, c=RED, marker="x")
    a1.set_title("Rectified label (similarity). Green: QR anchor,\nred: probe points far from the QR", fontsize=9, loc="left")
    a1.axis("off")
    for name, color in (("homography", RED), ("similarity", GREEN)):
        e = np.concatenate(err[name])
        r = np.hypot(e[:, 0], e[:, 1])
        a2.scatter(e[:, 0], e[:, 1], s=4, alpha=0.35, color=color,
                   label=f"{name}: median {np.median(r):.1f} px, 95% {np.percentile(r, 95):.1f} px")
    a2.axhline(0, color=GREY, lw=0.6)
    a2.axvline(0, color=GREY, lw=0.6)
    a2.set_aspect("equal", "datalim")
    a2.set_xlabel("shift of the probe point, x (label px)")
    a2.set_ylabel("y (label px)")
    a2.set_title(f"QR corners jittered by up to 2 px, {trials} trials", loc="left", fontsize=10)
    a2.legend(frameon=False, fontsize=8, loc="upper left")
    save(fig, out, "similarity_vs_homography.png")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("parcel", type=Path)
    parser.add_argument("--out", type=Path, default=PROJECT / "docs" / "media" / "algorithm")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    config = load_config(PROJECT / "config" / "default.yaml").raw

    camera_distance(args.out)
    rows, fired_at, settings, _bg = run_detector(args.parcel, config)
    if fired_at is None:
        raise SystemExit("detector did not fire on this parcel")
    arrival_stages(args.parcel, config, args.out, rows, fired_at)
    brightness_gain(args.parcel, config, args.out, rows)
    stop_timing(args.out, rows, fired_at, settings)

    meta = json.loads((args.parcel / "meta.json").read_text(encoding="utf-8"))
    burst = [cv2.imread(str(args.parcel / "burst" / n)) for n in meta["bursts"][0]]
    pipeline, _ = build_pipeline(config, PROJECT, PROJECT)
    pipeline.set_bench_mode(False)
    best, _metrics = pipeline.choose_best_frame(burst)
    same = [i for i, f in enumerate(burst) if np.array_equal(f, best)]
    burst_focus(burst, same[0] if same else 0, args.out)
    qr_finder(args.out)
    qr = pipeline.qr_reader.read(best)
    if qr is None or qr.corners is None:
        raise SystemExit("QR not found on the best frame")
    mask, _ = label_mask_in_frame(qr.corners, config["label"], best.shape)
    safe = pixelate(best, mask, block=22)
    qr_variants_figure(safe, qr.corners, args.out)
    similarity_vs_homography(best, qr.corners, config["label"], args.out)


if __name__ == "__main__":
    main()
