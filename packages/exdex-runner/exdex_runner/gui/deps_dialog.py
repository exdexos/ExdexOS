"""PySide6 dialog for reviewing, diagnosing, and installing Windows runtime dependencies."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from exdex_runner.deps import (
    DependencyInstallResult,
    DetectedDependency,
    analyze_app_log,
    install_dependencies,
    merge_and_resolve_dependencies,
    scan_binary_dependencies,
)
from exdex_runner.i18n import t
from exdex_runner.models import AppEntry, GlobalSettings, SystemCapabilities
from exdex_runner.paths import ExdexPaths
from exdex_runner.registry import AppRegistry
from exdex_runner.runner import run_prefix_tool


class _DepInstallWorker(QThread):
    """Run blocking winetricks/bundled dependency installation off the Qt main thread."""

    progress = Signal(int, int, str)
    log_line = Signal(str)
    completed = Signal(object, object)  # (AppEntry, list[DependencyInstallResult])

    def __init__(
        self,
        deps: list[DetectedDependency],
        entry: AppEntry,
        paths: ExdexPaths,
        capabilities: SystemCapabilities,
        prefer_bundled: bool,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._deps = deps
        self._entry = entry
        self._paths = paths
        self._caps = capabilities
        self._prefer_bundled = prefer_bundled
        self._cancelled = False

    def request_cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        updated, results = install_dependencies(
            deps=self._deps,
            entry=self._entry,
            paths=self._paths,
            capabilities=self._caps,
            prefer_bundled=self._prefer_bundled,
            progress_callback=lambda idx, total, dep: self.progress.emit(idx, total, dep.name),
            log_callback=lambda text: self.log_line.emit(text),
            cancel_check=lambda: self._cancelled,
        )
        self.completed.emit(updated, results)


class DependenciesDialog(QDialog):
    """Interactive dialog for inspecting and installing detected Windows runtime dependencies."""

    def __init__(
        self,
        entry: AppEntry,
        detected_deps: list[DetectedDependency],
        paths: ExdexPaths,
        registry: AppRegistry,
        capabilities: SystemCapabilities,
        settings: GlobalSettings,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._entry = entry
        self._deps: list[DetectedDependency] = list(detected_deps)
        self._paths = paths
        self._registry = registry
        self._caps = capabilities
        self._settings = settings
        self._worker: _DepInstallWorker | None = None

        self.setWindowTitle(t("deps.title", name=entry.name))
        self.resize(740, 480)

        root = QVBoxLayout(self)

        self.header_label = QLabel(t("deps.header", name=entry.name), self)
        self.header_label.setWordWrap(True)
        root.addWidget(self.header_label)

        self.warning_label = QLabel("", self)
        self.warning_label.setWordWrap(True)
        self.warning_label.setStyleSheet("color: #b45309; font-weight: bold;")
        self._update_warning_banner()
        root.addWidget(self.warning_label)

        self.table = QTableWidget(0, 5, self)
        self.table.setHorizontalHeaderLabels(
            [
                t("deps.col_name"),
                t("deps.col_tier"),
                t("deps.col_source"),
                t("deps.col_status"),
                t("deps.col_evidence"),
            ]
        )
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        root.addWidget(self.table, 1)

        self.status_label = QLabel("", self)
        self.status_label.setWordWrap(True)
        root.addWidget(self.status_label)

        self.progress_bar = QProgressBar(self)
        self.progress_bar.setVisible(False)
        root.addWidget(self.progress_bar)

        self.log_view = QPlainTextEdit(self)
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumHeight(130)
        self.log_view.setVisible(False)
        root.addWidget(self.log_view)

        btn_row = QHBoxLayout()
        self.rescan_btn = QPushButton(t("deps.rescan"), self)
        self.rescan_btn.clicked.connect(self._on_rescan)
        btn_row.addWidget(self.rescan_btn)

        self.winetricks_btn = QPushButton(t("deps.open_winetricks"), self)
        self.winetricks_btn.setEnabled(bool(self._caps.winetricks and self._entry.prefix_path.strip()))
        self.winetricks_btn.clicked.connect(self._on_open_winetricks)
        btn_row.addWidget(self.winetricks_btn)

        btn_row.addStretch()

        self.install_btn = QPushButton(t("deps.install_selected"), self)
        self.install_btn.clicked.connect(self._on_install_clicked)
        btn_row.addWidget(self.install_btn)

        self.close_btn = QPushButton(t("deps.close"), self)
        self.close_btn.clicked.connect(self.accept)
        btn_row.addWidget(self.close_btn)

        root.addLayout(btn_row)
        self._populate_table()

    def _update_warning_banner(self) -> None:
        if not self._caps.winetricks:
            self.warning_label.setText(t("deps.warn_no_winetricks"))
            self.warning_label.setVisible(True)
        elif not self._caps.cabextract:
            self.warning_label.setText(t("deps.warn_no_cabextract"))
            self.warning_label.setVisible(True)
        else:
            self.warning_label.setVisible(False)

    def _can_install_dep(self, dep: DetectedDependency) -> bool:
        if dep.recommended_toggle in ("dxvk", "vkd3d"):
            return True
        if dep.bundled_installer_path and Path(dep.bundled_installer_path).is_file():
            return True
        return bool(self._caps.winetricks and dep.winetricks_verb)

    def _populate_table(self) -> None:
        self.table.setRowCount(0)
        if not self._deps:
            self.status_label.setText(t("deps.empty"))
            self.install_btn.setEnabled(False)
            return

        self.status_label.setText("")
        any_installable = False
        for dep in self._deps:
            row = self.table.rowCount()
            self.table.insertRow(row)

            can_install = self._can_install_dep(dep) and dep.status not in ("installed", "bundled_locally")
            name_item = QTableWidgetItem(dep.name)
            name_item.setFlags(name_item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            if can_install:
                any_installable = True
                should_check = dep.status == "missing" and dep.tier == "safe"
                name_item.setCheckState(Qt.CheckState.Checked if should_check else Qt.CheckState.Unchecked)
            else:
                name_item.setCheckState(Qt.CheckState.Unchecked)
                name_item.setFlags(name_item.flags() & ~Qt.ItemFlag.ItemIsEnabled)

            tier_item = QTableWidgetItem(t(f"deps.tier_{dep.tier}"))
            source_item = QTableWidgetItem(t(f"deps.source_{dep.source}"))
            status_item = QTableWidgetItem(t(f"deps.status_{dep.status}"))
            evidence_item = QTableWidgetItem(dep.evidence)

            self.table.setItem(row, 0, name_item)
            self.table.setItem(row, 1, tier_item)
            self.table.setItem(row, 2, source_item)
            self.table.setItem(row, 3, status_item)
            self.table.setItem(row, 4, evidence_item)

        self.install_btn.setEnabled(any_installable)

    def selected_dependencies(self) -> list[DetectedDependency]:
        selected: list[DetectedDependency] = []
        for row, dep in enumerate(self._deps):
            item = self.table.item(row, 0)
            if item is not None and item.checkState() == Qt.CheckState.Checked:
                selected.append(dep)
        return selected

    def _on_rescan(self) -> None:
        effective_runner = (
            "wine" if (self._entry.runner == "umu" and not self._caps.umu_run) else self._entry.runner
        )
        arch = "x86" if self._entry.wine_arch == "win32" else "x64"
        static_deps = (
            scan_binary_dependencies(Path(self._entry.source_path), arch=arch)
            if self._entry.source_path and Path(self._entry.source_path).is_file()
            else []
        )
        log_deps = analyze_app_log(self._paths.logs_dir / f"{self._entry.id}.log")
        self._deps = merge_and_resolve_dependencies(static_deps, log_deps, self._entry, effective_runner)
        self._populate_table()

    def _on_open_winetricks(self) -> None:
        try:
            run_prefix_tool(self._entry, "winetricks", self._caps)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(
                self,
                t("settings.launch_failed_title"),
                t("settings.launch_failed_text", tool="winetricks", error=exc),
            )

    def _on_install_clicked(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.request_cancel()
            return

        chosen = self.selected_dependencies()
        if not chosen:
            self.status_label.setText(t("deps.none_selected"))
            return

        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, len(chosen))
        self.progress_bar.setValue(0)
        self.log_view.setVisible(True)
        self.log_view.clear()
        self.rescan_btn.setEnabled(False)
        self.close_btn.setEnabled(False)
        self.install_btn.setText(t("deps.cancel_install"))

        worker = _DepInstallWorker(
            deps=chosen,
            entry=self._entry,
            paths=self._paths,
            capabilities=self._caps,
            prefer_bundled=self._settings.prefer_bundled_redists,
            parent=self,
        )
        self._worker = worker
        worker.progress.connect(self._on_worker_progress)
        worker.log_line.connect(self._on_worker_log)
        worker.completed.connect(self._on_worker_completed)
        worker.start()

    def _on_worker_progress(self, idx: int, total: int, name: str) -> None:
        self.progress_bar.setValue(idx - 1)
        self.status_label.setText(t("deps.installing_item", name=name, idx=idx, total=total))

    def _on_worker_log(self, text: str) -> None:
        self.log_view.appendPlainText(text.rstrip("\n"))

    def _on_worker_completed(
        self,
        updated_entry: AppEntry,
        results: list[DependencyInstallResult],
    ) -> None:
        self._worker = None
        self._entry = updated_entry
        self._registry.upsert_app(updated_entry)
        self.progress_bar.setValue(self.progress_bar.maximum())
        ok_count = sum(1 for r in results if r.success)
        fail_count = sum(1 for r in results if not r.success)
        self.rescan_btn.setEnabled(True)
        self.close_btn.setEnabled(True)
        self.install_btn.setText(t("deps.install_selected"))
        self._on_rescan()
        self.status_label.setText(t("deps.done_summary", ok=ok_count, failed=fail_count))
