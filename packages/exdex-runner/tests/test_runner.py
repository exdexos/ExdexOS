from pathlib import Path
from unittest.mock import MagicMock

from exdex_runner.models import AppEntry, SystemCapabilities
from exdex_runner.paths import ExdexPaths
from exdex_runner.runner import build_launch_spec, launch_ephemeral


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


def test_wine_launch_spec_env_overrides_and_msi(tmp_path: Path):
    exe = tmp_path / "app.exe"
    exe.write_bytes(b"MZ")
    entry = AppEntry(
        id="app-1",
        name="App",
        source_path=str(exe),
        prefix_path=str(tmp_path / "pfx"),
        runner="wine",
        sandbox_enabled=False,
        dll_overrides={"d3d11": "n,b"},
        env_vars={"CUSTOM_VAR": "1"},
        esync=True,
        fsync=True,
        ntsync=True,
    )
    caps = SystemCapabilities(wine="/usr/bin/wine", ntsync_available=True)

    spec = build_launch_spec(entry, exe, caps, is_msi=False)
    assert spec.argv == ["/usr/bin/wine", str(exe)]
    assert spec.env["WINEPREFIX"] == str(tmp_path / "pfx")
    assert spec.env["WINEARCH"] == "win64"
    assert "winemenubuilder.exe=d" in spec.env["WINEDLLOVERRIDES"]
    assert "d3d11=n,b" in spec.env["WINEDLLOVERRIDES"]
    assert spec.env["WINEESYNC"] == "1"
    assert spec.env["WINEFSYNC"] == "1"
    assert spec.env["WINENTSYNC"] == "1"
    assert spec.env["CUSTOM_VAR"] == "1"

    msi = tmp_path / "setup.msi"
    msi.write_bytes(b"msi")
    msi_spec = build_launch_spec(entry, msi, caps, is_msi=True)
    assert msi_spec.argv == ["/usr/bin/wine", "msiexec", "/i", str(msi)]


def test_umu_launch_spec_proton_toggles_and_isolated_home(tmp_path: Path):
    exe = tmp_path / "game.exe"
    exe.write_bytes(b"MZ")
    prefix = tmp_path / "pfx"
    entry = AppEntry(
        id="game-1",
        name="Game",
        source_path=str(exe),
        prefix_path=str(prefix),
        runner="umu",
        dxvk=False,
        vkd3d=False,
        sandbox_enabled=True,
    )
    caps = SystemCapabilities(
        wine="/usr/bin/wine",
        umu_run="/usr/bin/umu-run",
        bwrap="/usr/bin/bwrap",
        proton_paths=["/opt/GE-Proton9-20"],
    )

    spec = build_launch_spec(entry, exe, caps)
    assert spec.effective_runner == "umu"
    assert spec.argv == ["/usr/bin/umu-run", str(exe)]
    assert "/usr/bin/bwrap" not in spec.argv
    assert spec.env["PROTONPATH"] == "/opt/GE-Proton9-20"
    assert spec.env["GAMEID"] == "0"
    assert spec.env["PROTON_USE_WINED3D"] == "1"
    assert spec.env["PROTON_NO_D3D12"] == "1"
    assert spec.env["HOME"] == str(prefix / "sandbox_home")
    assert spec.needs_proton_download is False


def test_missing_tools_degrade_gracefully_and_flag_proton_download(tmp_path: Path):
    exe = tmp_path / "game.exe"
    exe.write_bytes(b"MZ")
    entry = AppEntry(
        id="g-1",
        name="Game",
        source_path=str(exe),
        prefix_path=str(tmp_path / "pfx"),
        runner="umu",
        gamemode=True,
        gamescope=True,
        mangohud=True,
        sandbox_enabled=False,
    )

    # Missing umu-run -> falls back to wine + warns about missing wrappers
    caps_no_umu = SystemCapabilities(wine="/usr/bin/wine", umu_run=None)
    spec_fb = build_launch_spec(entry, exe, caps_no_umu)
    assert spec_fb.effective_runner == "wine"
    assert any("umu-run" in w for w in spec_fb.warnings)
    assert any("gamemode" in w.lower() for w in spec_fb.warnings)

    # umu-run present, no local proton -> flags needs_proton_download
    caps_no_proton = SystemCapabilities(wine="/usr/bin/wine", umu_run="/usr/bin/umu-run", proton_paths=[])
    spec_dl = build_launch_spec(entry, exe, caps_no_proton)
    assert spec_dl.effective_runner == "umu"
    assert spec_dl.needs_proton_download is True


