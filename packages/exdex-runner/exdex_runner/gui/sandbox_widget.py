"""Flatseal-style PySide6 sandbox configuration widget with ready-made profiles."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from exdex_runner.i18n import t
from exdex_runner.sandbox import (
    SANDBOX_PROFILES,
    USER_DIR_KEYS,
    SandboxConfig,
    SandboxPathShare,
    apply_sandbox_profile,
)


class SandboxSettingsWidget(QWidget):
    """Scrollable Flatseal-style permission manager with Off/Low/Standard/Maximum/Custom profiles."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._populating = False
        self._runner = "wine"

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        # Profile selector bar
        top_row = QHBoxLayout()
        top_row.addWidget(QLabel(t("sandbox.profile_label"), self))
        self.profile_combo = QComboBox(self)
        for prof in SANDBOX_PROFILES:
            self.profile_combo.addItem(t(f"sandbox.profile_{prof}"), prof)
        self.profile_combo.currentIndexChanged.connect(self._on_profile_changed)
        top_row.addWidget(self.profile_combo, 1)
        outer.addLayout(top_row)

        # Scrollable sections container
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        self._content = QWidget(scroll)
        content_layout = QVBoxLayout(self._content)

        # Section 1: Network & System Isolation
        self.system_group = QGroupBox(t("sandbox.group_system"), self._content)
        sys_lay = QVBoxLayout(self.system_group)
        self.allow_network_check = QCheckBox(t("sandbox.allow_network"), self.system_group)
        self.allow_network_check.setToolTip(t("sandbox.tooltip_network"))
        self.disable_z_check = QCheckBox(t("sandbox.disable_z_drive"), self.system_group)
        self.disable_z_check.setToolTip(t("sandbox.tooltip_z_drive"))
        self.isolate_home_check = QCheckBox(t("sandbox.isolate_home"), self.system_group)
        self.isolate_ns_check = QCheckBox(t("sandbox.isolate_namespaces"), self.system_group)
        self.private_tmp_check = QCheckBox(t("sandbox.private_tmp"), self.system_group)
        self.isolate_ipc_check = QCheckBox(t("sandbox.isolate_ipc"), self.system_group)
        self.minimal_dev_check = QCheckBox(t("sandbox.minimal_dev"), self.system_group)
        for chk in (
            self.allow_network_check,
            self.disable_z_check,
            self.isolate_home_check,
            self.isolate_ns_check,
            self.private_tmp_check,
            self.isolate_ipc_check,
            self.minimal_dev_check,
        ):
            chk.toggled.connect(self._mark_custom)
            sys_lay.addWidget(chk)
        content_layout.addWidget(self.system_group)

        # Section 2: Hardware & Peripherals
        self.hw_group = QGroupBox(t("sandbox.group_hardware"), self._content)
        hw_lay = QVBoxLayout(self.hw_group)
        display_lbl = QLabel(t("sandbox.display_always"), self.hw_group)
        display_lbl.setWordWrap(True)
        hw_lay.addWidget(display_lbl)

        self.allow_gpu_check = QCheckBox(t("sandbox.allow_gpu"), self.hw_group)
        self.allow_audio_check = QCheckBox(t("sandbox.allow_audio"), self.hw_group)
        self.allow_input_check = QCheckBox(t("sandbox.allow_input"), self.hw_group)
        self.allow_input_check.setToolTip(t("sandbox.tooltip_input"))
        self.allow_webcam_check = QCheckBox(t("sandbox.allow_webcam_usb"), self.hw_group)
        for chk in (
            self.allow_gpu_check,
            self.allow_audio_check,
            self.allow_input_check,
            self.allow_webcam_check,
        ):
            chk.toggled.connect(self._mark_custom)
            hw_lay.addWidget(chk)
        content_layout.addWidget(self.hw_group)

        # Section 3: Proton Runtime Confinement
        self.proton_group = QGroupBox(t("sandbox.group_proton"), self._content)
        pv_lay = QVBoxLayout(self.proton_group)
        self.bypass_pv_check = QCheckBox(t("sandbox.bypass_pv"), self.proton_group)
        self.bypass_pv_check.setToolTip(t("sandbox.tooltip_bypass_pv"))
        self.bypass_pv_check.toggled.connect(self._mark_custom)
        pv_lay.addWidget(self.bypass_pv_check)

        self.runner_note_label = QLabel(t("sandbox.proton_note_wine"), self.proton_group)
        self.runner_note_label.setWordWrap(True)
        pv_lay.addWidget(self.runner_note_label)
        content_layout.addWidget(self.proton_group)

        # Section 4: Filesystem Shares
        self.files_group = QGroupBox(t("sandbox.group_files"), self._content)
        files_lay = QVBoxLayout(self.files_group)
        files_lay.addWidget(QLabel(t("sandbox.quick_dirs_label"), self.files_group))

        quick_row = QHBoxLayout()
        self.user_dir_checks: dict[str, QCheckBox] = {}
        for key in USER_DIR_KEYS:
            chk = QCheckBox(t(f"sandbox.user_dir_{key.lower()}"), self.files_group)
            chk.toggled.connect(self._mark_custom)
            self.user_dir_checks[key] = chk
            quick_row.addWidget(chk)
        quick_row.addStretch()
        files_lay.addLayout(quick_row)

        self.shares_table = QTableWidget(0, 2, self.files_group)
        self.shares_table.setHorizontalHeaderLabels(
            [t("sandbox.col_folder"), t("sandbox.col_access")]
        )
        self.shares_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.shares_table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.ResizeToContents
        )
        self.shares_table.setMinimumHeight(110)
        files_lay.addWidget(self.shares_table)

        btn_row = QHBoxLayout()
        self.add_folder_btn = QPushButton(t("settings.add_folder"), self.files_group)
        self.add_folder_btn.clicked.connect(self._on_add_folder)
        self.remove_folder_btn = QPushButton(t("common.remove_selected"), self.files_group)
        self.remove_folder_btn.clicked.connect(self._on_remove_folder)
        btn_row.addWidget(self.add_folder_btn)
        btn_row.addWidget(self.remove_folder_btn)
        btn_row.addStretch()
        files_lay.addLayout(btn_row)
        content_layout.addWidget(self.files_group)

        sec_note = QLabel(t("sandbox.security_note"), self._content)
        sec_note.setWordWrap(True)
        content_layout.addWidget(sec_note)
        content_layout.addStretch()

        scroll.setWidget(self._content)
        outer.addWidget(scroll, 1)

    def set_runner(self, runner: str) -> None:
        self._runner = runner
        is_umu = runner == "umu"
        is_enabled = (self.profile_combo.currentData() or "standard") != "off"
        self.bypass_pv_check.setEnabled(is_enabled and is_umu)
        self.runner_note_label.setText(
            t("sandbox.proton_note_umu") if is_umu else t("sandbox.proton_note_wine")
        )

    def _add_share_row(self, path: str, mode: str = "ro") -> None:
        row = self.shares_table.rowCount()
        self.shares_table.insertRow(row)
        self.shares_table.setItem(row, 0, QTableWidgetItem(path))
        combo = QComboBox(self.shares_table)
        combo.addItem(t("sandbox.mode_ro"), "ro")
        combo.addItem(t("sandbox.mode_rw"), "rw")
        idx = combo.findData("rw" if mode == "rw" else "ro")
        if idx >= 0:
            combo.setCurrentIndex(idx)
        combo.currentIndexChanged.connect(self._mark_custom)
        self.shares_table.setCellWidget(row, 1, combo)

    def _on_add_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, t("settings.select_folder_title"))
        if folder:
            self._add_share_row(folder, "ro")
            self._mark_custom()

    def _on_remove_folder(self) -> None:
        row = self.shares_table.currentRow()
        if row >= 0:
            self.shares_table.removeRow(row)
            self._mark_custom()

    def _sync_enabled_state(self, profile: str) -> None:
        enabled = profile != "off"
        for grp in (self.system_group, self.hw_group, self.proton_group, self.files_group):
            grp.setEnabled(enabled)
        self.bypass_pv_check.setEnabled(enabled and self._runner == "umu")

    def _on_profile_changed(self) -> None:
        if self._populating:
            return
        prof = self.profile_combo.currentData() or "standard"
        if prof == "custom":
            self._sync_enabled_state(prof)
            return
        current = self.config()
        applied = apply_sandbox_profile(prof, existing=current)
        self.set_config(applied)

    def _mark_custom(self) -> None:
        if self._populating:
            return
        idx = self.profile_combo.findData("custom")
        if idx >= 0 and self.profile_combo.currentData() != "custom":
            self.profile_combo.blockSignals(True)
            self.profile_combo.setCurrentIndex(idx)
            self.profile_combo.blockSignals(False)

    def set_config(self, cfg: SandboxConfig) -> None:
        self._populating = True
        try:
            idx = self.profile_combo.findData(cfg.profile)
            if idx >= 0:
                self.profile_combo.blockSignals(True)
                self.profile_combo.setCurrentIndex(idx)
                self.profile_combo.blockSignals(False)

            self.allow_network_check.setChecked(cfg.allow_network)
            self.disable_z_check.setChecked(cfg.disable_z_drive)
            self.isolate_home_check.setChecked(cfg.isolate_home)
            self.isolate_ns_check.setChecked(cfg.isolate_namespaces)
            self.private_tmp_check.setChecked(cfg.private_tmp)
            self.isolate_ipc_check.setChecked(cfg.isolate_ipc)
            self.minimal_dev_check.setChecked(cfg.minimal_dev)

            self.allow_gpu_check.setChecked(cfg.allow_gpu)
            self.allow_audio_check.setChecked(cfg.allow_audio)
            self.allow_input_check.setChecked(cfg.allow_input_devices)
            self.allow_webcam_check.setChecked(cfg.allow_webcam_usb)

            self.bypass_pv_check.setChecked(cfg.bypass_pressure_vessel)

            for key, chk in self.user_dir_checks.items():
                chk.setChecked(key in cfg.shared_user_dirs)

            self.shares_table.setRowCount(0)
            for share in cfg.shared_paths:
                self._add_share_row(share.path, share.mode)

            self._sync_enabled_state(cfg.profile)
        finally:
            self._populating = False

    def config(self) -> SandboxConfig:
        shares: list[SandboxPathShare] = []
        for row in range(self.shares_table.rowCount()):
            path_item = self.shares_table.item(row, 0)
            path_str = path_item.text().strip() if path_item else ""
            if not path_str:
                continue
            combo = self.shares_table.cellWidget(row, 1)
            mode = combo.currentData() if isinstance(combo, QComboBox) else "ro"
            shares.append(SandboxPathShare(path=path_str, mode=mode or "ro"))

        user_dirs = [key for key, chk in self.user_dir_checks.items() if chk.isChecked()]
        return SandboxConfig(
            profile=self.profile_combo.currentData() or "standard",
            isolate_home=self.isolate_home_check.isChecked(),
            disable_z_drive=self.disable_z_check.isChecked(),
            allow_network=self.allow_network_check.isChecked(),
            allow_gpu=self.allow_gpu_check.isChecked(),
            allow_audio=self.allow_audio_check.isChecked(),
            allow_input_devices=self.allow_input_check.isChecked(),
            allow_webcam_usb=self.allow_webcam_check.isChecked(),
            private_tmp=self.private_tmp_check.isChecked(),
            isolate_namespaces=self.isolate_ns_check.isChecked(),
            isolate_ipc=self.isolate_ipc_check.isChecked(),
            minimal_dev=self.minimal_dev_check.isChecked(),
            bypass_pressure_vessel=self.bypass_pv_check.isChecked(),
            shared_user_dirs=user_dirs,
            shared_paths=shares,
        )
