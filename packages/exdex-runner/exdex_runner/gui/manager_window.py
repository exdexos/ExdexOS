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

from exdex_runner.deps import (
    analyze_app_log,
    merge_and_resolve_dependencies,
    scan_binary_dependencies,
)
from exdex_runner.gui import confirm_proton_download
from exdex_runner.gui.deps_dialog import DependenciesDialog
from exdex_runner.gui.preferences_dialog import PreferencesDialog
from exdex_runner.gui.prompt_dialog import PromptDialog
from exdex_runner.gui.runtime_widgets import (
    populate_unified_runtime_combo,
    read_unified_runtime_selection,
)
from exdex_runner.gui.settings_dialog import SettingsDialog
from exdex_runner.i18n import set_language, t, translate_profile, translate_sandbox_profile
from exdex_runner.inspector import inspect_binary
from exdex_runner.integration import detect_capabilities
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

        self.setWindowTitle(t("manager.title"))
        self.resize(880, 560)

        self._build_toolbar()
        self._build_central_ui()
        self.retranslate_ui()
        self.reload_apps()

    def _build_toolbar(self) -> None:
        toolbar = QToolBar("Main", self)
        toolbar.setMovable(False)
        self.addToolBar(toolbar)

        self.add_act = toolbar.addAction("")
        self.add_act.triggered.connect(self._on_add_exe)

        self.prefs_act = toolbar.addAction("")
        self.prefs_act.triggered.connect(self._on_preferences)

        self.refresh_act = toolbar.addAction("")
        self.refresh_act.triggered.connect(self._on_refresh_runtimes)

    def _build_central_ui(self) -> None:
        splitter = QSplitter(Qt.Orientation.Horizontal, self)

        # Left pane: search + app list
        left = QWidget(splitter)
        left_layout = QVBoxLayout(left)
        self.search_edit = QLineEdit(left)
        self.search_edit.textChanged.connect(self._apply_filter)
        left_layout.addWidget(self.search_edit)

        self.app_list = QListWidget(left)
        self.app_list.currentItemChanged.connect(self._on_selection_changed)
        left_layout.addWidget(self.app_list)

        # Right pane: details + actions
        right = QWidget(splitter)
        right_layout = QVBoxLayout(right)

        self.title_label = QLabel("", right)
        self.title_label.setTextFormat(Qt.TextFormat.RichText)
        self.meta_label = QLabel("", right)
        self.meta_label.setTextFormat(Qt.TextFormat.PlainText)
        self.meta_label.setWordWrap(True)
        right_layout.addWidget(self.title_label)
        right_layout.addWidget(self.meta_label)

        prof_row = QHBoxLayout()
        self.profile_label = QLabel("", right)
        prof_row.addWidget(self.profile_label)
        self.quick_profile_combo = QComboBox(right)
        for p in PROFILE_NAMES:
            self.quick_profile_combo.addItem(translate_profile(p), p)
        self.quick_profile_combo.currentIndexChanged.connect(self._on_quick_profile_changed)
        prof_row.addWidget(self.quick_profile_combo)
        prof_row.addStretch()
        right_layout.addLayout(prof_row)

        runtime_row = QHBoxLayout()
        self.runtime_label = QLabel("", right)
        runtime_row.addWidget(self.runtime_label)
        self.quick_runtime_combo = QComboBox(right)
        self.quick_runtime_combo.currentIndexChanged.connect(self._on_quick_runtime_changed)
        runtime_row.addWidget(self.quick_runtime_combo, 1)
        right_layout.addLayout(runtime_row)

        btn_row_1 = QHBoxLayout()
        self.launch_btn = QPushButton("", right)
        self.launch_btn.clicked.connect(self._on_launch)
        self.settings_btn = QPushButton("", right)
        self.settings_btn.clicked.connect(self._on_edit_settings)
        self.run_in_prefix_btn = QPushButton("", right)
        self.run_in_prefix_btn.clicked.connect(self._on_run_in_prefix)
        btn_row_1.addWidget(self.launch_btn)
        btn_row_1.addWidget(self.settings_btn)
        btn_row_1.addWidget(self.run_in_prefix_btn)
        right_layout.addLayout(btn_row_1)

        btn_row_2 = QHBoxLayout()
        self.open_prefix_btn = QPushButton("", right)
        self.open_prefix_btn.clicked.connect(self._on_open_prefix)
        self.deps_btn = QPushButton("", right)
        self.deps_btn.clicked.connect(self._on_dependencies)
        self.view_log_btn = QPushButton("", right)
        self.view_log_btn.clicked.connect(self._on_view_log)
        self.rescan_btn = QPushButton("", right)
        self.rescan_btn.clicked.connect(self._on_rescan_shortcuts)
        self.uninstall_btn = QPushButton("", right)
        self.uninstall_btn.clicked.connect(self._on_uninstall)
        btn_row_2.addWidget(self.open_prefix_btn)
        btn_row_2.addWidget(self.deps_btn)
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

    def retranslate_ui(self) -> None:
        """Apply current language translations to all persistent ManagerWindow widgets."""
        self.setWindowTitle(t("manager.title"))
        self.add_act.setText(t("manager.toolbar_add"))
        self.prefs_act.setText(t("manager.toolbar_prefs"))
        self.refresh_act.setText(t("manager.toolbar_refresh"))
        self.search_edit.setPlaceholderText(t("manager.search_placeholder"))
        self.profile_label.setText(t("manager.profile"))
        self.runtime_label.setText(t("manager.runtime"))

        self.quick_profile_combo.blockSignals(True)
        for idx, prof in enumerate(PROFILE_NAMES):
            if idx < self.quick_profile_combo.count():
                self.quick_profile_combo.setItemText(idx, translate_profile(prof))
        self.quick_profile_combo.blockSignals(False)

        self.launch_btn.setText(t("manager.launch"))
        self.settings_btn.setText(t("manager.settings"))
        self.run_in_prefix_btn.setText(t("manager.run_in_prefix"))
        self.open_prefix_btn.setText(t("manager.open_prefix"))
        self.deps_btn.setText(t("manager.dependencies"))
        self.view_log_btn.setText(t("manager.view_log"))
        self.rescan_btn.setText(t("manager.rescan_shortcuts"))
        self.uninstall_btn.setText(t("manager.uninstall"))
        self._update_capabilities_status()

    def _update_capabilities_status(self) -> None:
        wines = self.capabilities.resolved_wine_runtimes()
        protons = self.capabilities.resolved_proton_runtimes()
        if len(wines) == 1:
            wine_status = wines[0].name
        elif wines:
            wine_status = t("common.installed_count", count=len(wines))
        else:
            wine_status = t("common.missing")

        if not self.capabilities.umu_run:
            proton_status = t("common.missing")
        elif len(protons) == 1:
            proton_status = protons[0].name
        elif protons:
            proton_status = t("common.installed_count", count=len(protons))
        else:
            proton_status = t("common.ok_zero_local")

        ok_str = t("common.ok")
        no_str = t("common.no")
        missing_str = t("common.missing")
        flags = [
            t("manager.status_wine", status=wine_status),
            t("manager.status_proton", status=proton_status),
            t("manager.status_sandbox", status=ok_str if self.capabilities.bwrap else missing_str),
            t("manager.status_ntsync", status=ok_str if self.capabilities.ntsync_available else no_str),
            t("manager.status_gamemode", status=ok_str if self.capabilities.gamemode else no_str),
            t("manager.status_gamescope", status=ok_str if self.capabilities.gamescope else no_str),
            t("manager.status_mangohud", status=ok_str if self.capabilities.mangohud else no_str),
        ]
        if self.capabilities.has_discrete_gpu:
            vendor_name = (self.capabilities.discrete_gpu_vendor or "GPU").upper()
            flags.append(t("manager.status_dgpu", vendor=vendor_name))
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
            runtime_name = self.capabilities.describe_runtime(
                app.runner, app.wine_binary, app.proton_path
            )
            profile_label = translate_profile(app.profile)
            item = QListWidgetItem(f"{app.name}  [{runtime_name} · {profile_label}]")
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
            self.quick_runtime_combo,
            self.launch_btn,
            self.settings_btn,
            self.run_in_prefix_btn,
            self.open_prefix_btn,
            self.deps_btn,
            self.view_log_btn,
            self.rescan_btn,
            self.uninstall_btn,
        ):
            widget.setEnabled(has_app)

        if app is None:
            self.title_label.setText(f"<b>{html.escape(t('manager.no_app_selected'))}</b>")
            self.meta_label.setText(t("manager.no_app_hint"))
            self.deps_btn.setText(t("manager.dependencies"))
            self.quick_runtime_combo.blockSignals(True)
            self.quick_runtime_combo.clear()
            self.quick_runtime_combo.blockSignals(False)
            return

        log_issues = analyze_app_log(self.paths.logs_dir / f"{app.id}.log")
        if log_issues:
            self.deps_btn.setText(t("manager.dependencies_issues", count=len(log_issues)))
        else:
            self.deps_btn.setText(t("manager.dependencies"))

        runner_kind = "Proton" if app.runner == "umu" else "Wine"
        runtime_desc = self.capabilities.describe_runtime(
            app.runner,
            app.wine_binary,
            app.proton_path,
            include_source=True,
        )
        self.title_label.setText(f"<h3>{html.escape(app.name)}</h3>")
        self.meta_label.setText(
            t(
                "manager.meta_template",
                runner_kind=runner_kind,
                runtime_desc=runtime_desc,
                arch=app.wine_arch,
                sandbox=translate_sandbox_profile(app.resolved_sandbox_config().profile),
                exe=app.source_path,
                prefix=app.prefix_path,
                shortcuts=len(app.desktop_files),
            )
        )
        idx = self.quick_profile_combo.findData(app.profile)
        if idx >= 0:
            self.quick_profile_combo.blockSignals(True)
            self.quick_profile_combo.setCurrentIndex(idx)
            self.quick_profile_combo.blockSignals(False)
        populate_unified_runtime_combo(
            self.quick_runtime_combo,
            self.capabilities,
            current_runner=app.runner,
            current_wine_binary=app.wine_binary,
            current_proton_path=app.proton_path,
        )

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
            QMessageBox.critical(self, t("manager.op_failed"), msg)
            self.reload_apps()

        worker.finished_ok.connect(_done)
        worker.failed.connect(_err)
        worker.start()

    def _confirm_yes_no(self, title: str, text: str, warning: bool = False) -> bool:
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setIcon(QMessageBox.Icon.Warning if warning else QMessageBox.Icon.Question)
        box.setText(text)
        yes_btn = box.addButton(t("common.yes"), QMessageBox.ButtonRole.YesRole)
        no_btn = box.addButton(t("common.no"), QMessageBox.ButtonRole.NoRole)
        box.setEscapeButton(no_btn)
        box.exec()
        return box.clickedButton() is yes_btn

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
            if not self._confirm_yes_no(
                t("manager.runner_change_title"),
                t(
                    "manager.profile_runner_change_text",
                    profile=translate_profile(prof),
                    old=app.runner,
                    new=updated.runner,
                ),
                warning=True,
            ):
                self._update_detail_pane(app)
                return
        self.registry.upsert_app(updated)
        self.reload_apps()

    def _on_quick_runtime_changed(self) -> None:
        app = self._selected_app()
        if app is None:
            return
        new_runner, new_wine, new_proton = read_unified_runtime_selection(self.quick_runtime_combo)
        if (
            new_runner == app.runner
            and (new_runner != "wine" or new_wine == app.wine_binary)
            and (new_runner != "umu" or new_proton == app.proton_path)
        ):
            return
        if new_runner != app.runner:
            if not self._confirm_yes_no(
                t("manager.runner_change_title"),
                t(
                    "manager.runtime_runner_change_text",
                    old=app.runner,
                    new=new_runner,
                ),
                warning=True,
            ):
                self._update_detail_pane(app)
                return
        updated = replace(
            app,
            runner=new_runner,
            wine_binary=new_wine if new_runner == "wine" else app.wine_binary,
            proton_path=new_proton if new_runner == "umu" else app.proton_path,
            wine_arch="win64" if new_runner == "umu" else app.wine_arch,
        )
        self.registry.upsert_app(updated)
        self.reload_apps()

    def _on_launch(self) -> None:
        app = self._selected_app()
        if app is None:
            return
        target = Path(app.source_path)
        if not target.exists():
            QMessageBox.warning(
                self,
                t("manager.missing_exe_title"),
                t("manager.missing_exe_text", path=target),
            )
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
            QMessageBox.critical(self, t("settings.launch_failed_title"), str(exc))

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
            t("manager.run_in_prefix_dialog", name=app.name),
            str(Path.home()),
            t("common.file_filter_windows"),
        )
        if not selected:
            return
        target = Path(selected)
        inspection = inspect_binary(target)
        if not inspection.is_valid_windows_binary:
            QMessageBox.warning(
                self, t("manager.invalid_file_title"), t("manager.invalid_file_text")
            )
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

        self._run_background_task(
            t("manager.running_in_prefix", file=target.name, name=app.name), _work
        )

    def _on_open_prefix(self) -> None:
        app = self._selected_app()
        if app:
            QDesktopServices.openUrl(QUrl.fromLocalFile(app.prefix_path))

    def _on_dependencies(self) -> None:
        app = self._selected_app()
        if app is None:
            return
        effective_runner = "wine" if (app.runner == "umu" and not self.capabilities.umu_run) else app.runner
        arch = "x86" if app.wine_arch == "win32" else "x64"
        static_deps = (
            scan_binary_dependencies(Path(app.source_path), arch=arch)
            if app.source_path and Path(app.source_path).is_file()
            else []
        )
        log_deps = analyze_app_log(self.paths.logs_dir / f"{app.id}.log")
        resolved = merge_and_resolve_dependencies(static_deps, log_deps, app, effective_runner)
        settings = self.registry.load_settings()
        dlg = DependenciesDialog(
            entry=app,
            detected_deps=resolved,
            paths=self.paths,
            registry=self.registry,
            capabilities=self.capabilities,
            settings=settings,
            parent=self,
        )
        dlg.exec()
        self.reload_apps()

    def _on_view_log(self) -> None:
        app = self._selected_app()
        if app is None:
            return
        log_path = self.paths.logs_dir / f"{app.id}.log"
        content = (
            log_path.read_text(encoding="utf-8", errors="replace")
            if log_path.exists()
            else t("manager.no_log")
        )
        dlg = QDialog(self)
        dlg.setWindowTitle(t("manager.log_title", name=app.name))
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
            t("manager.shortcuts_synced_title"),
            t("manager.shortcuts_synced_text", count=len(created)),
        )

    def _on_uninstall(self) -> None:
        app = self._selected_app()
        if app is None:
            return
        if self._confirm_yes_no(
            t("manager.uninstall_title"),
            t("manager.uninstall_text", name=app.name),
            warning=False,
        ):
            cleanup_app_artifacts(app, self.paths)
            self.registry.remove_app(app.id)
            self.reload_apps()

    def _on_add_exe(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self,
            t("manager.add_exe_dialog"),
            str(Path.home()),
            t("common.file_filter_windows"),
        )
        if not selected:
            return
        file_path = Path(selected)
        inspection = inspect_binary(file_path)
        if not inspection.is_valid_windows_binary:
            QMessageBox.warning(
                self, t("manager.invalid_file_title"), t("manager.invalid_file_text")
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
                t("manager.processing_app", name=decision.app_name), _work
            )

    def _on_preferences(self) -> None:
        settings = self.registry.load_settings()
        dlg = PreferencesDialog(settings, self.capabilities, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            updated = dlg.updated_settings()
            self.registry.save_settings(updated)
            set_language(updated.language)
            self.retranslate_ui()
            self.reload_apps()

    def _on_refresh_runtimes(self) -> None:
        self.capabilities = detect_capabilities()
        self._update_capabilities_status()
        self.reload_apps()