def test_bwrap_sandbox_and_wrapper_ordering_with_spaces_in_path(tmp_path: Path):
    exe_dir = tmp_path / "My Downloads Folder"
    exe_dir.mkdir()
    exe = exe_dir / "Cool App.exe"
    exe.write_bytes(b"MZ")
    prefix = tmp_path / "pfx"
    extra = tmp_path / "Shared Saves"
    extra.mkdir()

    entry = AppEntry(
        id="app-2",
        name="Cool App",
        source_path=str(exe),
        prefix_path=str(prefix),
        runner="wine",
        gamemode=True,
        gamescope=True,
        gamescope_args=["-f", "-W", "1920", "-H", "1080"],
        mangohud=True,
        sandbox_enabled=True,
        sandbox_extra_paths=[str(extra)],
    )
    caps = SystemCapabilities(
        wine="/usr/bin/wine",
        gamemode="/usr/bin/gamemoderun",
        gamescope="/usr/bin/gamescope",
        mangohud="/usr/bin/mangohud",
        bwrap="/usr/bin/bwrap",
    )

    spec = build_launch_spec(entry, exe, caps)
    argv = spec.argv
    assert argv[:7] == ["/usr/bin/gamescope", "-f", "-W", "1920", "-H", "1080", "--"]
    assert argv.index("/usr/bin/gamemoderun") < argv.index("/usr/bin/mangohud") < argv.index("/usr/bin/bwrap")
    assert argv.index("/usr/bin/bwrap") < argv.index("/usr/bin/wine")
    # External exe dir is ro-bound with exact spaces preserved
    ro_idx = [i for i, tok in enumerate(argv) if tok == "--ro-bind"]
    ro_pairs = [(argv[i + 1], argv[i + 2]) for i in ro_idx]
    assert (str(exe_dir), str(exe_dir)) in ro_pairs
    # Prefix & extra path are RW bound
    rw_idx = [i for i, tok in enumerate(argv) if tok == "--bind"]
    rw_pairs = [(argv[i + 1], argv[i + 2]) for i in rw_idx]
    assert (str(prefix), str(prefix)) in rw_pairs
    assert (str(extra), str(extra)) in rw_pairs
    assert "--setenv" in argv and str(prefix / "sandbox_home") in argv


def test_launch_ephemeral_always_cleans_up_temp_prefix_on_failure(monkeypatch, tmp_path: Path):
    paths = _paths(tmp_path)
    exe = tmp_path / "portable.exe"
    exe.write_bytes(b"MZ")
    entry = AppEntry(id="tmp", name="Portable", source_path=str(exe), prefix_path="", sandbox_enabled=False)
    caps = SystemCapabilities(wine="/usr/bin/wine")

    # Case 1: process exits non-zero
    mock_proc = MagicMock()
    mock_proc.wait.return_value = 1
    monkeypatch.setattr("exdex_runner.runner.subprocess.Popen", lambda *a, **kw: mock_proc)
    monkeypatch.setattr("exdex_runner.runner.subprocess.run", lambda *a, **kw: MagicMock(returncode=0))
    rc = launch_ephemeral(exe, entry, paths, caps)
    assert rc == 1
    assert list(paths.tmp_prefixes_dir.iterdir()) == []

    # Case 2: Popen raises OSError
    def _boom(*a, **kw):
        raise OSError("spawn failed")

    monkeypatch.setattr("exdex_runner.runner.subprocess.Popen", _boom)
    try:
        launch_ephemeral(exe, entry, paths, caps)
        assert False, "Expected OSError"
    except OSError:
        pass
    assert list(paths.tmp_prefixes_dir.iterdir()) == []


