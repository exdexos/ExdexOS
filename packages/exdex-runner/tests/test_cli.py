import json
from pathlib import Path

from exdex_runner.cli import execute_install_flow, main_run
from exdex_runner.gui.prompt_dialog import PromptDecision
from exdex_runner.models import (
    AppEntry,
    GlobalSettings,
    InspectionResult,
    SystemCapabilities,
)
from exdex_runner.paths import ExdexPaths
from exdex_runner.registry import AppRegistry
from .test_inspector import _build_minimal_pe
from .test_lnk_parser import _build_lnk


def _env_paths(monkeypatch, tmp_path: Path) -> ExdexPaths:
    env = {
        "XDG_CONFIG_HOME": str(tmp_path / "cfg"),
        "XDG_DATA_HOME": str(tmp_path / "data"),
        "XDG_CACHE_HOME": str(tmp_path / "cache"),
    }
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    paths = ExdexPaths.from_env(env)
    paths.ensure_dirs()
    return paths


def test_cli_inspect_outputs_valid_json(capsys, tmp_path: Path):
    exe = tmp_path / "InnoSetup.exe"
    exe.write_bytes(_build_minimal_pe(overlay=b"Inno Setup Setup Data"))
    rc = main_run(["--inspect", str(exe)])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["is_valid_windows_binary"] is True
    assert payload["classification"] == "installer"
    assert payload["installer_framework"] == "Inno Setup"


def test_cli_register_mime_writes_desktop_handlers(monkeypatch, tmp_path: Path):
    paths = _env_paths(monkeypatch, tmp_path)
    monkeypatch.setattr("exdex_runner.integration.subprocess.run", lambda *a, **kw: None)
    rc = main_run(["--register-mime"])
    assert rc == 0
    assert (paths.applications_dir / "exdex-runner.desktop").exists()
    assert (paths.applications_dir / "exdex-manager.desktop").exists()


def test_cli_app_id_and_registered_exe_fast_launch_without_prompt(monkeypatch, tmp_path: Path):
    paths = _env_paths(monkeypatch, tmp_path)
    exe = tmp_path / "MyApp.exe"
    exe.write_bytes(_build_minimal_pe())

    reg = AppRegistry(paths)
    entry = AppEntry(
        id="myapp-1111",
        name="MyApp",
        source_path=str(exe),
        prefix_path=str(paths.prefixes_dir / "myapp-1111"),
    )
    reg.upsert_app(entry)

    launched: list[tuple[str, Path]] = []
    monkeypatch.setattr(
        "exdex_runner.cli.launch_app",
        lambda e, target, p, c, wait=False, is_msi=False: launched.append((e.id, target)),
    )
    monkeypatch.setattr(
        "exdex_runner.cli.detect_capabilities",
        lambda: SystemCapabilities(wine="/usr/bin/wine"),
    )

    assert main_run(["--app-id", "myapp-1111"]) == 0
    assert main_run([str(exe)]) == 0
    assert len(launched) == 2
    assert launched[0] == ("myapp-1111", exe)
    assert launched[1] == ("myapp-1111", exe)


def test_cli_auto_install_mode_installs_and_syncs_shortcuts(monkeypatch, tmp_path: Path):
    paths = _env_paths(monkeypatch, tmp_path)
    reg = AppRegistry(paths)
    reg.save_settings(GlobalSettings(auto_install_detected=True))

    setup = tmp_path / "CoolInstaller.exe"
    setup.write_bytes(_build_minimal_pe(overlay=b"Inno Setup Setup Data"))

    def fake_launch_app(entry, target, p, c, wait=False, is_msi=False):
        pfx = Path(entry.prefix_path)
        installed_exe = pfx / "drive_c" / "Program Files" / "Cool" / "Cool.exe"
        installed_exe.parent.mkdir(parents=True, exist_ok=True)
        installed_exe.write_bytes(_build_minimal_pe())
        sm = pfx / "drive_c" / "ProgramData" / "Microsoft" / "Windows" / "Start Menu" / "Programs"
        sm.mkdir(parents=True, exist_ok=True)
        (sm / "Cool App.lnk").write_bytes(_build_lnk(r"C:\Program Files\Cool\Cool.exe"))
        return 0

    monkeypatch.setattr("exdex_runner.cli.launch_app", fake_launch_app)
    monkeypatch.setattr("exdex_runner.menu_sync.refresh_desktop_caches", lambda *a, **kw: None)
    monkeypatch.setattr(
        "exdex_runner.cli.detect_capabilities",
        lambda: SystemCapabilities(wine="/usr/bin/wine"),
    )

    rc = main_run([str(setup)])
    assert rc == 0
    apps = reg.list_apps()
    assert len(apps) == 1
    assert len(apps[0].desktop_files) == 1
    assert Path(apps[0].desktop_files[0]).exists()


