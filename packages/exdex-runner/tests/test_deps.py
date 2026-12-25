"""Unit tests for exdex_runner.deps (catalog, static scan, log diagnosis, status, installer)."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from exdex_runner.deps import (
    DEPENDENCY_CATALOG,
    DetectedDependency,
    analyze_app_log,
    analyze_wine_log,
    build_winetricks_command,
    discover_bundled_redists,
    install_dependencies,
    install_dependency,
    match_dll_to_spec,
    merge_and_resolve_dependencies,
    read_prefix_installed_deps,
    resolve_dependency_statuses,
    resolve_proton_wine_binaries,
    scan_binary_dependencies,
)
from exdex_runner.models import AppEntry, SystemCapabilities
from exdex_runner.paths import ExdexPaths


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


def test_catalog_and_dll_matching_rules():
    for expected in (
        "vcrun2022",
        "vcrun2013",
        "vcrun2012",
        "vcrun2010",
        "vcrun2008",
        "vcrun2005",
        "d3dx9",
        "d3dx10",
        "d3dx11_43",
        "d3dcompiler_43",
        "d3dcompiler_47",
        "xact",
        "openal",
        "physx",
        "corefonts",
        "gdiplus",
        "mf",
        "webview2",
        "dotnet48",
        "dotnet35",
        "dotnetdesktop6",
        "dotnetdesktop7",
        "dotnetdesktop8",
        "dotnetdesktop9",
        "dxvk_hint",
        "vkd3d_hint",
    ):
        assert expected in DEPENDENCY_CATALOG

    assert match_dll_to_spec("VCRUNTIME140.DLL").id == "vcrun2022"
    assert match_dll_to_spec("msvcp140_1.dll").id == "vcrun2022"
    assert match_dll_to_spec("d3dx9_43.dll").id == "d3dx9"
    assert match_dll_to_spec("d3dx10_42.dll").id == "d3dx10"
    assert match_dll_to_spec("PhysX3_x64.dll").id == "physx"
    assert match_dll_to_spec("d3d12.dll").id == "vkd3d_hint"
    assert match_dll_to_spec("kernel32.dll") is None


def test_static_scan_detects_pe_imports_siblings_dotnet_manifest_and_bundled(monkeypatch, tmp_path: Path):
    app_dir = tmp_path / "MyGame"
    app_dir.mkdir()
    exe = app_dir / "Game.exe"
    exe.write_bytes(b"MZ" + b"\x00" * 64)
    engine_dll = app_dir / "Engine.dll"
    engine_dll.write_bytes(b"MZ" + b"\x00" * 64)
    # App ships its own openal32.dll locally -> must be marked bundled_locally
    (app_dir / "openal32.dll").write_bytes(b"MZ" + b"\x00" * 64)

    # .NET 8 runtimeconfig + .exe.config
    (app_dir / "Game.runtimeconfig.json").write_text(
        json.dumps(
            {
                "runtimeOptions": {
                    "framework": {"name": "Microsoft.WindowsDesktop.App", "version": "8.0.4"}
                }
            }
        ),
        encoding="utf-8",
    )
    (app_dir / "Game.exe.config").write_text(
        '<configuration><startup><supportedRuntime version="v4.0" sku=".NETFramework,Version=v4.8"/></startup></configuration>',
        encoding="utf-8",
    )

    # Bundled offline redistributables
    redist_dir = app_dir / "_CommonRedist" / "vcredist" / "2022"
    redist_dir.mkdir(parents=True)
    vc_installer = redist_dir / "vc_redist.x64.exe"
    vc_installer.write_bytes(b"MZ")
    dx_dir = app_dir / "_CommonRedist" / "DirectX"
    dx_dir.mkdir(parents=True)
    dx_installer = dx_dir / "DXSETUP.exe"
    dx_installer.write_bytes(b"MZ")

    def fake_signals(path: Path):
        if path == exe:
            return ({"d3d11.dll", "openal32.dll"}, None, ["Microsoft.VC90.CRT"])
        if path == engine_dll:
            return ({"vcruntime140.dll", "d3dcompiler_47.dll"}, None, [])
        return (set(), None, [])

    monkeypatch.setattr("exdex_runner.deps.extract_pe_dependency_signals", fake_signals)

    found = {d.spec_id: d for d in scan_binary_dependencies(exe)}
    assert "vcrun2022" in found
    assert found["vcrun2022"].status == "missing"
    assert found["vcrun2022"].bundled_installer_path == str(vc_installer)
    assert "d3dcompiler_47" in found
    assert "vcrun2008" in found and found["vcrun2008"].source == "pe_manifest"
    assert "dotnetdesktop8" in found and found["dotnetdesktop8"].tier == "heavy"
    assert "dotnet48" in found and found["dotnet48"].status == "advisory"
    assert "dxvk_hint" in found and found["dxvk_hint"].recommended_toggle == "dxvk"
    assert "openal" in found and found["openal"].status == "bundled_locally"
    assert "d3dx9" in found and found["d3dx9"].bundled_installer_path == str(dx_installer)


def test_discover_bundled_redists_respects_arch(tmp_path: Path):
    redist = tmp_path / "Redist"
    redist.mkdir()
    x64 = redist / "vc_redist.x64.exe"
    x86 = redist / "vc_redist.x86.exe"
    x64.write_bytes(b"MZ")
    x86.write_bytes(b"MZ")

    assert discover_bundled_redists(tmp_path, arch="x64")["vcrun2022"] == x64
    assert discover_bundled_redists(tmp_path, arch="x86")["vcrun2022"] == x86


def test_analyze_wine_log_detects_missing_dlls_mono_mf_and_fonts(tmp_path: Path):
    log_text = """
