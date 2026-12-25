"""Smart double-click Install / Run prompt dialog for Windows .exe/.msi files."""

from __future__ import annotations

from dataclasses import dataclass, replace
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

from exdex_runner.gui.runtime_widgets import (
    populate_unified_runtime_combo,
    read_unified_runtime_selection,
)
from exdex_runner.gui.settings_dialog import SettingsDialog
from exdex_runner.i18n import t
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
    sandbox_profile: str = "standard"
    auto_install_next_time: bool = False
    custom_entry: AppEntry | None = None
    runner: str | None = None
    wine_binary: str | None = None
    proton_path: str | None = None
    install_detected_deps: bool = False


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

        self.setWindowTitle(t("prompt.title"))
        self.resize(520, 360)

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
        form.addRow(t("prompt.app_name"), self.name_edit)

        self.target_prefix_combo = QComboBox(self)
        self.target_prefix_combo.addItem(t("prompt.new_prefix"), None)
        for app in existing_apps:
            self.target_prefix_combo.addItem(
                t("prompt.existing_prefix", name=app.name, id=app.id), app.id
            )
        form.addRow(t("prompt.target_prefix"), self.target_prefix_combo)

        self.profile_combo = QComboBox(self)
        self.profile_combo.addItem(t("profile.desktop_desc"), "desktop")
        self.profile_combo.addItem(t("profile.gaming_desc"), "gaming")
        self.profile_combo.addItem(t("profile.low_spec_desc"), "low_spec")
        self.profile_combo.currentIndexChanged.connect(self._on_profile_changed)
        form.addRow(t("prompt.profile"), self.profile_combo)

        self.runtime_combo = QComboBox(self)
        self.runtime_combo.currentIndexChanged.connect(self._on_runtime_changed)
        form.addRow(t("prompt.runtime"), self.runtime_combo)
        self._sync_runtime_combo_for_profile(self.profile_combo.currentData() or "desktop")

        self.sandbox_profile_combo = QComboBox(self)
        for prof in ("off", "low", "standard", "maximum"):
            self.sandbox_profile_combo.addItem(t(f"sandbox.profile_{prof}"), prof)
        sb_idx = self.sandbox_profile_combo.findData(settings.default_sandbox_profile)
        if sb_idx >= 0:
            self.sandbox_profile_combo.setCurrentIndex(sb_idx)
        form.addRow(t("prompt.sandbox_profile"), self.sandbox_profile_combo)

        root.addLayout(form)

        self.add_menu_check = QCheckBox(t("prompt.add_menu"), self)
        self.add_menu_check.setChecked(
            inspection.classification == "installer" or settings.auto_pin_portable_apps
        )
        root.addWidget(self.add_menu_check)

        self.auto_install_check = QCheckBox(t("prompt.auto_install"), self)
        self.auto_install_check.setChecked(settings.auto_install_detected)
        self.auto_install_check.setVisible(inspection.classification == "installer")
        root.addWidget(self.auto_install_check)

        safe_missing_names = [
            str(d.get("name", d.get("spec_id", "")))
            for d in inspection.detected_deps
            if d.get("status") == "missing" and d.get("tier") == "safe"
        ]
        self.install_deps_check = QCheckBox(
            t("prompt.install_deps", deps=", ".join(safe_missing_names[:3])),
            self,
        )
        can_auto_deps = bool(safe_missing_names) and inspection.classification != "installer"
        self.install_deps_check.setVisible(can_auto_deps)
        self.install_deps_check.setChecked(
            can_auto_deps
            and settings.auto_install_deps != "off"
            and bool(capabilities.winetricks)
        )
        root.addWidget(self.install_deps_check)

        # Action buttons
        btn_row = QHBoxLayout()
        self.configure_btn = QPushButton(t("prompt.configure"), self)
        self.configure_btn.clicked.connect(self._open_advanced)
        btn_row.addWidget(self.configure_btn)
        btn_row.addStretch()

        self.run_temp_btn = QPushButton(t("prompt.run_temp"), self)
        self.run_temp_btn.clicked.connect(lambda: self._finish("run_standalone"))
        btn_row.addWidget(self.run_temp_btn)

        self.install_btn = QPushButton(t("prompt.install"), self)
        self.install_btn.clicked.connect(lambda: self._finish("install"))
        btn_row.addWidget(self.install_btn)

        if inspection.classification == "installer":
            self.install_btn.setDefault(True)
        else:
            self.run_temp_btn.setDefault(True)

        cancel_btn = QPushButton(t("common.cancel"), self)
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(cancel_btn)

        root.addLayout(btn_row)

    @staticmethod
    def _classification_summary(inspection: InspectionResult) -> str:
        if inspection.classification == "installer":
            fw = f" ({inspection.installer_framework})" if inspection.installer_framework else ""
            return t("prompt.badge_installer", fw=fw)
        if inspection.classification == "application":
            return t("prompt.badge_application", arch=inspection.architecture)
        return t("prompt.badge_executable", arch=inspection.architecture)

    def _sync_runtime_combo_for_profile(self, profile: str) -> None:
        sample = apply_profile(
            AppEntry(
                id="draft",
                name=self.name_edit.text().strip() or self._file_path.stem,
                source_path=str(self._file_path),
                prefix_path="",
            ),
            profile,
            self._caps,
            settings=self._settings,
        )
        populate_unified_runtime_combo(
            self.runtime_combo,
            self._caps,
            current_runner=sample.runner,
            current_wine_binary=sample.wine_binary,
            current_proton_path=sample.proton_path,
        )

    def _on_profile_changed(self) -> None:
        # Clear stale custom overrides if user explicitly switches profile after Configure...
        self._custom_entry = None
        self._sync_runtime_combo_for_profile(self.profile_combo.currentData() or "desktop")

    def _on_runtime_changed(self) -> None:
        if self._custom_entry is not None:
            runner, wine_bin, proton_path = read_unified_runtime_selection(self.runtime_combo)
            self._custom_entry = replace(
                self._custom_entry,
                runner=runner,
                wine_binary=wine_bin if runner == "wine" else self._custom_entry.wine_binary,
                proton_path=proton_path if runner == "umu" else self._custom_entry.proton_path,
                wine_arch="win64" if runner == "umu" else self._custom_entry.wine_arch,
            )

    def _open_advanced(self) -> None:
        from exdex_runner.sandbox import apply_sandbox_profile

        sb_prof = self.sandbox_profile_combo.currentData() or "standard"
        runner, wine_bin, proton_path = read_unified_runtime_selection(self.runtime_combo)
        if self._custom_entry is not None:
            draft = self._custom_entry
        else:
            sb_cfg = apply_sandbox_profile(sb_prof)
            draft = apply_profile(
                AppEntry(
                    id="draft",
                    name=self.name_edit.text().strip() or self._file_path.stem,
                    source_path=str(self._file_path),
                    prefix_path="",
                    sandbox_enabled=sb_cfg.is_enabled,
                    sandbox_config=sb_cfg.to_dict(),
                ),
                self.profile_combo.currentData() or "desktop",
                self._caps,
                settings=self._settings,
            )
            draft = replace(
                draft,
                runner=runner,
                wine_binary=wine_bin if runner == "wine" else draft.wine_binary,
                proton_path=proton_path if runner == "umu" else draft.proton_path,
                wine_arch="win64" if runner == "umu" else draft.wine_arch,
            )
        dlg = SettingsDialog(draft, self._caps, is_existing_prefix=False, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._custom_entry = dlg.updated_entry()
            self.name_edit.setText(self._custom_entry.name)
            sb_idx = self.sandbox_profile_combo.findData(self._custom_entry.resolved_sandbox_config().profile)
            if sb_idx >= 0:
                self.sandbox_profile_combo.setCurrentIndex(sb_idx)
            populate_unified_runtime_combo(
                self.runtime_combo,
                self._caps,
                current_runner=self._custom_entry.runner,
                current_wine_binary=self._custom_entry.wine_binary,
                current_proton_path=self._custom_entry.proton_path,
            )

    def _finish(self, action: str) -> None:
        self._selected_action = action
        self.accept()

    def decision(self) -> PromptDecision:
        runner, wine_bin, proton_path = read_unified_runtime_selection(self.runtime_combo)
        sb_profile = self.sandbox_profile_combo.currentData() or "standard"
        return PromptDecision(
            action=self._selected_action,
            app_name=self.name_edit.text().strip() or self._file_path.stem,
            profile=self.profile_combo.currentData() or "desktop",
            target_prefix_app_id=self.target_prefix_combo.currentData(),
            add_to_menu=self.add_menu_check.isChecked(),
            sandbox_enabled=sb_profile != "off",
            sandbox_profile=sb_profile,
            auto_install_next_time=self.auto_install_check.isChecked(),
            custom_entry=self._custom_entry,
            runner=runner,
            wine_binary=wine_bin,
            proton_path=proton_path,
            install_detected_deps=self.install_deps_check.isVisible() and self.install_deps_check.isChecked(),
        )