def test_cli_target_prefix_merges_shortcuts_into_existing_app(monkeypatch, tmp_path: Path):
    paths = _env_paths(monkeypatch, tmp_path)
    reg = AppRegistry(paths)
    pfx = paths.prefixes_dir / "game-1234"
    base_exe = pfx / "drive_c" / "Game" / "Game.exe"
    base_exe.parent.mkdir(parents=True)
    base_exe.write_bytes(_build_minimal_pe())
    existing_desktop = paths.applications_dir / "exdex-game-1234-game.desktop"
    existing_desktop.write_text("[Desktop Entry]\nName=Game\n", encoding="utf-8")

    entry = AppEntry(
        id="game-1234",
        name="Game",
        source_path=str(base_exe),
        prefix_path=str(pfx),
        desktop_files=[str(existing_desktop)],
    )
    reg.upsert_app(entry)

    patch = tmp_path / "DLCSetup.exe"
    patch.write_bytes(_build_minimal_pe(overlay=b"NullsoftInst"))

    def fake_launch_app(e, target, p, c, wait=False, is_msi=False):
        dlc_exe = Path(e.prefix_path) / "drive_c" / "Game" / "DLCConfig.exe"
        dlc_exe.write_bytes(_build_minimal_pe())
        sm = Path(e.prefix_path) / "drive_c" / "ProgramData" / "Microsoft" / "Windows" / "Start Menu" / "Programs"
        sm.mkdir(parents=True, exist_ok=True)
        (sm / "DLC Config.lnk").write_bytes(_build_lnk(r"C:\Game\DLCConfig.exe"))
        return 0

    monkeypatch.setattr("exdex_runner.cli.launch_app", fake_launch_app)
    monkeypatch.setattr("exdex_runner.menu_sync.refresh_desktop_caches", lambda *a, **kw: None)
    monkeypatch.setattr(
        "exdex_runner.cli.detect_capabilities",
        lambda: SystemCapabilities(wine="/usr/bin/wine"),
    )

    rc = main_run(["--target-prefix", "game-1234", str(patch)])
    assert rc == 0
    updated = reg.get_app("game-1234")
    assert updated is not None
    assert str(existing_desktop) in updated.desktop_files
    assert len(updated.desktop_files) == 2


def test_portable_install_to_system_copies_into_prefix_and_creates_shortcut(monkeypatch, tmp_path: Path):
    paths = _env_paths(monkeypatch, tmp_path)
    reg = AppRegistry(paths)
    portable = tmp_path / "PortableCalc.exe"
    portable.write_bytes(_build_minimal_pe())

    monkeypatch.setattr("exdex_runner.menu_sync.refresh_desktop_caches", lambda *a, **kw: None)
    inspection = InspectionResult(
        is_valid_windows_binary=True,
        file_type="pe_exe",
        classification="application",
        app_name="PortableCalc",
        architecture="x64",
    )
    decision = PromptDecision(
        action="install",
        app_name="PortableCalc",
        profile="desktop",
        add_to_menu=True,
        sandbox_enabled=True,
    )
    caps = SystemCapabilities(wine="/usr/bin/wine")
    entry = execute_install_flow(portable, decision, inspection, paths, reg, caps)
    assert Path(entry.source_path).exists()
    assert "ExdexApps" in entry.source_path
    assert len(entry.desktop_files) == 1
    assert Path(entry.desktop_files[0]).exists()