0024:err:module:import_dll Library d3dcompiler_47.dll (which is needed by L"C:\\\\Game\\\\game.exe") not found
0024:err:module:import_dll Library VCRUNTIME140.dll (which is needed by L"C:\\\\Game\\\\game.exe") not found
0024:fixme:mscoree:parse_supported_runtime Wine Mono is not installed
0024:err:mfplat:mf_startup Media Foundation failed
0024:err:font:init_freetype missing font
"""
    found = {d.spec_id: d for d in analyze_wine_log(log_text)}
    assert "d3dcompiler_47" in found and found["d3dcompiler_47"].source == "wine_log"
    assert "vcrun2022" in found and found["vcrun2022"].status == "missing"
    assert "dotnet48" in found and found["dotnet48"].status == "missing" and found["dotnet48"].tier == "heavy"
    assert "mf" in found
    assert "corefonts" in found

    log_file = tmp_path / "app.log"
    log_file.write_text(log_text, encoding="utf-8")
    assert len(analyze_app_log(log_file)) == len(found)


def test_status_resolution_ignores_wine_builtin_stubs_and_tracks_markers(tmp_path: Path):
    pfx = tmp_path / "pfx"
    sys32 = pfx / "drive_c" / "windows" / "system32"
    sys32.mkdir(parents=True)
    # Wine builtin stub in system32 MUST NOT mark vcrun2022 as installed!
    (sys32 / "vcruntime140.dll").write_bytes(b"WINE_STUB")

    entry = AppEntry(
        id="app-1",
        name="App",
        source_path="/tmp/app.exe",
        prefix_path=str(pfx),
        runner="wine",
        dxvk=True,
    )
    deps = [
        DetectedDependency("vcrun2022", "Visual C++ 2015-2022", "vcrun2022", "safe", "vcredist", "pe_import", "vcruntime140.dll"),
        DetectedDependency("mf", "Windows Media Foundation", "mf", "heavy", "media", "pe_import", "mfplat.dll"),
        DetectedDependency("dxvk_hint", "DXVK", None, "advisory", "graphics_toggle", "pe_import", "d3d11.dll", recommended_toggle="dxvk"),
    ]

    res_wine = {d.spec_id: d for d in resolve_dependency_statuses(deps, entry, "wine")}
    assert res_wine["vcrun2022"].status == "missing"
    assert res_wine["mf"].status == "missing"
    assert res_wine["dxvk_hint"].status == "installed"

    # Under Proton (umu), mf is handled_by_proton
    res_umu = {d.spec_id: d for d in resolve_dependency_statuses(deps, entry, "umu")}
    assert res_umu["mf"].status == "handled_by_proton"

    # Once recorded in winetricks.log, vcrun2022 resolves to installed
    (pfx / "winetricks.log").write_text("vcrun2022\n", encoding="utf-8")
    assert "vcrun2022" in read_prefix_installed_deps(pfx)
    res_after = {d.spec_id: d for d in resolve_dependency_statuses(deps, entry, "wine")}
    assert res_after["vcrun2022"].status == "installed"


def test_merge_escalates_advisory_dotnet_when_wine_log_reports_mono_failure(tmp_path: Path):
    entry = AppEntry(id="a1", name="A", source_path="/tmp/a.exe", prefix_path=str(tmp_path / "pfx"))
    static_deps = [
        DetectedDependency("dotnet48", ".NET Framework 4.8", "dotnet48", "advisory", "dotnet", "pe_clr", "CLR v4.0", status="advisory")
    ]
    log_deps = analyze_wine_log("Wine Mono is not installed")
    merged = merge_and_resolve_dependencies(static_deps, log_deps, entry, "wine")
    assert len(merged) == 1
    assert merged[0].status == "missing"
    assert merged[0].source == "wine_log"


def test_build_winetricks_command_for_wine_and_proton(tmp_path: Path):
    spec = DEPENDENCY_CATALOG["vcrun2022"]
    pfx = tmp_path / "pfx"
    wine_entry = AppEntry(
        id="w1",
        name="W",
        source_path="/tmp/w.exe",
        prefix_path=str(pfx),
        runner="wine",
        wine_arch="win64",
    )
    caps_wine = SystemCapabilities(wine="/usr/bin/wine", winetricks="/usr/bin/winetricks")
    cmd, env = build_winetricks_command(spec, wine_entry, caps_wine)
    assert cmd == ["/usr/bin/winetricks", "-q", "vcrun2022"]
    assert env["WINEPREFIX"] == str(pfx)
    assert env["WINE"] == "/usr/bin/wine"
    assert "winemenubuilder.exe=d" in env["WINEDLLOVERRIDES"]

    # Proton (umu) resolves files/bin/wine & files/bin/wineserver
    proton_dir = tmp_path / "GE-Proton9-20"
    (proton_dir / "files" / "bin").mkdir(parents=True)
    p_wine = proton_dir / "files" / "bin" / "wine"
    p_ws = proton_dir / "files" / "bin" / "wineserver"
    p_wine.write_text("#!/bin/sh\n", encoding="utf-8")
    p_ws.write_text("#!/bin/sh\n", encoding="utf-8")
    assert resolve_proton_wine_binaries(proton_dir) == (str(p_wine), str(p_ws))

    umu_entry = AppEntry(
        id="u1",
        name="U",
        source_path="/tmp/u.exe",
        prefix_path=str(pfx),
        runner="umu",
        proton_path=str(proton_dir),
    )
    caps_umu = SystemCapabilities(
        wine="/usr/bin/wine",
        umu_run="/usr/bin/umu-run",
        winetricks="/usr/bin/winetricks",
        proton_paths=[str(proton_dir)],
    )
    cmd_u, env_u = build_winetricks_command(spec, umu_entry, caps_umu)
    assert cmd_u == ["/usr/bin/winetricks", "-q", "vcrun2022"]
    assert env_u["WINE"] == str(p_wine)
    assert env_u["WINESERVER"] == str(p_ws)
    assert env_u["WINEARCH"] == "win64"


def test_install_dependencies_handles_bundled_3010_fallback_toggle_sandbox_and_cancel(monkeypatch, tmp_path: Path):
    paths = _paths(tmp_path)
    pfx = paths.prefixes_dir / "game-1"
    (pfx / "drive_c" / "windows" / "system32").mkdir(parents=True)
    bundled_vc = tmp_path / "vc_redist.x64.exe"
    bundled_vc.write_bytes(b"MZ")
    bundled_dx = tmp_path / "DXSETUP.exe"
    bundled_dx.write_bytes(b"MZ")

    entry = AppEntry(
        id="game-1",
        name="Game",
        source_path="/tmp/game.exe",
        prefix_path=str(pfx),
        runner="wine",
        sandbox_enabled=True,
    )
    caps = SystemCapabilities(wine="/usr/bin/wine", winetricks="/usr/bin/winetricks")

    calls: list[list[str]] = []
    hardened: list[Path] = []

    def fake_run(cmd, **kw):
        calls.append(list(cmd))
        # Bundled VC returns 3010 (reboot required = success)
        if str(bundled_vc) in cmd:
            return SimpleNamespace(returncode=3010, stdout="VC OK\n")
        # Bundled DX fails with 1603 -> falls back to winetricks
        if str(bundled_dx) in cmd:
            return SimpleNamespace(returncode=1603, stdout="DX FAIL\n")
        return SimpleNamespace(returncode=0, stdout="WT OK\n")

    monkeypatch.setattr("exdex_runner.deps.subprocess.run", fake_run)
    monkeypatch.setattr("exdex_runner.deps._wait_for_wineserver", lambda *a, **kw: None)
    monkeypatch.setattr("exdex_runner.deps.harden_prefix_user_dirs", lambda p: hardened.append(p))

    deps = [
        DetectedDependency("vcrun2022", "VC++", "vcrun2022", "safe", "vcredist", "pe_import", "vcruntime140.dll", bundled_installer_path=str(bundled_vc)),
        DetectedDependency("d3dx9", "DX9", "d3dx9", "safe", "directx", "pe_import", "d3dx9_43.dll", bundled_installer_path=str(bundled_dx)),
        DetectedDependency("dxvk_hint", "DXVK", None, "advisory", "graphics_toggle", "pe_import", "d3d11.dll", recommended_toggle="dxvk"),
        DetectedDependency("openal", "OpenAL", "openal", "safe", "audio", "pe_import", "openal32.dll"),
    ]

    cancel_flag = {"stop": False}

    def on_progress(idx, total, dep):
        if dep.spec_id == "dxvk_hint":
            cancel_flag["stop"] = True

    updated, results = install_dependencies(
        deps=deps,
        entry=entry,
        paths=paths,
        capabilities=caps,
        prefer_bundled=True,
        progress_callback=on_progress,
        cancel_check=lambda: cancel_flag["stop"],
    )

    assert results[0].success is True and results[0].method == "bundled_installer" and results[0].returncode == 3010
    assert results[1].success is True and results[1].method == "winetricks"
    assert results[2].success is True and results[2].method == "profile_toggle"
    assert results[3].success is False and results[3].method == "skipped"
    assert updated.dxvk is True
    assert "vcrun2022" in updated.installed_deps
    assert "d3dx9" in updated.installed_deps
    assert "openal" not in updated.installed_deps
    assert (pfx / ".exdex-deps.json").is_file()
    assert (paths.logs_dir / "game-1-deps.log").is_file()
    assert len(hardened) >= 2


def test_install_dependency_degrades_cleanly_without_winetricks(monkeypatch, tmp_path: Path):
    paths = _paths(tmp_path)
    pfx = paths.prefixes_dir / "a-1"
    (pfx / "drive_c" / "windows" / "system32").mkdir(parents=True)
    entry = AppEntry(id="a-1", name="A", source_path="/tmp/a.exe", prefix_path=str(pfx))
    caps = SystemCapabilities(wine="/usr/bin/wine", winetricks=None)
    monkeypatch.setattr("exdex_runner.deps.shutil.which", lambda name: None)

    dep = DetectedDependency("vcrun2022", "VC++", "vcrun2022", "safe", "vcredist", "pe_import", "vcruntime140.dll")
    res = install_dependency(dep, entry, paths, caps)
    assert res.success is False
    assert res.error and "winetricks" in res.error.lower()
