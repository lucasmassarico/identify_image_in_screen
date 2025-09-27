from __future__ import annotations
import sys
import logging
import ctypes
from PySide6 import QtWidgets
from logging_setup import setup_logging
from infra.capture.window_capture import set_process_dpi_aware
from services.action_executor import ActionExecutor
from services.detector import Detector
from ui.main_window import MainWindow
from storage.json_store import ensure_dirs


def main() -> int:
    # Windows: declare DPI awareness early
    set_process_dpi_aware()

    logger = setup_logging(level=logging.INFO)
    ensure_dirs()

    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName("Win CV Trigger")

    executor = ActionExecutor()
    executor.start()
    detector = Detector(executor=executor)

    win = MainWindow(executor=executor, detector=detector)
    win.show()

    code = app.exec()
    detector.stop()
    executor.stop()
    return code


if __name__ == "__main__":
    raise SystemExit(main())
