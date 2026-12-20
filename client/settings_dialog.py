"""Settings dialog for choosing the SynthV 1 and SynthV 2 executables."""
from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)


class SynthVPathsDialog(QDialog):
    """Two empty-by-default fields for the SynthV 2 / SynthV 1 .exe paths."""

    def __init__(self, parent=None, synthv2_exe: str = "", synthv1_exe: str = ""):
        super().__init__(parent)
        self.setObjectName("SettingsDialog")
        self.setWindowTitle("设置")
        self.setModal(True)
        self.setMinimumWidth(640)
        self._values = ("", "")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(10)

        title = QLabel("SynthV 可执行文件位置")
        title.setObjectName("CardTitle")
        lay.addWidget(title)

        hint = QLabel(
            "选择“在 SynthV 2 / 1 中打开”时要启动的 .exe。路径只保存在本机；"
            "留空时点击打开会提示在这里设置。首次使用请分别定位两个程序。"
        )
        hint.setObjectName("CardHint")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        self.edit_sv2 = self._path_row(
            lay, "SynthV 2 的 .exe", synthv2_exe,
            "选择 Synthesizer V Studio 2 的可执行文件",
        )
        self.edit_sv1 = self._path_row(
            lay, "SynthV 1 的 .exe", synthv1_exe,
            "选择 Synthesizer V Studio 1 的可执行文件",
        )

        note = QLabel("留空也可以，之后再从右上角“设置”补全；当前配置为空时会先提示设置。")
        note.setObjectName("CardHint")
        note.setWordWrap(True)
        lay.addWidget(note)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("取消")
        cancel.setObjectName("GhostButton")
        cancel.setCursor(Qt.PointingHandCursor)
        cancel.clicked.connect(self.reject)
        save = QPushButton("保存")
        save.setObjectName("PrimaryButton")
        save.setCursor(Qt.PointingHandCursor)
        save.setDefault(True)
        save.clicked.connect(self._accept)
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        lay.addLayout(buttons)

        self.edit_sv2.setFocus()

    def _path_row(self, parent_layout: QVBoxLayout, label: str, value: str,
                  dialog_title: str) -> QLineEdit:
        row = QHBoxLayout()
        row.setSpacing(8)
        lab = QLabel(label)
        lab.setObjectName("FieldLabel")
        lab.setFixedWidth(110)
        edit = QLineEdit(str(value or ""))
        edit.setPlaceholderText("留空，点击“浏览…”选择 .exe")
        edit.setClearButtonEnabled(True)
        edit.setToolTip("SynthV 可执行文件路径（.exe）；只保存在本机")
        browse = QPushButton("浏览…")
        browse.setObjectName("SecondarySmall")
        browse.setCursor(Qt.PointingHandCursor)
        browse.clicked.connect(lambda: self._browse(edit, dialog_title))
        row.addWidget(lab)
        row.addWidget(edit, 1)
        row.addWidget(browse)
        parent_layout.addLayout(row)
        return edit

    def _browse(self, edit: QLineEdit, title: str) -> None:
        current = edit.text().strip().strip('"')
        start = ""
        if current:
            start = str(Path(current).expanduser().parent)
        if not start or not Path(start).is_dir():
            for candidate in (os.environ.get("ProgramFiles", r"C:\Program Files"),
                              os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")):
                if candidate and Path(candidate).is_dir():
                    start = candidate
                    break
        path, _ = QFileDialog.getOpenFileName(
            self, title, start, "可执行文件 (*.exe);;所有文件 (*)",
        )
        if path:
            edit.setText(str(Path(path)))

    @staticmethod
    def _normalized(text: str) -> str:
        return str(Path(os.path.expandvars(text.strip().strip('"'))).expanduser())

    def _accept(self) -> None:
        normalized = []
        for edit, label in ((self.edit_sv2, "SynthV 2"), (self.edit_sv1, "SynthV 1")):
            raw = edit.text().strip().strip('"')
            if not raw:
                normalized.append("")
                continue
            path = Path(self._normalized(raw))
            if not path.is_file():
                QMessageBox.warning(
                    self, "路径无效",
                    f"找不到 {label} 的可执行文件：\n{path}\n\n请重新选择，或留空后稍再设置。",
                )
                edit.setFocus()
                return
            if path.suffix.lower() != ".exe":
                QMessageBox.warning(self, "路径无效", f"{label} 需要选择 .exe 文件：\n{path}")
                edit.setFocus()
                return
            normalized.append(str(path.resolve()))
        self._values = (normalized[0], normalized[1])
        self.accept()

    def synthv_paths(self) -> tuple[str, str]:
        """Returns (synthv2_exe, synthv1_exe), both may be empty strings."""
        return self._values
