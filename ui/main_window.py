from __future__ import annotations
from PySide6 import QtWidgets, QtCore
import logging
from domain.models import AppConfig, Rule
from storage.json_store import load_config, save_config, load_ui_state, save_ui_state
from ui.process_panel import ProcessPanel
from ui.rules_panel import RulesPanel
from ui.live_test_panel import LiveTestPanel
from ui.cropper import CropperDialog
from services.action_executor import ActionExecutor
from services.detector import Detector

logger = logging.getLogger("win_cv_trigger.ui")


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self, executor: ActionExecutor, detector: Detector) -> None:
        super().__init__()
        self.setWindowTitle("Win CV Trigger (MVP)")
        self.resize(1100, 700)

        self._cfg: AppConfig = load_config()
        self._executor = executor
        self._detector = detector
        self._bound_hwnd: int | None = None
        self._bound_title: str = ""

        central = QtWidgets.QWidget()
        central.setLayout(QtWidgets.QVBoxLayout())
        btnCrop = QtWidgets.QPushButton("Open Cropper")
        central.layout().addWidget(QtWidgets.QLabel("Welcome — use docks to configure and test."))
        central.layout().addWidget(btnCrop)
        self.setCentralWidget(central)
        btnCrop.clicked.connect(self._open_cropper)

        self.procPanel = ProcessPanel()
        d1 = QtWidgets.QDockWidget("Processes & Window")
        d1.setWidget(self.procPanel)
        self.addDockWidget(QtCore.Qt.LeftDockWidgetArea, d1)

        # Pass a provider that returns the current bound hwnd (or None)
        hwnd_provider = lambda: self._bound_hwnd

        self.rulesPanel = RulesPanel(hwnd_provider=hwnd_provider)
        d2 = QtWidgets.QDockWidget("Rules")
        d2.setWidget(self.rulesPanel)
        self.addDockWidget(QtCore.Qt.RightDockWidgetArea, d2)

        self.livePanel = LiveTestPanel()
        d3 = QtWidgets.QDockWidget("Live Test")
        d3.setWidget(self.livePanel)
        self.addDockWidget(QtCore.Qt.BottomDockWidgetArea, d3)

        self.procPanel.windowSelected.connect(self._on_bind_window)
        self.rulesPanel.ruleChanged.connect(self._on_rule_changed)
        self.livePanel.startRequested.connect(self._on_start)
        self.livePanel.stopRequested.connect(self._on_stop)

        self._timer = QtCore.QTimer(self)
        self._timer.timeout.connect(self._poll_status)
        self._timer.start(200)

        self._restore_ui_state()

    def closeEvent(self, ev) -> None:
        self._save_ui_state()
        save_config(self._cfg)
        return super().closeEvent(ev)

    def _open_cropper(self) -> None:
        dlg = CropperDialog(self)
        dlg.exec()

    def _on_bind_window(self, hwnd: int, title: str) -> None:
        self._bound_hwnd = hwnd
        self._bound_title = title
        self.statusBar().showMessage(f"Bound to HWND={hwnd}  title={title}")

    def _on_rule_changed(self, rule: Rule) -> None:
        self._cfg.rules = [rule]
        save_config(self._cfg)
        self.statusBar().showMessage(f"Rule saved: {rule.name}")

    def _on_start(self) -> None:
        if not self._cfg.rules:
            QtWidgets.QMessageBox.warning(self, "Live Test", "No rule configured.")
            return
        if not self._bound_hwnd:
            QtWidgets.QMessageBox.warning(self, "Live Test", "No window bound.")
            return
        rule = self._cfg.rules[0]
        if not rule.enabled:
            QtWidgets.QMessageBox.warning(self, "Live Test", "Rule is disabled.")
            return
        self._detector.start(rule, self._bound_hwnd, self._bound_title)

    def _on_stop(self) -> None:
        self._detector.stop()

    def _poll_status(self) -> None:
        s = self._detector.status
        self.livePanel.update_status(s.running, s.last_msg, s.last_score, s.last_hit_ts)

    def _restore_ui_state(self) -> None:
        st = load_ui_state()
        if g := st.get("geometry"):
            self.restoreGeometry(QtCore.QByteArray.fromBase64(g.encode("utf-8")))
        if s := st.get("state"):
            self.restoreState(QtCore.QByteArray.fromBase64(s.encode("utf-8")))

    def _save_ui_state(self) -> None:
        st = {
            "geometry": self.saveGeometry().toBase64().data().decode("utf-8"),
            "state": self.saveState().toBase64().data().decode("utf-8"),
        }
        save_ui_state(st)
