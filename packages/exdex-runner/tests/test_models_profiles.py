from pathlib import Path

from exdex_runner.models import (
    AppEntry,
    GlobalSettings,
    RuntimeInstallation,
    SystemCapabilities,
    infer_wine_name,
)
from exdex_runner.paths import ExdexPaths
from exdex_runner.profiles import apply_profile


def test_paths_respect_xdg_env(tmp_path: Path):
    paths = ExdexPaths.from_env(
        {
            "XDG_CONFIG_HOME": str(tmp_path / "cfg"),
            "XDG_DATA_HOME": str(tmp_path / "data"),
            "XDG_CACHE_HOME": str(tmp_path / "cache"),
        }
    )
    assert paths.settings_file == tmp_path / "cfg" / "exdex" / "settings.json"
    assert paths.apps_file == tmp_path / "data" / "exdex" / "apps.json"
    assert paths.prefixes_dir == tmp_path / "data" / "exdex" / "prefixes"
    assert paths.tmp_prefixes_dir == tmp_path / "cache" / "exdex" / "tmp-prefixes"
    assert paths.applications_dir == tmp_path / "data" / "applications"
    paths.ensure_dirs()
    assert paths.prefixes_dir.is_dir()
    assert paths.icons_dir.is_dir()
    assert paths.logs_dir.is_dir()
    assert paths.tmp_prefixes_dir.is_dir()


def test_app_entry_and_settings_roundtrip():
    entry = AppEntry(
        id="notepadpp-a1b2",
        name="Notepad++",
        source_path="/tmp/npp.exe",
        prefix_path="/tmp/pfx/notepadpp-a1b2",
        dll_overrides={"d3d11": "n,b"},
        env_vars={"FOO": "bar"},
    )
    restored = AppEntry.from_dict(entry.to_dict())
    assert restored == entry

    settings = GlobalSettings(auto_install_detected=True, default_sandbox_enabled=False)
    assert GlobalSettings.from_dict(settings.to_dict()) == settings

    # Backward-compatible defaults for auto-deps fields
    legacy_entry = AppEntry.from_dict(
        {"id": "old-1", "name": "Old", "source_path": "/tmp/a.exe", "prefix_path": "/tmp/p"}
    )
    assert legacy_entry.installed_deps == []
    legacy_settings = GlobalSettings.from_dict({"language": "en"})
    assert legacy_settings.auto_install_deps == "ask"
    assert legacy_settings.prefer_bundled_redists is True


def test_apply_gaming_profile_with_and_without_umu():
    entry = AppEntry(
        id="g-1234", name="Game", source_path="/tmp/g.exe", prefix_path="/tmp/p"
    )
    full_caps = SystemCapabilities(
        wine="/usr/bin/wine",
        umu_run="/usr/bin/umu-run",
        gamemode="/usr/bin/gamemoderun",
        ntsync_available=True,
    )
    updated = apply_profile(entry, "gaming", full_caps)
    assert updated.profile == "gaming"
    assert updated.runner == "umu"
    assert updated.dxvk is True and updated.vkd3d is True
    assert updated.gamemode is True and updated.ntsync is True

    no_umu_caps = SystemCapabilities(
        wine="/usr/bin/wine",
        umu_run=None,
        gamemode=None,
        ntsync_available=False,
    )
    fallback = apply_profile(entry, "gaming", no_umu_caps)
    assert fallback.runner == "wine"
    assert fallback.gamemode is False and fallback.ntsync is False


def test_apply_low_spec_enables_dxvk_only_when_available():
    entry = AppEntry(
        id="a-1234", name="App", source_path="/tmp/a.exe", prefix_path="/tmp/p"
    )
    with_dxvk = apply_profile(
        entry,
        "low_spec",
        SystemCapabilities(wine="/usr/bin/wine", dxvk_dir="/usr/share/dxvk"),
    )
    without_dxvk = apply_profile(
        entry,
        "low_spec",
        SystemCapabilities(wine="/usr/bin/wine", dxvk_dir=None),
    )
    assert with_dxvk.runner == "wine" and with_dxvk.dxvk is True and with_dxvk.vkd3d is False
    assert without_dxvk.dxvk is False


