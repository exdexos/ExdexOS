"""Reusable Qt widgets and helpers for selecting named Wine and Proton runtimes."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from exdex_runner.i18n import format_runtime_label, t
from exdex_runner.models import (
    RuntimeInstallation,
    SystemCapabilities,
    infer_proton_name,
    infer_wine_name,
)


def _paths_equal(a: str | None, b: str | None) -> bool:
    if not a or not b:
        return False
    if a == b:
        return True
    try:
        return Path(a).expanduser().resolve() == Path(b).expanduser().resolve()
    except OSError:
        return False


def _set_combo_item_enabled(combo: QComboBox, index: int, enabled: bool) -> None:
    model = combo.model()
    if hasattr(model, "item"):
        item = model.item(index)
        if item is not None:
            item.setEnabled(enabled)


class RuntimeSelector(QWidget):
    """Named Wine or Proton runtime dropdown with Browse button and resolved path preview."""

    selection_changed = Signal()

    def __init__(
        self,
        kind: str,
        runtimes: list[RuntimeInstallation],
        auto_label: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._kind = kind  # "wine" | "proton"
        self._runtimes = list(runtimes)
        if auto_label is not None:
            self._auto_label = auto_label
        elif kind == "proton":
            self._auto_label = (
                t("common.auto_value", value=self._runtimes[0].name)
                if self._runtimes
                else t("common.auto_ge_proton")
            )
        else:
            self._auto_label = (
                t("common.auto_value", value=self._runtimes[0].name)
                if self._runtimes
                else t("common.auto_system_wine")
            )

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(2)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)

        self.combo = QComboBox(self)
        self.combo.setEditable(True)
        self.combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)

        self.combo.addItem(self._auto_label, "")
        if self._runtimes:
            self.combo.setItemData(
                0,
                t(
                    "runtime.tooltip_auto_uses",
                    label=self._runtimes[0].display_label,
                    path=self._runtimes[0].path,
                ),
                Qt.ItemDataRole.ToolTipRole,
            )
        else:
            self.combo.setItemData(0, self._auto_label, Qt.ItemDataRole.ToolTipRole)

        for rt in self._runtimes:
            idx = self.combo.count()
            self.combo.addItem(rt.display_label, rt.path)
            self.combo.setItemData(idx, rt.path, Qt.ItemDataRole.ToolTipRole)

        self.browse_btn = QPushButton(t("common.browse"), self)
        self.browse_btn.setToolTip(
            t("runtime.tooltip_browse_proton")
            if kind == "proton"
            else t("runtime.tooltip_browse_wine")
        )
        self.browse_btn.clicked.connect(self._on_browse)

        row.addWidget(self.combo, 1)
        row.addWidget(self.browse_btn)
        root.addLayout(row)

        self.path_label = QLabel(self)
        self.path_label.setTextFormat(Qt.TextFormat.PlainText)
        self.path_label.setStyleSheet("color: gray; font-size: 11px;")
        self.path_label.setWordWrap(True)
        root.addWidget(self.path_label)

        self.combo.currentIndexChanged.connect(self._on_changed)
        self.combo.editTextChanged.connect(self._on_changed)
        self._refresh_path_hint()

    def _infer_name(self, path: str) -> str:
        return infer_proton_name(path) if self._kind == "proton" else infer_wine_name(path)

    def _on_browse(self) -> None:
        current = self.selected_path()
        start_dir = str(Path(current).parent) if current else str(Path.home())
        if self._kind == "proton":
            chosen = QFileDialog.getExistingDirectory(
                self, t("runtime.dialog_browse_proton"), start_dir
            )
        else:
            chosen, _ = QFileDialog.getOpenFileName(
                self, t("runtime.dialog_browse_wine"), start_dir
            )
        if chosen:
            self.set_selected_path(chosen)
            self.selection_changed.emit()

    def _on_changed(self) -> None:
        self._refresh_path_hint()
        self.selection_changed.emit()

    def _refresh_path_hint(self) -> None:
        chosen = self.selected_path()
        if chosen:
            self.path_label.setText(t("runtime.path_selected", path=chosen))
            self.combo.setToolTip(chosen)
        elif self._runtimes:
            self.path_label.setText(t("runtime.path_auto", path=self._runtimes[0].path))
            self.combo.setToolTip(self._runtimes[0].path)
        else:
            hint = (
                t("runtime.hint_no_proton")
                if self._kind == "proton"
                else t("runtime.hint_system_wine")
            )
            self.path_label.setText(hint)
            self.combo.setToolTip(hint)

    def selected_path(self) -> str | None:
        """Return the resolved runtime path, or ``None`` when Auto is selected."""
        text = self.combo.currentText().strip()
        cur_idx = self.combo.currentIndex()
        matches_item = cur_idx >= 0 and text == self.combo.itemText(cur_idx).strip()
        if matches_item:
            data = self.combo.currentData()
            return str(data) if data else None
        if not text or text == self._auto_label:
            return None
        return text

    def set_selected_path(self, path: str | None) -> None:
        """Select *path* by matching a discovered entry or adding a labeled custom item."""
        self.combo.blockSignals(True)
        try:
            if not path:
                self.combo.setCurrentIndex(0)
            else:
                found_idx = -1
                for idx in range(1, self.combo.count()):
                    item_path = self.combo.itemData(idx)
                    if _paths_equal(str(item_path) if item_path else None, path):
                        found_idx = idx
                        break
                if found_idx >= 0:
                    self.combo.setCurrentIndex(found_idx)
                else:
                    label = format_runtime_label(self._infer_name(path), "Custom")
                    new_idx = self.combo.count()
                    self.combo.addItem(label, path)
                    self.combo.setItemData(new_idx, path, Qt.ItemDataRole.ToolTipRole)
                    self.combo.setCurrentIndex(new_idx)
        finally:
            self.combo.blockSignals(False)
        self._refresh_path_hint()


def populate_unified_runtime_combo(
    combo: QComboBox,
    capabilities: SystemCapabilities,
    current_runner: str = "wine",
    current_wine_binary: str | None = None,
    current_proton_path: str | None = None,
) -> None:
    """Populate *combo* with all installed Wine and Proton runtimes by display name.

    Each item's userData is a ``(runner, path_or_none)`` tuple where ``runner`` is
    ``"wine"`` or ``"umu"``.
    """
    combo.blockSignals(True)
    try:
        combo.clear()

        wine_runtimes = capabilities.resolved_wine_runtimes()
        if wine_runtimes:
            for rt in wine_runtimes:
                idx = combo.count()
                combo.addItem(
                    t("runtime.wine_prefix", label=rt.display_label), ("wine", rt.path)
                )
                combo.setItemData(idx, rt.path, Qt.ItemDataRole.ToolTipRole)
        else:
            idx = combo.count()
            combo.addItem(
                t("runtime.wine_prefix", label=t("common.system_wine")), ("wine", None)
            )
            combo.setItemData(idx, t("runtime.hint_system_wine"), Qt.ItemDataRole.ToolTipRole)

        if current_wine_binary and not any(
            _paths_equal(rt.path, current_wine_binary) for rt in wine_runtimes
        ):
            idx = combo.count()
            custom_label = format_runtime_label(infer_wine_name(current_wine_binary), "Custom")
            combo.addItem(
                t("runtime.wine_prefix", label=custom_label),
                ("wine", current_wine_binary),
            )
            combo.setItemData(idx, current_wine_binary, Qt.ItemDataRole.ToolTipRole)

        proton_runtimes = capabilities.resolved_proton_runtimes()
        if proton_runtimes:
            for rt in proton_runtimes:
                idx = combo.count()
                combo.addItem(
                    t("runtime.proton_prefix", label=rt.display_label), ("umu", rt.path)
                )
                if capabilities.umu_run:
                    combo.setItemData(idx, rt.path, Qt.ItemDataRole.ToolTipRole)
                else:
                    _set_combo_item_enabled(combo, idx, False)
                    combo.setItemData(
                        idx,
                        t("runtime.tooltip_path_install_umu", path=rt.path),
                        Qt.ItemDataRole.ToolTipRole,
                    )
        else:
            idx = combo.count()
            combo.addItem(
                t("runtime.proton_prefix", label=t("common.auto_ge_proton")), ("umu", None)
            )
            if not capabilities.umu_run:
                _set_combo_item_enabled(combo, idx, False)
                combo.setItemData(
                    idx,
                    t("runtime.tooltip_install_umu"),
                    Qt.ItemDataRole.ToolTipRole,
                )

        if current_proton_path and not any(
            _paths_equal(rt.path, current_proton_path) for rt in proton_runtimes
        ):
            idx = combo.count()
            custom_label = format_runtime_label(infer_proton_name(current_proton_path), "Custom")
            combo.addItem(
                t("runtime.proton_prefix", label=custom_label),
                ("umu", current_proton_path),
            )
            if capabilities.umu_run:
                combo.setItemData(idx, current_proton_path, Qt.ItemDataRole.ToolTipRole)
            else:
                _set_combo_item_enabled(combo, idx, False)
                combo.setItemData(
                    idx,
                    t("runtime.tooltip_path_install_umu", path=current_proton_path),
                    Qt.ItemDataRole.ToolTipRole,
                )

        target_path = current_proton_path if current_runner == "umu" else current_wine_binary
        selected_idx = _find_unified_combo_index(combo, current_runner, target_path)
        if selected_idx >= 0:
            combo.setCurrentIndex(selected_idx)
    finally:
        combo.blockSignals(False)


def _find_unified_combo_index(
    combo: QComboBox,
    runner: str,
    path: str | None,
) -> int:
    first_matching_runner = -1
    for idx in range(combo.count()):
        data = combo.itemData(idx)
        if not isinstance(data, tuple) or len(data) != 2:
            continue
        item_runner, item_path = data
        if item_runner != runner:
            continue
        if first_matching_runner < 0:
            first_matching_runner = idx
        if path and _paths_equal(item_path, path):
            return idx
    return first_matching_runner


def read_unified_runtime_selection(combo: QComboBox) -> tuple[str, str | None, str | None]:
    """Return ``(runner, wine_binary, proton_path)`` for the current unified combo item."""
    data = combo.currentData()
    if isinstance(data, tuple) and len(data) == 2:
        runner, path = data
        if runner == "umu":
            return "umu", None, path
        return "wine", path, None
    return "wine", None, None
