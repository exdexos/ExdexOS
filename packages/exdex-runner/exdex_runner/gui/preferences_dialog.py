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

from exdex_runner.gui.runtime_widgets import RuntimeSelector
from exdex_runner.i18n import LANGUAGE_OPTIONS, t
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
        self.setWindowTitle(t("prefs.title"))
        self.resize(540, 390)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.language_combo = QComboBox(self)
        for code in LANGUAGE_OPTIONS:
            self.language_combo.addItem(t(f"lang.{code}"), code)
        l_idx = self.language_combo.findData(settings.language)
        if l_idx >= 0:
            self.language_combo.setCurrentIndex(l_idx)

        self.auto_install_check = QCheckBox(t("prefs.auto_install"), self)
        self.auto_install_check.setChecked(settings.auto_install_detected)

        self.auto_pin_check = QCheckBox(t("prefs.auto_pin"), self)
        self.auto_pin_check.setChecked(settings.auto_pin_portable_apps)

        self.sandbox_profile_combo = QComboBox(self)
        for prof in ("off", "low", "standard", "maximum"):
            self.sandbox_profile_combo.addItem(t(f"sandbox.profile_{prof}"), prof)
        sb_idx = self.sandbox_profile_combo.findData(settings.default_sandbox_profile)
        if sb_idx >= 0:
            self.sandbox_profile_combo.setCurrentIndex(sb_idx)

        self.auto_deps_combo = QComboBox(self)
        self.auto_deps_combo.addItem(t("prefs.auto_deps_ask"), "ask")
        self.auto_deps_combo.addItem(t("prefs.auto_deps_safe"), "safe")
        self.auto_deps_combo.addItem(t("prefs.auto_deps_off"), "off")
        deps_idx = self.auto_deps_combo.findData(settings.auto_install_deps)
        if deps_idx >= 0:
            self.auto_deps_combo.setCurrentIndex(deps_idx)

        self.prefer_bundled_check = QCheckBox(t("prefs.prefer_bundled"), self)
        self.prefer_bundled_check.setChecked(settings.prefer_bundled_redists)

        self.discrete_gpu_check = QCheckBox(t("prefs.discrete_gpu"), self)
        self.discrete_gpu_check.setChecked(settings.default_use_discrete_gpu and capabilities.has_discrete_gpu)
        if not capabilities.has_discrete_gpu:
            self.discrete_gpu_check.setEnabled(False)
            self.discrete_gpu_check.setToolTip(t("settings.tooltip_no_discrete_gpu"))

        self.desktop_runner_combo = QComboBox(self)
        self.desktop_runner_combo.addItem(t("prefs.wine_recommended"), "wine")
        self.desktop_runner_combo.addItem(t("prefs.proton_umu"), "umu")
        if not capabilities.umu_run:
            m = self.desktop_runner_combo.model()
            if hasattr(m, "item") and m.item(1) is not None:
                m.item(1).setEnabled(False)
        d_idx = self.desktop_runner_combo.findData(settings.default_desktop_runner)
        if d_idx >= 0:
            self.desktop_runner_combo.setCurrentIndex(d_idx)

        self.game_runner_combo = QComboBox(self)
        self.game_runner_combo.addItem(t("prefs.proton_umu_recommended"), "umu")
        self.game_runner_combo.addItem(t("prefs.wine"), "wine")
        if not capabilities.umu_run:
            m = self.game_runner_combo.model()
            if hasattr(m, "item") and m.item(0) is not None:
                m.item(0).setEnabled(False)
        g_idx = self.game_runner_combo.findData(settings.default_game_runner)
        if g_idx >= 0:
            self.game_runner_combo.setCurrentIndex(g_idx)

        self.wine_selector = RuntimeSelector(
            kind="wine",
            runtimes=capabilities.resolved_wine_runtimes(),
            parent=self,
        )
        self.wine_combo = self.wine_selector.combo
        self.wine_selector.set_selected_path(settings.default_wine_binary)

        self.proton_selector = RuntimeSelector(
            kind="proton",
            runtimes=capabilities.resolved_proton_runtimes(),
            parent=self,
        )
        self.proton_combo = self.proton_selector.combo
        self.proton_selector.set_selected_path(settings.default_proton_path)

        form.addRow(t("prefs.language"), self.language_combo)
        form.addRow(self.auto_install_check)
        form.addRow(self.auto_pin_check)
        form.addRow(t("prefs.default_sandbox_profile"), self.sandbox_profile_combo)
        form.addRow(t("prefs.auto_deps"), self.auto_deps_combo)
        form.addRow(self.prefer_bundled_check)
        form.addRow(self.discrete_gpu_check)
        form.addRow(t("prefs.desktop_runner"), self.desktop_runner_combo)
        form.addRow(t("prefs.game_runner"), self.game_runner_combo)
        form.addRow(t("prefs.default_wine"), self.wine_selector)
        form.addRow(t("prefs.default_proton"), self.proton_selector)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok_btn is not None:
            ok_btn.setText(t("common.ok"))
        cancel_btn = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        if cancel_btn is not None:
            cancel_btn.setText(t("common.cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def updated_settings(self) -> GlobalSettings:
        return GlobalSettings(
            language=self.language_combo.currentData() or "auto",
            auto_install_detected=self.auto_install_check.isChecked(),
            default_desktop_runner=self.desktop_runner_combo.currentData() or "wine",
            default_game_runner=self.game_runner_combo.currentData() or "umu",
            default_wine_binary=self.wine_selector.selected_path(),
            default_proton_path=self.proton_selector.selected_path(),
            default_sandbox_enabled=(self.sandbox_profile_combo.currentData() or "standard") != "off",
            default_sandbox_profile=self.sandbox_profile_combo.currentData() or "standard",
            auto_pin_portable_apps=self.auto_pin_check.isChecked(),
            auto_install_deps=self.auto_deps_combo.currentData() or "ask",
            prefer_bundled_redists=self.prefer_bundled_check.isChecked(),
            default_use_discrete_gpu=self.discrete_gpu_check.isChecked(),
        )
