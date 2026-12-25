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
    RuntimeInstallation,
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


def test_settings_dialog_shows_named_wine_and_proton_runtimes(qapp):
    caps = SystemCapabilities(
        wine="/usr/bin/wine",
        umu_run="/usr/bin/umu-run",
        wine_runtimes=[
            RuntimeInstallation("Wine 10.0", "/usr/bin/wine", "wine", "System"),
            RuntimeInstallation(
                "wine-ge-8-26", "/home/u/.local/share/lutris/runners/wine/wine-ge-8-26/bin/wine", "wine", "Lutris"
            ),
        ],
        proton_runtimes=[
            RuntimeInstallation("GE-Proton9-20", "/opt/GE-Proton9-20", "proton", "Steam"),
            RuntimeInstallation("Proton - Experimental", "/opt/Proton - Experimental", "proton", "Steam"),
        ],
        proton_paths=["/opt/GE-Proton9-20", "/opt/Proton - Experimental"],
    )
    entry = AppEntry(
        id="app-1",
        name="MyApp",
        source_path="/tmp/app.exe",
        prefix_path="/tmp/pfx/app-1",
        runner="wine",
        wine_binary="/home/u/.local/share/lutris/runners/wine/wine-ge-8-26/bin/wine",
    )
    dlg = SettingsDialog(entry, caps, is_existing_prefix=True)

    # Dropdown shows clean human-readable names, not raw paths
    assert dlg.wine_combo.currentText() == "wine-ge-8-26 [Lutris]"
    assert dlg.wine_selector.isEnabled() is True
    assert dlg.proton_selector.isEnabled() is False
    assert dlg.proton_combo.itemText(1) == "GE-Proton9-20 [Steam]"
    assert dlg.proton_combo.itemText(2) == "Proton - Experimental [Steam]"
    assert dlg.updated_entry().wine_binary == "/home/u/.local/share/lutris/runners/wine/wine-ge-8-26/bin/wine"

    # Switch runner to Proton -> Proton selector enables, Wine disables
    dlg.runner_combo.setCurrentIndex(1)
    assert dlg.proton_selector.isEnabled() is True
    assert dlg.wine_selector.isEnabled() is False
    dlg.proton_combo.setCurrentIndex(2)
    updated = dlg.updated_entry()
    assert updated.runner == "umu"
    assert updated.proton_path == "/opt/Proton - Experimental"
    dlg.close()


def test_preferences_dialog_selects_named_default_wine_and_proton(qapp):
    caps = SystemCapabilities(
        wine="/usr/bin/wine",
        umu_run="/usr/bin/umu-run",
        wine_runtimes=[
            RuntimeInstallation("Wine 10.0", "/usr/bin/wine", "wine", "System"),
            RuntimeInstallation("wine-ge-8-26", "/opt/wine-ge/bin/wine", "wine", "Lutris"),
        ],
        proton_runtimes=[
            RuntimeInstallation("GE-Proton9-20", "/opt/GE-Proton9-20", "proton", "Steam"),
        ],
        proton_paths=["/opt/GE-Proton9-20"],
    )
    initial = GlobalSettings(
        default_wine_binary="/opt/wine-ge/bin/wine",
        default_proton_path="/opt/GE-Proton9-20",
    )
    dlg = PreferencesDialog(initial, caps)
    assert dlg.wine_combo.currentText() == "wine-ge-8-26 [Lutris]"
    assert dlg.proton_combo.currentText() == "GE-Proton9-20 [Steam]"
    result = dlg.updated_settings()
    assert result.default_wine_binary == "/opt/wine-ge/bin/wine"
    assert result.default_proton_path == "/opt/GE-Proton9-20"
    dlg.close()


