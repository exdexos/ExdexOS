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

        self.setWindowTitle(f"Settings — {entry.name}")
        self.resize(620, 500)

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
            self.profile_combo.addItem(prof.replace("_", " ").title(), prof)
        self.profile_combo.currentIndexChanged.connect(self._on_profile_changed)

        form.addRow("App Name:", self.name_edit)
        form.addRow("Executable Path:", self.exe_edit)
        form.addRow("Working Directory:", self.working_dir_edit)
        form.addRow("Extra Arguments:", self.extra_args_edit)
        form.addRow("Performance Profile:", self.profile_combo)
        self.tabs.addTab(tab, "General & Profile")

    def _build_wine_tab(self) -> None:
        tab = QWidget(self)
        layout = QVBoxLayout(tab)
        form = QFormLayout()

        self.runner_combo = QComboBox(tab)
        self.runner_combo.addItem("Wine (Lightweight)", "wine")
        self.runner_combo.addItem("Proton via umu-run (Gaming)", "umu")
        if not self._caps.umu_run:
            model = self.runner_combo.model()
            if hasattr(model, "item"):
                umu_item = model.item(1)
                if umu_item is not None:
                    umu_item.setEnabled(False)
            self.runner_combo.setToolTip("umu-run is not installed; Wine will be used.")
        self.runner_combo.currentIndexChanged.connect(self._sync_runner_dependent_controls)
        self.runner_combo.currentIndexChanged.connect(self._mark_custom_profile)

        self.wine_bin_edit = QLineEdit(tab)
        self.wine_bin_edit.setPlaceholderText(self._caps.wine or "System wine")

        self.proton_combo = QComboBox(tab)
        self.proton_combo.setEditable(True)
        self.proton_combo.addItem("Auto-detect / GE-Proton", "")
        for p in self._caps.proton_paths:
            self.proton_combo.addItem(p, p)

        self.winver_combo = QComboBox(tab)
        for ver in ("win11", "win10", "win81", "win7"):
            self.winver_combo.addItem(ver, ver)

        self.arch_combo = QComboBox(tab)
        self.arch_combo.addItem("win64", "win64")
        self.arch_combo.addItem("win32", "win32")
        if self._is_existing_prefix:
            self.arch_combo.setEnabled(False)
            self.arch_combo.setToolTip("Wine architecture cannot be changed after prefix creation.")

        self.vdesktop_edit = QLineEdit(tab)
        self.vdesktop_edit.setPlaceholderText("e.g. 1920x1080 (leave blank to disable)")

        self.dxvk_check = QCheckBox("Enable DXVK (DirectX 9/10/11)", tab)
        self.vkd3d_check = QCheckBox("Enable VKD3D-Proton (DirectX 12)", tab)
        self.esync_check = QCheckBox("Enable Esync", tab)
        self.fsync_check = QCheckBox("Enable Fsync", tab)
        self.ntsync_check = QCheckBox("Enable NTSync", tab)
        for chk in (self.dxvk_check, self.vkd3d_check, self.esync_check, self.fsync_check, self.ntsync_check):
            chk.toggled.connect(self._mark_custom_profile)
        if not self._caps.ntsync_available:
            self.ntsync_check.setEnabled(False)
            self.ntsync_check.setToolTip("/dev/ntsync is not available on this kernel.")

        form.addRow("Runner:", self.runner_combo)
        form.addRow("Custom Wine Binary:", self.wine_bin_edit)
        form.addRow("Proton Path:", self.proton_combo)
        form.addRow("Windows Version:", self.winver_combo)
        form.addRow("Architecture:", self.arch_combo)
        form.addRow("Virtual Desktop:", self.vdesktop_edit)
        layout.addLayout(form)
        layout.addWidget(self.dxvk_check)
        layout.addWidget(self.vkd3d_check)
        layout.addWidget(self.esync_check)
        layout.addWidget(self.fsync_check)
        layout.addWidget(self.ntsync_check)

        has_prefix = self._is_existing_prefix and bool(self._entry.prefix_path.strip())
        tools_row = QHBoxLayout()
        self.winecfg_btn = QPushButton("Open winecfg", tab)
        self.winecfg_btn.setEnabled(has_prefix)
        if not has_prefix:
            self.winecfg_btn.setToolTip("Create or install the prefix first before running winecfg.")
        self.winecfg_btn.clicked.connect(lambda: self._run_tool("winecfg"))
        self.winetricks_btn = QPushButton("Open winetricks", tab)
        self.winetricks_btn.setEnabled(has_prefix and bool(self._caps.winetricks))
        if not has_prefix:
            self.winetricks_btn.setToolTip("Create or install the prefix first before running winetricks.")
        elif not self._caps.winetricks:
            self.winetricks_btn.setToolTip("Install winetricks to enable this button.")
        self.winetricks_btn.clicked.connect(lambda: self._run_tool("winetricks"))
        tools_row.addWidget(self.winecfg_btn)
        tools_row.addWidget(self.winetricks_btn)
        tools_row.addStretch()
        layout.addLayout(tools_row)
        layout.addStretch()

        self.tabs.addTab(tab, "Wine / Proton")

    def _build_gaming_tab(self) -> None:
        tab = QWidget(self)
        form = QFormLayout(tab)

        self.gamemode_check = QCheckBox("Enable Feral GameMode (gamemoderun)", tab)
        if not self._caps.gamemode:
            self.gamemode_check.setEnabled(False)
            self.gamemode_check.setToolTip("Install gamemode to enable GameMode.")

        self.gamescope_check = QCheckBox("Enable Gamescope micro-compositor", tab)
        if not self._caps.gamescope:
            self.gamescope_check.setEnabled(False)
            self.gamescope_check.setToolTip("Install gamescope to enable Gamescope.")

        self.gamescope_args_edit = QLineEdit(tab)
        self.gamescope_args_edit.setPlaceholderText("-f -W 1920 -H 1080")
        self.gamescope_args_edit.setEnabled(bool(self._caps.gamescope))

        self.mangohud_check = QCheckBox("Enable MangoHud performance overlay", tab)
        if not self._caps.mangohud:
            self.mangohud_check.setEnabled(False)
            self.mangohud_check.setToolTip("Install mangohud to enable MangoHud.")
        for chk in (self.gamemode_check, self.gamescope_check, self.mangohud_check):
            chk.toggled.connect(self._mark_custom_profile)

        form.addRow(self.gamemode_check)
        form.addRow(self.gamescope_check)
        form.addRow("Gamescope Flags:", self.gamescope_args_edit)
        form.addRow(self.mangohud_check)
        self.tabs.addTab(tab, "Gaming & Performance")

    def _build_overrides_tab(self) -> None:
        tab = QWidget(self)
        layout = QVBoxLayout(tab)

        layout.addWidget(QLabel("DLL Overrides (e.g. d3d11 -> n,b):", tab))
        self.dll_table = QTableWidget(0, 2, tab)
        self.dll_table.setHorizontalHeaderLabels(["DLL Name", "Mode (n,b / b / n / d)"])
        self.dll_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.dll_table)

        dll_btns = QHBoxLayout()
        add_dll = QPushButton("Add DLL Override", tab)
        add_dll.clicked.connect(lambda: self.dll_table.insertRow(self.dll_table.rowCount()))
        rem_dll = QPushButton("Remove Selected", tab)
        rem_dll.clicked.connect(lambda: self._remove_selected_row(self.dll_table))
        dll_btns.addWidget(add_dll)
        dll_btns.addWidget(rem_dll)
        dll_btns.addStretch()
        layout.addLayout(dll_btns)

        layout.addWidget(QLabel("Custom Environment Variables:", tab))
        self.env_table = QTableWidget(0, 2, tab)
        self.env_table.setHorizontalHeaderLabels(["Variable", "Value"])
        self.env_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.env_table)

        env_btns = QHBoxLayout()
        add_env = QPushButton("Add Env Var", tab)
        add_env.clicked.connect(lambda: self.env_table.insertRow(self.env_table.rowCount()))
        rem_env = QPushButton("Remove Selected", tab)
        rem_env.clicked.connect(lambda: self._remove_selected_row(self.env_table))
        env_btns.addWidget(add_env)
        env_btns.addWidget(rem_env)
        env_btns.addStretch()
        layout.addLayout(env_btns)

        self.tabs.addTab(tab, "Overrides & Environment")

    def _build_sandbox_tab(self) -> None:
        tab = QWidget(self)
        layout = QVBoxLayout(tab)

        self.sandbox_check = QCheckBox("Enable filesystem isolation (Sandbox)", tab)
        layout.addWidget(self.sandbox_check)

        self.sandbox_info = QLabel(
            "Wine apps run inside bubblewrap (bwrap) with an isolated HOME and read-only host access. "
            "Proton/umu apps run inside pressure-vessel with an isolated HOME and prefix-local user folders.",
            tab,
        )
        self.sandbox_info.setWordWrap(True)
        layout.addWidget(self.sandbox_info)

        layout.addWidget(QLabel("Additional Host Folders Accessible to this App:", tab))
        self.extra_paths_list = QListWidget(tab)
        layout.addWidget(self.extra_paths_list)

        row = QHBoxLayout()
        add_path = QPushButton("Add Folder...", tab)
        add_path.clicked.connect(self._add_sandbox_folder)
        rem_path = QPushButton("Remove Selected", tab)
        rem_path.clicked.connect(self._remove_sandbox_folder)
        row.addWidget(add_path)
        row.addWidget(rem_path)
        row.addStretch()
        layout.addLayout(row)

        self.tabs.addTab(tab, "Isolation & Sandbox")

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

            self.wine_bin_edit.setText(entry.wine_binary or "")
            if entry.proton_path:
                p_idx = self.proton_combo.findData(entry.proton_path)
                if p_idx >= 0:
                    self.proton_combo.setCurrentIndex(p_idx)
                else:
                    self.proton_combo.setCurrentText(entry.proton_path)
            else:
                self.proton_combo.setCurrentIndex(0)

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
            self.dxvk_check.setEnabled(True)
            self.dxvk_check.setToolTip("Controlled via Proton (PROTON_USE_WINED3D).")
            self.vkd3d_check.setEnabled(True)
            self.vkd3d_check.setToolTip("Controlled via Proton (PROTON_NO_D3D12).")
        else:
            has_dxvk = bool(self._caps.dxvk_dir)
            has_vkd3d = bool(self._caps.vkd3d_dir)
            self.dxvk_check.setEnabled(has_dxvk)
            if not has_dxvk:
                self.dxvk_check.setToolTip("Install dxvk-bin or switch runner to Proton (umu-run).")
            self.vkd3d_check.setEnabled(has_vkd3d)
            if not has_vkd3d:
                self.vkd3d_check.setToolTip("Install vkd3d-proton-bin or switch runner to Proton (umu-run).")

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
        folder = QFileDialog.getExistingDirectory(self, "Select Host Folder to Share")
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
            QMessageBox.warning(self, "Launch Failed", f"Could not launch {tool}: {exc}")

    def _on_accept(self) -> None:
        new_runner = self.runner_combo.currentData()
        if self._is_existing_prefix and new_runner != self._initial_runner:
            box = QMessageBox(self)
            box.setWindowTitle("Runner Changed")
            box.setIcon(QMessageBox.Icon.Warning)
            box.setText(f"Switching runner from {self._initial_runner} to {new_runner}.")
            box.setInformativeText(
                "Wine and Proton use different prefix internals (users/<user> vs users/steamuser). "
                "Keep drive_c in-place or reset the prefix?"
            )
            inplace_btn = box.addButton("Switch In-Place", QMessageBox.ButtonRole.AcceptRole)
            reset_btn = box.addButton("Reset Prefix", QMessageBox.ButtonRole.DestructiveRole)
            box.addButton(QMessageBox.StandardButton.Cancel)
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
            wine_binary=self.wine_bin_edit.text().strip() or None,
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
            dll_overrides=self._read_table(self.dll_table),
            env_vars=self._read_table(self.env_table),
            sandbox_enabled=self.sandbox_check.isChecked(),
            sandbox_extra_paths=extra_paths,
        )
