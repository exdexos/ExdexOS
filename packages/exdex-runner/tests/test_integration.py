from pathlib import Path

from exdex_runner.integration import (
    WINDOWS_MIME_TYPES,
    _discover_steam_library_common_dirs,
    configure_wine_dxvk,
    detect_capabilities,
    detect_gpus,
    discover_proton_installations,
    discover_proton_runtimes,
    discover_wine_runtimes,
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


def test_discover_proton_runtimes_reads_vdf_display_name_and_deduplicates(tmp_path: Path):
    compat = tmp_path / "compatibilitytools.d"
    cachy = compat / "proton-cachyos-slr"
    cachy.mkdir(parents=True)
    (cachy / "proton").write_text("#!/bin/sh\n", encoding="utf-8")
    (cachy / "compatibilitytool.vdf").write_text(
        '"compatibilitytools"\n{\n  "compat_tools"\n  {\n    "proton-cachyos-slr"\n    {\n'
        '      "display_name" "Proton-CachyOS (SLR)"\n    }\n  }\n}\n',
        encoding="utf-8",
    )

    # Duplicate symlink in a second root should be deduplicated
    compat2 = tmp_path / "compat2"
    compat2.mkdir()
    (compat2 / "alias-cachy").symlink_to(cachy)

    exp = compat / "Proton - Experimental"
    exp.mkdir(parents=True)
    (exp / "proton").write_text("#!/bin/sh\n", encoding="utf-8")

    runtimes = discover_proton_runtimes([compat, compat2])
    assert len(runtimes) == 2
    by_path = {rt.path: rt for rt in runtimes}
    assert by_path[str(cachy)].name == "Proton-CachyOS (SLR)"
    assert by_path[str(exp)].name == "Proton - Experimental"


def test_discover_wine_runtimes_finds_custom_builds_and_skips_proton_dirs(tmp_path: Path):
    runners = tmp_path / "runners"
    lutris_wine = runners / "wine-ge-8-26-x86_64"
    (lutris_wine / "bin").mkdir(parents=True)
    (lutris_wine / "bin" / "wine").write_text("#!/bin/sh\n", encoding="utf-8")

    bottles_wine = runners / "soda-9.0-1"
    (bottles_wine / "files" / "bin").mkdir(parents=True)
    (bottles_wine / "files" / "bin" / "wine").write_text("#!/bin/sh\n", encoding="utf-8")

    # Proton folder also has files/bin/wine, but must be skipped by Wine discovery
    proton_dir = runners / "GE-Proton9-20"
    (proton_dir / "files" / "bin").mkdir(parents=True)
    (proton_dir / "proton").write_text("#!/bin/sh\n", encoding="utf-8")
    (proton_dir / "files" / "bin" / "wine").write_text("#!/bin/sh\n", encoding="utf-8")

    found = discover_wine_runtimes(search_roots=[runners], probe_version=False)
    names = [rt.name for rt in found]
    assert names == ["soda-9.0-1", "wine-ge-8-26-x86_64"]
    assert all(rt.kind == "wine" for rt in found)


def test_discover_steam_library_common_dirs_parses_vdf(tmp_path: Path):
    steam_root = tmp_path / "Steam"
    (steam_root / "steamapps").mkdir(parents=True)
    extra_lib = tmp_path / "NVMeLibrary"
    (steam_root / "steamapps" / "libraryfolders.vdf").write_text(
        f'"libraryfolders"\n{{\n  "0"\n  {{\n    "path"\t\t"{extra_lib}"\n  }}\n}}\n',
        encoding="utf-8",
    )
    extra = _discover_steam_library_common_dirs([(steam_root, "Steam")])
    assert extra == [(extra_lib / "steamapps" / "common", "Steam")]


def _make_drm_card(drm_root: Path, card: str, vendor: str, device: str, boot_vga: str) -> None:
    dev = drm_root / card / "device"
    dev.mkdir(parents=True)
    (dev / "vendor").write_text(f"0x{vendor}\n", encoding="utf-8")
    (dev / "device").write_text(f"0x{device}\n", encoding="utf-8")
    (dev / "boot_vga").write_text(f"{boot_vga}\n", encoding="utf-8")


def test_detect_gpus_single_and_hybrid_laptops(tmp_path: Path):
    # Single GPU desktop + connector dirs (must be ignored)
    single = tmp_path / "single"
    _make_drm_card(single, "card0", "8086", "a7a0", "1")
    (single / "card0-DP-1").mkdir()
    (single / "renderD128").mkdir()
    gpus_single = detect_gpus(single)
    assert len(gpus_single) == 1
    assert gpus_single[0].is_discrete is False

    # Intel iGPU + NVIDIA Optimus dGPU
    optimus = tmp_path / "optimus"
    _make_drm_card(optimus, "card0", "8086", "a7a0", "1")
    _make_drm_card(optimus, "card1", "10de", "28e0", "0")
    caps_nv = detect_capabilities(search_roots=[], wine_search_roots=[], drm_root=optimus, env={"XDG_SESSION_TYPE": "wayland"})
    assert caps_nv.has_discrete_gpu is True
    assert caps_nv.discrete_gpu_vendor == "nvidia"
    assert caps_nv.discrete_gpu_pci_id == "10de:28e0"
    assert caps_nv.wayland_session is True

    # AMD iGPU + AMD dGPU on X11
    amd_hybrid = tmp_path / "amd_hybrid"
    _make_drm_card(amd_hybrid, "card0", "1002", "15bf", "1")
    _make_drm_card(amd_hybrid, "card1", "1002", "7480", "0")
    caps_amd = detect_capabilities(search_roots=[], wine_search_roots=[], drm_root=amd_hybrid, env={"XDG_SESSION_TYPE": "x11"})
    assert caps_amd.has_discrete_gpu is True
    assert caps_amd.discrete_gpu_vendor == "amd"
    assert caps_amd.discrete_gpu_pci_id == "1002:7480"
    assert caps_amd.wayland_session is False