def test_execute_install_flow_prefers_lnk_target_over_alphabetical_fallback(monkeypatch, tmp_path: Path):
    paths = _env_paths(monkeypatch, tmp_path)
    reg = AppRegistry(paths)
    setup = tmp_path / "AppSetup.exe"
    setup.write_bytes(_build_minimal_pe(overlay=b"Inno Setup Setup Data"))

    def fake_launch_app(entry, target, p, c, wait=False, is_msi=False):
        pfx = Path(entry.prefix_path)
        pf = pfx / "drive_c" / "Program Files" / "MySuite"
        pf.mkdir(parents=True, exist_ok=True)
        # Alphabetically first secondary exe
        (pf / "AAConfigTool.exe").write_bytes(_build_minimal_pe())
        # Actual main exe pointed to by .lnk
        (pf / "RealMain.exe").write_bytes(_build_minimal_pe())
        sm = pfx / "drive_c" / "ProgramData" / "Microsoft" / "Windows" / "Start Menu" / "Programs"
        sm.mkdir(parents=True, exist_ok=True)
        (sm / "Real Main.lnk").write_bytes(_build_lnk(r"C:\Program Files\MySuite\RealMain.exe"))
        return 0

    monkeypatch.setattr("exdex_runner.cli.launch_app", fake_launch_app)
    monkeypatch.setattr("exdex_runner.menu_sync.refresh_desktop_caches", lambda *a, **kw: None)

    inspection = InspectionResult(
        is_valid_windows_binary=True,
        file_type="pe_exe",
        classification="installer",
        installer_framework="Inno Setup",
        app_name="MySuite",
        architecture="x64",
    )
    decision = PromptDecision(action="install", app_name="MySuite", profile="desktop", add_to_menu=True)
    entry = execute_install_flow(setup, decision, inspection, paths, reg, SystemCapabilities(wine="/usr/bin/wine"))
    assert Path(entry.source_path).name == "RealMain.exe"


def test_target_prefix_rejects_invalid_binary(monkeypatch, tmp_path: Path):
    paths = _env_paths(monkeypatch, tmp_path)
    reg = AppRegistry(paths)
    reg.upsert_app(
        AppEntry(id="g-1", name="G", source_path="/tmp/g.exe", prefix_path=str(paths.prefixes_dir / "g-1"))
    )
    bad = tmp_path / "not_exe.exe"
    bad.write_text("plain text", encoding="utf-8")
    rc = main_run(["--target-prefix", "g-1", str(bad)])
    assert rc == 1


def test_execute_install_flow_honors_prompt_decision_runtime(monkeypatch, tmp_path: Path):
    paths = _env_paths(monkeypatch, tmp_path)
    reg = AppRegistry(paths)
    portable = tmp_path / "GameTool.exe"
    portable.write_bytes(_build_minimal_pe())
    monkeypatch.setattr("exdex_runner.menu_sync.refresh_desktop_caches", lambda *a, **kw: None)

    inspection = InspectionResult(
        is_valid_windows_binary=True,
        file_type="pe_exe",
        classification="application",
        app_name="GameTool",
        architecture="x64",
    )
    decision = PromptDecision(
        action="install",
        app_name="GameTool",
        profile="gaming",
        add_to_menu=False,
        runner="umu",
        proton_path="/opt/GE-Proton9-20",
    )
    caps = SystemCapabilities(
        wine="/usr/bin/wine",
        umu_run="/usr/bin/umu-run",
        proton_paths=["/opt/GE-Proton9-20"],
    )
    entry = execute_install_flow(portable, decision, inspection, paths, reg, caps)
    assert entry.runner == "umu"
    assert entry.proton_path == "/opt/GE-Proton9-20"
    assert entry.wine_arch == "win64"


