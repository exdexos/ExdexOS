"""Tests for English/Turkish localization (i18n) and live UI retranslation."""

from __future__ import annotations

from pathlib import Path
import string

import pytest
from PySide6.QtWidgets import QApplication

from exdex_runner.gui.manager_window import ManagerWindow
from exdex_runner.gui.preferences_dialog import PreferencesDialog
from exdex_runner.gui.prompt_dialog import PromptDialog
from exdex_runner.gui.settings_dialog import SettingsDialog
from exdex_runner.i18n import (
    _TRANSLATIONS,
    detect_system_language,
    get_language,
    set_language,
    t,
)
from exdex_runner.integration import register_user_mime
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


def _placeholders(template: str) -> set[str]:
    formatter = string.Formatter()
    return {field for _, field, _, _ in formatter.parse(template) if field is not None}


def test_en_and_tr_catalogs_have_identical_keys_placeholders_and_no_em_dashes():
    en_keys = set(_TRANSLATIONS["en"].keys())
    tr_keys = set(_TRANSLATIONS["tr"].keys())
    assert en_keys == tr_keys

    for key in sorted(en_keys):
        en_val = _TRANSLATIONS["en"][key]
        tr_val = _TRANSLATIONS["tr"][key]
        assert en_val.strip(), f"Empty EN translation for {key}"
        assert tr_val.strip(), f"Empty TR translation for {key}"
        assert _placeholders(en_val) == _placeholders(tr_val), f"Placeholder mismatch for {key}"
        assert "—" not in en_val and "–" not in en_val, f"Dash found in EN {key}"
        assert "—" not in tr_val and "–" not in tr_val, f"Dash found in TR {key}"


def test_detect_system_language_supports_turkish_and_english():
    assert detect_system_language({"LANG": "tr_TR.UTF-8"}) == "tr"
    assert detect_system_language({"LC_ALL": "tr_TR.utf8"}) == "tr"
    assert detect_system_language({"LANGUAGE": "tr:en"}) == "tr"
    assert detect_system_language({"LANG": "en_US.UTF-8"}) == "en"
    assert detect_system_language({"LANG": "C"}) == "en"
    assert detect_system_language({}) == "en"


def test_set_language_switches_active_translations(monkeypatch):
    set_language("tr")
    assert get_language() == "tr"
    assert t("manager.title") == "ExdexOS Uygulama Yöneticisi"

    set_language("en")
    assert get_language() == "en"
    assert t("manager.title") == "ExdexOS App Manager"

    monkeypatch.setenv("LC_ALL", "tr_TR.UTF-8")
    set_language("auto")
    assert get_language() == "tr"


def test_turkish_gui_dialogs_and_live_manager_retranslation(qapp, tmp_path: Path):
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
            id="app-1",
            name="TestApp",
            source_path="/tmp/app.exe",
            prefix_path=str(paths.prefixes_dir / "app-1"),
            runner="wine",
            profile="desktop",
        )
    )
    caps = SystemCapabilities(
        wine="/usr/bin/wine",
        umu_run="/usr/bin/umu-run",
        wine_runtimes=[RuntimeInstallation("Wine 11.23", "/usr/bin/wine", "wine", "System")],
        proton_runtimes=[RuntimeInstallation("GE-Proton9-20", "/opt/GE-Proton9-20", "proton", "Steam")],
        proton_paths=["/opt/GE-Proton9-20"],
    )

    # Start ManagerWindow in English, then switch live to Turkish
    set_language("en")
    win = ManagerWindow(paths, reg, caps)
    assert win.windowTitle() == "ExdexOS App Manager"
    assert win.launch_btn.text() == "Launch"

    set_language("tr")
    win.retranslate_ui()
    win.reload_apps()
    assert win.windowTitle() == "ExdexOS Uygulama Yöneticisi"
    assert win.launch_btn.text() == "Başlat"
    assert win.deps_btn.text() == "Bağımlılıklar..."
    assert win.uninstall_btn.text() == "Kaldır"
    assert "Masaüstü" in win.app_list.item(0).text()
    assert "Çalıştırıcı:" in win.meta_label.text()
    assert "Wine: Wine 11.23 [Sistem]" == win.quick_runtime_combo.itemText(0)
    win.close()

    # Preferences dialog roundtrips language selection
    prefs = PreferencesDialog(GlobalSettings(language="tr"), caps)
    assert prefs.windowTitle() == "ExdexOS Çalıştırıcı Tercihleri"
    assert prefs.language_combo.currentData() == "tr"
    assert prefs.updated_settings().language == "tr"
    prefs.close()

    # Settings dialog renders Turkish tabs & controls
    settings_dlg = SettingsDialog(reg.get_app("app-1"), caps, is_existing_prefix=True)
    assert settings_dlg.windowTitle() == "Ayarlar - TestApp"
    assert settings_dlg.tabs.tabText(0) == "Genel ve Profil"
    assert settings_dlg.tabs.tabText(2) == "Oyun ve Performans"
    assert settings_dlg.wine_selector.browse_btn.text() == "Gözat..."
    settings_dlg.close()

    # Prompt dialog renders Turkish buttons & labels
    prompt = PromptDialog(
        inspection=InspectionResult(
            is_valid_windows_binary=True,
            file_type="pe_exe",
            classification="installer",
            installer_framework="Inno Setup",
            app_name="Demo",
            architecture="x64",
        ),
        file_path=tmp_path / "setup.exe",
        existing_apps=[],
        settings=GlobalSettings(language="tr"),
        capabilities=caps,
    )
    assert prompt.windowTitle() == "ExdexOS - Windows Uygulaması Çalıştır"
    assert prompt.install_btn.text() == "Sisteme Kur"
    assert prompt.run_temp_btn.text() == "Tek Seferlik Çalıştır (Geçici)"
    assert "Windows Kurulum Dosyası Algılandı (Inno Setup)" in prompt.badge_label.text()
    prompt.close()


def test_desktop_files_include_turkish_translations(tmp_path: Path):
    paths = ExdexPaths.from_env(
        {
            "XDG_CONFIG_HOME": str(tmp_path / "cfg"),
            "XDG_DATA_HOME": str(tmp_path / "data"),
            "XDG_CACHE_HOME": str(tmp_path / "cache"),
        }
    )
    register_user_mime(paths, run_xdg_mime=False)
    runner_txt = (paths.applications_dir / "exdex-runner.desktop").read_text(encoding="utf-8")
    manager_txt = (paths.applications_dir / "exdex-manager.desktop").read_text(encoding="utf-8")
    assert "Name[tr]=ExdexOS Windows Çalıştırıcısı" in runner_txt
    assert "Comment[tr]=" in runner_txt
    assert "Name[tr]=ExdexOS Uygulama Yöneticisi" in manager_txt
    assert "Comment[tr]=" in manager_txt
