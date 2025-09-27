from __future__ import annotations
from typing import Optional, List
from PySide6 import QtWidgets, QtCore
from domain.models import Rule, Template, ROI, ProcessMatcher, PostAction, ShortcutAction
from ui.roi_selector import ROISelectorDialog


class TemplateDialog(QtWidgets.QDialog):
    def __init__(self, hwnd_provider: callable[[], Optional[int]] | None, template: Optional[Template] = None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Template Editor")
        self.resize(520, 420)
        self._hwnd_provider = hwnd_provider

        form = QtWidgets.QFormLayout(self)

        self.edTplId = QtWidgets.QLineEdit(template.id if template else "")
        self.edTplName = QtWidgets.QLineEdit(template.name if template else "")
        self.edTplPath = QtWidgets.QLineEdit(template.image_path if template else "")
        btnBrowse = QtWidgets.QPushButton("Browse…")
        pathLay = QtWidgets.QHBoxLayout()
        pathLay.addWidget(self.edTplPath);
        pathLay.addWidget(btnBrowse)

        self.spinX = QtWidgets.QSpinBox();
        self.spinX.setMaximum(10000)
        self.spinY = QtWidgets.QSpinBox();
        self.spinY.setMaximum(10000)
        self.spinW = QtWidgets.QSpinBox();
        self.spinW.setMaximum(10000);
        self.spinW.setValue(200)
        self.spinH = QtWidgets.QSpinBox();
        self.spinH.setMaximum(10000);
        self.spinH.setValue(140)
        if template:
            self.spinX.setValue(template.roi.x);
            self.spinY.setValue(template.roi.y)
            self.spinW.setValue(template.roi.w);
            self.spinH.setValue(template.roi.h)

        roiLay = QtWidgets.QHBoxLayout()
        for w, name in [(self.spinX, "x"), (self.spinY, "y"), (self.spinW, "w"), (self.spinH, "h")]:
            sub = QtWidgets.QFormLayout();
            sub.addRow(name, w);
            roiLay.addLayout(sub)
        btnPickROI = QtWidgets.QPushButton("Pick ROI from Screenshot…")

        self.edThreshold = QtWidgets.QDoubleSpinBox();
        self.edThreshold.setRange(0.1, 0.999);
        self.edThreshold.setSingleStep(0.01);
        self.edThreshold.setValue(template.threshold if template else 0.87)
        self.chkMultiScale = QtWidgets.QCheckBox();
        self.chkMultiScale.setChecked(bool(template and template.multi_scale))
        self.edScales = QtWidgets.QLineEdit(",".join(str(s) for s in (template.scales if template else [1.0])))

        btnOk = QtWidgets.QPushButton("OK");
        btnCancel = QtWidgets.QPushButton("Cancel")
        btns = QtWidgets.QHBoxLayout();
        btns.addStretch(1);
        btns.addWidget(btnOk);
        btns.addWidget(btnCancel)

        form.addRow("Template ID", self.edTplId)
        form.addRow("Name", self.edTplName)
        form.addRow("Image", pathLay)
        form.addRow("ROI", roiLay)
        form.addRow(btnPickROI)
        form.addRow("Threshold", self.edThreshold)
        form.addRow("Multi-scale", self.chkMultiScale)
        form.addRow("Scales (comma)", self.edScales)
        form.addRow(btns)

        btnBrowse.clicked.connect(self._browse)
        btnPickROI.clicked.connect(self._pick_roi)
        btnOk.clicked.connect(self.accept)
        btnCancel.clicked.connect(self.reject)

    def _browse(self) -> None:
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Choose template image")
        if path:
            self.edTplPath.setText(path)

    def _parse_scales(self) -> list[float]:
        txt = self.edScales.text().strip()
        if not txt:
            return [1.0]
        out: list[float] = []
        for part in txt.split(","):
            try:
                v = float(part.strip())
                if 0.2 <= v <= 5.0:
                    out.append(v)
            except ValueError:
                continue
        return out or [1.0]

    def _pick_roi(self) -> None:
        dlg = ROISelectorDialog(hwnd_provider=self._hwnd_provider, parent=self)
        if dlg.exec() == QtWidgets.QDialog.DialogCode.Accepted and dlg.roi:
            x, y, w, h = dlg.roi
            self.spinX.setValue(x);
            self.spinY.setValue(y);
            self.spinW.setValue(w);
            self.spinH.setValue(h)

    def build_template(self) -> Template:
        return Template(
            id=self.edTplId.text().strip(),
            name=self.edTplName.text().strip(),
            image_path=self.edTplPath.text().strip(),
            roi=ROI(x=self.spinX.value(), y=self.spinY.value(), w=self.spinW.value(), h=self.spinH.value()),
            threshold=self.edThreshold.value(),
            multi_scale=self.chkMultiScale.isChecked(),
            scales=self._parse_scales()
        )


class RulesPanel(QtWidgets.QWidget):
    ruleChanged = QtCore.Signal(Rule)

    def __init__(self, hwnd_provider: callable[[], Optional[int]] | None = None, parent=None) -> None:
        super().__init__(parent)
        self._hwnd_provider = hwnd_provider
        self.setLayout(QtWidgets.QVBoxLayout())

        # --- Rule header ---
        head = QtWidgets.QGroupBox("Rule")
        hf = QtWidgets.QFormLayout(head)
        self.edRuleId = QtWidgets.QLineEdit("rule-1")
        self.edRuleName = QtWidgets.QLineEdit("Sample Rule")
        self.chkEnabled = QtWidgets.QCheckBox();
        self.chkEnabled.setChecked(True)
        self.cbMatchMode = QtWidgets.QComboBox();
        self.cbMatchMode.addItems(["any", "all"])
        self.spinFPS = QtWidgets.QSpinBox();
        self.spinFPS.setRange(1, 60);
        self.spinFPS.setValue(8)
        self.edDebounce = QtWidgets.QDoubleSpinBox();
        self.edDebounce.setRange(0.0, 60.0);
        self.edDebounce.setValue(2.0)
        self.spinPriority = QtWidgets.QSpinBox();
        self.spinPriority.setRange(0, 100);
        self.spinPriority.setValue(10)
        self.edExe = QtWidgets.QLineEdit("League")
        self.edTitleRe = QtWidgets.QLineEdit("League.*Game")
        hf.addRow("Rule ID", self.edRuleId)
        hf.addRow("Name", self.edRuleName)
        hf.addRow("Enabled", self.chkEnabled)
        hf.addRow("Match mode", self.cbMatchMode)
        hf.addRow("FPS", self.spinFPS)
        hf.addRow("Debounce (s)", self.edDebounce)
        hf.addRow("Queue Priority", self.spinPriority)
        hf.addRow(QtWidgets.QLabel("<b>Process matcher</b>"))
        hf.addRow("exe contains", self.edExe)
        hf.addRow("title regex", self.edTitleRe)

        # --- Templates table ---
        tmplBox = QtWidgets.QGroupBox("Templates")
        vb = QtWidgets.QVBoxLayout(tmplBox)
        self.table = QtWidgets.QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["ID", "Name", "Image", "x", "y", "w", "h"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        vb.addWidget(self.table)

        hb = QtWidgets.QHBoxLayout()
        self.btnAdd = QtWidgets.QPushButton("Add…")
        self.btnEdit = QtWidgets.QPushButton("Edit…")
        self.btnRemove = QtWidgets.QPushButton("Remove")
        hb.addWidget(self.btnAdd);
        hb.addWidget(self.btnEdit);
        hb.addWidget(self.btnRemove);
        hb.addStretch(1)
        vb.addLayout(hb)

        # --- Actions (MVP: one POST + one Shortcut optional) ---
        actBox = QtWidgets.QGroupBox("Actions")
        af = QtWidgets.QFormLayout(actBox)
        self.edPostUrl = QtWidgets.QLineEdit("http://127.0.0.1:18000/hook")
        self.edShortcut = QtWidgets.QLineEdit("ctrl+shift+1")
        af.addRow("POST URL", self.edPostUrl)
        af.addRow("Shortcut", self.edShortcut)

        # Save
        btnSave = QtWidgets.QPushButton("Save Rule")

        # Layout
        self.layout().addWidget(head)
        self.layout().addWidget(tmplBox)
        self.layout().addWidget(actBox)
        self.layout().addWidget(btnSave)

        # Data
        self._templates: List[Template] = []

        # Signals
        self.btnAdd.clicked.connect(self._on_add)
        self.btnEdit.clicked.connect(self._on_edit)
        self.btnRemove.clicked.connect(self._on_remove)
        btnSave.clicked.connect(self._save_rule)

    # --- Templates ops ---
    def _on_add(self) -> None:
        dlg = TemplateDialog(hwnd_provider=self._hwnd_provider, parent=self)
        if dlg.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            tpl = dlg.build_template()
            self._templates.append(tpl)
            self._refresh_table()

    def _on_edit(self) -> None:
        row = self._selected_row()
        if row is None:
            return
        current = self._templates[row]
        dlg = TemplateDialog(hwnd_provider=self._hwnd_provider, template=current, parent=self)
        if dlg.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            self._templates[row] = dlg.build_template()
            self._refresh_table()

    def _on_remove(self) -> None:
        row = self._selected_row()
        if row is None:
            return
        del self._templates[row]
        self._refresh_table()

    def _selected_row(self) -> Optional[int]:
        items = self.table.selectedItems()
        if not items:
            return None
        return items[0].row()

    def _refresh_table(self) -> None:
        self.table.setRowCount(len(self._templates))
        for i, t in enumerate(self._templates):
            vals = [t.id, t.name, t.image_path, str(t.roi.x), str(t.roi.y), str(t.roi.w), str(t.roi.h)]
            for c, v in enumerate(vals):
                self.table.setItem(i, c, QtWidgets.QTableWidgetItem(v))

    # --- Save rule ---
    def _save_rule(self) -> None:
        # Actions (MVP)
        actions = []
        url = self.edPostUrl.text().strip()
        if url:
            actions.append(PostAction(url=url, headers={"Content-Type": "application/json"},
                                      body={"event": "match", "rule": "${rule_id}", "tpl": "${template_name}", "score": "${match_score}"}))
        combo = self.edShortcut.text().strip()
        if combo:
            actions.append(ShortcutAction(combo=combo, repeat=1))

        if not self._templates:
            QtWidgets.QMessageBox.warning(self, "Rule", "Add at least one template.")
            return

        rule = Rule(
            id=self.edRuleId.text().strip(),
            name=self.edRuleName.text().strip(),
            enabled=self.chkEnabled.isChecked(),
            match_mode=self.cbMatchMode.currentText(),  # type: ignore
            fps_target=self.spinFPS.value(),
            debounce_seconds=self.edDebounce.value(),
            queue_priority=self.spinPriority.value(),
            anti_spam={"max_per_minute": 10},
            process_matcher=ProcessMatcher(
                exe_name_contains=self.edExe.text().strip(),
                window_title_regex=self.edTitleRe.text().strip(),
            ),
            templates=self._templates,
            actions=actions,
        )
        self.ruleChanged.emit(rule)
