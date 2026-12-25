"""Per-app Wine/Proton, Gaming Performance, Overrides, and Sandbox settings dialog."""

from __future__ import annotations

import shlex
from dataclasses import replace

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from exdex_runner.gui.runtime_widgets import RuntimeSelector
from exdex_runner.i18n import t, translate_profile
from exdex_runner.models import AppEntry, SystemCapabilities
from exdex_runner.profiles import PROFILE_NAMES, apply_profile
from exdex_runner.runner import run_prefix_tool


class SettingsDialog(QDialog):
    """Tabbed per-app settings editor for Wine/Proton, Gaming, Overrides, and Sandbox."""

    def __init__(
        self,
        entry: AppEntry,
        capabilities: SystemCapabilities,
        is_existing_prefix: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._original = entry
        self._entry = replace(
            entry,
            dll_overrides=dict(entry.dll_overrides),
            env_vars=dict(entry.env_vars),
            extra_args=list(entry.extra_args),
            gamescope_args=list(entry.gamescope_args),
            sandbox_extra_paths=list(entry.sandbox_extra_paths),
            desktop_files=list(entry.desktop_files),
        )
        self._caps = capabilities
        self._is_existing_prefix = is_existing_prefix
        self.reset_prefix_requested: bool = False
        self._initial_runner = entry.runner

        self.setWindowTitle(t("settings.title", name=entry.name))
        self.resize(640, 520)

        root = QVBoxLayout(self)
        self.tabs = QTabWidget(self)
        root.addWidget(self.tabs)

        self._build_general_tab()
        self._build_wine_tab()
        self._build_gaming_tab()
        self._build_overrides_tab()
        self._build_sandbox_tab()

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
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

        self._populate_from_entry(self._entry)

    def _build_general_tab(self) -> None:
        tab = QWidget(self)
        form = QFormLayout(tab)

        self.name_edit = QLineEdit(tab)
        self.exe_edit = QLineEdit(tab)
        self.working_dir_edit = QLineEdit(tab)
        self.extra_args_edit = QLineEdit(tab)

        self.profile_combo = QComboBox(tab)
        for prof in PROFILE_NAMES:
            self.profile_combo.addItem(translate_profile(prof), prof)
        self.profile_combo.currentIndexChanged.connect(self._on_profile_changed)

        form.addRow(t("settings.app_name"), self.name_edit)
        form.addRow(t("settings.exe_path"), self.exe_edit)
        form.addRow(t("settings.working_dir"), self.working_dir_edit)
        form.addRow(t("settings.extra_args"), self.extra_args_edit)
        form.addRow(t("settings.profile"), self.profile_combo)
        self.tabs.addTab(tab, t("settings.tab_general"))

    def _build_wine_tab(self) -> None:
        tab = QWidget(self)
        layout = QVBoxLayout(tab)
        form = QFormLayout()

        self.runner_combo = QComboBox(tab)
        self.runner_combo.addItem(t("settings.runner_wine"), "wine")
        self.runner_combo.addItem(t("settings.runner_umu"), "umu")
        if not self._caps.umu_run:
            model = self.runner_combo.model()
            if hasattr(model, "item"):
                umu_item = model.item(1)
                if umu_item is not None:
                    umu_item.setEnabled(False)
            self.runner_combo.setToolTip(t("settings.tooltip_no_umu"))
        self.runner_combo.currentIndexChanged.connect(self._sync_runner_dependent_controls)
        self.runner_combo.currentIndexChanged.connect(self._mark_custom_profile)

        self.wine_selector = RuntimeSelector(
            kind="wine",
            runtimes=self._caps.resolved_wine_runtimes(),
            parent=tab,
        )
        self.wine_combo = self.wine_selector.combo
        self.wine_selector.selection_changed.connect(self._mark_custom_profile)

        self.proton_selector = RuntimeSelector(
            kind="proton",
            runtimes=self._caps.resolved_proton_runtimes(),
            parent=tab,
        )
        self.proton_combo = self.proton_selector.combo
        self.proton_selector.selection_changed.connect(self._mark_custom_profile)

        self.winver_combo = QComboBox(tab)
        for ver in ("win11", "win10", "win81", "win7"):
            self.winver_combo.addItem(ver, ver)

        self.arch_combo = QComboBox(tab)
        self.arch_combo.addItem("win64", "win64")
        self.arch_combo.addItem("win32", "win32")
        if self._is_existing_prefix:
            self.arch_combo.setEnabled(False)
            self.arch_combo.setToolTip(t("settings.tooltip_arch_locked"))

        self.vdesktop_edit = QLineEdit(tab)
        self.vdesktop_edit.setPlaceholderText(t("settings.virtual_desktop_placeholder"))

        self.dxvk_check = QCheckBox(t("settings.dxvk"), tab)
        self.vkd3d_check = QCheckBox(t("settings.vkd3d"), tab)
        self.esync_check = QCheckBox(t("settings.esync"), tab)
        self.fsync_check = QCheckBox(t("settings.fsync"), tab)
        self.ntsync_check = QCheckBox(t("settings.ntsync"), tab)
        for chk in (self.dxvk_check, self.vkd3d_check, self.esync_check, self.fsync_check, self.ntsync_check):
            chk.toggled.connect(self._mark_custom_profile)
        if not self._caps.ntsync_available:
            self.ntsync_check.setEnabled(False)
            self.ntsync_check.setToolTip(t("settings.tooltip_no_ntsync"))

        form.addRow(t("settings.runner"), self.runner_combo)
        form.addRow(t("settings.wine_version"), self.wine_selector)
        form.addRow(t("settings.proton_version"), self.proton_selector)
        form.addRow(t("settings.win_version"), self.winver_combo)
        form.addRow(t("settings.arch"), self.arch_combo)
        form.addRow(t("settings.virtual_desktop"), self.vdesktop_edit)
        layout.addLayout(form)
        layout.addWidget(self.dxvk_check)
        layout.addWidget(self.vkd3d_check)
        layout.addWidget(self.esync_check)
        layout.addWidget(self.fsync_check)
        layout.addWidget(self.ntsync_check)

        has_prefix = self._is_existing_prefix and bool(self._entry.prefix_path.strip())
        tools_row = QHBoxLayout()
        self.winecfg_btn = QPushButton(t("settings.open_winecfg"), tab)
        self.winecfg_btn.setEnabled(has_prefix)
        if not has_prefix:
            self.winecfg_btn.setToolTip(t("settings.tooltip_need_prefix_winecfg"))
        self.winecfg_btn.clicked.connect(lambda: self._run_tool("winecfg"))
        self.winetricks_btn = QPushButton(t("settings.open_winetricks"), tab)
        self.winetricks_btn.setEnabled(has_prefix and bool(self._caps.winetricks))
        if not has_prefix:
            self.winetricks_btn.setToolTip(t("settings.tooltip_need_prefix_winetricks"))
        elif not self._caps.winetricks:
            self.winetricks_btn.setToolTip(t("settings.tooltip_install_winetricks"))
        self.winetricks_btn.clicked.connect(lambda: self._run_tool("winetricks"))
        tools_row.addWidget(self.winecfg_btn)
        tools_row.addWidget(self.winetricks_btn)
        tools_row.addStretch()
        layout.addLayout(tools_row)
        layout.addStretch()

        self.tabs.addTab(tab, t("settings.tab_wine"))

    def _build_gaming_tab(self) -> None:
        tab = QWidget(self)
        form = QFormLayout(tab)

        self.gamemode_check = QCheckBox(t("settings.gamemode"), tab)
        if not self._caps.gamemode:
            self.gamemode_check.setEnabled(False)
            self.gamemode_check.setToolTip(t("settings.tooltip_install_gamemode"))

        self.gamescope_check = QCheckBox(t("settings.gamescope"), tab)
        if not self._caps.gamescope:
            self.gamescope_check.setEnabled(False)
            self.gamescope_check.setToolTip(t("settings.tooltip_install_gamescope"))

        self.gamescope_args_edit = QLineEdit(tab)
        self.gamescope_args_edit.setPlaceholderText("-f -W 1920 -H 1080")
        self.gamescope_args_edit.setEnabled(bool(self._caps.gamescope))

        self.mangohud_check = QCheckBox(t("settings.mangohud"), tab)
        if not self._caps.mangohud:
            self.mangohud_check.setEnabled(False)
            self.mangohud_check.setToolTip(t("settings.tooltip_install_mangohud"))

        self.discrete_gpu_check = QCheckBox(t("settings.discrete_gpu"), tab)
        if self._caps.has_discrete_gpu:
            vendor_name = (self._caps.discrete_gpu_vendor or "GPU").upper()
            self.discrete_gpu_check.setToolTip(t("settings.tooltip_discrete_gpu", vendor=vendor_name))
        else:
            self.discrete_gpu_check.setEnabled(False)
            self.discrete_gpu_check.setToolTip(t("settings.tooltip_no_discrete_gpu"))

        self.hdr_check = QCheckBox(t("settings.hdr"), tab)
        if self._caps.wayland_session or bool(self._caps.gamescope):
            self.hdr_check.setToolTip(t("settings.tooltip_hdr"))
        else:
            self.hdr_check.setEnabled(False)
            self.hdr_check.setToolTip(t("settings.tooltip_no_hdr"))

        for chk in (
            self.gamemode_check,
            self.gamescope_check,
            self.mangohud_check,
            self.discrete_gpu_check,
            self.hdr_check,
        ):
            chk.toggled.connect(self._mark_custom_profile)

        form.addRow(self.gamemode_check)
        form.addRow(self.gamescope_check)
        form.addRow(t("settings.gamescope_flags"), self.gamescope_args_edit)
        form.addRow(self.mangohud_check)
        form.addRow(self.discrete_gpu_check)
        form.addRow(self.hdr_check)
        self.tabs.addTab(tab, t("settings.tab_gaming"))

    def _build_overrides_tab(self) -> None:
        tab = QWidget(self)
        layout = QVBoxLayout(tab)

        layout.addWidget(QLabel(t("settings.dll_header"), tab))
        self.dll_table = QTableWidget(0, 2, tab)
        self.dll_table.setHorizontalHeaderLabels(
            [t("settings.dll_col_name"), t("settings.dll_col_mode")]
        )
        self.dll_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.dll_table)

        dll_btns = QHBoxLayout()
        add_dll = QPushButton(t("settings.add_dll"), tab)
        add_dll.clicked.connect(lambda: self.dll_table.insertRow(self.dll_table.rowCount()))
        rem_dll = QPushButton(t("common.remove_selected"), tab)
        rem_dll.clicked.connect(lambda: self._remove_selected_row(self.dll_table))
        dll_btns.addWidget(add_dll)
        dll_btns.addWidget(rem_dll)
        dll_btns.addStretch()
        layout.addLayout(dll_btns)

        layout.addWidget(QLabel(t("settings.env_header"), tab))
        self.env_table = QTableWidget(0, 2, tab)
        self.env_table.setHorizontalHeaderLabels(
            [t("settings.env_col_var"), t("settings.env_col_val")]
        )
        self.env_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.env_table)

        env_btns = QHBoxLayout()
        add_env = QPushButton(t("settings.add_env"), tab)
        add_env.clicked.connect(lambda: self.env_table.insertRow(self.env_table.rowCount()))
        rem_env = QPushButton(t("common.remove_selected"), tab)
        rem_env.clicked.connect(lambda: self._remove_selected_row(self.env_table))
        env_btns.addWidget(add_env)
        env_btns.addWidget(rem_env)
        env_btns.addStretch()
        layout.addLayout(env_btns)

        self.tabs.addTab(tab, t("settings.tab_overrides"))

    def _build_sandbox_tab(self) -> None:
        tab = QWidget(self)
        layout = QVBoxLayout(tab)

        self.sandbox_check = QCheckBox(t("prompt.sandbox"), tab)
        layout.addWidget(self.sandbox_check)

        self.sandbox_info = QLabel(t("settings.sandbox_info"), tab)
        self.sandbox_info.setWordWrap(True)
        layout.addWidget(self.sandbox_info)

        layout.addWidget(QLabel(t("settings.sandbox_extra_label"), tab))
        self.extra_paths_list = QListWidget(tab)
        layout.addWidget(self.extra_paths_list)

        row = QHBoxLayout()
        add_path = QPushButton(t("settings.add_folder"), tab)
        add_path.clicked.connect(self._add_sandbox_folder)
        rem_path = QPushButton(t("common.remove_selected"), tab)
        rem_path.clicked.connect(self._remove_sandbox_folder)
        row.addWidget(add_path)
        row.addWidget(rem_path)
        row.addStretch()
        layout.addLayout(row)

        self.tabs.addTab(tab, t("settings.tab_sandbox"))

    def _populate_from_entry(self, entry: AppEntry) -> None:
        self._populating = True
        try:
            self.name_edit.setText(entry.name)
            self.exe_edit.setText(entry.source_path)
            self.working_dir_edit.setText(entry.working_dir or "")
            self.extra_args_edit.setText(shlex.join(entry.extra_args) if entry.extra_args else "")

            idx = self.profile_combo.findData(entry.profile)
            if idx >= 0:
                self.profile_combo.blockSignals(True)
                self.profile_combo.setCurrentIndex(idx)
                self.profile_combo.blockSignals(False)

            r_idx = self.runner_combo.findData(entry.runner)
            if r_idx >= 0:
                self.runner_combo.setCurrentIndex(r_idx)

            self.wine_selector.set_selected_path(entry.wine_binary)
            self.proton_selector.set_selected_path(entry.proton_path)

            v_idx = self.winver_combo.findData(entry.windows_version)
            if v_idx >= 0:
                self.winver_combo.setCurrentIndex(v_idx)

            a_idx = self.arch_combo.findData(entry.wine_arch)
            if a_idx >= 0:
                self.arch_combo.setCurrentIndex(a_idx)

            self.vdesktop_edit.setText(entry.virtual_desktop or "")
            self.dxvk_check.setChecked(entry.dxvk)
            self.vkd3d_check.setChecked(entry.vkd3d)
            self.esync_check.setChecked(entry.esync)
            self.fsync_check.setChecked(entry.fsync)
            self.ntsync_check.setChecked(entry.ntsync and self._caps.ntsync_available)

            self.gamemode_check.setChecked(entry.gamemode and bool(self._caps.gamemode))
            self.gamescope_check.setChecked(entry.gamescope and bool(self._caps.gamescope))
            self.gamescope_args_edit.setText(shlex.join(entry.gamescope_args))
            self.mangohud_check.setChecked(entry.mangohud and bool(self._caps.mangohud))
            self.discrete_gpu_check.setChecked(entry.use_discrete_gpu and self._caps.has_discrete_gpu)
            self.hdr_check.setChecked(
                entry.hdr and (self._caps.wayland_session or bool(self._caps.gamescope))
            )

            self.dll_table.setRowCount(0)
            for dll, mode in entry.dll_overrides.items():
                row = self.dll_table.rowCount()
                self.dll_table.insertRow(row)
                self.dll_table.setItem(row, 0, QTableWidgetItem(dll))
                self.dll_table.setItem(row, 1, QTableWidgetItem(mode))

            self.env_table.setRowCount(0)
            for key, val in entry.env_vars.items():
                row = self.env_table.rowCount()
                self.env_table.insertRow(row)
                self.env_table.setItem(row, 0, QTableWidgetItem(key))
                self.env_table.setItem(row, 1, QTableWidgetItem(val))

            self.sandbox_check.setChecked(entry.sandbox_enabled)
            self.extra_paths_list.clear()
            for p in entry.sandbox_extra_paths:
                self.extra_paths_list.addItem(p)

            self._sync_runner_dependent_controls()
        finally:
            self._populating = False

    def _mark_custom_profile(self) -> None:
        if getattr(self, "_populating", False):
            return
        idx = self.profile_combo.findData("custom")
        if idx >= 0 and self.profile_combo.currentData() != "custom":
            self.profile_combo.blockSignals(True)
            self.profile_combo.setCurrentIndex(idx)
            self.profile_combo.blockSignals(False)

    def _sync_runner_dependent_controls(self) -> None:
        runner = self.runner_combo.currentData()
        if runner == "umu":
            self.wine_selector.setEnabled(False)
            self.wine_selector.setToolTip(t("settings.tooltip_switch_wine"))
            self.proton_selector.setEnabled(True)
            self.proton_selector.setToolTip("")
            self.dxvk_check.setEnabled(True)
            self.dxvk_check.setToolTip(t("settings.tooltip_dxvk_proton"))
            self.vkd3d_check.setEnabled(True)
            self.vkd3d_check.setToolTip(t("settings.tooltip_vkd3d_proton"))
        else:
            self.wine_selector.setEnabled(True)
            self.wine_selector.setToolTip("")
            self.proton_selector.setEnabled(False)
            self.proton_selector.setToolTip(t("settings.tooltip_switch_proton"))
            has_dxvk = bool(self._caps.dxvk_dir)
            has_vkd3d = bool(self._caps.vkd3d_dir)
            self.dxvk_check.setEnabled(has_dxvk)
            if not has_dxvk:
                self.dxvk_check.setToolTip(t("settings.tooltip_install_dxvk"))
            self.vkd3d_check.setEnabled(has_vkd3d)
            if not has_vkd3d:
                self.vkd3d_check.setToolTip(t("settings.tooltip_install_vkd3d"))

    def _on_profile_changed(self) -> None:
        profile = self.profile_combo.currentData()
        if profile and profile != "custom":
            updated = apply_profile(self.updated_entry(), profile, self._caps)
            self._populate_from_entry(updated)

    def _remove_selected_row(self, table: QTableWidget) -> None:
        row = table.currentRow()
        if row >= 0:
            table.removeRow(row)

    def _add_sandbox_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, t("settings.select_folder_title"))
        if folder:
            self.extra_paths_list.addItem(folder)

    def _remove_sandbox_folder(self) -> None:
        row = self.extra_paths_list.currentRow()
        if row >= 0:
            self.extra_paths_list.takeItem(row)

    def _run_tool(self, tool: str) -> None:
        try:
            run_prefix_tool(self.updated_entry(), tool, self._caps)
        except OSError as exc:
            QMessageBox.warning(
                self,
                t("settings.launch_failed_title"),
                t("settings.launch_failed_text", tool=tool, error=exc),
            )

    def _on_accept(self) -> None:
        new_runner = self.runner_combo.currentData()
        if self._is_existing_prefix and new_runner != self._initial_runner:
            box = QMessageBox(self)
            box.setWindowTitle(t("settings.runner_changed_title"))
            box.setIcon(QMessageBox.Icon.Warning)
            box.setText(
                t("settings.runner_changed_text", old=self._initial_runner, new=new_runner)
            )
            box.setInformativeText(t("settings.runner_changed_info"))
            inplace_btn = box.addButton(
                t("settings.switch_inplace"), QMessageBox.ButtonRole.AcceptRole
            )
            reset_btn = box.addButton(
                t("settings.reset_prefix"), QMessageBox.ButtonRole.DestructiveRole
            )
            cancel_btn = box.addButton(t("common.cancel"), QMessageBox.ButtonRole.RejectRole)
            box.setEscapeButton(cancel_btn)
            box.exec()
            clicked = box.clickedButton()
            if clicked is reset_btn:
                self.reset_prefix_requested = True
            elif clicked is not inplace_btn:
                return
        self.accept()

    def _read_table(self, table: QTableWidget) -> dict[str, str]:
        result: dict[str, str] = {}
        for row in range(table.rowCount()):
            k_item = table.item(row, 0)
            v_item = table.item(row, 1)
            key = k_item.text().strip() if k_item else ""
            val = v_item.text().strip() if v_item else ""
            if key:
                result[key] = val
        return result

    def updated_entry(self) -> AppEntry:
        """Return an :class:`AppEntry` reflecting the current dialog fields."""
        try:
            extra_args = shlex.split(self.extra_args_edit.text().strip())
        except ValueError:
            extra_args = self.extra_args_edit.text().split()

        try:
            gs_args = shlex.split(self.gamescope_args_edit.text().strip())
        except ValueError:
            gs_args = self.gamescope_args_edit.text().split()

        wine_binary = self.wine_selector.selected_path()
        proton_path = self.proton_selector.selected_path()

        extra_paths = [
            self.extra_paths_list.item(i).text()
            for i in range(self.extra_paths_list.count())
        ]

        runner = self.runner_combo.currentData() or "wine"
        wine_arch = "win64" if runner == "umu" else (self.arch_combo.currentData() or "win64")

        return replace(
            self._entry,
            name=self.name_edit.text().strip() or self._entry.name,
            source_path=self.exe_edit.text().strip() or self._entry.source_path,
            working_dir=self.working_dir_edit.text().strip() or None,
            extra_args=extra_args,
            profile=self.profile_combo.currentData() or "custom",
            runner=runner,
            wine_binary=wine_binary,
            proton_path=proton_path,
            windows_version=self.winver_combo.currentData() or "win10",
            wine_arch=wine_arch,
            virtual_desktop=self.vdesktop_edit.text().strip() or None,
            dxvk=self.dxvk_check.isChecked(),
            vkd3d=self.vkd3d_check.isChecked(),
            esync=self.esync_check.isChecked(),
            fsync=self.fsync_check.isChecked(),
            ntsync=self.ntsync_check.isChecked(),
            gamemode=self.gamemode_check.isChecked(),
            gamescope=self.gamescope_check.isChecked(),
            gamescope_args=gs_args or ["-f", "-W", "1920", "-H", "1080"],
            mangohud=self.mangohud_check.isChecked(),
            use_discrete_gpu=self.discrete_gpu_check.isChecked(),
            hdr=self.hdr_check.isChecked(),
            dll_overrides=self._read_table(self.dll_table),
            env_vars=self._read_table(self.env_table),
            sandbox_enabled=self.sandbox_check.isChecked(),
            sandbox_extra_paths=extra_paths,
        )
