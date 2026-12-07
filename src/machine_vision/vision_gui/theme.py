"""Look of the Vision GUI: a light bench tool, like software written for one machine.

Colours come from the station itself: extruded aluminium of the frame, the green PVC belt,
the red/yellow of an emergency stop. One loud element only (the STOP button); everything
else is plain grey panels with thin lines, sentence-case text, Segoe UI. Numbers and the
waybill code use Bahnschrift (DIN-style, ships with Windows 10+), the type of machine plates.
"""

from __future__ import annotations

from PyQt6.QtGui import QColor, QFont, QFontDatabase, QPalette

ALU = "#D5D8DA"        # window background: aluminium profile
PANEL = "#F2F3F3"      # group surfaces
PAPER = "#FFFFFF"      # tables, entry fields
INK = "#202427"        # text
MUTED = "#5C646A"      # secondary text
LINE = "#A9AFB3"       # 1 px frames
GRID = "#D9DDE0"       # table grid
BELT = "#2E6A4B"       # the belt PVC: running, PASS
SIGNAL = "#BE2A1F"     # stop, REJECT
HAZARD = "#F0C11A"     # stop button border only
OCHRE = "#8C5B00"      # MANUAL_REVIEW, warnings
VIDEO = "#2A2E31"      # behind the camera picture

DECISION_COLOR = {"PASS": BELT, "REJECT": SIGNAL, "MANUAL_REVIEW": OCHRE}
DECISION_TEXT = {"PASS": "Đạt", "REJECT": "Loại", "MANUAL_REVIEW": "Cần kiểm tra lại"}


def number_family() -> str:
    families = set(QFontDatabase.families())
    for name in ("Bahnschrift", "DIN Alternate", "Segoe UI"):
        if name in families:
            return name
    return QFont().family()


def number_font(point_size: float, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    font = QFont(number_family())
    font.setPointSizeF(point_size)
    font.setWeight(weight)
    return font


def light_palette() -> QPalette:
    """Light palette independent of the Windows dark/light setting."""
    pal = QPalette()
    roles = {
        QPalette.ColorRole.Window: PANEL, QPalette.ColorRole.WindowText: INK,
        QPalette.ColorRole.Base: PAPER, QPalette.ColorRole.AlternateBase: "#EEF0F1",
        QPalette.ColorRole.Text: INK, QPalette.ColorRole.Button: "#E9EBEC",
        QPalette.ColorRole.ButtonText: INK, QPalette.ColorRole.ToolTipBase: PAPER,
        QPalette.ColorRole.ToolTipText: INK, QPalette.ColorRole.Highlight: "#CFE0D6",
        QPalette.ColorRole.HighlightedText: INK, QPalette.ColorRole.PlaceholderText: MUTED,
    }
    for role, color in roles.items():
        pal.setColor(role, QColor(color))
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText):
        pal.setColor(QPalette.ColorGroup.Disabled, role, QColor("#9AA0A4"))
    return pal


STYLE = f"""
QMainWindow, QWidget#body {{ background: {ALU}; }}
QWidget {{ color: {INK}; font-family: "Segoe UI"; font-size: 10pt; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#title {{ font-size: 13pt; font-weight: 600; }}
QLabel#waybill {{ font-family: "Bahnschrift", "Segoe UI"; font-size: 21pt; font-weight: 600; }}
QLabel#caption {{ color: {MUTED}; font-size: 9pt; }}
QGroupBox {{
    background: {PANEL}; border: 1px solid {LINE}; border-radius: 2px;
    margin-top: 14px; padding: 10px 8px 8px 8px;
}}
QGroupBox::title {{
    subcontrol-origin: margin; left: 8px; padding: 0 4px; background: {ALU};
    font-weight: 600;
}}
QPushButton {{
    background: #E9EBEC; border: 1px solid #969DA2; border-radius: 2px;
    padding: 5px 12px; min-height: 18px;
}}
QPushButton:hover {{ background: #F7F8F8; }}
QPushButton:pressed {{ background: #D9DCDE; }}
QPushButton:disabled {{ color: #9AA0A4; border-color: #BFC4C7; background: #E4E6E7; }}
QPushButton:focus {{ border: 1px solid {INK}; }}
QPushButton#run {{ background: {BELT}; color: white; border-color: #1F4A34; font-weight: 600; }}
QPushButton#run:hover {{ background: #357857; }}
QPushButton#run:disabled {{ background: #8FA99B; color: #E8EEEA; }}
QPushButton#run[running="true"] {{ background: #E9EBEC; color: {INK}; border-color: #969DA2; }}
QLineEdit, QSpinBox {{
    background: {PAPER}; border: 1px solid #969DA2; border-radius: 2px; padding: 3px 5px;
}}
QTableWidget {{
    background: {PAPER}; gridline-color: {GRID}; border: 1px solid {LINE};
    selection-background-color: #CFE0D6; selection-color: {INK};
}}
QHeaderView::section {{
    background: #E3E6E8; border: 0; border-right: 1px solid {GRID};
    border-bottom: 1px solid {LINE}; padding: 4px 6px; font-weight: 600;
}}
QSlider::groove:horizontal {{ height: 4px; background: #B9BFC3; border-radius: 2px; }}
QSlider::handle:horizontal {{
    width: 14px; margin: -6px 0; background: #F7F8F8; border: 1px solid #6F777C; border-radius: 3px;
}}
QSlider::sub-page:horizontal {{ background: {BELT}; border-radius: 2px; }}
QSplitter::handle {{ background: {ALU}; }}
QDialog, QMessageBox, QInputDialog, QFileDialog {{ background: {PANEL}; }}
QMessageBox QLabel, QDialog QLabel {{ color: {INK}; background: transparent; }}
QToolTip {{ background: {PAPER}; color: {INK}; border: 1px solid {LINE}; }}
"""