def test_prompt_dialog_shows_unified_runtime_names_and_syncs_with_profile(qapp, tmp_path: Path):
    caps = SystemCapabilities(
        wine="/usr/bin/wine",
        umu_run="/usr/bin/umu-run",
        wine_runtimes=[
            RuntimeInstallation("Wine 10.0", "/usr/bin/wine", "wine", "System"),
            RuntimeInstallation("wine-ge-8-26", "/opt/wine-ge/bin/wine", "wine", "Lutris"),
        ],
        proton_runtimes=[
            RuntimeInstallation("GE-Proton9-20", "/opt/GE-Proton9-20", "proton", "Steam"),
            RuntimeInstallation("Proton - Experimental", "/opt/Proton - Experimental", "proton", "Steam"),
        ],
        proton_paths=["/opt/GE-Proton9-20", "/opt/Proton - Experimental"],
    )
    inspection = InspectionResult(
        is_valid_windows_binary=True,
        file_type="pe_exe",
        classification="application",
        app_name="CoolGame",
        architecture="x64",
    )
    dlg = PromptDialog(
        inspection=inspection,
        file_path=tmp_path / "game.exe",
        existing_apps=[],
        settings=GlobalSettings(),
        capabilities=caps,
    )
    labels = [dlg.runtime_combo.itemText(i) for i in range(dlg.runtime_combo.count())]
    assert "Wine: Wine 10.0 [System]" in labels
    assert "Wine: wine-ge-8-26 [Lutris]" in labels
    assert "Proton: GE-Proton9-20 [Steam]" in labels
    assert "Proton: Proton - Experimental [Steam]" in labels

    # Desktop profile defaults to Wine; switching to Gaming auto-selects Proton
    assert dlg.runtime_combo.currentText() == "Wine: Wine 10.0 [System]"
    dlg.profile_combo.setCurrentIndex(1)  # gaming
    assert dlg.runtime_combo.currentText() == "Proton: GE-Proton9-20 [Steam]"

    # User picks Proton - Experimental directly from the prompt
    exp_idx = labels.index("Proton: Proton - Experimental [Steam]")
    dlg.runtime_combo.setCurrentIndex(exp_idx)
    dlg._selected_action = "install"
    decision = dlg.decision()
    assert decision.runner == "umu"
    assert decision.proton_path == "/opt/Proton - Experimental"
    dlg.close()


def test_manager_window_displays_runtime_names_and_quick_switches(qapp, tmp_path: Path):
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
            id="game-1",
            name="CyberGame",
            source_path="/tmp/cyber.exe",
            prefix_path=str(paths.prefixes_dir / "game-1"),
            profile="gaming",
            runner="umu",
            proton_path="/opt/GE-Proton9-20",
        )
    )
    caps = SystemCapabilities(
        wine="/usr/bin/wine",
        umu_run="/usr/bin/umu-run",
        wine_runtimes=[RuntimeInstallation("Wine 10.0", "/usr/bin/wine", "wine", "System")],
        proton_runtimes=[
            RuntimeInstallation("GE-Proton9-20", "/opt/GE-Proton9-20", "proton", "Steam"),
            RuntimeInstallation("Proton - Experimental", "/opt/Proton - Experimental", "proton", "Steam"),
        ],
        proton_paths=["/opt/GE-Proton9-20", "/opt/Proton - Experimental"],
    )
    win = ManagerWindow(paths, reg, caps)
    assert "GE-Proton9-20" in win.app_list.item(0).text()
    assert "GE-Proton9-20 [Steam]" in win.meta_label.text()
    assert win.quick_runtime_combo.currentText() == "Proton: GE-Proton9-20 [Steam]"

    # Quick-switch from GE-Proton9-20 to Proton - Experimental (same runner -> instant save)
    labels = [win.quick_runtime_combo.itemText(i) for i in range(win.quick_runtime_combo.count())]
    win.quick_runtime_combo.setCurrentIndex(labels.index("Proton: Proton - Experimental [Steam]"))
    saved = reg.get_app("game-1")
    assert saved is not None
    assert saved.proton_path == "/opt/Proton - Experimental"
    assert "Proton - Experimental [Steam]" in win.meta_label.text()
    win.close()


