"""Global ExdexOS runner preferences dialog."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QVBoxLayout,
    QWidget,
)

from exdex_runner.models import GlobalSettings, SystemCapabilities


class PreferencesDialog(QDialog):
    """Dialog for editing ``~/.config/exdex/settings.json`` preferences."""

    def __init__(
        self,
        settings: GlobalSettings,
        capabilities: SystemCapabilities,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._caps = capabilities
        self.setWindowTitle("ExdexOS Runner Preferences")
        self.resize(460, 280)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.auto_install_check = QCheckBox(
            "Automatically install detected Windows installers without prompting", self
        )
        self.auto_install_check.setChecked(settings.auto_install_detected)

        self.auto_pin_check = QCheckBox(
            "Automatically pin standalone portable apps to the search menu", self
        )
        self.auto_pin_check.setChecked(settings.auto_pin_portable_apps)

        self.sandbox_check = QCheckBox(
            "Enable filesystem sandboxing by default for new apps", self
        )
        self.sandbox_check.setChecked(settings.default_sandbox_enabled)

        self.desktop_runner_combo = QComboBox(self)
        self.desktop_runner_combo.addItem("Wine (Recommended)", "wine")
        self.desktop_runner_combo.addItem("Proton via umu-run", "umu")
        if not capabilities.umu_run:
            m = self.desktop_runner_combo.model()
            if hasattr(m, "item") and m.item(1) is not None:
                m.item(1).setEnabled(False)
        d_idx = self.desktop_runner_combo.findData(settings.default_desktop_runner)
        if d_idx >= 0:
            self.desktop_runner_combo.setCurrentIndex(d_idx)

        self.game_runner_combo = QComboBox(self)
        self.game_runner_combo.addItem("Proton via umu-run (Recommended)", "umu")
        self.game_runner_combo.addItem("Wine", "wine")
        if not capabilities.umu_run:
            m = self.game_runner_combo.model()
            if hasattr(m, "item") and m.item(0) is not None:
                m.item(0).setEnabled(False)
        g_idx = self.game_runner_combo.findData(settings.default_game_runner)
        if g_idx >= 0:
            self.game_runner_combo.setCurrentIndex(g_idx)

        self.proton_combo = QComboBox(self)
        self.proton_combo.setEditable(True)
        self.proton_combo.addItem("Auto-detect / GE-Proton", "")
        for p in capabilities.proton_paths:
            self.proton_combo.addItem(p, p)
        if settings.default_proton_path:
            p_idx = self.proton_combo.findData(settings.default_proton_path)
            if p_idx >= 0:
                self.proton_combo.setCurrentIndex(p_idx)
            else:
                self.proton_combo.setCurrentText(settings.default_proton_path)

        form.addRow(self.auto_install_check)
        form.addRow(self.auto_pin_check)
        form.addRow(self.sandbox_check)
        form.addRow("Default Desktop Runner:", self.desktop_runner_combo)
        form.addRow("Default Gaming Runner:", self.game_runner_combo)
        form.addRow("Default Proton Path:", self.proton_combo)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def updated_settings(self) -> GlobalSettings:
        proton_text = self.proton_combo.currentText().strip()
        cur_idx = self.proton_combo.currentIndex()
        matches_item = cur_idx >= 0 and proton_text == self.proton_combo.itemText(cur_idx).strip()
        proton_data = self.proton_combo.currentData() if matches_item else None
        if proton_data:
            proton_path: str | None = str(proton_data)
        elif proton_text and proton_text != "Auto-detect / GE-Proton":
            proton_path = proton_text
        else:
            proton_path = None

        return GlobalSettings(
            auto_install_detected=self.auto_install_check.isChecked(),
            default_desktop_runner=self.desktop_runner_combo.currentData() or "wine",
            default_game_runner=self.game_runner_combo.currentData() or "umu",
            default_proton_path=proton_path,
            default_sandbox_enabled=self.sandbox_check.isChecked(),
            auto_pin_portable_apps=self.auto_pin_check.isChecked(),
        )
