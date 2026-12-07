"""Start the Vision GUI:  python -m machine_vision.vision_gui [--config config/default.yaml]"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PyQt6.QtWidgets import QApplication, QMessageBox

from machine_vision.app import build_pipeline, build_reporter
from machine_vision.config import load_config
from machine_vision.paths import asset_root, default_config_path, runtime_root
from machine_vision.services.evidence import EvidenceWriter
from machine_vision.ui.wheel_guard import install_wheel_guard
from machine_vision.vision_gui.theme import light_palette
from machine_vision.vision_gui.window import VisionWindow


def main() -> int:
    writable_root = runtime_root()
    try:
        from dotenv import load_dotenv  # type: ignore

        load_dotenv(writable_root / ".env")
    except ImportError:
        pass
    parser = argparse.ArgumentParser(description="Vision GUI: camera, inspection, conveyor, 1:1 twin")
    parser.add_argument("--config", default=str(default_config_path()))
    args = parser.parse_args()
    config_path = Path(args.config).resolve()
    config = load_config(config_path).raw
    project_root = asset_root(config_path)

    app = QApplication(sys.argv)
    app.setApplicationName("Trạm kiểm tra kiện")
    # Windows đang để chế độ tối thì hộp thoại mặc định nền đen, chữ theme đen -> không đọc được.
    # Fusion + bảng màu sáng: mọi hộp thoại, menu đều sáng như cửa sổ chính.
    app.setStyle("Fusion")
    app.setPalette(light_palette())
    install_wheel_guard(app)
    pipeline, warning = build_pipeline(config, project_root, writable_root)
    evidence = EvidenceWriter(config.get("audit", {}), writable_root)
    reporter = build_reporter(config, writable_root)
    window = VisionWindow(config, pipeline, evidence, project_root=project_root, reporter=reporter)
    window.show()
    if warning:
        QMessageBox.warning(window, "Cần cài đặt thêm", warning)
    try:
        return app.exec()
    finally:
        if reporter is not None:
            reporter.close()


if __name__ == "__main__":
    raise SystemExit(main())
