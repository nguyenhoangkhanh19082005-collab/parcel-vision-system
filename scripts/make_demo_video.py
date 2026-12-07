"""Demo video from recorded station runs: real camera frames next to the 3D twin.

Usage:
    python scripts/make_demo_video.py logs/runs/20261125_152136 --out docs/media

Nothing here is staged. The left panel replays the frames the station camera saw on
2026-11-25 (logs/runs, ui/run_recorder.py) at their recorded timestamps, with the arrival
detector (current code) drawn on top; the phases come from the recorded cycle log. The
right panel is the Vision GUI's 3D twin, driven by the same events (scripts/twin_offscreen.py),
so it is a simulation of where the parcel is on the belt, labelled as such in the video.

Clips (folders of the run):
    p01            PASS: stop under the camera, inspect, carry to the pick point
    p02            REJECT: QR unreadable, inspected twice, runs off into the reject bin
    p04 + p05      overshoot: the parcel reaches the pick sensor uninspected, the belt
                   reverses, the camera stops it on the way back, PASS

Outputs: demo.mp4 (H.264, 1280x720), demo_cycle.gif (p01 only, for the README),
reverse_recovery.gif (p04 + p05).
Label text is blurred on every frame; the QR and the waybill code stay visible.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import cv2
import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFont

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "src"))
sys.path.insert(0, str(PROJECT / "scripts"))

from machine_vision.app import build_pipeline  # noqa: E402
from machine_vision.config import load_config  # noqa: E402
from machine_vision.imaging.perspective import order_quad  # noqa: E402
from machine_vision.services.arrival import ArrivalDetector, ArrivalSettings  # noqa: E402
from make_readme_media import label_mask_in_frame, pixelate  # noqa: E402
from twin_offscreen import offscreen_twin, overview, snapshot  # noqa: E402

W, H, FPS = 1280, 720, 30
CAM_W = 760                     # left panel width; twin gets the rest
BAR_H = 118                     # caption bar under the camera
PWM = 40
INK, MUTED, PAPER, PANEL = (32, 36, 39), (92, 100, 106), (255, 255, 255), (242, 243, 243)
GREEN, RED, AMBER, OCHRE = (46, 106, 75), (190, 42, 31), (240, 193, 26), (140, 91, 0)
DECISION = {"PASS": GREEN, "REJECT": RED, "MANUAL_REVIEW": OCHRE}

CAPTIONS = {
    "RUNNING": ("Belt running. The camera waits until the parcel is fully in view.",
                "Băng chạy. Camera chờ tới khi kiện nằm trọn trong khung hình."),
    "REVERSE": ("The parcel reached the pick sensor uninspected: the belt runs backwards.",
                "Kiện tới cảm biến gắp khi chưa kiểm tra: băng chạy lùi về camera."),
    "SETTLING": ("STOP sent. Waiting 0.4 s for the parcel to settle.",
                 "Đã gửi lệnh dừng. Chờ 0,4 s cho kiện hết rung."),
    "INSPECTING": ("15-frame burst, sharpest frame, QR code, decision.",
                   "Chụp 15 ảnh, chọn ảnh nét nhất, đọc QR, ra quyết định."),
    "RELEASING": ("PASS: the belt carries the parcel to the robot pick point.",
                  "Đạt: băng đưa kiện tới điểm gắp của robot."),
    "EJECTING": ("Not accepted: the parcel runs off the belt into the reject bin.",
                 "Không đạt: kiện chạy hết băng, rơi xuống thùng lỗi."),
    "PICKING": ("Parcel at the pick point, waiting for the robot.",
                "Kiện ở điểm gắp, chờ robot lấy."),
}


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    for name in (("segoeuib.ttf" if bold else "segoeui.ttf"), "arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


F_BIG, F_TXT, F_SMALL, F_TAG = font(30, True), font(19), font(15), font(14, True)


def clock(text: str) -> float:
    t = datetime.strptime(text, "%H:%M:%S.%f")
    return t.hour * 3600 + t.minute * 60 + t.second + t.microsecond / 1e6


# --------------------------------------------------------------------------- data
@dataclass
class Clip:
    title: str
    frames: list[tuple[float, Path]] = field(default_factory=list)   # (stamp, jpg)
    phases: list[tuple[float, str]] = field(default_factory=list)    # (stamp, key in CAPTIONS)
    inspections: list[tuple[float, list[Path], dict]] = field(default_factory=list)
    background: Path | None = None
    settings: dict | None = None
    end: float = 0.0


def load_clip(run: Path, parcels: list[str], title: str, offset: float) -> Clip:
    """``offset``: wall clock (s of day) minus camera stamp, same for a whole run."""
    clip = Clip(title, background=run / "background.png",
                settings=json.loads((run / "settings.json").read_text(encoding="utf-8"))["arrival"])
    for name in parcels:
        folder = run / name
        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        stamps = json.loads((folder / "arrival" / "stamps.json").read_text(encoding="utf-8"))
        clip.frames += [(stamps[f], folder / "arrival" / f) for f in sorted(stamps)]
        inspect_starts = []
        for wall, phase, text in meta.get("phases", []):
            t = clock(wall) - offset
            key = "REVERSE" if phase == "RUNNING" and "lùi" in text else phase
            clip.phases.append((t, key))
            if phase == "INSPECTING":
                inspect_starts.append(t)
        results = meta.get("results") or [{}]
        for i, burst in enumerate(meta.get("bursts", [])):
            result = results[min(i, len(results) - 1)] if i == len(meta["bursts"]) - 1 else {"decision": "retry"}
            clip.inspections.append((inspect_starts[i], [folder / "burst" / b for b in burst], result))
    clip.frames.sort()
    clip.phases.sort()
    clip.end = clip.phases[-1][0] + 2.0
    return clip


def run_offset(run: Path) -> float:
    for folder in sorted(run.glob("p*")):
        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        settle = [p for p in meta.get("phases", []) if p[1] == "SETTLING"]
        if meta.get("fired_time") and settle:
            return clock(settle[0][0]) - float(meta["fired_time"])
    raise SystemExit("no fired parcel in this run: cannot align the clocks")


# --------------------------------------------------------------------------- drawing
def camera_view(frame: np.ndarray, settings: ArrivalSettings, blob, stopped: bool) -> np.ndarray:
    h, w = frame.shape[:2]
    x0f, x1f = 0.12, 0.88
    crop = frame[:, int(x0f * w):int(x1f * w)]
    ph = H - BAR_H
    view = cv2.resize(crop, (CAM_W, ph), interpolation=cv2.INTER_AREA)
    sx = CAM_W / crop.shape[1]
    rx, _ry, rw, _rh = settings.roi
    rx0 = int((rx * w - x0f * w) * sx)
    rx1 = int(((rx + rw) * w - x0f * w) * sx)
    view = cv2.GaussianBlur(view, (0, 0), 2.6)      # label text unreadable, wherever the parcel is
    cv2.rectangle(view, (rx0, 0), (rx1 - 1, ph - 1), AMBER[::-1], 2)
    cv2.line(view, (rx0 - 14, ph // 2), (rx1 + 14, ph // 2), (225, 225, 225), 1, cv2.LINE_AA)
    if blob is not None:
        color = RED if stopped else GREEN
        cv2.rectangle(view, (rx0 + 4, int(blob.start * ph)), (rx1 - 5, int(blob.end * ph)), color[::-1], 3)
    return view


def inspection_view(frame: np.ndarray, qr, label_cfg) -> np.ndarray:
    view = frame
    if qr is not None and qr.corners is not None:
        mask, _ = label_mask_in_frame(qr.corners, label_cfg, frame.shape)
        view = pixelate(frame, mask, block=22)
        quad = order_quad(qr.corners).astype(np.int32)
        cv2.polylines(view, [quad], True, GREEN[::-1], 8, cv2.LINE_AA)
    else:
        h, w = frame.shape[:2]
        view = frame.copy()
        view[:, int(0.3 * w):int(0.7 * w)] = cv2.GaussianBlur(view[:, int(0.3 * w):int(0.7 * w)], (0, 0), 8)
    h, w = view.shape[:2]
    crop = view[:, int(0.12 * w):int(0.88 * w)]
    return cv2.resize(crop, (CAM_W, H - BAR_H), interpolation=cv2.INTER_AREA)


def compose(cam_bgr: np.ndarray, twin_rgb: np.ndarray, phase: str, clip: Clip, t: float,
            tag: str | None, decision: str | None) -> np.ndarray:
    canvas = Image.new("RGB", (W, H), PANEL)
    canvas.paste(Image.fromarray(cv2.cvtColor(cam_bgr, cv2.COLOR_BGR2RGB)), (0, 0))
    canvas.paste(Image.fromarray(twin_rgb), (CAM_W, 0))
    d = ImageDraw.Draw(canvas)
    # labels on the two panels
    d.rectangle((0, 0, 300, 28), fill=(32, 36, 39))
    d.text((10, 5), "Station camera, recorded 25/11/2026", font=F_TAG, fill=PAPER)
    d.rectangle((CAM_W, 0, W, 28), fill=(32, 36, 39))
    d.text((CAM_W + 10, 5), "3D twin, 1:1 (simulation of the same events)", font=F_TAG, fill=PAPER)
    if tag:
        tw = d.textlength(tag, font=F_BIG)
        d.rectangle((CAM_W - tw - 36, 44, CAM_W - 12, 92), fill=DECISION.get(decision, INK))
        d.text((CAM_W - tw - 24, 50), tag, font=F_BIG, fill=PAPER)
    # caption bar
    y0 = H - BAR_H
    d.rectangle((0, y0, CAM_W, H), fill=PAPER)
    d.line((0, y0, CAM_W, y0), fill=(169, 175, 179), width=1)
    en, vi = CAPTIONS.get(phase, ("", ""))
    d.text((16, y0 + 12), clip.title, font=F_SMALL, fill=MUTED)
    d.text((16, y0 + 36), en, font=F_TXT, fill=INK)
    d.text((16, y0 + 64), vi, font=F_TXT, fill=MUTED)
    # phase strip
    names = ["RUNNING", "SETTLING", "INSPECTING", "RELEASING", "PICKING"]
    if any(p == "EJECTING" for _, p in clip.phases):
        names = ["RUNNING", "SETTLING", "INSPECTING", "EJECTING"]
    if any(p == "REVERSE" for _, p in clip.phases):
        names = ["RUNNING", "REVERSE", "SETTLING", "INSPECTING", "RELEASING", "PICKING"]
    x = 16
    for name in names:
        label = name.lower()
        tw = d.textlength(label, font=F_SMALL)
        on = name == phase
        d.rectangle((x - 6, y0 + 92, x + tw + 6, y0 + 112), fill=(32, 36, 39) if on else PANEL)
        d.text((x, y0 + 93), label, font=F_SMALL, fill=PAPER if on else MUTED)
        x += tw + 22
    d.text((CAM_W - 86, y0 + 12), f"t = {t:4.1f} s", font=F_SMALL, fill=MUTED)
    return np.asarray(canvas)


def title_card(lines: list[tuple[str, ImageFont.FreeTypeFont, tuple]], seconds: float) -> list[np.ndarray]:
    img = Image.new("RGB", (W, H), PANEL)
    d = ImageDraw.Draw(img)
    y = 250
    for text, f, color in lines:
        d.text((90, y), text, font=f, fill=color)
        y += f.size + 18
    frame = np.asarray(img)
    return [frame] * int(seconds * FPS)


# --------------------------------------------------------------------------- render
def render_clip(clip: Clip, pipeline, config: dict, twin) -> list[np.ndarray]:
    settings = ArrivalSettings.from_config(clip.settings)
    first = cv2.imread(str(clip.frames[0][1]))
    h, w = first.shape[:2]
    background = cv2.resize(cv2.imread(str(clip.background)), (w, h), interpolation=cv2.INTER_AREA)
    det = ArrivalDetector(background, settings)
    measured = []                                 # (stamp, frame path, blob, velocity, fired)
    fired_seen = False
    for stamp, path in clip.frames:
        fired = det.update(cv2.imread(str(path)), stamp)
        fired_seen = fired_seen or fired
        measured.append((stamp, path, det.state.blob, det.state.velocity, fired_seen))

    # inspections: best frame, QR, the 15 frames shown as they were shot
    shots = []
    for start, burst, result in clip.inspections:
        frames = [cv2.imread(str(p)) for p in burst]
        best, _ = pipeline.choose_best_frame(frames)
        qr = pipeline.qr_reader.read(best)
        views = [inspection_view(f, None, None) for f in frames]
        shots.append((start, views, inspection_view(best, qr, config["label"]), result))

    t = twin.tracker
    t.clear()
    twin._set_parcel_visible(False)
    out = []
    t0 = clip.frames[0][0]
    now, mi, pi = t0, 0, 0
    phase = "RUNNING"
    cam = camera_view(first, settings, None, False)
    tag, decision, last_view = None, None, cam
    dt = 1.0 / FPS
    while now <= clip.end:
        while pi < len(clip.phases) and clip.phases[pi][0] <= now:
            phase = clip.phases[pi][1]
            belt = {"RUNNING": "FWD", "REVERSE": "REV", "RELEASING": "FWD", "EJECTING": "FWD"}.get(phase, "STOP")
            t.set_belt(belt, PWM if belt != "STOP" else 0)
            t.on_phase("RUNNING" if phase == "REVERSE" else phase)
            pi += 1
        new_frame = False
        while mi < len(measured) and measured[mi][0] <= now:
            stamp, path, blob, velocity, fired = measured[mi]
            if blob is not None and phase in ("RUNNING", "REVERSE", "SETTLING"):
                t.on_camera(blob.start, blob.end, velocity)
            mi += 1
            new_frame = True
        if new_frame and phase in ("RUNNING", "REVERSE", "SETTLING"):
            stamp, path, blob, velocity, fired = measured[mi - 1]
            cam = camera_view(cv2.imread(str(path)), settings, blob, fired)
            last_view = cam
        # inspection panel: burst frames as shot (~0.5 s), then the best one with its QR
        for start, views, best_view, result in shots:
            if now >= start:
                k = int((now - start) / 0.035)
                if k < len(views):
                    cam, tag, decision = views[k], None, None
                else:
                    cam = best_view
                    if result.get("decision") == "retry":
                        tag, decision = "QR not read: try again", "MANUAL_REVIEW"
                    else:
                        decision = result.get("decision")
                        tag = {"PASS": "PASS", "REJECT": "REJECT"}.get(decision, decision)
                        if result.get("waybill"):
                            tag = f"{tag}  {result['waybill']}"
                        t.on_result(decision)
        if phase in ("RELEASING", "EJECTING", "PICKING") and cam is not None:
            cam = (cam.astype(np.float32) * 0.55 + 255 * 0.45).astype(np.uint8)     # camera no longer used
        twin.tick(dt)
        out.append(compose(cam if cam is not None else last_view, snapshot(twin), phase, clip, now - t0, tag, decision))
        if phase in ("RELEASING", "EJECTING", "PICKING"):
            cam = shots[-1][2] if shots else last_view
        now += dt
    return out


def write_mp4(frames: list[np.ndarray], path: Path) -> None:
    writer = imageio_ffmpeg.write_frames(str(path), (W, H), fps=FPS, codec="libx264", quality=None,
                                         output_params=["-crf", "26", "-preset", "slow",
                                                        "-movflags", "+faststart"])
    writer.send(None)
    for f in frames:
        writer.send(np.ascontiguousarray(f))
    writer.close()


def write_gif(frames: list[np.ndarray], path: Path, width: int = 760, step: int = 3, colors: int = 96) -> None:
    picks = frames[::step]
    hgt = int(H * width / W)
    small = [Image.fromarray(f).resize((width, hgt), Image.Resampling.LANCZOS) for f in picks]
    montage = Image.new("RGB", (width, hgt * 3))
    for i, im in enumerate((small[0], small[len(small) // 2], small[-1])):
        montage.paste(im, (0, i * hgt))
    palette = montage.quantize(colors=colors, method=Image.Quantize.MEDIANCUT)
    images = [im.quantize(palette=palette, dither=Image.Dither.NONE) for im in small]
    images[0].save(path, save_all=True, append_images=images[1:], duration=int(1000 * step / FPS), loop=0,
                   optimize=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path, help="logs/runs/<run> with p01, p02, p04, p05")
    parser.add_argument("--out", type=Path, default=PROJECT / "docs" / "media")
    args = parser.parse_args()
    config = load_config(PROJECT / "config" / "default.yaml").raw
    pipeline, _ = build_pipeline(config, PROJECT, PROJECT)
    pipeline.set_bench_mode(False)
    twin = offscreen_twin((W - CAM_W, H), config)
    overview(twin, 1.3)
    offset = run_offset(args.run)

    clips = {
        "pass": load_clip(args.run, ["p01"], "Parcel 1 of the run: QR read, PASS", offset),
        "reject": load_clip(args.run, ["p02"], "Parcel 2: defective label, QR unreadable, REJECT", offset),
        "reverse": load_clip(args.run, ["p04", "p05"], "Parcel 4: overshoot, the belt reverses, then PASS", offset),
    }
    rendered = {k: render_clip(c, pipeline, config, twin) for k, c in clips.items()}
    for k, v in rendered.items():
        print(k, len(v), "frames")

    intro = title_card([("Parcel Vision System", F_BIG, INK),
                        ("Camera-only stop, QR inspection and sorting decision on a running conveyor.", F_TXT, INK),
                        ("Left: frames recorded by the station camera, 25/11/2026, real time.", F_TXT, MUTED),
                        ("Right: the Vision GUI's 3D twin replaying the same events (simulation).", F_TXT, MUTED)], 3.5)
    gap = lambda text: title_card([(text, F_BIG, INK)], 1.4)  # noqa: E731
    movie = intro + rendered["pass"] + gap("A defective label") + rendered["reject"] \
        + gap("The camera missed the stop") + rendered["reverse"]
    args.out.mkdir(parents=True, exist_ok=True)
    write_mp4(movie, args.out / "demo.mp4")
    write_gif(rendered["pass"], args.out / "demo_cycle.gif")
    write_gif(rendered["reverse"], args.out / "reverse_recovery.gif")
    for name in ("demo.mp4", "demo_cycle.gif", "reverse_recovery.gif"):
        print(name, round((args.out / name).stat().st_size / 1e6, 2), "MB")


if __name__ == "__main__":
    main()
