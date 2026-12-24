from pathlib import Path

from exdex_runner.menu_sync import (
    cleanup_app_artifacts,
    create_desktop_entry,
    find_fallback_executables,
    snapshot_prefix_lnks,
    sync_prefix_shortcuts,
    windows_to_prefix_path,
)
from exdex_runner.models import AppEntry
from exdex_runner.paths import ExdexPaths
from .test_lnk_parser import _build_lnk


def _paths(tmp_path: Path) -> ExdexPaths:
    p = ExdexPaths.from_env(
        {
            "XDG_CONFIG_HOME": str(tmp_path / "cfg"),
            "XDG_DATA_HOME": str(tmp_path / "data"),
            "XDG_CACHE_HOME": str(tmp_path / "cache"),
        }
    )
    p.ensure_dirs()
    return p


def test_windows_to_prefix_path_resolves_case_insensitively(tmp_path: Path):
    prefix = tmp_path / "pfx"
    target = prefix / "drive_c" / "Program Files" / "My App" / "App.exe"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"MZ")
    resolved = windows_to_prefix_path(r"C:\program files\MY APP\app.exe", prefix)
    assert resolved == target


def test_snapshot_scans_both_linux_user_and_steamuser_and_sync_filters_noise(tmp_path: Path):
    paths = _paths(tmp_path)
    prefix = paths.prefixes_dir / "myapp-1234"
    exe = prefix / "drive_c" / "Program Files" / "Türkçe App" / "My App.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"MZ")

    # Pre-existing shortcut should be ignored by diff
    progdata = prefix / "drive_c" / "ProgramData" / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    progdata.mkdir(parents=True)
    existing_lnk = progdata / "Existing.lnk"
    existing_lnk.write_bytes(_build_lnk(r"C:\Program Files\Türkçe App\My App.exe"))

    before = snapshot_prefix_lnks(prefix)
    assert existing_lnk in before

    # New shortcuts: one under steamuser, plus noise uninstaller/readme
    steam_sm = prefix / "drive_c" / "users" / "steamuser" / "AppData" / "Roaming" / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    steam_sm.mkdir(parents=True)
    good_lnk = steam_sm / "Türkçe App.lnk"
    good_lnk.write_bytes(_build_lnk(r"C:\Program Files\Türkçe App\My App.exe"))
    uninstall_lnk = steam_sm / "Uninstall Türkçe App.lnk"
    uninstall_lnk.write_bytes(_build_lnk(r"C:\Program Files\Türkçe App\unins000.exe"))
    readme_lnk = steam_sm / "ReadMe.lnk"
    readme_lnk.write_bytes(_build_lnk(r"C:\Program Files\Türkçe App\readme.txt"))

    entry = AppEntry(
        id="myapp-1234",
        name="Türkçe App",
        source_path=str(exe),
        prefix_path=str(prefix),
        profile="gaming",
    )

    created = sync_prefix_shortcuts(entry, paths, before_lnks=before, refresh_cache=False)
    assert len(created) == 1
    desktop_text = created[0].read_text(encoding="utf-8")
    assert "Name=Türkçe App" in desktop_text
    assert "Categories=Game;" in desktop_text
    assert "--app-id myapp-1234" in desktop_text
    assert "My App.exe" in desktop_text
    assert str(created[0]) in entry.desktop_files

    # Running sync again merges without duplicating entry.desktop_files
    sync_prefix_shortcuts(entry, paths, before_lnks=before, refresh_cache=False)
    assert len(entry.desktop_files) == 1


def test_fallback_exe_scan_and_idempotent_cleanup(tmp_path: Path):
    paths = _paths(tmp_path)
    prefix = paths.prefixes_dir / "tool-9999"
    app_dir = prefix / "drive_c" / "Program Files" / "CoolTool"
    app_dir.mkdir(parents=True)
    main_exe = app_dir / "CoolTool.exe"
    unins_exe = app_dir / "unins000.exe"
    main_exe.write_bytes(b"MZ")
    unins_exe.write_bytes(b"MZ")

    found = find_fallback_executables(prefix)
    assert found == [main_exe]

    entry = AppEntry(
        id="tool-9999",
        name="CoolTool",
        source_path=str(main_exe),
        prefix_path=str(prefix),
    )
    desktop = create_desktop_entry(entry, paths, "CoolTool", main_exe, "cooltool")
    entry.desktop_files.append(str(desktop))
    icon = paths.icons_dir / "tool-9999.png"
    icon.write_bytes(b"png")
    entry.icon_path = str(icon)
    log = paths.logs_dir / "tool-9999.log"
    log.write_text("ok", encoding="utf-8")

    # Simulate user having manually deleted the desktop file before uninstall
    desktop.unlink()
    cleanup_app_artifacts(entry, paths)
    assert not prefix.exists()
    assert not icon.exists()
    assert not log.exists()
    # Second call is completely idempotent
    cleanup_app_artifacts(entry, paths)
