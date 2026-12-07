"""Off-screen rendering of the Vision GUI's 3D twin (no Qt window), for docs and video.

The scene is built by the same StationTwin code as the GUI; only the plotter differs
(pv.Plotter(off_screen=True) instead of a pyvistaqt QtInteractor).
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pyvista as pv

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "src"))

from machine_vision.config import load_config  # noqa: E402
from machine_vision.vision_gui.geometry import ParcelTracker, TwinGeometry  # noqa: E402
from machine_vision.vision_gui.twin_view import StationTwin  # noqa: E402


def offscreen_twin(size=(640, 720), config: dict | None = None) -> StationTwin:
    config = config or load_config(PROJECT / "config" / "default.yaml").raw
    geometry = TwinGeometry.from_config(config.get("vision_gui", {}).get("twin"))
    tracker = ParcelTracker(geometry)
    twin = StationTwin.__new__(StationTwin)           # skip the Qt widget
    twin.g, twin.tracker = geometry, tracker
    twin.plotter = pv.Plotter(off_screen=True, window_size=list(size))
    twin.widget = twin.plotter
    twin._belt_offset = 0.0
    twin._stripes = []
    twin._build(PROJECT / "assets" / "station_twin")
    twin.reset_camera()
    return twin


def overview(twin: StationTwin, zoom: float = 1.0) -> None:
    """Whole station in view: camera on the diagonal, aimed at the middle of the scene."""
    xmin, xmax, ymin, ymax, zmin, zmax = twin.plotter.bounds
    centre = np.array([0.0, 0.5 * (ymin + ymax), 0.5 * zmax])
    reach = 2.7 * max(zmax, ymax - ymin) / zoom
    direction = np.array([0.62, 0.78, 0.34])
    twin.plotter.camera_position = [tuple(centre + reach * direction / np.linalg.norm(direction)),
                                    tuple(centre), (0, 0, 1)]
    twin.plotter.camera.view_angle = 30.0
    twin.plotter.reset_camera_clipping_range()


def snapshot(twin: StationTwin) -> np.ndarray:
    """RGB image of the current scene."""
    twin.plotter.render()
    return twin.plotter.screenshot(return_img=True)


if __name__ == "__main__":
    import cv2

    out = PROJECT / "docs" / "media"
    twin = offscreen_twin((1400, 900))
    t = twin.tracker
    t.set_belt("STOP", 0)
    t.on_phase("INSPECTING")
    t.on_result("PASS")
    twin.tick(0.0)
    overview(twin, 1.3)
    cv2.imwrite(str(out / "station_twin.png"), cv2.cvtColor(snapshot(twin), cv2.COLOR_RGB2BGR))
    print("station_twin.png")