def test_dependencies_dialog_prechecks_safe_and_warns_without_winetricks(qapp, tmp_path: Path):
    from exdex_runner.deps import DetectedDependency
    from exdex_runner.gui.deps_dialog import DependenciesDialog

    paths = ExdexPaths.from_env(
        {
            "XDG_CONFIG_HOME": str(tmp_path / "cfg"),
            "XDG_DATA_HOME": str(tmp_path / "data"),
            "XDG_CACHE_HOME": str(tmp_path / "cache"),
        }
    )
    reg = AppRegistry(paths)
    entry = AppEntry(id="g-1", name="Game", source_path="/tmp/g.exe", prefix_path=str(paths.prefixes_dir / "g-1"))
    deps = [
        DetectedDependency("vcrun2022", "Visual C++ 2015-2022", "vcrun2022", "safe", "vcredist", "pe_import", "vcruntime140.dll", status="missing"),
        DetectedDependency("dotnetdesktop8", ".NET Desktop Runtime 8", "dotnetdesktop8", "heavy", "dotnet", "runtimeconfig", "net8.0", status="missing"),
        DetectedDependency("dxvk_hint", "DXVK", None, "advisory", "graphics_toggle", "pe_import", "d3d11.dll", status="advisory", recommended_toggle="dxvk"),
    ]

    caps_ok = SystemCapabilities(wine="/usr/bin/wine", winetricks="/usr/bin/winetricks", cabextract="/usr/bin/cabextract")
    dlg = DependenciesDialog(entry, deps, paths, reg, caps_ok, GlobalSettings())
    selected_ids = [d.spec_id for d in dlg.selected_dependencies()]
    assert selected_ids == ["vcrun2022"]
    assert dlg.warning_label.isHidden() is True
    dlg.close()

    # Without winetricks -> warning shown, winetricks-only rows disabled, graphics toggle still enabled
    caps_no_wt = SystemCapabilities(wine="/usr/bin/wine", winetricks=None)
    dlg2 = DependenciesDialog(entry, deps, paths, reg, caps_no_wt, GlobalSettings())
    assert dlg2.warning_label.isHidden() is False
    assert dlg2.selected_dependencies() == []
    dlg2.close()


def test_prompt_and_preferences_auto_deps_controls(qapp, tmp_path: Path):
    caps = SystemCapabilities(wine="/usr/bin/wine", winetricks="/usr/bin/winetricks")
    inspection = InspectionResult(
        is_valid_windows_binary=True,
        file_type="pe_exe",
        classification="application",
        app_name="Tool",
        architecture="x64",
        detected_deps=[
            {"spec_id": "vcrun2022", "name": "Visual C++ 2015-2022", "tier": "safe", "status": "missing"}
        ],
    )
    prompt = PromptDialog(inspection, tmp_path / "tool.exe", [], GlobalSettings(auto_install_deps="ask"), caps)
    assert prompt.install_deps_check.isHidden() is False
    assert prompt.install_deps_check.isChecked() is True
    prompt.close()

    prefs = PreferencesDialog(GlobalSettings(auto_install_deps="safe", prefer_bundled_redists=False), caps)
    updated = prefs.updated_settings()
    assert updated.auto_install_deps == "safe"
    assert updated.prefer_bundled_redists is False
    prefs.close()


def test_settings_preferences_and_manager_gaming_controls(qapp, tmp_path: Path):
    caps_hybrid = SystemCapabilities(
        wine="/usr/bin/wine",
        umu_run="/usr/bin/umu-run",
        ntsync_available=True,
        has_discrete_gpu=True,
        discrete_gpu_vendor="nvidia",
        wayland_session=True,
    )
    entry = AppEntry(
        id="g-1",
        name="Game",
        source_path="/tmp/g.exe",
        prefix_path="/tmp/pfx/g-1",
        use_discrete_gpu=True,
        hdr=True,
    )
    dlg = SettingsDialog(entry, caps_hybrid, is_existing_prefix=True)
    assert dlg.discrete_gpu_check.isEnabled() is True
    assert dlg.discrete_gpu_check.isChecked() is True
    assert dlg.hdr_check.isEnabled() is True
    assert dlg.hdr_check.isChecked() is True
    updated = dlg.updated_entry()
    assert updated.use_discrete_gpu is True
    assert updated.hdr is True
    dlg.close()

    # Single-GPU X11 host without Gamescope -> both disabled
    caps_basic = SystemCapabilities(wine="/usr/bin/wine", has_discrete_gpu=False, wayland_session=False, gamescope=None)
    dlg_basic = SettingsDialog(entry, caps_basic, is_existing_prefix=True)
    assert dlg_basic.discrete_gpu_check.isEnabled() is False
    assert dlg_basic.hdr_check.isEnabled() is False
    dlg_basic.close()

    prefs = PreferencesDialog(GlobalSettings(default_use_discrete_gpu=True), caps_hybrid)
    assert prefs.discrete_gpu_check.isEnabled() is True
    assert prefs.updated_settings().default_use_discrete_gpu is True
    prefs.close()

    paths = ExdexPaths.from_env(
        {
            "XDG_CONFIG_HOME": str(tmp_path / "cfg"),
            "XDG_DATA_HOME": str(tmp_path / "data"),
            "XDG_CACHE_HOME": str(tmp_path / "cache"),
        }
    )
    win = ManagerWindow(paths, AppRegistry(paths), caps_hybrid)
    status = win.statusBar().currentMessage()
    assert "NTSync:" in status
    assert "dGPU: NVIDIA" in status
    win.close()