def test_cli_version_outputs_1_0_0(capsys):
    import pytest

    with pytest.raises(SystemExit) as exc:
        main_run(["--version"])
    assert exc.value.code == 0
    assert "1.0.0" in capsys.readouterr().out


def test_cli_deps_scan_and_install_deps(monkeypatch, capsys, tmp_path: Path):
    from exdex_runner.deps import DependencyInstallResult, DetectedDependency

    paths = _env_paths(monkeypatch, tmp_path)
    reg = AppRegistry(paths)
    exe = tmp_path / "Game.exe"
    exe.write_bytes(_build_minimal_pe())
    pfx = paths.prefixes_dir / "game-1"
    pfx.mkdir(parents=True)
    reg.upsert_app(AppEntry(id="game-1", name="Game", source_path=str(exe), prefix_path=str(pfx)))

    monkeypatch.setattr(
        "exdex_runner.cli.scan_binary_dependencies",
        lambda path, **kw: [
            DetectedDependency("vcrun2022", "Visual C++ 2015-2022", "vcrun2022", "safe", "vcredist", "pe_import", "vcruntime140.dll")
        ],
    )
    monkeypatch.setattr(
        "exdex_runner.cli.detect_capabilities",
        lambda: SystemCapabilities(wine="/usr/bin/wine", winetricks="/usr/bin/winetricks"),
    )

    rc_scan = main_run(["--deps-scan", "game-1"])
    assert rc_scan == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["app_id"] == "game-1"
    assert payload["dependencies"][0]["spec_id"] == "vcrun2022"

    def fake_install_deps(deps, entry, paths, capabilities, prefer_bundled=True, **kw):
        from dataclasses import replace

        updated = replace(entry, installed_deps=[*entry.installed_deps, *(d.spec_id for d in deps)])
        return updated, [DependencyInstallResult(d.spec_id, True, "winetricks", 0) for d in deps]

    monkeypatch.setattr("exdex_runner.cli.install_dependencies", fake_install_deps)

    rc_inst = main_run(["--install-deps", "game-1", "--verbs", "vcrun2022"])
    assert rc_inst == 0
    out = json.loads(capsys.readouterr().out)
    assert "vcrun2022" in out["installed"]
    assert "vcrun2022" in reg.get_app("game-1").installed_deps


def test_post_install_auto_safe_scans_installed_target_not_installer(monkeypatch, tmp_path: Path):
    from exdex_runner.deps import DependencyInstallResult, DetectedDependency

    paths = _env_paths(monkeypatch, tmp_path)
    reg = AppRegistry(paths)
    reg.save_settings(GlobalSettings(auto_install_deps="safe"))

    setup = tmp_path / "GameSetup.exe"
    setup.write_bytes(_build_minimal_pe(overlay=b"Inno Setup Setup Data"))

    scanned_paths: list[Path] = []
    installed_verbs: list[str] = []

    def fake_launch(entry, target, p, c, wait=False, is_msi=False):
        pfx = Path(entry.prefix_path)
        installed_exe = pfx / "drive_c" / "Program Files" / "MyGame" / "MyGame.exe"
        installed_exe.parent.mkdir(parents=True, exist_ok=True)
        installed_exe.write_bytes(_build_minimal_pe())
        sm = pfx / "drive_c" / "ProgramData" / "Microsoft" / "Windows" / "Start Menu" / "Programs"
        sm.mkdir(parents=True, exist_ok=True)
        (sm / "MyGame.lnk").write_bytes(_build_lnk(r"C:\Program Files\MyGame\MyGame.exe"))
        return 0

    def fake_scan(path, **kw):
        scanned_paths.append(Path(path))
        return [
            DetectedDependency("vcrun2022", "Visual C++ 2015-2022", "vcrun2022", "safe", "vcredist", "pe_import", "vcruntime140.dll")
        ]

    def fake_install_deps(deps, entry, paths, capabilities, prefer_bundled=True, **kw):
        from dataclasses import replace

        installed_verbs.extend(d.spec_id for d in deps)
        updated = replace(entry, installed_deps=[*entry.installed_deps, *(d.spec_id for d in deps)])
        return updated, [DependencyInstallResult(d.spec_id, True, "winetricks", 0) for d in deps]

    monkeypatch.setattr("exdex_runner.cli.launch_app", fake_launch)
    monkeypatch.setattr("exdex_runner.cli.scan_binary_dependencies", fake_scan)
    monkeypatch.setattr("exdex_runner.cli.install_dependencies", fake_install_deps)
    monkeypatch.setattr("exdex_runner.menu_sync.refresh_desktop_caches", lambda *a, **kw: None)

    inspection = InspectionResult(
        is_valid_windows_binary=True,
        file_type="pe_exe",
        classification="installer",
        installer_framework="Inno Setup",
        app_name="MyGame",
        architecture="x64",
    )
    decision = PromptDecision(action="install", app_name="MyGame", profile="desktop", add_to_menu=True)
    entry = execute_install_flow(
        setup, decision, inspection, paths, reg, SystemCapabilities(wine="/usr/bin/wine", winetricks="/usr/bin/winetricks")
    )
    assert len(scanned_paths) == 1
    assert scanned_paths[0].name == "MyGame.exe"
    assert installed_verbs == ["vcrun2022"]
    assert "vcrun2022" in entry.installed_deps


