"""Small widgets of the Vision GUI: camera picture, stop button, result plate."""

from __future__ import annotations

import cv2
import numpy as np
from PyQt6.QtCore import QRectF, QSize, Qt
from PyQt6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import QGridLayout, QGroupBox, QLabel, QPushButton, QSizePolicy, QWidget

from machine_vision.vision_gui import theme as T


class CameraView(QWidget):
    """Camera picture, letterboxed, with the arrival ROI and the tracked parcel drawn on top."""

    def __init__(self, roi_x: tuple[float, float]) -> None:
        super().__init__()
        self.setMinimumSize(480, 270)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._image: QImage | None = None
        self.roi_x = roi_x
        self.show_roi = True
        self.blob: tuple[float, float, bool] | None = None   # start, end, stopped
        self.message = "Camera chưa kết nối. Bấm Kết nối camera."

    def show_frame(self, frame: np.ndarray) -> None:
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        h, w = rgb.shape[:2]
        self._image = QImage(rgb.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()
        self.update()

    def clear(self, message: str) -> None:
        self._image, self.blob, self.message = None, None, message
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt name
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(T.VIDEO))
        if self._image is None:
            p.setPen(QColor("#C9CED1"))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.message)
            return
        img = self._image
        scale = min(self.width() / img.width(), self.height() / img.height())
        w, h = img.width() * scale, img.height() * scale
        x, y = (self.width() - w) / 2, (self.height() - h) / 2
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawImage(QRectF(x, y, w, h), img)
        if not self.show_roi:
            return
        a, b = self.roi_x
        rx0, rx1 = x + a * w, x + b * w
        pen = QPen(QColor(T.HAZARD), 1.2, Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.drawRect(QRectF(rx0, y, rx1 - rx0, h - 1))
        p.setPen(QPen(QColor(255, 255, 255, 150), 1))
        p.drawLine(int(rx0 - 10), int(y + h / 2), int(rx1 + 10), int(y + h / 2))
        if self.blob is not None:
            start, end, stopped = self.blob
            color = QColor(T.SIGNAL if stopped else "#7FD3A2")
            p.setPen(QPen(color, 2.4))
            p.drawRect(QRectF(rx0 + 3, y + start * h, rx1 - rx0 - 6, (end - start) * h))


class StopButton(QPushButton):
    """The only loud thing on screen: red stop with the yellow/black hazard frame."""

    def __init__(self, text: str = "Dừng toàn trạm") -> None:
        super().__init__(text)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(QSize(176, 44))
        self.setToolTip("Dừng băng tải và chu trình tự động ngay (phím Esc)")

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        frame = QPainterPath()
        frame.addRoundedRect(r, 3, 3)
        p.setClipPath(frame)
        p.fillRect(r, QColor(T.HAZARD))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#1D1D1B"))
        step = 12
        for k in range(-int(r.height()), int(r.width()) + step, 2 * step):
            stripe = QPainterPath()
            stripe.moveTo(k, r.bottom())
            stripe.lineTo(k + step, r.bottom())
            stripe.lineTo(k + step + r.height(), r.top())
            stripe.lineTo(k + r.height(), r.top())
            p.drawPath(stripe)
        inner = r.adjusted(5, 5, -5, -5)
        pressed = self.isDown()
        p.setBrush(QColor("#9E2218" if pressed else T.SIGNAL))
        p.setPen(QPen(QColor("#5E120C"), 1))
        p.drawRoundedRect(inner, 2, 2)
        font = T.number_font(11.5, QFont.Weight.DemiBold)
        p.setFont(font)
        p.setPen(QColor("white"))
        p.drawText(inner, Qt.AlignmentFlag.AlignCenter, self.text())
        if self.hasFocus():
            p.setClipping(False)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(T.INK), 1, Qt.PenStyle.DotLine))
            p.drawRoundedRect(r, 3, 3)


class ResultPlate(QGroupBox):
    """Last inspected parcel: the waybill large, the verdict, three facts, the label."""

    def __init__(self) -> None:
        super().__init__("Kiện vừa kiểm tra")
        grid = QGridLayout(self)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(2)
        self.waybill = QLabel("Chưa có kiện nào", objectName="waybill")
        self.waybill.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.verdict = QLabel("Đặt kiện dưới camera rồi bấm Kiểm tra một kiện, hoặc chạy tự động.")
        self.verdict.setWordWrap(True)
        self.verdict.setObjectName("muted")
        self.facts = QLabel("")
        self.facts.setObjectName("muted")
        self.facts.setWordWrap(True)
        self.label_view = QLabel()
        self.label_view.setFixedSize(96, 135)
        self.label_view.setStyleSheet(f"background:{T.PAPER}; border:1px solid {T.LINE};")
        self.label_view.setAlignment(Qt.AlignmentFlag.AlignCenter)
        grid.addWidget(self.waybill, 0, 0)
        grid.addWidget(self.verdict, 1, 0)
        grid.addWidget(self.facts, 2, 0)
        grid.addWidget(self.label_view, 0, 1, 3, 1, Qt.AlignmentFlag.AlignTop)
        grid.setColumnStretch(0, 1)

    def show_result(self, waybill: str, decision: str, destination: str, facts: str,
                    reason: str, label: np.ndarray | None) -> None:
        self.waybill.setText(waybill or "Không đọc được mã")
        color = T.DECISION_COLOR.get(decision, T.INK)
        text = T.DECISION_TEXT.get(decision, decision)
        if decision == "PASS" and destination:
            text += f", thùng {destination}"
        self.verdict.setText(text)
        self.verdict.setObjectName("")
        self.verdict.setStyleSheet(f"color:{color}; font-size:13pt; font-weight:600;")
        self.facts.setText(facts)
        self.setToolTip(reason)
        if label is not None and label.size:
            rgb = cv2.cvtColor(label, cv2.COLOR_BGR2RGB)
            h, w = rgb.shape[:2]
            image = QImage(rgb.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()
            self.label_view.setPixmap(QPixmap.fromImage(image).scaled(
                self.label_view.size(), Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation))


def hline() -> QWidget:
    line = QWidget()
    line.setFixedHeight(1)
    line.setStyleSheet(f"background:{T.LINE};")
    return line


__all__ = ["CameraView", "StopButton", "ResultPlate", "hline"]