def test_flatseal_sandbox_widget_and_dialogs(qapp, tmp_path: Path):
    from exdex_runner.sandbox import SandboxPathShare, apply_sandbox_profile

    caps = SystemCapabilities(wine="/usr/bin/wine", umu_run="/usr/bin/umu-run", bwrap="/usr/bin/bwrap")
    entry = AppEntry(
        id="sb-1",
        name="SandboxedGame",
        source_path="/tmp/g.exe",
        prefix_path="/tmp/pfx/sb-1",
        runner="umu",
        sandbox_config=apply_sandbox_profile("standard").to_dict(),
    )
    dlg = SettingsDialog(entry, caps, is_existing_prefix=True)
    sw = dlg.sandbox_widget
    assert sw.profile_combo.currentData() == "standard"
    assert sw.allow_network_check.isChecked() is True
    assert sw.disable_z_check.isChecked() is True
    assert sw.bypass_pv_check.isEnabled() is True

    # Switch to Maximum preset -> network off, input off, IPC isolated, bypass PV on, GPU stays on
    max_idx = sw.profile_combo.findData("maximum")
    sw.profile_combo.setCurrentIndex(max_idx)
    assert sw.allow_network_check.isChecked() is False
    assert sw.allow_gpu_check.isChecked() is True
    assert sw.allow_input_check.isChecked() is False
    assert sw.isolate_ipc_check.isChecked() is True
    assert sw.bypass_pv_check.isChecked() is True

    # Toggle one switch -> flips profile to custom
    sw.allow_input_check.setChecked(True)
    assert sw.profile_combo.currentData() == "custom"

    # Add a RO folder share and verify round-trip through SettingsDialog.updated_entry()
    sw._add_share_row("/tmp/shared_mods", "ro")
    updated = dlg.updated_entry()
    cfg = updated.resolved_sandbox_config()
    assert cfg.profile == "custom"
    assert cfg.allow_network is False
    assert cfg.allow_input_devices is True
    assert SandboxPathShare("/tmp/shared_mods", "ro") in cfg.shared_paths
    assert updated.sandbox_enabled is True
    dlg.close()

    # PromptDialog & PreferencesDialog sandbox profile dropdowns
    inspection = InspectionResult(
        is_valid_windows_binary=True,
        file_type="pe_exe",
        classification="application",
        app_name="Untrusted",
        architecture="x64",
    )
    prompt = PromptDialog(inspection, tmp_path / "u.exe", [], GlobalSettings(default_sandbox_profile="maximum"), caps)
    assert prompt.sandbox_profile_combo.currentData() == "maximum"
    prompt._selected_action = "run_standalone"
    dec = prompt.decision()
    assert dec.sandbox_profile == "maximum"
    assert dec.sandbox_enabled is True
    prompt.close()

    prefs = PreferencesDialog(GlobalSettings(default_sandbox_profile="maximum"), caps)
    assert prefs.updated_settings().default_sandbox_profile == "maximum"
    assert prefs.updated_settings().default_sandbox_enabled is True
    prefs.close()
