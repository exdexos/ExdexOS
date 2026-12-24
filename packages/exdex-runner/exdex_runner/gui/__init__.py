"""PySide6 Qt 6 graphical interface for ExdexOS Windows app management."""

from __future__ import annotations

from PySide6.QtWidgets import QMessageBox, QWidget

from exdex_runner.i18n import t


def confirm_proton_download(parent: QWidget | None = None) -> str:
    """Ask before allowing ``umu-run`` to auto-download GE-Proton (~400 MB).

    Returns ``"download"``, ``"fallback_wine"``, or ``"cancel"``.
    """
    box = QMessageBox(parent)
    box.setWindowTitle(t("proton_dl.title"))
    box.setIcon(QMessageBox.Icon.Question)
    box.setText(t("proton_dl.text"))
    box.setInformativeText(t("proton_dl.info"))
    dl_btn = box.addButton(t("proton_dl.download_btn"), QMessageBox.ButtonRole.AcceptRole)
    wine_btn = box.addButton(t("proton_dl.wine_btn"), QMessageBox.ButtonRole.ActionRole)
    cancel_btn = box.addButton(t("common.cancel"), QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(dl_btn)
    box.setEscapeButton(cancel_btn)
    box.exec()
    clicked = box.clickedButton()
    if clicked is dl_btn:
        return "download"
    if clicked is wine_btn:
        return "fallback_wine"
    return "cancel"
