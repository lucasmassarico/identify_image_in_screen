from __future__ import annotations
from typing import Optional
from pathlib import Path
from PySide6 import QtWidgets, QtGui, QtCore
import numpy as np
import mss

from infra.capture.window_capture import grab_window_bgr


def np_bgr_to_qpixmap(arr: np.ndarray) -> QtGui.QPixmap:
    # arr: (H, W, 3) BGR
    h, w, _ = arr.shape
    rgb = arr[:, :, ::-1].copy()
    img = QtGui.QImage(rgb.data, w, h, 3 * w, QtGui.QImage.Format.Format_RGB888)
    return QtGui.QPixmap.fromImage(img)


class ROISelectorDialog(QtWidgets.QDialog):
    """
    ROI selector that can capture the currently bound window (preferred) or the desktop.
    - If hwnd is provided, capture that window region.
    - User draws a rectangle; we return ROI relative to the captured image.
    """

    def __init__(self, hwnd_provider: callable[[], Optional[int]] | None = None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("ROI Selector")
        self.resize(1000, 700)
        self._hwnd_provider = hwnd_provider
        self._pixmap: QtGui.QPixmap | None = None
        self._crop_rect: QtCore.QRect | None = None

        v = QtWidgets.QVBoxLayout(self)
        # Toolbar
        tb = QtWidgets.QHBoxLayout()
        self.btnCaptureWindow = QtWidgets.QPushButton("Capture Bound Window")
        self.btnCaptureDesktop = QtWidgets.QPushButton("Capture Desktop")
        tb.addWidget(self.btnCaptureWindow)
        tb.addWidget(self.btnCaptureDesktop)
        tb.addStretch(1)
        v.addLayout(tb)

        # View
        self.view = QtWidgets.QGraphicsView()
        self.view.setRenderHints(QtGui.QPainter.Antialiasing | QtGui.QPainter.SmoothPixmapTransform)
        self.scene = QtWidgets.QGraphicsScene(self)
        self.view.setScene(self.scene)
        v.addWidget(self.view)

        # Status + actions
        bottom = QtWidgets.QHBoxLayout()
        self.lblInfo = QtWidgets.QLabel("No capture yet.")
        bottom.addWidget(self.lblInfo)
        bottom.addStretch(1)
        self.btnUse = QtWidgets.QPushButton("Use Selection")
        self.btnUse.setEnabled(False)
        bottom.addWidget(self.btnUse)
        v.addLayout(bottom)

        # Rubber band selection
        self._rubber = QtWidgets.QRubberBand(QtWidgets.QRubberBand.Rectangle, self.view.viewport())
        self._origin = QtCore.QPoint()
        self.view.viewport().installEventFilter(self)

        # Signals
        self.btnCaptureWindow.clicked.connect(self._capture_window)
        self.btnCaptureDesktop.clicked.connect(self._capture_desktop)
        self.btnUse.clicked.connect(self._on_use_selection)

        # Result ROI (x, y, w, h) in image coords
        self.roi: tuple[int, int, int, int] | None = None

    def eventFilter(self, obj, ev):
        if obj is self.view.viewport() and self._pixmap:
            if ev.type() == QtCore.QEvent.Type.MouseButtonPress:
                self._origin = ev.pos()
                self._rubber.setGeometry(QtCore.QRect(self._origin, QtCore.QSize()))
                self._rubber.show()
            elif ev.type() == QtCore.QEvent.Type.MouseMove and self._rubber.isVisible():
                rect = QtCore.QRect(self._origin, ev.pos()).normalized()
                self._rubber.setGeometry(rect)
            elif ev.type() == QtCore.QEvent.Type.MouseButtonRelease and self._rubber.isVisible():
                self._rubber.hide()
                self._crop_rect = self._viewport_rect_to_image(self._rubber.geometry())
                if self._crop_rect and self._crop_rect.width() > 2 and self._crop_rect.height() > 2:
                    self.btnUse.setEnabled(True)
                    self.lblInfo.setText(f"Selection: x={self._crop_rect.x()} y={self._crop_rect.y()} "
                                         f"w={self._crop_rect.width()} h={self._crop_rect.height()}")
                else:
                    self.btnUse.setEnabled(False)
        return super().eventFilter(obj, ev)

    def _viewport_rect_to_image(self, vrect: QtCore.QRect) -> QtCore.QRect:
        tl = self.view.mapToScene(vrect.topLeft())
        br = self.view.mapToScene(vrect.bottomRight())
        img_rect = QtCore.QRectF(tl, br).toRect()
        if self._pix_item:
            bounds = self._pix_item.boundingRect().toRect()
            return img_rect.intersected(bounds)
        return img_rect

    def _show_image(self, pm: QtGui.QPixmap) -> None:
        self.scene.clear()
        self._pix_item = self.scene.addPixmap(pm)
        self.scene.setSceneRect(self._pix_item.boundingRect())
        self.view.fitInView(self.scene.sceneRect(), QtCore.Qt.KeepAspectRatio)
        self._pixmap = pm
        self._crop_rect = None
        self.btnUse.setEnabled(False)
        self.lblInfo.setText(f"Captured: {pm.width()}x{pm.height()} — draw a rectangle.")

    def _capture_window(self) -> None:
        hwnd = self._hwnd_provider() if self._hwnd_provider else None
        if not hwnd:
            QtWidgets.QMessageBox.warning(self, "Capture", "No bound window. Bind a window first.")
            return
        arr = grab_window_bgr(hwnd)
        if arr is None:
            QtWidgets.QMessageBox.warning(self, "Capture", "Failed to capture bound window (try borderless windowed).")
            return
        pm = np_bgr_to_qpixmap(arr)
        self._show_image(pm)

    def _capture_desktop(self) -> None:
        with mss.mss() as sct:
            mon = sct.monitors[1]  # primary
            shot = sct.grab(mon)
        arr = np.array(shot)[:, :, :3][:, :, ::-1]  # BGR
        pm = np_bgr_to_qpixmap(arr)
        self._show_image(pm)

    def _on_use_selection(self) -> None:
        if not (self._pixmap and self._crop_rect):
            return
        r = self._crop_rect
        self.roi = (int(r.x()), int(r.y()), int(r.width()), int(r.height()))
        self.accept()
