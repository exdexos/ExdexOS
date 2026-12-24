from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from exdex_runner.gui.manager_window import ManagerWindow
from exdex_runner.gui.preferences_dialog import PreferencesDialog
from exdex_runner.gui.prompt_dialog import PromptDialog
from exdex_runner.gui.settings_dialog import SettingsDialog
from exdex_runner.models import (
    AppEntry,
    GlobalSettings,
    InspectionResult,
    SystemCapabilities,
)
from exdex_runner.paths import ExdexPaths
from exdex_runner.registry import AppRegistry


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_prompt_dialog_populates_installer_and_target_prefixes(qapp, tmp_path: Path):
    existing = [
        AppEntry(
            id="skyrim-1111",
            name="Skyrim",
            source_path="/tmp/skyrim.exe",
            prefix_path="/tmp/pfx/skyrim-1111",
        )
    ]
    inspection = InspectionResult(
        is_valid_windows_binary=True,
        file_type="pe_exe",
        classification="installer",
        installer_framework="Inno Setup",
        confidence=0.96,
        app_name="My Great App",
        architecture="x64",
    )
    caps = SystemCapabilities(wine="/usr/bin/wine", umu_run="/usr/bin/umu-run")
    dlg = PromptDialog(
        inspection=inspection,
        file_path=tmp_path / "setup.exe",
        existing_apps=existing,
        settings=GlobalSettings(),
        capabilities=caps,
    )
    assert dlg.name_edit.text() == "My Great App"
    assert dlg.target_prefix_combo.count() == 2  # New prefix + Skyrim
    assert dlg.target_prefix_combo.currentData() is None
    dlg.target_prefix_combo.setCurrentIndex(1)
    dlg._selected_action = "install"
    decision = dlg.decision()
    assert decision.action == "install"
    assert decision.target_prefix_app_id == "skyrim-1111"
    assert decision.app_name == "My Great App"
    dlg.close()


def test_settings_dialog_locks_arch_and_preserves_overrides(qapp):
    entry = AppEntry(
        id="app-1234",
        name="TestApp",
        source_path="/tmp/app.exe",
        prefix_path="/tmp/pfx/app-1234",
        wine_arch="win64",
        dll_overrides={"d3d11": "n,b"},
        env_vars={"DXVK_HUD": "fps"},
    )
    caps = SystemCapabilities(
        wine="/usr/bin/wine",
        umu_run=None,
        gamemode=None,
        gamescope=None,
        mangohud=None,
    )
    dlg = SettingsDialog(entry, caps, is_existing_prefix=True)
    assert dlg.arch_combo.isEnabled() is False
    assert dlg.gamemode_check.isEnabled() is False
    assert dlg.gamescope_check.isEnabled() is False
    assert dlg.mangohud_check.isEnabled() is False

    updated = dlg.updated_entry()
    assert updated.dll_overrides == {"d3d11": "n,b"}
    assert updated.env_vars == {"DXVK_HUD": "fps"}
    assert updated.wine_arch == "win64"
    dlg.close()


def test_preferences_dialog_roundtrip(qapp):
    initial = GlobalSettings(
        auto_install_detected=True,
        default_desktop_runner="wine",
        default_game_runner="umu",
        default_sandbox_enabled=False,
    )
    caps = SystemCapabilities(wine="/usr/bin/wine", umu_run="/usr/bin/umu-run")
    dlg = PreferencesDialog(initial, caps)
    result = dlg.updated_settings()
    assert result.auto_install_detected is True
    assert result.default_sandbox_enabled is False
    assert result.default_desktop_runner == "wine"
    assert result.default_game_runner == "umu"
    dlg.close()


def test_manager_window_renders_and_filters_apps(qapp, tmp_path: Path):
    paths = ExdexPaths.from_env(
        {
            "XDG_CONFIG_HOME": str(tmp_path / "cfg"),
            "XDG_DATA_HOME": str(tmp_path / "data"),
            "XDG_CACHE_HOME": str(tmp_path / "cache"),
        }
    )
    reg = AppRegistry(paths)
    reg.upsert_app(
        AppEntry(
            id="npp-1111",
            name="Notepad++",
            source_path="/tmp/npp.exe",
            prefix_path=str(paths.prefixes_dir / "npp-1111"),
        )
    )
    reg.upsert_app(
        AppEntry(
            id="game-2222",
            name="CyberGame",
            source_path="/tmp/cyber.exe",
            prefix_path=str(paths.prefixes_dir / "game-2222"),
            profile="gaming",
            runner="umu",
        )
    )
    caps = SystemCapabilities(wine="/usr/bin/wine", umu_run="/usr/bin/umu-run", bwrap="/usr/bin/bwrap")
    win = ManagerWindow(paths, reg, caps)
    assert win.app_list.count() == 2
    win.search_edit.setText("Cyber")
    assert win.app_list.count() == 1
    assert "wine" in win.statusBar().currentMessage().lower()
    win.close()


def test_settings_dialog_disables_prefix_tools_for_draft_and_reads_typed_proton(qapp):
    draft = AppEntry(id="draft", name="Draft", source_path="/tmp/a.exe", prefix_path="")
    caps = SystemCapabilities(
        wine="/usr/bin/wine",
        umu_run="/usr/bin/umu-run",
        proton_paths=["/opt/GE-Proton9-20"],
    )
    dlg = SettingsDialog(draft, caps, is_existing_prefix=False)
    assert dlg.winecfg_btn.isEnabled() is False
    assert dlg.winetricks_btn.isEnabled() is False

    # Pick discovered Proton then edit text manually -> custom text must win
    dlg.proton_combo.setCurrentIndex(1)
    dlg.proton_combo.setEditText("/custom/MyProton")
    assert dlg.updated_entry().proton_path == "/custom/MyProton"
    dlg.close()


def test_manager_window_escapes_html_and_preserves_selection(qapp, tmp_path: Path):
    paths = ExdexPaths.from_env(
        {
            "XDG_CONFIG_HOME": str(tmp_path / "cfg"),
            "XDG_DATA_HOME": str(tmp_path / "data"),
            "XDG_CACHE_HOME": str(tmp_path / "cache"),
        }
    )
    reg = AppRegistry(paths)
    reg.upsert_app(
        AppEntry(
            id="a-1",
            name="App One",
            source_path="/tmp/a.exe",
            prefix_path=str(paths.prefixes_dir / "a-1"),
        )
    )
    reg.upsert_app(
        AppEntry(
            id="b-2",
            name="<img src=x>Evil",
            source_path="/tmp/b.exe",
            prefix_path=str(paths.prefixes_dir / "b-2"),
        )
    )
    win = ManagerWindow(paths, reg, SystemCapabilities(wine="/usr/bin/wine"))
    win.app_list.setCurrentRow(1)
    assert "&lt;img src=x&gt;Evil" in win.title_label.text()
    win.reload_apps()
    assert win._selected_app().id == "b-2"
    win.close()
