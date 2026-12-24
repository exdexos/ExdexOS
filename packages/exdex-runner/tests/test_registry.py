from pathlib import Path

from exdex_runner.models import AppEntry, GlobalSettings
from exdex_runner.paths import ExdexPaths
from exdex_runner.registry import AppRegistry, make_app_id


def _make_paths(tmp_path: Path) -> ExdexPaths:
    return ExdexPaths.from_env(
        {
            "XDG_CONFIG_HOME": str(tmp_path / "cfg"),
            "XDG_DATA_HOME": str(tmp_path / "data"),
            "XDG_CACHE_HOME": str(tmp_path / "cache"),
        }
    )


def test_make_app_id_slugifies_and_avoids_collisions():
    aid = make_app_id("Notepad++ (64-bit)!")
    assert aid.startswith("notepad-")
    assert len(aid.split("-")[-1]) == 4
    aid2 = make_app_id("Notepad++ (64-bit)!", existing_ids={aid})
    assert aid2 != aid
    # Non-ASCII / punctuation-only fallback
    fallback = make_app_id("!!!")
    assert fallback.startswith("app-")


def test_registry_crud_and_lookup_by_exe(tmp_path: Path):
    paths = _make_paths(tmp_path)
    reg = AppRegistry(paths)
    exe = tmp_path / "My App" / "app.exe"
    exe.parent.mkdir()
    exe.write_bytes(b"MZ")
    entry = AppEntry(
        id="myapp-1234",
        name="My App",
        source_path=str(exe),
        prefix_path=str(paths.prefixes_dir / "myapp-1234"),
    )
    reg.upsert_app(entry)
    assert reg.get_app("myapp-1234") == entry
    assert reg.find_by_exe(exe) == entry
    assert len(reg.list_apps()) == 1

    # Updating existing entry replaces rather than duplicates
    updated = AppEntry.from_dict({**entry.to_dict(), "name": "My App Pro"})
    reg.upsert_app(updated)
    assert len(reg.list_apps()) == 1
    assert reg.get_app("myapp-1234").name == "My App Pro"

    assert reg.remove_app("myapp-1234") is True
    assert reg.remove_app("myapp-1234") is False
    assert reg.get_app("myapp-1234") is None


def test_settings_persistence_and_corrupt_json_fallback(tmp_path: Path):
    paths = _make_paths(tmp_path)
    reg = AppRegistry(paths)
    custom = GlobalSettings(auto_install_detected=True, default_desktop_runner="umu")
    reg.save_settings(custom)
    assert reg.load_settings() == custom

    # Corrupt both files and verify safe recovery with backup
    paths.settings_file.write_text("{broken json", encoding="utf-8")
    paths.apps_file.write_text("{broken json", encoding="utf-8")
    assert reg.load_settings() == GlobalSettings()
    assert reg.list_apps() == []
    assert paths.settings_file.with_suffix(".json.bak").exists()
    assert paths.apps_file.with_suffix(".json.bak").exists()