def test_apply_profile_respects_global_settings_defaults():
    entry = AppEntry(id="g-5", name="Game", source_path="/tmp/g.exe", prefix_path="/tmp/p")
    caps = SystemCapabilities(wine="/usr/bin/wine", umu_run="/usr/bin/umu-run")
    settings = GlobalSettings(
        default_desktop_runner="umu",
        default_game_runner="wine",
        default_proton_path="/opt/CustomProton",
    )
    desk = apply_profile(entry, "desktop", caps, settings=settings)
    assert desk.runner == "umu"
    assert desk.proton_path == "/opt/CustomProton"

    game = apply_profile(entry, "gaming", caps, settings=settings)
    assert game.runner == "wine"


def test_paths_resolves_localized_desktop_dir_from_user_dirs(tmp_path: Path):
    cfg = tmp_path / "cfg"
    cfg.mkdir()
    (cfg / "user-dirs.dirs").write_text('XDG_DESKTOP_DIR="$HOME/Masaüstü"\n', encoding="utf-8")
    paths = ExdexPaths.from_env(
        {
            "HOME": str(tmp_path),
            "XDG_CONFIG_HOME": str(cfg),
            "XDG_DATA_HOME": str(tmp_path / "data"),
            "XDG_CACHE_HOME": str(tmp_path / "cache"),
        }
    )
    assert paths.desktop_dir == tmp_path / "Masaüstü"


def test_runtime_name_inference_and_describe_runtime():
    assert infer_wine_name("/usr/bin/wine") == "System Wine"
    assert infer_wine_name("/opt/wine-staging/bin/wine") == "wine-staging"
    assert infer_wine_name("/home/u/.local/share/bottles/runners/soda-9.0/files/bin/wine") == "soda-9.0"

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
    )
    assert caps.describe_runtime("wine", wine_binary="/opt/wine-ge/bin/wine") == "wine-ge-8-26"
    assert (
        caps.describe_runtime("wine", wine_binary="/opt/wine-ge/bin/wine", include_source=True)
        == "wine-ge-8-26 [Lutris]"
    )
    assert caps.describe_runtime("umu", proton_path="/opt/GE-Proton9-20") == "GE-Proton9-20"
    assert caps.describe_runtime("umu", proton_path=None) == "Auto (GE-Proton9-20)"


def test_apply_profile_respects_default_wine_binary():
    entry = AppEntry(id="a-1", name="App", source_path="/tmp/a.exe", prefix_path="/tmp/p")
    caps = SystemCapabilities(wine="/usr/bin/wine", umu_run="/usr/bin/umu-run")
    settings = GlobalSettings(default_wine_binary="/opt/wine-ge/bin/wine")

    desk = apply_profile(entry, "desktop", caps, settings=settings)
    assert desk.runner == "wine"
    assert desk.wine_binary == "/opt/wine-ge/bin/wine"

    low = apply_profile(entry, "low_spec", caps, settings=settings)
    assert low.runner == "wine"
    assert low.wine_binary == "/opt/wine-ge/bin/wine"


def test_gaming_settings_defaults_and_profile_discrete_gpu():
    legacy_entry = AppEntry.from_dict(
        {"id": "g-1", "name": "G", "source_path": "/tmp/g.exe", "prefix_path": "/tmp/p"}
    )
    assert legacy_entry.use_discrete_gpu is False
    assert legacy_entry.hdr is False

    legacy_settings = GlobalSettings.from_dict({})
    assert legacy_settings.default_use_discrete_gpu is False

    hybrid_caps = SystemCapabilities(
        wine="/usr/bin/wine",
        umu_run="/usr/bin/umu-run",
        has_discrete_gpu=True,
        discrete_gpu_vendor="nvidia",
    )
    game = apply_profile(legacy_entry, "gaming", hybrid_caps)
    assert game.use_discrete_gpu is True
    assert game.hdr is False

    desk = apply_profile(legacy_entry, "desktop", hybrid_caps, settings=GlobalSettings(default_use_discrete_gpu=False))
    assert desk.use_discrete_gpu is False

    desk_on = apply_profile(legacy_entry, "desktop", hybrid_caps, settings=GlobalSettings(default_use_discrete_gpu=True))
    assert desk_on.use_discrete_gpu is True
