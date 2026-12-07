"""Vision GUI (machine_vision.vision_gui): twin geometry, parcel tracking, window smoke test."""

from __future__ import annotations

import os

import numpy as np
import pytest

from machine_vision.vision_gui.geometry import ParcelTracker, TwinGeometry

G = TwinGeometry(camera_y=72.5, camera_height=400.0, view_along=171.0, parcel_size=(90, 120, 60))


def test_view_centre_maps_to_camera_axis():
    assert G.image_to_belt_y(0.5, 0.0) == pytest.approx(72.5)
    assert G.image_to_belt_y(0.0, 0.0) == pytest.approx(72.5 - 85.5)
    assert G.image_to_belt_y(1.0, 0.0) == pytest.approx(72.5 + 85.5)


def test_parcel_top_is_closer_so_the_view_is_smaller():
    # 60 mm parcel, lens 400 mm above the belt: the top face sees 340/400 of the footprint.
    centre, length = G.blob_on_belt(0.1, 0.9)
    assert centre == pytest.approx(72.5)
    assert length == pytest.approx(0.8 * 171.0 * 340 / 400)


def test_flow_up_mirrors_the_image():
    g = TwinGeometry(image_flow_down=False)
    assert g.image_to_belt_y(0.0, 0.0) > g.image_to_belt_y(1.0, 0.0)


def test_config_values_and_unknown_keys():
    g = TwinGeometry.from_config({"camera_height": 250, "parcel_size": [80, 100, 40], "note": "x",
                                  "image_flow_down": False})
    assert g.camera_height == 250.0 and g.parcel_size == (80.0, 100.0, 40.0)
    assert g.image_flow_down is False


def test_tracker_follows_camera_then_dead_reckons():
    t = ParcelTracker(G)
    t.on_phase("RUNNING")
    t.set_belt("FWD", 40)
    t.on_camera(0.2, 0.6, 0.25)            # moving towards the image bottom
    y0 = t.y
    assert t.source == "camera" and t.speed > 0
    t.advance(0.5)
    assert t.y == pytest.approx(y0 + 0.5 * t.speed)
    assert t.speed == pytest.approx(0.25 * 171.0 * 340 / 400)


def test_tracker_phases_pin_the_position():
    t = ParcelTracker(G)
    t.on_phase("INSPECTING")
    assert t.y == pytest.approx(G.camera_y)
    t.on_result("PASS")
    t.on_phase("PICKING")
    assert t.y == pytest.approx(G.pick_stop_y) and t.decision == "PASS"
    t.set_belt("STOP", 0)
    t.advance(1.0)
    assert t.y == pytest.approx(G.pick_stop_y)


def test_parcel_leaves_the_belt_end():
    t = ParcelTracker(G)
    t.on_phase("EJECTING")
    t.y = G.belt_end
    t.set_belt("FWD", 40)
    t.advance(5.0)
    assert t.y is None


def test_sensor_beam_sees_the_parcel():
    t = ParcelTracker(G)
    t.y = G.sensor_y + 10
    assert t.on_sensor_beam()
    t.y = G.sensor_y - 200
    assert not t.on_sensor_beam()


def test_window_builds_without_hardware(qtbot_like_app, monkeypatch):
    from machine_vision.vision_gui import window as w

    monkeypatch.setattr(w, "twin_available", lambda: False)  # VTK needs a GL context

    class Pipe:
        damage_detector = None

        def damage_reference_ready(self):
            return False

    config = {"acquisition": {"burst_frames": 15}, "camera": {}, "label": {"roi": [0, 0, 1, 1]},
              "station_cycle": {"arrival": {"roi": [0.35, 0, 0.3, 1]}},
              "vision_gui": {"twin": {"camera_height": 300}}}
    window = w.VisionWindow(config, Pipe())
    assert window.geometry.roi_x == pytest.approx((0.35, 0.65))
    assert window.geometry.camera_height == 300.0
    assert not window.inspect_button.isEnabled() and not window.auto_button.isEnabled()
    assert "Camera chưa kết nối" in window.status_line.text()
    window.camera_view.show_frame(np.zeros((90, 160, 3), np.uint8))
    window._on_phase("PICKING", "x")
    assert window.tracker.y == pytest.approx(window.geometry.pick_stop_y)
    window.conveyor.shutdown()
    window.close()


@pytest.fixture
def qtbot_like_app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app