def test_bwrap_safe_mount_ordering_for_tmp_home_and_sockets(monkeypatch, tmp_path: Path):
    # Simulate XDG_RUNTIME_DIR with wayland + pipewire + dangerous bus/systemd sockets
    rt_dir = tmp_path / "run_user"
    rt_dir.mkdir()
    (rt_dir / "wayland-0").write_text("")
    (rt_dir / "pipewire-0").write_text("")
    (rt_dir / "bus").write_text("")
    (rt_dir / "systemd").mkdir()
    (rt_dir / "systemd" / "private").write_text("")
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(rt_dir))

    # Case 1: exe directly in /tmp -> /tmp must stay writable, only exe file ro-bound, -- before cmd
    tmp_exe = Path("/tmp/exdex-test-setup.exe")
    tmp_exe.write_bytes(b"MZ")
    try:
        prefix = tmp_path / "pfx"
        entry = AppEntry(
            id="t1", name="T1", source_path=str(tmp_exe), prefix_path=str(prefix), runner="wine", sandbox_enabled=True
        )
        caps = SystemCapabilities(wine="/usr/bin/wine", bwrap="/usr/bin/bwrap")
        spec = build_launch_spec(entry, tmp_exe, caps)
        argv = spec.argv
        # Must NOT wholesale bind XDG_RUNTIME_DIR (leaks bus/systemd)
        bind_pairs = [(argv[i + 1], argv[i + 2]) for i, tok in enumerate(argv) if tok == "--bind"]
        ro_pairs = [(argv[i + 1], argv[i + 2]) for i, tok in enumerate(argv) if tok == "--ro-bind"]
        assert (str(rt_dir), str(rt_dir)) not in bind_pairs
        assert (str(rt_dir / "wayland-0"), str(rt_dir / "wayland-0")) in bind_pairs
        assert (str(rt_dir / "bus"), str(rt_dir / "bus")) not in bind_pairs
        # /tmp must NOT be ro-bound as a directory; target file itself is ro-bound
        assert ("/tmp", "/tmp") not in ro_pairs
        assert ("/tmp", "/tmp") in bind_pairs
        assert (str(tmp_exe), str(tmp_exe)) in ro_pairs
        # -- separator before wine
        wine_idx = argv.index("/usr/bin/wine")
        assert argv[wine_idx - 1] == "--"
    finally:
        tmp_exe.unlink(missing_ok=True)


def test_umu_preserves_host_xdg_cache_and_data_dirs_when_sandboxed(monkeypatch, tmp_path: Path):
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.delenv("XDG_CACHE_HOME", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "real_home"))
    exe = tmp_path / "game.exe"
    exe.write_bytes(b"MZ")
    prefix = tmp_path / "pfx"
    entry = AppEntry(
        id="g1", name="G1", source_path=str(exe), prefix_path=str(prefix), runner="umu", sandbox_enabled=True
    )
    caps = SystemCapabilities(wine="/usr/bin/wine", umu_run="/usr/bin/umu-run", proton_paths=["/opt/GE"])
    spec = build_launch_spec(entry, exe, caps)
    assert spec.env["HOME"] == str(prefix / "sandbox_home")
    assert spec.env["XDG_DATA_HOME"] == str(tmp_path / "real_home" / ".local" / "share")
    assert spec.env["XDG_CACHE_HOME"] == str(tmp_path / "real_home" / ".cache")


def test_run_prefix_tool_rejects_empty_prefix_and_sets_winemenubuilder(monkeypatch, tmp_path: Path):
    from exdex_runner.runner import run_prefix_tool
    import pytest

    caps = SystemCapabilities(wine="/usr/bin/wine")
    bad_entry = AppEntry(id="draft", name="Draft", source_path="/tmp/a.exe", prefix_path="")
    with pytest.raises(ValueError):
        run_prefix_tool(bad_entry, "winecfg", caps)

    captured = {}

    def fake_popen(cmd, env=None, **kw):
        captured["cmd"] = cmd
        captured["env"] = env
        return MagicMock()

    monkeypatch.setattr("exdex_runner.runner.subprocess.Popen", fake_popen)
    good_entry = AppEntry(id="a", name="A", source_path="/tmp/a.exe", prefix_path=str(tmp_path / "pfx"))
    run_prefix_tool(good_entry, "winecfg", caps)
    assert "winemenubuilder.exe=d" in captured["env"]["WINEDLLOVERRIDES"]


