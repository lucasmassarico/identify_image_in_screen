from __future__ import annotations
from typing import Optional
from PySide6 import QtWidgets, QtCore
from domain.models import Rule


class LiveTestPanel(QtWidgets.QWidget):
    startRequested = QtCore.Signal()
    stopRequested = QtCore.Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setLayout(QtWidgets.QFormLayout())
        self.lblStatus = QtWidgets.QLabel("idle")
        self.lblScore = QtWidgets.QLabel("0.000")
        self.lblLastHit = QtWidgets.QLabel("-")
        self.btnStart = QtWidgets.QPushButton("Start Live Test")
        self.btnStop = QtWidgets.QPushButton("Stop")

        f: QtWidgets.QFormLayout = self.layout()
        f.addRow("Status", self.lblStatus)
        f.addRow("Score", self.lblScore)
        f.addRow("Last hit (unix)", self.lblLastHit)
        f.addRow(self.btnStart, self.btnStop)

        self.btnStart.clicked.connect(self.startRequested.emit)
        self.btnStop.clicked.connect(self.stopRequested.emit)

    def update_status(self, running: bool, msg: str, score: float, last_hit_ts: float) -> None:
        self.lblStatus.setText(("running" if running else "stopped") + f" ({msg})")
        self.lblScore.setText(f"{score:.3f}")
        self.lblLastHit.setText(f"{last_hit_ts:.0f}" if last_hit_ts > 0 else "-")
