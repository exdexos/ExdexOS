from pathlib import Path

from exdex_runner.integration import (
    WINDOWS_MIME_TYPES,
    configure_wine_dxvk,
    detect_capabilities,
    discover_proton_installations,
    harden_prefix_user_dirs,
    register_user_mime,
)
from exdex_runner.models import SystemCapabilities
from exdex_runner.paths import ExdexPaths


def test_discover_proton_installations(tmp_path: Path):
    compat = tmp_path / "compatibilitytools.d"
    ge = compat / "GE-Proton9-20"
    ge.mkdir(parents=True)
    (ge / "proton").write_text("#!/bin/sh\n", encoding="utf-8")

    steam_common = tmp_path / "common"
    exp = steam_common / "Proton - Experimental"
    exp.mkdir(parents=True)
    (exp / "proton").write_text("#!/bin/sh\n", encoding="utf-8")

    not_proton = steam_common / "RandomGame"
    not_proton.mkdir(parents=True)

    found = discover_proton_installations([compat, steam_common])
    assert found == [ge, exp]


def test_detect_capabilities_handles_missing_tools(monkeypatch, tmp_path: Path):
    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/wine" if name == "wine" else None)
    caps = detect_capabilities(search_roots=[tmp_path / "nonexistent"])
    assert caps.wine == "/usr/bin/wine"
    assert caps.umu_run is None
    assert caps.gamemode is None
    assert caps.gamescope is None
    assert caps.mangohud is None
    assert caps.proton_paths == []


def test_harden_prefix_user_dirs_replaces_symlinks_without_touching_host(tmp_path: Path):
    host_docs = tmp_path / "host_docs"
    host_docs.mkdir()
    secret = host_docs / "secret.txt"
    secret.write_text("keep safe", encoding="utf-8")

    prefix = tmp_path / "pfx"
    for user in ("fiatsiz", "steamuser"):
        user_dir = prefix / "drive_c" / "users" / user
        user_dir.mkdir(parents=True)
        (user_dir / "Documents").symlink_to(host_docs)
        (user_dir / "Desktop").symlink_to(host_docs)

    harden_prefix_user_dirs(prefix)

    for user in ("fiatsiz", "steamuser"):
        docs = prefix / "drive_c" / "users" / user / "Documents"
        assert docs.is_dir() and not docs.is_symlink()
        assert not (docs / "secret.txt").exists()
    assert secret.exists() and secret.read_text(encoding="utf-8") == "keep safe"


def test_configure_wine_dxvk_installs_dlls_and_returns_overrides(tmp_path: Path):
    dxvk_dir = tmp_path / "dxvk"
    (dxvk_dir / "x64").mkdir(parents=True)
    (dxvk_dir / "x32").mkdir(parents=True)
    for dll in ("d3d11.dll", "dxgi.dll"):
        (dxvk_dir / "x64" / dll).write_bytes(b"DXVK64")
        (dxvk_dir / "x32" / dll).write_bytes(b"DXVK32")

    prefix = tmp_path / "pfx"
    (prefix / "drive_c" / "windows" / "system32").mkdir(parents=True)
    (prefix / "drive_c" / "windows" / "syswow64").mkdir(parents=True)

    caps = SystemCapabilities(wine="/usr/bin/wine", dxvk_dir=str(dxvk_dir))
    overrides = configure_wine_dxvk(prefix, enable_dxvk=True, enable_vkd3d=False, capabilities=caps)
    assert overrides["d3d11"] == "n,b"
    assert overrides["dxgi"] == "n,b"
    assert (prefix / "drive_c" / "windows" / "system32" / "d3d11.dll").exists()
    assert (prefix / "drive_c" / "windows" / "syswow64" / "d3d11.dll").exists()

    no_dxvk = configure_wine_dxvk(
        prefix, enable_dxvk=True, enable_vkd3d=False, capabilities=SystemCapabilities(wine="/usr/bin/wine")
    )
    assert no_dxvk == {}


def test_register_user_mime_writes_desktop_files(tmp_path: Path):
    paths = ExdexPaths.from_env(
        {
            "XDG_CONFIG_HOME": str(tmp_path / "cfg"),
            "XDG_DATA_HOME": str(tmp_path / "data"),
            "XDG_CACHE_HOME": str(tmp_path / "cache"),
        }
    )
    written = register_user_mime(paths, run_xdg_mime=False)
    runner_desktop = paths.applications_dir / "exdex-runner.desktop"
    manager_desktop = paths.applications_dir / "exdex-manager.desktop"
    assert runner_desktop in written and manager_desktop in written
    content = runner_desktop.read_text(encoding="utf-8")
    for mime in WINDOWS_MIME_TYPES:
        assert mime in content


def test_configure_wine_dxvk_win32_uses_x32_and_revert_removes_dlls(tmp_path: Path):
    dxvk_dir = tmp_path / "dxvk"
    (dxvk_dir / "x64").mkdir(parents=True)
    (dxvk_dir / "x32").mkdir(parents=True)
    (dxvk_dir / "x64" / "d3d11.dll").write_bytes(b"DXVK64")
    (dxvk_dir / "x32" / "d3d11.dll").write_bytes(b"DXVK32")

    prefix = tmp_path / "pfx32"
    sys32 = prefix / "drive_c" / "windows" / "system32"
    sys32.mkdir(parents=True)

    caps = SystemCapabilities(wine="/usr/bin/wine", dxvk_dir=str(dxvk_dir))
    overrides = configure_wine_dxvk(
        prefix, enable_dxvk=True, enable_vkd3d=False, capabilities=caps, wine_arch="win32"
    )
    assert overrides["d3d11"] == "n,b"
    assert (sys32 / "d3d11.dll").read_bytes() == b"DXVK32"

    # Disabling DXVK removes previously installed DLLs and returns empty overrides
    reverted = configure_wine_dxvk(
        prefix, enable_dxvk=False, enable_vkd3d=False, capabilities=caps, wine_arch="win32"
    )
    assert reverted == {}
    assert not (sys32 / "d3d11.dll").exists()


def test_register_user_mime_quotes_binary_with_spaces(monkeypatch, tmp_path: Path):
    paths = ExdexPaths.from_env(
        {
            "XDG_CONFIG_HOME": str(tmp_path / "cfg"),
            "XDG_DATA_HOME": str(tmp_path / "data"),
            "XDG_CACHE_HOME": str(tmp_path / "cache"),
        }
    )
    monkeypatch.setattr(
        "exdex_runner.integration.shutil.which",
        lambda name: f"/opt/My Exdex/{name}" if name in ("exdex-run", "exdex-manager") else None,
    )
    register_user_mime(paths, run_xdg_mime=False)
    runner_text = (paths.applications_dir / "exdex-runner.desktop").read_text(encoding="utf-8")
    assert 'Exec="/opt/My Exdex/exdex-run" %f' in runner_text
