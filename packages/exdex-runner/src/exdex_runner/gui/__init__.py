"""PySide6 Qt 6 graphical interface for ExdexOS Windows app management."""

from __future__ import annotations

from PySide6.QtWidgets import QMessageBox, QWidget


def confirm_proton_download(parent: QWidget | None = None) -> str:
    """Ask before allowing ``umu-run`` to auto-download GE-Proton (~400 MB).

    Returns ``"download"``, ``"fallback_wine"``, or ``"cancel"``.
    """
    box = QMessageBox(parent)
    box.setWindowTitle("Proton Runtime Required")
    box.setIcon(QMessageBox.Icon.Question)
    box.setText("No local Proton installation was found for umu-run.")
    box.setInformativeText(
        "umu-run can automatically download GE-Proton (~400 MB) on first launch, "
        "or you can fall back to system Wine right now."
    )
    dl_btn = box.addButton("Download GE-Proton", QMessageBox.ButtonRole.AcceptRole)
    wine_btn = box.addButton("Use Wine Instead", QMessageBox.ButtonRole.ActionRole)
    box.addButton(QMessageBox.StandardButton.Cancel)
    box.exec()
    clicked = box.clickedButton()
    if clicked is dl_btn:
        return "download"
    if clicked is wine_btn:
        return "fallback_wine"
    return "cancel"