def test_file_association_inputs(monkeypatch, tmp_path):
    from unittest.mock import Mock
    from exdex_runner.integration import WINDOWS_MIME_TYPES

    _env_paths(monkeypatch, tmp_path)
    monkeypatch.setattr("exdex_runner.cli.detect_capabilities", lambda: SystemCapabilities(wine="/usr/bin/wine"))
    folder = tmp_path / "Çalışma Alanı"
    folder.mkdir()
    for name, action in [("App.EXE", "run_standalone"), ("Setup.EXE", "install"),
                         ("Cancel.exe", "cancel"), ("Library.dll", "reject")]:
        path = folder / name
        path.write_bytes(_build_minimal_pe(overlay=b"Inno Setup Setup Data" if action == "install" else b""))
        dialog = Mock()
        dialog.return_value.exec.return_value = int(action != "cancel")
        dialog.return_value.decision.return_value = PromptDecision(action, name, "desktop", add_to_menu=False)
        run, install = Mock(return_value=0), Mock()
        monkeypatch.setattr("exdex_runner.gui.prompt_dialog.PromptDialog", dialog)
        monkeypatch.setattr("exdex_runner.cli.launch_ephemeral", run)
        monkeypatch.setattr("exdex_runner.cli.execute_install_flow", install)
        assert main_run([str(path)]) == int(action == "reject")
        assert run.call_count == int(action == "run_standalone")
        assert install.call_count == int(action == "install")
        if action != "reject":
            assert dialog.call_args.kwargs["file_path"] == path
        else:
            dialog.assert_not_called()
    assert "application/x-msdownload" in WINDOWS_MIME_TYPES


def test_registered_exe_replaced_by_dll(monkeypatch, tmp_path, capsys):
    from unittest.mock import Mock

    paths = _env_paths(monkeypatch, tmp_path)
    registry = AppRegistry(paths)
    registry.save_settings(GlobalSettings(language="tr"))
    path = tmp_path / "Setup.EXE"
    dll = bytearray(_build_minimal_pe())
    dll[0x80 + 4 + 19] |= 0x20  # IMAGE_FILE_DLL in COFF Characteristics
    path.write_bytes(dll)
    registry.upsert_app(AppEntry(id="replaced", name="Setup", source_path=str(path),
                                 prefix_path=str(paths.prefixes_dir / "replaced")))
    launch = Mock()
    monkeypatch.setattr("exdex_runner.cli.launch_app", launch)
    monkeypatch.setattr("exdex_runner.cli.detect_capabilities", SystemCapabilities)
    assert main_run([str(path)]) == 1
    launch.assert_not_called()
    assert "geçerli" in capsys.readouterr().err
    assert main_run(["--inspect", str(path)]) == 1
