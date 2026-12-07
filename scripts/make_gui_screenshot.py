"""Screenshot of the Vision GUI fed with a recorded run (no camera, no ESP32 needed).

Usage:
    python scripts/make_gui_screenshot.py logs/runs/20261125_152136 --out docs/media/vision_gui.png

The window is the real VisionWindow. The two parcels are inspected by the real pipeline
from their recorded 15-frame bursts (p05 then p01), the camera view shows the frame on
which p01 was stopped, with the detector box from the recording. Label text is blurred.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from pathlib import Path
from time import perf_counter

import cv2
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "src"))
sys.path.insert(0, str(PROJECT / "scripts"))

from machine_vision.app import build_pipeline  # noqa: E402
from machine_vision.config import load_config  # noqa: E402
from machine_vision.vision_gui.theme import light_palette  # noqa: E402
from machine_vision.vision_gui.window import VisionWindow  # noqa: E402
from make_readme_media import label_mask_canvas, pixelate  # noqa: E402


def burst(folder: Path) -> list:
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    return [cv2.imread(str(folder / "burst" / n)) for n in meta["bursts"][0]]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("--out", type=Path, default=PROJECT / "docs" / "media" / "vision_gui.png")
    args = parser.parse_args()
    config = load_config(PROJECT / "config" / "default.yaml").raw

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setPalette(light_palette())
    pipeline, _ = build_pipeline(config, PROJECT, PROJECT)
    pipeline.set_bench_mode(False)
    w = VisionWindow(config, pipeline, None, project_root=PROJECT)
    w.resize(1680, 980)
    w.show()

    for name in ("p05", "p01"):
        w._on_phase("INSPECTING", "")
        w._started = perf_counter()
        result = pipeline.inspect(burst(args.run / name))
        if result.label_image is not None:
            result = dataclasses.replace(result, label_image=pixelate(result.label_image,
                                                                      label_mask_canvas(config["label"]), 26))
        w._show_result(result)

    p01 = args.run / "p01"
    meta = json.loads((p01 / "meta.json").read_text(encoding="utf-8"))
    stamps = json.loads((p01 / "arrival" / "stamps.json").read_text(encoding="utf-8"))
    fired = min(stamps, key=lambda n: abs(stamps[n] - meta["fired_time"]))
    frame = cv2.GaussianBlur(cv2.imread(str(p01 / "arrival" / fired)), (0, 0), 5)
    w.camera_view.show_frame(frame)
    at = meta["at_fire"]
    w._on_phase("RUNNING", "")                      # the instant STOP was sent for p01
    w._on_parcel_seen({"start": at["start"], "end": at["end"], "velocity": at["velocity"], "fired": True})

    def shot() -> None:
        w.grab().save(str(args.out))
        print(args.out.name)
        w.conveyor.shutdown()
        app.quit()

    QTimer.singleShot(2500, shot)
    app.exec()


if __name__ == "__main__":
    main()