def test_bwrap_detached_omits_die_with_parent_and_binds_xauthority(monkeypatch, tmp_path: Path):
    xauth = tmp_path / ".mutter-Xwaylandauth.TEST"
    xauth.write_bytes(b"cookie")
    monkeypatch.setenv("XAUTHORITY", str(xauth))

    exe = tmp_path / "app.exe"
    exe.write_bytes(b"MZ")
    entry = AppEntry(
        id="a1",
        name="A1",
        source_path=str(exe),
        prefix_path=str(tmp_path / "pfx"),
        runner="wine",
        sandbox_enabled=True,
    )
    caps = SystemCapabilities(wine="/usr/bin/wine", bwrap="/usr/bin/bwrap")

    detached = build_launch_spec(entry, exe, caps, die_with_parent=False)
    assert "--die-with-parent" not in detached.argv
    ro_pairs = [(detached.argv[i + 1], detached.argv[i + 2]) for i, tok in enumerate(detached.argv) if tok == "--ro-bind"]
    assert (str(xauth), str(xauth)) in ro_pairs

    attached = build_launch_spec(entry, exe, caps, die_with_parent=True)
    assert "--die-with-parent" in attached.argv


def test_bwrap_ro_binds_custom_wine_runner_directory(tmp_path: Path):
    wine_root = tmp_path / "lutris-wine" / "wine-ge-8-26"
    (wine_root / "bin").mkdir(parents=True)
    custom_wine = wine_root / "bin" / "wine"
    custom_wine.write_text("#!/bin/sh\n", encoding="utf-8")

    exe = tmp_path / "app.exe"
    exe.write_bytes(b"MZ")
    entry = AppEntry(
        id="w1",
        name="W1",
        source_path=str(exe),
        prefix_path=str(tmp_path / "pfx"),
        runner="wine",
        wine_binary=str(custom_wine),
        sandbox_enabled=True,
    )
    caps = SystemCapabilities(wine="/usr/bin/wine", bwrap="/usr/bin/bwrap")
    spec = build_launch_spec(entry, exe, caps)
    ro_pairs = [
        (spec.argv[i + 1], spec.argv[i + 2])
        for i, tok in enumerate(spec.argv)
        if tok == "--ro-bind"
    ]
    assert (str(wine_root), str(wine_root)) in ro_pairs
    assert str(custom_wine) in spec.argv


def test_run_prefix_tool_prefers_sibling_winecfg_and_sets_wine_env(monkeypatch, tmp_path: Path):
    from exdex_runner.runner import run_prefix_tool

    wine_bin_dir = tmp_path / "wine-ge" / "bin"
    wine_bin_dir.mkdir(parents=True)
    custom_wine = wine_bin_dir / "wine"
    custom_winecfg = wine_bin_dir / "winecfg"
    custom_wine.write_text("#!/bin/sh\n", encoding="utf-8")
    custom_winecfg.write_text("#!/bin/sh\n", encoding="utf-8")

    captured: list[tuple[list[str], dict[str, str]]] = []

    def fake_popen(cmd, env=None, **kw):
        captured.append((list(cmd), dict(env or {})))
        return MagicMock()

    monkeypatch.setattr("exdex_runner.runner.subprocess.Popen", fake_popen)
    entry = AppEntry(
        id="a",
        name="A",
        source_path="/tmp/a.exe",
        prefix_path=str(tmp_path / "pfx"),
        wine_binary=str(custom_wine),
    )
    caps = SystemCapabilities(wine="/usr/bin/wine", winetricks="/usr/bin/winetricks")
    run_prefix_tool(entry, "winecfg", caps)
    run_prefix_tool(entry, "winetricks", caps)
    assert captured[0][0] == [str(custom_winecfg)]
    assert captured[1][1]["WINE"] == str(custom_wine)
