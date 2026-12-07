"""3D twin of the vision station at 1:1 scale (PyVista/VTK), millimetres.

What is drawn and where it comes from:
* conveyor: parametric model of the real belt (conveyor_model.py, tape measurements);
* gantry, webcam, ring lamp, E18 pick sensor: CAD meshes from the station STEP
  (assets/station_twin, scripts/build_station_twin.py). The camera assembly is lifted to
  the configured lens height and the two uprights stretched to meet it, because the CAD
  gantry (lens 135 mm above the belt) is lower than the camera on the real station;
* camera view: the footprint measured on the empty-belt image (belt width in pixels),
  the arrival ROI band and the centre line where the parcel is stopped;
* parcel: size from the config, position from ParcelTracker (camera, cycle phase, belt).
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from machine_vision.vision_gui import theme as T
from machine_vision.vision_gui.conveyor_model import ConveyorSpec, build_parts
from machine_vision.vision_gui.geometry import ParcelTracker, TwinGeometry

CAD_LENS_Z = 219.0          # bottom of the webcam mesh in the CAD gantry (table frame, mm)
CAD_CROSSBAR_Z = 247.0      # top of the uprights in the CAD gantry
LIFTED = {"Webcam", "Den_ring"}
LIFTED_FILES = {"Gia_Thanh_ngang_tren", "Gia_Tay_don_webcam_den"}
STRETCHED_FILES = {"Gia_Chan_khung_1", "Gia_Chan_khung_2"}
COLORS = {"Gia_camera_den_cam_bien": "#8B9298", "Cam_bien": "#E0B321", "Den_ring": "#F4F4F2",
          "Webcam": "#2C2F33"}

try:  # optional: the GUI runs without the 3D view when VTK is missing
    import pyvista as pv
    from pyvistaqt import QtInteractor
except Exception:  # pragma: no cover - depends on the installation
    pv = None
    QtInteractor = None


def twin_available() -> bool:
    return pv is not None and QtInteractor is not None


def load_cad_parts(folder: Path, geometry: TwinGeometry) -> list[tuple[object, str]]:
    """CAD meshes in the conveyor frame, camera assembly moved to the configured height."""
    manifest = folder / "manifest.json"
    if pv is None or not manifest.is_file():
        return []
    lift = geometry.lens_z - CAD_LENS_Z
    out = []
    for part in json.loads(manifest.read_text(encoding="utf-8"))["parts"]:
        path = folder / part["file"]
        if not path.is_file():
            continue
        mesh = pv.read(str(path))
        stem = path.stem
        if part["group"] in LIFTED or stem in LIFTED_FILES:
            mesh = mesh.translate((0, 0, lift), inplace=False)
        elif stem in STRETCHED_FILES and lift > 0:
            pts = mesh.points.copy()
            pts[:, 2] *= (CAD_CROSSBAR_Z + lift) / CAD_CROSSBAR_Z
            mesh = mesh.copy()
            mesh.points = pts
        out.append((mesh, COLORS.get(part["group"], "#8B9298")))
    return out


class StationTwin:
    """Owns the plotter actors; ``widget`` is the Qt widget to put in a layout."""

    def __init__(self, geometry: TwinGeometry, tracker: ParcelTracker, assets: Path, parent=None):
        self.g, self.tracker = geometry, tracker
        self.widget = QtInteractor(parent, auto_update=False)
        self.plotter = self.widget
        self._belt_offset = 0.0
        self._stripes: list = []
        self._build(assets)
        self.reset_camera()

    # ------------------------------------------------------------------ scene
    def _build(self, assets: Path) -> None:
        p, g = self.plotter, self.g
        p.set_background("#E8EBED", top="#F6F7F7")
        p.enable_anti_aliasing("msaa")
        table = pv.Plane(center=(0, 0, -0.5), direction=(0, 0, 1), i_size=520, j_size=640,
                         i_resolution=13, j_resolution=16)
        p.add_mesh(table, color="#C9CDD0", show_edges=True, edge_color="#B7BCC0", line_width=1)
        spec = ConveyorSpec(length_total=g.belt_length, belt_width=g.belt_width,
                            belt_top_height=g.belt_top)
        for _name, mesh, color in build_parts(spec, scale=1.0):
            p.add_mesh(mesh, color=color, smooth_shading=True)
        for mesh, color in load_cad_parts(assets, g):
            p.add_mesh(mesh, color=color, smooth_shading=True, specular=0.2)
        z = g.belt_top + 0.4
        # belt motion marks (the real belt is plain; these only show it running)
        self._stripe_len = 2 * (0.5 * g.belt_length - 0.5 * spec.cap_height)
        for _ in range(8):
            mark = pv.Box((-0.5 * g.belt_width + 6, 0.5 * g.belt_width - 6, -1.0, 1.0, z, z + 0.3))
            self._stripes.append(p.add_mesh(mark, color="#3E8460"))
        # what the camera sees on the belt, the ROI and the stop line
        x0, x1, y0, y1 = g.view_rect()
        corners = [(x0, y0, z + 0.3), (x1, y0, z + 0.3), (x1, y1, z + 0.3), (x0, y1, z + 0.3)]
        apex = (0.0, g.camera_y, g.lens_z)
        for c in corners:
            p.add_mesh(pv.Line(apex, c), color="#4D6B85", line_width=1, opacity=0.55)
        p.add_mesh(pv.MultipleLines(corners + corners[:1]), color="#4D6B85", line_width=2)
        rx0, rx1, ry0, ry1 = g.roi_rect()
        roi = pv.Plane(center=(0.5 * (rx0 + rx1), 0.5 * (ry0 + ry1), z + 0.5), direction=(0, 0, 1),
                       i_size=rx1 - rx0, j_size=ry1 - ry0)
        p.add_mesh(roi, color=T.HAZARD, opacity=0.28)
        p.add_mesh(pv.Line((x0, g.camera_y, z + 0.6), (x1, g.camera_y, z + 0.6)), color="#FFFFFF",
                   line_width=2)
        # pick sensor beam across the belt
        by = g.sensor_y
        bz = g.belt_top + g.sensor_height
        self._beam = p.add_mesh(pv.Line((-0.5 * g.belt_width - 8, by, bz), (0.5 * g.belt_width + 8, by, bz)),
                                color="#C0392B", line_width=3, opacity=0.35)
        # parcel
        sx, sy, sz = g.parcel_size
        self._parcel_shape = (sx, sy, sz)
        self._parcel = p.add_mesh(pv.Box((-sx / 2, sx / 2, -sy / 2, sy / 2, 0, sz)), color="#B98B57",
                                  show_edges=True, edge_color="#7D5A32", line_width=1, smooth_shading=False)
        self._label = p.add_mesh(pv.Box((-37, 37, -52, 52, sz, sz + 0.6)), color="#FAFAF7")
        self.caption = ""   # shown by the window in a Qt label (VTK fonts lack Vietnamese)
        self._set_parcel_visible(False)

    def reset_camera(self) -> None:
        g = self.g
        mid = 0.5 * (g.lens_z + 30.0)
        reach = 2.4 * (g.lens_z + 30.0)
        self.plotter.camera_position = [
            (0.62 * reach, 0.75 * reach, mid + 0.35 * reach),
            (0.0, 10.0, mid),
            (0.0, 0.0, 1.0),
        ]
        self.plotter.camera.view_angle = 30.0
        self.plotter.render()

    def view_from_camera(self) -> None:
        """Look through the station camera: should match the live picture."""
        g = self.g
        self.plotter.camera_position = [(0.0, g.camera_y, g.lens_z), (0.0, g.camera_y, g.belt_top),
                                        (0.0, 1.0 if not g.image_flow_down else -1.0, 0.0)]
        self.plotter.camera.view_angle = float(np.degrees(2 * np.arctan(0.5 * g.view_along / g.camera_height)))
        self.plotter.render()

    # ------------------------------------------------------------------ update
    def _set_parcel_visible(self, visible: bool) -> None:
        self._parcel.SetVisibility(visible)
        self._label.SetVisibility(visible)

    def tick(self, dt: float) -> None:
        t, g = self.tracker, self.g
        t.advance(dt)
        if t.speed:
            self._belt_offset = (self._belt_offset + t.speed * dt) % self._stripe_len
        spacing = self._stripe_len / len(self._stripes)
        y_start = -0.5 * self._stripe_len
        for i, actor in enumerate(self._stripes):
            actor.SetPosition(0.0, y_start + (i * spacing + self._belt_offset) % self._stripe_len, 0.0)
        if t.y is None:
            self._set_parcel_visible(False)
            self.caption = "Không có kiện trên băng."
        else:
            self._set_parcel_visible(True)
            sy = self._parcel_shape[1]
            self._parcel.SetScale(1.0, max(0.3, t.length / sy), 1.0)
            self._label.SetScale(1.0, 1.0, 1.0)
            for actor in (self._parcel, self._label):
                actor.SetPosition(0.0, t.y, g.belt_top)
            color = {"PASS": "#7FB08E", "REJECT": "#D9776E", "MANUAL_REVIEW": "#D9B25E"}.get(t.decision or "")
            self._label.GetProperty().SetColor(*_rgb(color or "#FAFAF7"))
            source = {"camera": "camera đo", "phase": "theo chu trình", "estimate": "ước theo tốc độ băng"}
            self.caption = (f"Tâm kiện cách tâm băng {t.y:+.0f} mm theo chiều chạy "
                            f"({source.get(t.source, t.source)}). Băng {t.speed:+.0f} mm/s.")
        on_beam = t.on_sensor_beam()
        self._beam.GetProperty().SetOpacity(1.0 if on_beam else 0.35)
        self.plotter.render()

    def close(self) -> None:
        self.widget.close()


def _rgb(hex_color: str) -> tuple[float, float, float]:
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
