"""Smart double-click Install / Run prompt dialog for Windows .exe/.msi files."""

from __future__ import annotations

from dataclasses import dataclass
import html
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from exdex_runner.gui.settings_dialog import SettingsDialog
from exdex_runner.models import (
    AppEntry,
    GlobalSettings,
    InspectionResult,
    SystemCapabilities,
)
from exdex_runner.profiles import apply_profile


@dataclass
class PromptDecision:
    """User choice returned by :class:`PromptDialog`."""

    action: str  # "install" | "run_standalone" | "cancel"
    app_name: str
    profile: str
    target_prefix_app_id: str | None = None
    add_to_menu: bool = True
    sandbox_enabled: bool = True
    auto_install_next_time: bool = False
    custom_entry: AppEntry | None = None


class PromptDialog(QDialog):
    """Compact native Qt prompt shown when double-clicking an unregistered .exe or .msi."""

    def __init__(
        self,
        inspection: InspectionResult,
        file_path: Path,
        existing_apps: list[AppEntry],
        settings: GlobalSettings,
        capabilities: SystemCapabilities,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._inspection = inspection
        self._file_path = file_path
        self._caps = capabilities
        self._settings = settings
        self._selected_action: str = "cancel"
        self._custom_entry: AppEntry | None = None

        self.setWindowTitle("ExdexOS — Run Windows Application")
        self.resize(500, 340)

        root = QVBoxLayout(self)

        # Header with icon + classification badge
        header = QHBoxLayout()
        icon_label = QLabel(self)
        icon_label.setFixedSize(48, 48)
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if inspection.icon_bytes:
            img = QImage.fromData(inspection.icon_bytes)
            if not img.isNull():
                icon_label.setPixmap(
                    QPixmap.fromImage(img).scaled(
                        48, 48, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
                    )
                )
        header.addWidget(icon_label)

        title_col = QVBoxLayout()
        badge_text = self._classification_summary(inspection)
        self.badge_label = QLabel(f"<b>{html.escape(badge_text)}</b>", self)
        self.badge_label.setTextFormat(Qt.TextFormat.RichText)
        path_label = QLabel(str(file_path), self)
        path_label.setTextFormat(Qt.TextFormat.PlainText)
        path_label.setWordWrap(True)
        title_col.addWidget(self.badge_label)
        title_col.addWidget(path_label)
        header.addLayout(title_col, 1)
        root.addLayout(header)

        form = QFormLayout()

        self.name_edit = QLineEdit(inspection.app_name or file_path.stem, self)
        form.addRow("Application Name:", self.name_edit)

        self.target_prefix_combo = QComboBox(self)
        self.target_prefix_combo.addItem("Create new isolated prefix", None)
        for app in existing_apps:
            self.target_prefix_combo.addItem(f"Existing prefix: {app.name} ({app.id})", app.id)
        form.addRow("Target Prefix:", self.target_prefix_combo)

        self.profile_combo = QComboBox(self)
        self.profile_combo.addItem("Desktop (Wine — Fast & Lightweight)", "desktop")
        self.profile_combo.addItem("Gaming (Proton / umu-run — DXVK/VKD3D)", "gaming")
        self.profile_combo.addItem("Low-Spec (Wine — Lightweight)", "low_spec")
        self.profile_combo.currentIndexChanged.connect(self._on_profile_changed)
        form.addRow("Performance Profile:", self.profile_combo)

        root.addLayout(form)

        self.add_menu_check = QCheckBox("Add to KDE search menu", self)
        self.add_menu_check.setChecked(
            inspection.classification == "installer" or settings.auto_pin_portable_apps
        )
        root.addWidget(self.add_menu_check)

        self.sandbox_check = QCheckBox("Enable filesystem isolation (Sandbox)", self)
        self.sandbox_check.setChecked(settings.default_sandbox_enabled)
        root.addWidget(self.sandbox_check)

        self.auto_install_check = QCheckBox(
            "Automatically install detected installers next time", self
        )
        self.auto_install_check.setChecked(settings.auto_install_detected)
        self.auto_install_check.setVisible(inspection.classification == "installer")
        root.addWidget(self.auto_install_check)

        # Action buttons
        btn_row = QHBoxLayout()
        self.configure_btn = QPushButton("Configure...", self)
        self.configure_btn.clicked.connect(self._open_advanced)
        btn_row.addWidget(self.configure_btn)
        btn_row.addStretch()

        self.run_temp_btn = QPushButton("Run Standalone (Temp)", self)
        self.run_temp_btn.clicked.connect(lambda: self._finish("run_standalone"))
        btn_row.addWidget(self.run_temp_btn)

        self.install_btn = QPushButton("Install to System", self)
        self.install_btn.clicked.connect(lambda: self._finish("install"))
        btn_row.addWidget(self.install_btn)

        if inspection.classification == "installer":
            self.install_btn.setDefault(True)
        else:
            self.run_temp_btn.setDefault(True)

        cancel_btn = QPushButton("Cancel", self)
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(cancel_btn)

        root.addLayout(btn_row)

    @staticmethod
    def _classification_summary(inspection: InspectionResult) -> str:
        if inspection.classification == "installer":
            fw = f" ({inspection.installer_framework})" if inspection.installer_framework else ""
            return f"Windows Installer Detected{fw}"
        if inspection.classification == "application":
            return f"Windows Application ({inspection.architecture})"
        return f"Windows Executable ({inspection.architecture})"

    def _on_profile_changed(self) -> None:
        # Clear stale custom overrides if user explicitly switches profile after Configure...
        self._custom_entry = None

    def _open_advanced(self) -> None:
        draft = self._custom_entry or apply_profile(
            AppEntry(
                id="draft",
                name=self.name_edit.text().strip() or self._file_path.stem,
                source_path=str(self._file_path),
                prefix_path="",
                sandbox_enabled=self.sandbox_check.isChecked(),
            ),
            self.profile_combo.currentData() or "desktop",
            self._caps,
            settings=self._settings,
        )
        dlg = SettingsDialog(draft, self._caps, is_existing_prefix=False, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._custom_entry = dlg.updated_entry()
            self.name_edit.setText(self._custom_entry.name)
            self.sandbox_check.setChecked(self._custom_entry.sandbox_enabled)

    def _finish(self, action: str) -> None:
        self._selected_action = action
        self.accept()

    def decision(self) -> PromptDecision:
        return PromptDecision(
            action=self._selected_action,
            app_name=self.name_edit.text().strip() or self._file_path.stem,
            profile=self.profile_combo.currentData() or "desktop",
            target_prefix_app_id=self.target_prefix_combo.currentData(),
            add_to_menu=self.add_menu_check.isChecked(),
            sandbox_enabled=self.sandbox_check.isChecked(),
            auto_install_next_time=self.auto_install_check.isChecked(),
            custom_entry=self._custom_entry,
        )
