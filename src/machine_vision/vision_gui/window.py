"""Main window of the Vision GUI: camera, inspection, conveyor and the 1:1 station twin.

Separate from ``machine_vision.ui.main_window`` (the integrated SortingStation inherits
that one and stays untouched). Reuses the same workers: CameraWorker, TaskThread,
AutoCycleThread, ConveyorPanel, VisionPipeline, sorting_logs reporter.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from time import monotonic, perf_counter

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from machine_vision.models import InspectionResult
from machine_vision.paths import runtime_root
from machine_vision.repositories.sorting_logs import SortingLogReporter
from machine_vision.services.evidence import EvidenceWriter
from machine_vision.services.pipeline import FrameQualityError, VisionPipeline
from machine_vision.ui.auto_cycle import AutoCycleThread
from machine_vision.ui.camera_worker import CameraWorker, FrameBuffer, TaskThread
from machine_vision.ui.conveyor_panel import ConveyorPanel
from machine_vision.vision_gui import theme as T
from machine_vision.vision_gui.geometry import ParcelTracker, TwinGeometry
from machine_vision.vision_gui.twin_view import StationTwin, twin_available
from machine_vision.vision_gui.widgets import CameraView, ResultPlate, StopButton

DEFAULT_PWM = 40

# Cycle phase -> sentence for the operator, belt state for the twin.
PHASES = {
    "IDLE": ("Chạy tự động đang tắt.", "STOP"),
    "RUNNING": ("Băng đang chạy, chờ kiện vào giữa khung camera.", "FWD"),
    "SETTLING": ("Kiện đã dừng dưới camera, chờ hết rung.", "STOP"),
    "INSPECTING": ("Đang chụp 15 ảnh và đọc mã.", "STOP"),
    "RELEASING": ("Đưa kiện tới điểm gắp.", "FWD"),
    "PICKING": ("Kiện ở điểm gắp: nhấc kiện ra rồi bấm Đã lấy kiện (phím Space).", "STOP"),
    "EJECTING": ("Kiện bị loại chạy ra cuối băng.", "FWD"),
    "FAULT": ("Chu trình dừng vì lỗi.", "STOP"),
}


class VisionWindow(QMainWindow):
    def __init__(
        self,
        config: dict,
        pipeline: VisionPipeline,
        evidence: EvidenceWriter | None = None,
        project_root: Path | None = None,
        reporter: SortingLogReporter | None = None,
    ) -> None:
        super().__init__()
        self.config, self.pipeline, self.evidence, self.reporter = config, pipeline, evidence, reporter
        self.project_root = project_root or Path(__file__).resolve().parents[3]
        self.local_test = bool(config.get("classification", {}).get("local_test_mode", False))
        self.camera: CameraWorker | None = None
        self.frames = FrameBuffer(int(config["acquisition"].get("burst_frames", 15)))
        self.inspection_thread: TaskThread | None = None
        self.auto_thread: AutoCycleThread | None = None
        self._started = 0.0
        self.counts = {"PASS": 0, "REJECT": 0, "MANUAL_REVIEW": 0}
        twin_cfg = (config.get("vision_gui") or {}).get("twin") or {}
        self.geometry = TwinGeometry.from_config(twin_cfg)
        roi = (config.get("station_cycle", {}).get("arrival") or {}).get("roi")
        if roi:  # [x, y, w, h] of the arrival detector
            self.geometry = TwinGeometry.from_config({**twin_cfg, "roi_x": [roi[0], roi[0] + roi[2]]})
        self.tracker = ParcelTracker(self.geometry)
        self._esp_online = False
        self.setWindowTitle("Trạm kiểm tra kiện")
        self.resize(1460, 880)
        self.setMinimumSize(1180, 720)
        self.setStyleSheet(T.STYLE)
        self._build()
        self._last_tick = monotonic()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(40)
        self._status_timer = QTimer(self)
        self._status_timer.timeout.connect(self._refresh_status_line)
        self._status_timer.start(2000)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, activated=self.stop_everything)
        QShortcut(QKeySequence(Qt.Key.Key_Space), self, activated=self._confirm_pick)

    # ================================================================== layout
    def _build(self) -> None:
        body = QWidget(objectName="body")
        outer = QVBoxLayout(body)
        outer.setContentsMargins(12, 8, 12, 12)
        outer.setSpacing(8)

        top = QHBoxLayout()
        names = QVBoxLayout()
        names.setSpacing(0)
        title = QLabel("Trạm kiểm tra kiện", objectName="title")
        self.status_line = QLabel("", objectName="muted")
        names.addWidget(title)
        names.addWidget(self.status_line)
        top.addLayout(names, 1)
        self.stop_button = StopButton()
        self.stop_button.clicked.connect(self.stop_everything)
        top.addWidget(self.stop_button)
        outer.addLayout(top)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        split.addWidget(self._left_column())
        split.addWidget(self._right_column())
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        split.setSizes([860, 560])
        outer.addWidget(split, 1)
        self.setCentralWidget(body)
        self._refresh_status_line()

    def _left_column(self) -> QWidget:
        column = QWidget()
        lay = QVBoxLayout(column)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        cam_box = QGroupBox("Camera")
        cam = QVBoxLayout(cam_box)
        self.camera_view = CameraView(self.geometry.roi_x)
        cam.addWidget(self.camera_view, 1)
        self.cycle_line = QLabel(PHASES["IDLE"][0], objectName="muted")
        self.cycle_line.setWordWrap(True)
        cam.addWidget(self.cycle_line)
        buttons = QHBoxLayout()
        self.connect_button = QPushButton("Kết nối camera")
        self.connect_button.clicked.connect(self.toggle_camera)
        self.background_button = QPushButton("Chụp nền trống")
        self.background_button.setToolTip(
            "Lấy hết kiện khỏi khung hình rồi bấm. Chụp lại mỗi khi dời camera, đèn hoặc băng tải.")
        self.background_button.clicked.connect(self.capture_background)
        self.inspect_button = QPushButton("Kiểm tra một kiện")
        self.inspect_button.setToolTip("Kiện đứng yên dưới camera: chụp 15 ảnh, đọc mã, ra kết quả")
        self.inspect_button.clicked.connect(self.inspect_once)
        self.auto_button = QPushButton("Chạy tự động", objectName="run")
        self.auto_button.clicked.connect(self.toggle_auto)
        self.picked_button = QPushButton("Đã lấy kiện")
        self.picked_button.setToolTip("Kiện ở điểm gắp đã được nhấc ra (phím Space)")
        self.picked_button.clicked.connect(self._confirm_pick)
        for b in (self.connect_button, self.background_button, self.inspect_button):
            buttons.addWidget(b)
        buttons.addStretch(1)
        buttons.addWidget(self.picked_button)
        buttons.addWidget(self.auto_button)
        cam.addLayout(buttons)
        lay.addWidget(cam_box, 3)

        log_box = QGroupBox("Các kiện đã kiểm tra")
        log = QVBoxLayout(log_box)
        self.count_line = QLabel("Chưa có kiện nào trong phiên này.", objectName="muted")
        log.addWidget(self.count_line)
        self.history = QTableWidget(0, 5)
        self.history.setHorizontalHeaderLabels(["Giờ", "Mã vận đơn", "Kết quả", "Thời gian", "Lý do"])
        self.history.verticalHeader().setVisible(False)
        self.history.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.history.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        header = self.history.horizontalHeader()
        for col, mode in enumerate((QHeaderView.ResizeMode.ResizeToContents,) * 4):
            header.setSectionResizeMode(col, mode)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        log.addWidget(self.history)
        lay.addWidget(log_box, 2)
        self._set_buttons()
        return column

    def _right_column(self) -> QWidget:
        column = QWidget()
        lay = QVBoxLayout(column)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.result = ResultPlate()
        lay.addWidget(self.result)

        twin_box = QGroupBox("Mô hình trạm, tỉ lệ 1:1")
        twin = QVBoxLayout(twin_box)
        self.twin: StationTwin | None = None
        if twin_available():
            self.twin = StationTwin(self.geometry, self.tracker,
                                    self.project_root / "assets" / "station_twin", parent=twin_box)
            twin.addWidget(self.twin.widget, 1)
            self.twin_caption = QLabel("", objectName="caption")
            self.twin_caption.setWordWrap(True)
            twin.addWidget(self.twin_caption)
            views = QHBoxLayout()
            overview = QPushButton("Nhìn toàn trạm")
            overview.clicked.connect(self.twin.reset_camera)
            through = QPushButton("Nhìn qua camera")
            through.setToolTip("Góc nhìn của camera thật: khung hình phải trùng với ảnh camera")
            through.clicked.connect(self.twin.view_from_camera)
            views.addWidget(overview)
            views.addWidget(through)
            views.addStretch(1)
            twin.addLayout(views)
        else:
            missing = QLabel("Chưa cài PyVista nên không vẽ được mô hình 3D.\n"
                             "Cài bằng: pip install pyvista pyvistaqt", objectName="muted")
            missing.setAlignment(Qt.AlignmentFlag.AlignCenter)
            twin.addWidget(missing, 1)
        lay.addWidget(twin_box, 3)

        belt_box = QGroupBox("Băng tải")
        belt = QVBoxLayout(belt_box)
        belt.setContentsMargins(4, 4, 4, 4)
        self.conveyor = ConveyorPanel(self.config.get("conveyor_controller", {}))
        self.conveyor.setStyleSheet("QFrame { background: transparent; border: 0; }")
        # 27/11: mặc định PWM 40 (tốc độ đã chạy thật ngày 25/11); người dùng kéo cao hơn thì dùng số đó.
        self.conveyor.speed.setValue(DEFAULT_PWM)
        self.conveyor.stop_button.setStyleSheet(
            f"background:{T.SIGNAL}; color:white; border:1px solid #7A1A12; font-weight:600;")
        self.conveyor.status.setStyleSheet(f"color:{T.MUTED}; font-size:9pt;")
        self.conveyor.state_changed.connect(self._on_belt_state)
        self.conveyor.connection_changed.connect(self._on_esp_connection)
        belt.addWidget(self.conveyor)
        lay.addWidget(belt_box, 0)
        return column

    # ================================================================== status
    def _refresh_status_line(self) -> None:
        parts = ["Camera đang chạy" if self.camera is not None else "Camera chưa kết nối"]
        parts.append("ảnh nền đã có" if self.pipeline.damage_reference_ready() else "chưa chụp nền trống")
        parts.append("ESP32 đang trả lời" if self._esp_online else "ESP32 chưa kết nối")
        if self.reporter is None:
            parts.append("không gửi web (thử cục bộ)")
        else:
            status = self.reporter.status()
            parts.append({"ONLINE": "đã nối web", "OFFLINE": "mất mạng"}.get(status.state, "web sẵn sàng")
                         + (f", {status.pending} kết quả chờ gửi" if status.pending else ""))
        self.status_line.setText(", ".join(parts) + ".")

    def _set_buttons(self) -> None:
        live = self.camera is not None
        busy = self.inspection_thread is not None
        auto = self.auto_thread is not None
        self.connect_button.setText("Ngắt camera" if live else "Kết nối camera")
        self.background_button.setEnabled(live and not busy and not auto)
        self.inspect_button.setEnabled(live and not busy and not auto)
        self.auto_button.setEnabled(live and not busy)
        self.auto_button.setText("Dừng chạy tự động" if auto else "Chạy tự động")
        self.auto_button.setProperty("running", "true" if auto else "false")
        self.auto_button.style().unpolish(self.auto_button)
        self.auto_button.style().polish(self.auto_button)
        if not auto:
            self.picked_button.setEnabled(False)

    # ================================================================== camera
    def toggle_camera(self) -> None:
        if self.camera is not None:
            self._stop_camera()
            return
        self.frames.clear()
        self.camera = CameraWorker(self.config["camera"], self.config["label"]["roi"], self.frames)
        self.camera.opened.connect(self._on_camera_opened)
        self.camera.failed.connect(self._on_camera_failed)
        self.camera.frame_ready.connect(self._on_frame)
        self.connect_button.setEnabled(False)
        self.camera_view.clear("Đang mở camera…")
        self.camera.start()

    def _stop_camera(self) -> None:
        if self.auto_thread is not None:
            self.auto_thread.request_stop()
        worker, self.camera = self.camera, None
        if worker is not None:
            worker.stop()
            worker.wait(3000)
        self.camera_view.clear("Camera đã ngắt.")
        self.connect_button.setEnabled(True)
        self._set_buttons()
        self._refresh_status_line()

    def _on_camera_opened(self, warnings: list) -> None:
        if self.sender() is not self.camera:
            return
        self.connect_button.setEnabled(True)
        self._set_buttons()
        self._refresh_status_line()
        if warnings:
            QMessageBox.warning(self, "Cấu hình camera", "\n\n".join(warnings))

    def _on_camera_failed(self, message: str) -> None:
        if self.sender() is not self.camera:
            return
        self._stop_camera()
        QMessageBox.critical(self, "Không mở được camera", message)

    def _on_frame(self, frame, _metrics, _detection) -> None:
        worker = self.sender()
        try:
            if worker is self.camera:
                self.camera_view.show_frame(frame)
        finally:
            if isinstance(worker, CameraWorker):
                worker.frame_consumed()

    def capture_background(self) -> None:
        if not self.frames:
            return
        answer = QMessageBox.question(
            self, "Chụp nền trống",
            "Băng tải trong khung hình đã trống, đèn và camera ở đúng vị trí chạy?")
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            path = self.pipeline.capture_bench_background(self.frames.snapshot())
        except Exception as exc:
            QMessageBox.warning(self, "Chưa chụp được nền", str(exc))
            return
        self.frames.clear()
        if self.camera is not None:
            self.camera.reset_motion()
        self._refresh_status_line()
        self.cycle_line.setText(f"Đã lưu ảnh nền mới: {path}")

    # ================================================================== inspection
    def inspect_once(self) -> None:
        if not self.frames or self.inspection_thread is not None or self.auto_thread is not None:
            return
        frames = self.frames.snapshot()
        self._started = perf_counter()
        self.cycle_line.setText("Đang chụp 15 ảnh và đọc mã.")
        self.tracker.on_phase("INSPECTING")

        def run():
            result = self.pipeline.inspect(frames)
            return (result, *self._record(result))

        self.inspection_thread = TaskThread(run)
        self.inspection_thread.succeeded.connect(self._on_inspected)
        self.inspection_thread.errored.connect(self._on_inspect_error)
        self.inspection_thread.finished.connect(self._on_inspect_finished)
        self.inspection_thread.start()
        self._set_buttons()

    def _record(self, result: InspectionResult) -> tuple[str | None, str | None]:
        """Evidence + upload, in the worker thread (same rules as the station GUI)."""
        storage_error = upload_error = None
        folder = None
        if self.evidence is not None:
            try:
                folder = self.evidence.save(result)
            except Exception as exc:
                storage_error = str(exc)
        if self.reporter is not None:
            try:
                upload_error = self.reporter.report(result, folder)
            except Exception as exc:
                upload_error = str(exc)
        return storage_error, upload_error

    def _on_inspected(self, payload) -> None:
        result, storage_error, _upload_error = payload
        if storage_error:
            self.cycle_line.setText(f"Không lưu được ảnh bằng chứng: {storage_error}")
        self._show_result(result)

    def _on_inspect_error(self, exc: Exception) -> None:
        title = "Ảnh chưa đạt" if isinstance(exc, FrameQualityError) else "Lỗi khi kiểm tra"
        self.cycle_line.setText(f"{title}: {exc}")
        QMessageBox.warning(self, title, str(exc))

    def _on_inspect_finished(self) -> None:
        self.inspection_thread = None
        self._set_buttons()

    def _show_result(self, result: InspectionResult) -> None:
        c = result.classification
        decision = c.decision.value
        elapsed = perf_counter() - self._started if self._started else 0.0
        qr = c.parcel.qr_read_ratio
        facts = [f"Kiểm tra trong {elapsed:.2f} s".replace(".", ",")]
        if qr is not None:
            facts.append(f"mã đọc được trên {qr * 100:.0f} % số ảnh")
        facts.append(datetime.now().strftime("lúc %H:%M:%S"))
        destination = "" if self.local_test else c.destination_bin
        self.result.show_result(c.parcel.waybill_code or "", decision, destination,
                                ", ".join(facts) + ".", c.reason, result.label_image)
        self.tracker.on_result(decision)
        self.counts[decision] = self.counts.get(decision, 0) + 1
        total = sum(self.counts.values())
        self.count_line.setText(
            f"{total} kiện trong phiên: {self.counts['PASS']} đạt, {self.counts['REJECT']} loại, "
            f"{self.counts['MANUAL_REVIEW']} cần kiểm tra lại.")
        self.history.insertRow(0)
        row = (datetime.now().strftime("%H:%M:%S"), c.parcel.waybill_code or "không đọc được",
               T.DECISION_TEXT.get(decision, decision), f"{elapsed:.2f} s".replace(".", ","), c.reason)
        for col, text in enumerate(row):
            item = QTableWidgetItem(text)
            item.setToolTip(c.reason)
            if col == 2:
                item.setForeground(QColor(T.DECISION_COLOR.get(decision, T.INK)))
            self.history.setItem(0, col, item)
        self._refresh_status_line()

    # ================================================================== automatic cycle
    def toggle_auto(self) -> None:
        if self.auto_thread is not None:
            self.auto_thread.request_stop()
            self.auto_button.setEnabled(False)
            self.cycle_line.setText("Đang dừng chạy tự động…")
            return
        if self.camera is None or self.inspection_thread is not None:
            return
        cycle_cfg = dict(self.config.get("station_cycle", {}))
        # Chạy tự động theo đúng thanh PWM; nới khoảng cho phép (30–50 trong config) để không bị kẹp lại.
        pwm = int(self.conveyor.speed.value())
        low, high = (int(v) for v in cycle_cfg.get("speed_range", (pwm, pwm)))
        cycle_cfg["speed"] = pwm
        cycle_cfg["speed_range"] = [min(low, pwm), max(high, pwm)]
        self.auto_thread = AutoCycleThread(
            self.conveyor.host.text(), self.conveyor.port.value(), cycle_cfg, self.frames,
            int(self.config["acquisition"].get("burst_frames", 15)),
            inspect=self.pipeline.inspect, record=self._record,
            background=getattr(self.pipeline.damage_detector, "reference", None),
            log_dir=runtime_root() / "logs", parent=self,
        )
        self.auto_thread.phase_changed.connect(self._on_phase)
        self.auto_thread.result_ready.connect(self._on_auto_result)
        self.auto_thread.parcel_at_pick.connect(lambda _r: self.picked_button.setEnabled(True))
        self.auto_thread.parcel_seen.connect(self._on_parcel_seen)
        self.auto_thread.finished.connect(self._on_auto_finished)
        self._auto_speed = int(cycle_cfg.get("speed", 40))
        self.auto_thread.start()
        self._set_buttons()

    def _on_phase(self, phase: str, text: str) -> None:
        sentence, belt = PHASES.get(phase, (text, "STOP"))
        if phase == "FAULT":
            sentence = f"Chu trình dừng: {text}"
        elif "lùi" in text:
            sentence, belt = text, "REV"
        self.cycle_line.setText(sentence)
        self.cycle_line.setStyleSheet(f"color:{T.SIGNAL};" if phase == "FAULT" else "")
        if phase in ("SETTLING", "INSPECTING"):
            self._started = self._started if phase == "INSPECTING" and self._started else perf_counter()
        if phase == "RUNNING":
            self._started = 0.0
        if phase != "PICKING":
            self.picked_button.setEnabled(False)
        self.tracker.on_phase(phase)
        self.tracker.set_belt(belt, getattr(self, "_auto_speed", 40))
        if phase != "RUNNING":
            self.camera_view.blob = None

    def _on_parcel_seen(self, snap: dict) -> None:
        start, end = snap.get("start"), snap.get("end")
        if start is None or end is None:
            self.camera_view.blob = None
            return
        self.camera_view.blob = (start, end, bool(snap.get("fired")))
        self.tracker.on_camera(start, end, float(snap.get("velocity") or 0.0))

    def _on_auto_result(self, payload) -> None:
        result, storage_error, _upload_error = payload
        if storage_error:
            self.cycle_line.setText(f"Không lưu được ảnh bằng chứng: {storage_error}")
        self._show_result(result)

    def _on_auto_finished(self) -> None:
        self.auto_thread = None
        self.tracker.on_phase("IDLE")
        self.tracker.set_belt("STOP", 0)
        self.camera_view.blob = None
        self.cycle_line.setText(PHASES["IDLE"][0])
        self._set_buttons()

    def _confirm_pick(self) -> None:
        if self.auto_thread is not None and self.picked_button.isEnabled():
            self.picked_button.setEnabled(False)
            self.auto_thread.notify_manual_pick()
            self.tracker.clear()

    # ================================================================== belt / stop
    def _on_esp_connection(self, online: bool) -> None:
        self._esp_online = online
        self._refresh_status_line()

    def _on_belt_state(self, state: str, speed: int) -> None:
        if self.auto_thread is None:   # manual jog from the conveyor panel
            self.tracker.set_belt(state, speed)
        self._refresh_status_line()

    def stop_everything(self) -> None:
        if self.auto_thread is not None:
            self.auto_thread.request_stop()
        self.conveyor._send("STOP")
        self.tracker.set_belt("STOP", 0)
        self.cycle_line.setText("Đã gửi lệnh dừng băng tải.")

    # ================================================================== timers
    def _tick(self) -> None:
        now = monotonic()
        dt, self._last_tick = min(0.2, now - self._last_tick), now
        if self.twin is not None:
            self.twin.tick(dt)
            if self.twin_caption.text() != self.twin.caption:
                self.twin_caption.setText(self.twin.caption)
        else:
            self.tracker.advance(dt)

    def closeEvent(self, event) -> None:  # noqa: N802
        if self.auto_thread is not None:
            self.auto_thread.request_stop()
            self.auto_thread.wait(5000)
        error = self.conveyor.shutdown()
        if error:
            QMessageBox.warning(self, "Chưa đóng", "Không xác nhận được lệnh dừng băng tải: "
                                f"{error}. Dừng băng tại chỗ rồi đóng lại.")
            event.ignore()
            return
        self._stop_camera()
        if self.twin is not None:
            self.twin.close()
        super().closeEvent(event)


__all__ = ["VisionWindow"]
