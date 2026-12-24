"""ExdexOS Windows App Manager main window."""

from __future__ import annotations

import html
import shutil
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QThread, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressDialog,
    QPushButton,
    QSplitter,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from exdex_runner.gui import confirm_proton_download
from exdex_runner.gui.preferences_dialog import PreferencesDialog
from exdex_runner.gui.prompt_dialog import PromptDialog
from exdex_runner.gui.settings_dialog import SettingsDialog
from exdex_runner.inspector import inspect_binary
from exdex_runner.menu_sync import (
    cleanup_app_artifacts,
    snapshot_prefix_lnks,
    sync_prefix_shortcuts,
)
from exdex_runner.models import AppEntry, SystemCapabilities
from exdex_runner.paths import ExdexPaths
from exdex_runner.profiles import PROFILE_NAMES, apply_profile
from exdex_runner.registry import AppRegistry
from exdex_runner.runner import build_launch_spec, launch_app


class _TaskWorker(QThread):
    """Run blocking Wine/Proton install tasks off the Qt main thread."""

    finished_ok = Signal()
    failed = Signal(str)

    def __init__(self, fn: Callable[[], None], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._fn = fn

    def run(self) -> None:
        try:
            self._fn()
        except Exception as exc:
            self.failed.emit(str(exc))
        else:
            self.finished_ok.emit()


class ManagerWindow(QMainWindow):
    """Main ExdexOS GUI window for managing Windows apps, games, and Wine profiles."""

    def __init__(
        self,
        paths: ExdexPaths,
        registry: AppRegistry,
        capabilities: SystemCapabilities,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.paths = paths
        self.registry = registry
        self.capabilities = capabilities
        self._apps: list[AppEntry] = []
        self._active_worker: _TaskWorker | None = None

        self.setWindowTitle("ExdexOS App Manager")
        self.resize(860, 560)

        self._build_toolbar()
        self._build_central_ui()
        self._update_capabilities_status()
        self.reload_apps()

    def _build_toolbar(self) -> None:
        toolbar = QToolBar("Main", self)
        toolbar.setMovable(False)
        self.addToolBar(toolbar)

        add_act = toolbar.addAction("Install / Add .exe...")
        add_act.triggered.connect(self._on_add_exe)

        prefs_act = toolbar.addAction("Global Preferences")
        prefs_act.triggered.connect(self._on_preferences)

    def _build_central_ui(self) -> None:
        splitter = QSplitter(Qt.Orientation.Horizontal, self)

        # Left pane: search + app list
        left = QWidget(splitter)
        left_layout = QVBoxLayout(left)
        self.search_edit = QLineEdit(left)
        self.search_edit.setPlaceholderText("Search installed Windows apps & games...")
        self.search_edit.textChanged.connect(self._apply_filter)
        left_layout.addWidget(self.search_edit)

        self.app_list = QListWidget(left)
        self.app_list.currentItemChanged.connect(self._on_selection_changed)
        left_layout.addWidget(self.app_list)

        # Right pane: details + actions
        right = QWidget(splitter)
        right_layout = QVBoxLayout(right)

        self.title_label = QLabel("Select an application", right)
        self.title_label.setTextFormat(Qt.TextFormat.RichText)
        self.meta_label = QLabel("", right)
        self.meta_label.setTextFormat(Qt.TextFormat.PlainText)
        self.meta_label.setWordWrap(True)
        right_layout.addWidget(self.title_label)
        right_layout.addWidget(self.meta_label)

        prof_row = QHBoxLayout()
        prof_row.addWidget(QLabel("Performance Profile:", right))
        self.quick_profile_combo = QComboBox(right)
        for p in PROFILE_NAMES:
            self.quick_profile_combo.addItem(p.replace("_", " ").title(), p)
        self.quick_profile_combo.currentIndexChanged.connect(self._on_quick_profile_changed)
        prof_row.addWidget(self.quick_profile_combo)
        prof_row.addStretch()
        right_layout.addLayout(prof_row)

        btn_row_1 = QHBoxLayout()
        self.launch_btn = QPushButton("Launch", right)
        self.launch_btn.clicked.connect(self._on_launch)
        self.settings_btn = QPushButton("Wine & Performance Settings", right)
        self.settings_btn.clicked.connect(self._on_edit_settings)
        self.run_in_prefix_btn = QPushButton("Run .exe / Installer in this Prefix...", right)
        self.run_in_prefix_btn.clicked.connect(self._on_run_in_prefix)
        btn_row_1.addWidget(self.launch_btn)
        btn_row_1.addWidget(self.settings_btn)
        btn_row_1.addWidget(self.run_in_prefix_btn)
        right_layout.addLayout(btn_row_1)

        btn_row_2 = QHBoxLayout()
        self.open_prefix_btn = QPushButton("Open Prefix Folder", right)
        self.open_prefix_btn.clicked.connect(self._on_open_prefix)
        self.view_log_btn = QPushButton("View Last Log", right)
        self.view_log_btn.clicked.connect(self._on_view_log)
        self.rescan_btn = QPushButton("Rescan Shortcuts", right)
        self.rescan_btn.clicked.connect(self._on_rescan_shortcuts)
        self.uninstall_btn = QPushButton("Uninstall", right)
        self.uninstall_btn.clicked.connect(self._on_uninstall)
        btn_row_2.addWidget(self.open_prefix_btn)
        btn_row_2.addWidget(self.view_log_btn)
        btn_row_2.addWidget(self.rescan_btn)
        btn_row_2.addWidget(self.uninstall_btn)
        right_layout.addLayout(btn_row_2)

        right_layout.addStretch()

        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)
        self.setCentralWidget(splitter)

    def _update_capabilities_status(self) -> None:
        flags = [
            f"Wine: {'OK' if self.capabilities.wine else 'Missing'}",
            f"Proton/umu: {'OK' if self.capabilities.umu_run else 'Missing'}",
            f"Sandbox (bwrap): {'OK' if self.capabilities.bwrap else 'Missing'}",
            f"GameMode: {'OK' if self.capabilities.gamemode else 'No'}",
            f"Gamescope: {'OK' if self.capabilities.gamescope else 'No'}",
            f"MangoHud: {'OK' if self.capabilities.mangohud else 'No'}",
        ]
        self.statusBar().showMessage("  |  ".join(flags))

    def _current_selected_id(self) -> str | None:
        item = self.app_list.currentItem()
        if item is None:
            return None
        return item.data(Qt.ItemDataRole.UserRole)

    def reload_apps(self) -> None:
        prev_id = self._current_selected_id()
        self._apps = self.registry.list_apps()
        self._apply_filter(preserve_id=prev_id)

    def _apply_filter(self, _text: str = "", preserve_id: str | None = None) -> None:
        target_id = preserve_id if preserve_id is not None else self._current_selected_id()
        query = self.search_edit.text().strip().lower()
        self.app_list.blockSignals(True)
        self.app_list.clear()
        restored_row = -1
        for app in self._apps:
            if query and query not in app.name.lower() and query not in app.id.lower():
                continue
            runner_tag = "Proton" if app.runner == "umu" else "Wine"
            item = QListWidgetItem(f"{app.name}  [{runner_tag} · {app.profile}]")
            item.setData(Qt.ItemDataRole.UserRole, app.id)
            if app.icon_path and Path(app.icon_path).exists():
                item.setIcon(QIcon(app.icon_path))
            self.app_list.addItem(item)
            if target_id and app.id == target_id:
                restored_row = self.app_list.count() - 1
        self.app_list.blockSignals(False)

        if self.app_list.count() > 0:
            self.app_list.setCurrentRow(restored_row if restored_row >= 0 else 0)
            self._update_detail_pane(self._selected_app())
        else:
            self._update_detail_pane(None)

    def _selected_app(self) -> AppEntry | None:
        app_id = self._current_selected_id()
        if app_id is None:
            return None
        return self.registry.get_app(app_id)

    def _on_selection_changed(self) -> None:
        self._update_detail_pane(self._selected_app())

    def _update_detail_pane(self, app: AppEntry | None) -> None:
        has_app = app is not None
        for widget in (
            self.quick_profile_combo,
            self.launch_btn,
            self.settings_btn,
            self.run_in_prefix_btn,
            self.open_prefix_btn,
            self.view_log_btn,
            self.rescan_btn,
            self.uninstall_btn,
        ):
            widget.setEnabled(has_app)

        if app is None:
            self.title_label.setText("<b>No application selected</b>")
            self.meta_label.setText(
                "Click 'Install / Add .exe...' or double-click any .exe/.msi file."
            )
            return

        self.title_label.setText(f"<h3>{html.escape(app.name)}</h3>")
        self.meta_label.setText(
            f"Runner: {app.runner}  |  Arch: {app.wine_arch}  |  "
            f"Sandbox: {'On' if app.sandbox_enabled else 'Off'}\n"
            f"Executable: {app.source_path}\n"
            f"Prefix: {app.prefix_path}\n"
            f"Menu Shortcuts: {len(app.desktop_files)}"
        )
        idx = self.quick_profile_combo.findData(app.profile)
        if idx >= 0:
            self.quick_profile_combo.blockSignals(True)
            self.quick_profile_combo.setCurrentIndex(idx)
            self.quick_profile_combo.blockSignals(False)

    def _run_background_task(self, label: str, fn: Callable[[], None]) -> None:
        progress = QProgressDialog(label, None, 0, 0, self)
        progress.setWindowTitle("ExdexOS")
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(0)
        progress.show()

        worker = _TaskWorker(fn, self)
        self._active_worker = worker

        def _done() -> None:
            progress.close()
            self._active_worker = None
            self.reload_apps()

        def _err(msg: str) -> None:
            progress.close()
            self._active_worker = None
            QMessageBox.critical(self, "Operation Failed", msg)
            self.reload_apps()

        worker.finished_ok.connect(_done)
        worker.failed.connect(_err)
        worker.start()

    def _on_quick_profile_changed(self) -> None:
        app = self._selected_app()
        if app is None:
            return
        prof = self.quick_profile_combo.currentData()
        if not prof or prof == app.profile:
            return
        settings = self.registry.load_settings()
        updated = apply_profile(app, prof, self.capabilities, settings=settings)
        if updated.runner != app.runner:
            reply = QMessageBox.warning(
                self,
                "Runner Change",
                f"Applying the '{prof}' profile switches runner from {app.runner} to {updated.runner}.\n"
                "Wine and Proton use different prefix internals. Continue?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                self._update_detail_pane(app)
                return
        self.registry.upsert_app(updated)
        self.reload_apps()

    def _on_launch(self) -> None:
        app = self._selected_app()
        if app is None:
            return
        target = Path(app.source_path)
        if not target.exists():
            QMessageBox.warning(self, "Missing Executable", f"File not found:\n{target}")
            return
        spec = build_launch_spec(app, target, self.capabilities)
        if spec.needs_proton_download:
            choice = confirm_proton_download(self)
            if choice == "cancel":
                return
            if choice == "fallback_wine":
                app = replace(app, runner="wine")
        try:
            launch_app(app, target, self.paths, self.capabilities, wait=False)
        except OSError as exc:
            QMessageBox.critical(self, "Launch Failed", str(exc))

    def _on_edit_settings(self) -> None:
        app = self._selected_app()
        if app is None:
            return
        dlg = SettingsDialog(app, self.capabilities, is_existing_prefix=True, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            updated = dlg.updated_entry()
            if dlg.reset_prefix_requested:
                pfx = Path(updated.prefix_path)
                if pfx.exists():
                    shutil.rmtree(pfx, ignore_errors=True)
            self.registry.upsert_app(updated)
            self.reload_apps()

    def _on_run_in_prefix(self) -> None:
        app = self._selected_app()
        if app is None:
            return
        selected, _ = QFileDialog.getOpenFileName(
            self,
            f"Run .exe or .msi inside {app.name}'s Prefix",
            str(Path.home()),
            "Windows Executables (*.exe *.msi);;All Files (*)",
        )
        if not selected:
            return
        target = Path(selected)
        inspection = inspect_binary(target)
        if not inspection.is_valid_windows_binary:
            QMessageBox.warning(self, "Invalid File", "Selected file is not a valid Windows .exe or .msi.")
            return
        is_msi = inspection.file_type == "msi" or target.suffix.lower() == ".msi"
        spec = build_launch_spec(app, target, self.capabilities, is_msi=is_msi)
        run_entry = app
        if spec.needs_proton_download:
            choice = confirm_proton_download(self)
            if choice == "cancel":
                return
            if choice == "fallback_wine":
                run_entry = replace(app, runner="wine")

        def _work() -> None:
            before = snapshot_prefix_lnks(Path(app.prefix_path))
            launch_app(run_entry, target, self.paths, self.capabilities, wait=True, is_msi=is_msi)
            sync_prefix_shortcuts(app, self.paths, before_lnks=before)
            self.registry.upsert_app(app)

        self._run_background_task(f"Running {target.name} inside {app.name}'s prefix...", _work)

    def _on_open_prefix(self) -> None:
        app = self._selected_app()
        if app:
            QDesktopServices.openUrl(QUrl.fromLocalFile(app.prefix_path))

    def _on_view_log(self) -> None:
        app = self._selected_app()
        if app is None:
            return
        log_path = self.paths.logs_dir / f"{app.id}.log"
        content = (
            log_path.read_text(encoding="utf-8", errors="replace")
            if log_path.exists()
            else "No log recorded yet."
        )
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Last Log — {app.name}")
        dlg.resize(640, 400)
        lay = QVBoxLayout(dlg)
        view = QPlainTextEdit(content, dlg)
        view.setReadOnly(True)
        lay.addWidget(view)
        dlg.exec()

    def _on_rescan_shortcuts(self) -> None:
        app = self._selected_app()
        if app is None:
            return
        created = sync_prefix_shortcuts(app, self.paths, before_lnks=set())
        self.registry.upsert_app(app)
        self.reload_apps()
        QMessageBox.information(
            self,
            "Shortcuts Synced",
            f"Synced {len(created)} shortcut(s) into the KDE search menu.",
        )

    def _on_uninstall(self) -> None:
        app = self._selected_app()
        if app is None:
            return
        reply = QMessageBox.question(
            self,
            "Uninstall Application",
            f"Remove '{app.name}', its isolated prefix, and all its search menu shortcuts?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            cleanup_app_artifacts(app, self.paths)
            self.registry.remove_app(app.id)
            self.reload_apps()

    def _on_add_exe(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self,
            "Select Windows .exe or .msi",
            str(Path.home()),
            "Windows Executables (*.exe *.msi);;All Files (*)",
        )
        if not selected:
            return
        file_path = Path(selected)
        inspection = inspect_binary(file_path)
        if not inspection.is_valid_windows_binary:
            QMessageBox.warning(
                self, "Invalid File", "Selected file is not a valid Windows .exe or .msi."
            )
            return
        settings = self.registry.load_settings()
        dlg = PromptDialog(
            inspection=inspection,
            file_path=file_path,
            existing_apps=self.registry.list_apps(),
            settings=settings,
            capabilities=self.capabilities,
            parent=self,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted:
            decision = dlg.decision()
            from exdex_runner.cli import execute_prompt_decision

            def _work() -> None:
                execute_prompt_decision(
                    file_path=file_path,
                    decision=decision,
                    inspection=inspection,
                    paths=self.paths,
                    registry=self.registry,
                    capabilities=self.capabilities,
                    parent=None,
                    interactive=False,
                )

            self._run_background_task(
                f"Processing {decision.app_name}... syncing menu shortcuts when done.", _work
            )

    def _on_preferences(self) -> None:
        settings = self.registry.load_settings()
        dlg = PreferencesDialog(settings, self.capabilities, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.registry.save_settings(dlg.updated_settings())
