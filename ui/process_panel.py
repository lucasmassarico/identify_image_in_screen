from __future__ import annotations
from typing import Optional, Tuple
from PySide6 import QtWidgets, QtCore
from infra.capture.window_capture import enum_windows_for_process


class ProcessPanel(QtWidgets.QWidget):
    """
    Lists visible top-level windows with PID/exe filter (simple).
    Emits (hwnd:int, title:str).
    """
    windowSelected = QtCore.Signal(int, str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setLayout(QtWidgets.QVBoxLayout())
        form = QtWidgets.QHBoxLayout()
        self.exeEdit = QtWidgets.QLineEdit()
        self.exeEdit.setPlaceholderText("exe contains (e.g., League)")
        self.reEdit = QtWidgets.QLineEdit()
        self.reEdit.setPlaceholderText("window title regex (e.g., League.*Game)")
        self.btnRefresh = QtWidgets.QPushButton("Refresh")
        form.addWidget(self.exeEdit)
        form.addWidget(self.reEdit)
        form.addWidget(self.btnRefresh)
        self.layout().addLayout(form)

        self.table = QtWidgets.QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["HWND", "Title", "PID"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.layout().addWidget(self.table)

        self.btnBind = QtWidgets.QPushButton("Bind to window")
        self.layout().addWidget(self.btnBind)

        self.btnRefresh.clicked.connect(self.refresh)
        self.btnBind.clicked.connect(self.bind_selected)

        self.refresh()

    def refresh(self) -> None:
        exe = self.exeEdit.text().strip() or None
        rgx = self.reEdit.text().strip() or None
        rows = enum_windows_for_process(exe, rgx)
        self.table.setRowCount(len(rows))
        for i, (hwnd, title, pid) in enumerate(rows):
            self.table.setItem(i, 0, QtWidgets.QTableWidgetItem(str(hwnd)))
            self.table.setItem(i, 1, QtWidgets.QTableWidgetItem(title))
            self.table.setItem(i, 2, QtWidgets.QTableWidgetItem(str(pid)))

    def bind_selected(self) -> None:
        items = self.table.selectedItems()
        if not items:
            return
        row = items[0].row()
        hwnd = int(self.table.item(row, 0).text())
        title = self.table.item(row, 1).text()
        self.windowSelected.emit(hwnd, title)
