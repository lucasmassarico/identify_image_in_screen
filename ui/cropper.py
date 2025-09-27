from __future__ import annotations
from PySide6 import QtWidgets, QtGui, QtCore
from pathlib import Path


class CropperDialog(QtWidgets.QDialog):
    """
    Minimal crop tool using QGraphicsView + rubber band selection.
    Exports cropped PNG to ./templates/
    """

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Template Cropper")
        self.resize(800, 600)
        v = QtWidgets.QVBoxLayout(self)

        self.view = QtWidgets.QGraphicsView()
        self.scene = QtWidgets.QGraphicsScene(self)
        self.view.setScene(self.scene)
        v.addWidget(self.view)

        h = QtWidgets.QHBoxLayout()
        self.btnOpen = QtWidgets.QPushButton("Open Image")
        self.btnSave = QtWidgets.QPushButton("Save Crop")
        self.btnSave.setEnabled(False)
        h.addWidget(self.btnOpen);
        h.addWidget(self.btnSave)
        v.addLayout(h)

        self._pix_item: QtWidgets.QGraphicsPixmapItem | None = None
        self._rubber = QtWidgets.QRubberBand(QtWidgets.QRubberBand.Rectangle, self.view.viewport())
        self._origin = QtCore.QPoint()

        self.view.viewport().installEventFilter(self)

        self.btnOpen.clicked.connect(self._open)
        self.btnSave.clicked.connect(self._save)

    def _open(self) -> None:
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Open image")
        if not path:
            return
        img = QtGui.QPixmap(path)
        self.scene.clear()
        self._pix_item = self.scene.addPixmap(img)
        self.scene.setSceneRect(img.rect())
        self.view.fitInView(self.scene.sceneRect(), QtCore.Qt.KeepAspectRatio)
        self.btnSave.setEnabled(True)
        self._source_path = path

    def eventFilter(self, obj, ev):
        if obj is self.view.viewport() and self._pix_item:
            if ev.type() == QtCore.QEvent.MouseButtonPress:
                self._origin = ev.pos()
                self._rubber.setGeometry(QtCore.QRect(self._origin, QtCore.QSize()))
                self._rubber.show()
            elif ev.type() == QtCore.QEvent.MouseMove and self._rubber.isVisible():
                rect = QtCore.QRect(self._origin, ev.pos()).normalized()
                self._rubber.setGeometry(rect)
            elif ev.type() == QtCore.QEvent.MouseButtonRelease and self._rubber.isVisible():
                self._rubber.hide()
                self._crop_rect = self._map_to_image(self._rubber.geometry())
        return super().eventFilter(obj, ev)

    def _map_to_image(self, vrect: QtCore.QRect) -> QtCore.QRect:
        # Map viewport rect to scene/image coordinates
        tl = self.view.mapToScene(vrect.topLeft())
        br = self.view.mapToScene(vrect.bottomRight())
        r = QtCore.QRectF(tl, br).toRect()
        return r

    def _save(self) -> None:
        if not getattr(self, "_crop_rect", None) or not self._pix_item:
            QtWidgets.QMessageBox.warning(self, "Crop", "No selection.")
            return
        src: QtGui.QPixmap = self._pix_item.pixmap()
        r: QtCore.QRect = self._crop_rect.intersected(src.rect())
        if r.width() <= 1 or r.height() <= 1:
            QtWidgets.QMessageBox.warning(self, "Crop", "Selection too small.")
            return
        cropped = src.copy(r)
        Path("templates").mkdir(parents=True, exist_ok=True)
        out = Path("templates") / f"crop_{int(QtCore.QDateTime.currentSecsSinceEpoch())}.png"
        cropped.save(str(out), "PNG")
        QtWidgets.QMessageBox.information(self, "Saved", f"Saved: {out}")
        self.accept()
