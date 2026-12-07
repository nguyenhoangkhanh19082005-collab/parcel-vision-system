"""Station geometry and parcel tracking for the Vision GUI twin (no Qt, no VTK).

Frame (same as assets/station_twin/manifest.json): millimetres, origin on the table under
the belt centre, X across the belt, Y along the belt (parcels flow towards +Y), Z up.

Where each number comes from is written next to it in ``config/default.yaml``
(``vision_gui.twin``). Two kinds of values:

* measured: belt 400 x 100 mm, belt top 84 mm (tape, assets/conveyor_photos), camera view
  305 x 171 mm at belt level (belt width in pixels on config/calibration/empty_belt.png);
* to confirm on site: camera height, camera / pick sensor positions along the belt,
  belt speed per PWM step. The twin works with any values; only its accuracy changes.
"""

from __future__ import annotations

from dataclasses import dataclass, fields


@dataclass(frozen=True)
class TwinGeometry:
    belt_length: float = 400.0          # mm, end cap to end cap
    belt_width: float = 100.0
    belt_top: float = 84.0              # belt surface above the table
    camera_y: float = 72.5              # optical axis along the belt
    camera_height: float = 400.0        # lens above the belt surface
    view_across: float = 305.0          # camera footprint at belt level, image x (across)
    view_along: float = 171.0           # camera footprint at belt level, image y (along)
    image_flow_down: bool = True        # parcels move towards the bottom of the image
    roi_x: tuple[float, float] = (0.35, 0.65)  # arrival ROI across the image (fraction)
    sensor_y: float = 176.0             # pick sensor beam (E18-D80NK) along the belt
    sensor_height: float = 32.0         # beam above the belt surface
    pick_stop_y: float = 150.0          # parcel centre when the belt stops at the pick point
    parcel_size: tuple[float, float, float] = (90.0, 120.0, 60.0)  # across, along, height
    speed_per_pwm: float = 1.0          # belt mm/s per PWM step (40 -> 40 mm/s), used without camera

    @staticmethod
    def from_config(section: dict | None) -> "TwinGeometry":
        if not section:
            return TwinGeometry()
        known = {f.name: f for f in fields(TwinGeometry)}
        values = {}
        for key, value in section.items():
            if key not in known:
                continue  # comments / future keys stay harmless
            if isinstance(value, (list, tuple)):
                values[key] = tuple(float(v) for v in value)
            elif isinstance(value, bool):
                values[key] = value
            else:
                values[key] = float(value)
        return TwinGeometry(**values)

    # ------------------------------------------------------------------ camera
    @property
    def lens_z(self) -> float:
        return self.belt_top + self.camera_height

    def view_scale(self, height_above_belt: float) -> float:
        """Footprint shrink at a plane ``height_above_belt`` (pinhole camera looking down)."""
        return max(0.05, (self.camera_height - height_above_belt) / self.camera_height)

    def view_rect(self, height_above_belt: float = 0.0) -> tuple[float, float, float, float]:
        """(x0, x1, y0, y1) the camera sees on a plane above the belt."""
        k = self.view_scale(height_above_belt)
        hx, hy = 0.5 * self.view_across * k, 0.5 * self.view_along * k
        return -hx, hx, self.camera_y - hy, self.camera_y + hy

    def roi_rect(self) -> tuple[float, float, float, float]:
        x0, x1, y0, y1 = self.view_rect()
        a, b = self.roi_x
        return x0 + a * (x1 - x0), x0 + b * (x1 - x0), y0, y1

    def image_to_belt_y(self, fraction: float, height_above_belt: float) -> float:
        """Image-y fraction (0 top .. 1 bottom) of a point on a plane -> belt Y (mm)."""
        f = fraction if self.image_flow_down else 1.0 - fraction
        _, _, y0, y1 = self.view_rect(height_above_belt)
        return y0 + f * (y1 - y0)

    def blob_on_belt(self, start: float, end: float) -> tuple[float, float]:
        """Detector blob (ROI fractions along the belt, top face) -> (centre Y, length) in mm."""
        top = self.parcel_size[2]
        a = self.image_to_belt_y(start, top)
        b = self.image_to_belt_y(end, top)
        return 0.5 * (a + b), abs(b - a)

    def blob_speed(self, velocity: float) -> float:
        """Detector velocity (ROI fractions/s, + = towards image bottom) -> belt mm/s."""
        mm = velocity * self.view_along * self.view_scale(self.parcel_size[2])
        return mm if self.image_flow_down else -mm

    @property
    def belt_end(self) -> float:
        return 0.5 * self.belt_length


class ParcelTracker:
    """Where the parcel is on the belt, from what the station actually reports.

    Priority: the camera measurement while the parcel is in view, the cycle phase when it
    pins the position (PICKING), otherwise dead reckoning at the last known belt speed.
    """

    def __init__(self, geometry: TwinGeometry):
        self.g = geometry
        self.y: float | None = None       # parcel centre along the belt, None = no parcel
        self.length = geometry.parcel_size[1]
        self.speed = 0.0                  # mm/s, + = downstream
        self.measured_speed: float | None = None
        self.belt = "STOP"                # FWD / REV / STOP
        self.pwm = 0
        self.decision: str | None = None  # PASS / REJECT / MANUAL_REVIEW after inspection
        self.phase = "IDLE"
        self.source = "none"              # camera / phase / estimate

    # -------------------------------------------------------------- inputs
    def set_belt(self, state: str, pwm: int) -> None:
        self.belt, self.pwm = state, int(pwm)
        self.speed = self._belt_speed()

    def _belt_speed(self) -> float:
        if self.belt not in ("FWD", "REV"):
            return 0.0
        base = self.measured_speed if self.measured_speed else self.g.speed_per_pwm * self.pwm
        return abs(base) if self.belt == "FWD" else -abs(base)

    def on_camera(self, start: float | None, end: float | None, velocity: float) -> None:
        """Detector state of the newest frame (start/end None: nothing in view)."""
        if start is None or end is None:
            return
        centre, length = self.blob_on_belt(start, end)
        if self.phase == "RUNNING" and self.source != "camera":
            self.decision = None             # a new parcel rides in: not inspected yet
        self.y, self.length = centre, max(20.0, length)
        if abs(velocity) > 0.03:
            self.measured_speed = abs(self.g.blob_speed(velocity))
            self.speed = self._belt_speed()
        self.source = "camera"

    def blob_on_belt(self, start: float, end: float) -> tuple[float, float]:
        return self.g.blob_on_belt(start, end)

    def on_phase(self, phase: str) -> None:
        self.phase = phase
        if phase == "RUNNING" and self.y is not None and self.y > self.g.belt_end:
            self.y = None
        if phase in ("SETTLING", "INSPECTING") and self.y is None:
            self.y, self.source = self.g.camera_y, "phase"   # stopped under the camera
        if phase == "PICKING":
            self.y, self.source = self.g.pick_stop_y, "phase"

    def on_result(self, decision: str) -> None:
        self.decision = decision

    def clear(self) -> None:
        self.y, self.decision, self.source = None, None, "none"

    # -------------------------------------------------------------- motion
    def advance(self, dt: float) -> None:
        if self.y is None or self.speed == 0.0:
            return
        self.y += self.speed * dt
        if self.source == "camera":
            self.source = "estimate"
        if self.y - 0.5 * self.length > self.g.belt_end + 40.0 or self.y < -self.g.belt_end - 200.0:
            self.y = None                    # off the belt (reject bin / back to the start)

    def on_sensor_beam(self) -> bool:
        if self.y is None:
            return False
        return abs(self.y - self.g.sensor_y) <= 0.5 * self.length
