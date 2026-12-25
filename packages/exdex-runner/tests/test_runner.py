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
    assert spec.argv == ["/usr/bin/umu-run", r"C:\ExdexStage\game.exe"]
    assert "/usr/bin/bwrap" not in spec.argv
    assert spec.env["PROTONPATH"] == "/opt/GE-Proton9-20"
    assert spec.env["GAMEID"] == "0"
    assert spec.env["PROTON_USE_WINED3D"] == "1"
    assert spec.env["PROTON_NO_D3D12"] == "1"
    assert spec.env["HOME"] == str(prefix / "sandbox_home")
    assert spec.env["PRESSURE_VESSEL_SHARE_HOME"] == "0"
    assert spec.env["PRESSURE_VESSEL_HOME"] == str(prefix / "sandbox_home")
    assert spec.env["PRESSURE_VESSEL_SHARE_PID"] == "0"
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
    # Under default standard profile, external exe dir is RO-staged into drive_c/ExdexStage
    ro_idx = [i for i, tok in enumerate(argv) if tok == "--ro-bind"]
    ro_pairs = [(argv[i + 1], argv[i + 2]) for i in ro_idx]
    assert (str(exe_dir), str(prefix / "drive_c" / "ExdexStage")) in ro_pairs
    assert r"C:\ExdexStage\Cool App.exe" in argv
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
        # Standard profile: private --tmpfs /tmp + single-file RO stage into drive_c/ExdexStage
        assert ("/tmp", "/tmp") not in ro_pairs
        assert "--tmpfs" in argv
        assert (str(tmp_exe), str(prefix / "drive_c" / "ExdexStage" / tmp_exe.name)) in ro_pairs
        # -- separator before wine
        wine_idx = argv.index("/usr/bin/wine")
        assert argv[wine_idx - 1] == "--"

        # Low profile: host /tmp stays writable, target file RO-bound directly
        from exdex_runner.sandbox import apply_sandbox_profile

        low_entry = AppEntry(
            id="t1-low",
            name="T1Low",
            source_path=str(tmp_exe),
            prefix_path=str(prefix),
            runner="wine",
            sandbox_enabled=True,
            sandbox_config=apply_sandbox_profile("low").to_dict(),
        )
        low_spec = build_launch_spec(low_entry, tmp_exe, caps)
        low_bind = [(low_spec.argv[i + 1], low_spec.argv[i + 2]) for i, tok in enumerate(low_spec.argv) if tok == "--bind"]
        low_ro = [(low_spec.argv[i + 1], low_spec.argv[i + 2]) for i, tok in enumerate(low_spec.argv) if tok == "--ro-bind"]
        assert ("/tmp", "/tmp") in low_bind
        assert (str(tmp_exe), str(tmp_exe)) in low_ro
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


def test_ntsync_proton_wine_on_off_and_vkd3d_warning(tmp_path: Path):
    exe = tmp_path / "game.exe"
    exe.write_bytes(b"MZ")
    caps_nt = SystemCapabilities(
        wine="/usr/bin/wine",
        umu_run="/usr/bin/umu-run",
        proton_paths=["/opt/GE-Proton10"],
        ntsync_available=True,
    )

    # Proton with NTSync enabled
    e_on = AppEntry(id="g1", name="G", source_path=str(exe), prefix_path=str(tmp_path / "p"), runner="umu", ntsync=True, sandbox_enabled=False)
    spec_on = build_launch_spec(e_on, exe, caps_nt)
    assert spec_on.env["WINENTSYNC"] == "1"
    assert spec_on.env["PROTON_USE_NTSYNC"] == "1"
    assert "PROTON_NO_NTSYNC" not in spec_on.env

    # Proton with NTSync explicitly disabled on /dev/ntsync kernel
    e_off = AppEntry(id="g2", name="G", source_path=str(exe), prefix_path=str(tmp_path / "p"), runner="umu", ntsync=False, sandbox_enabled=False)
    spec_off = build_launch_spec(e_off, exe, caps_nt)
    assert spec_off.env["WINENTSYNC"] == "0"
    assert spec_off.env["PROTON_NO_NTSYNC"] == "1"
    assert "PROTON_USE_NTSYNC" not in spec_off.env

    # Plain Wine with NTSync disabled on /dev/ntsync kernel
    e_wine_off = AppEntry(id="w1", name="W", source_path=str(exe), prefix_path=str(tmp_path / "p"), runner="wine", ntsync=False, sandbox_enabled=False)
    spec_woff = build_launch_spec(e_wine_off, exe, caps_nt)
    assert spec_woff.env["WINENTSYNC"] == "0"
    assert spec_woff.env["WINE_DISABLE_NTSYNC"] == "1"

    # Missing /dev/ntsync + missing vkd3d_dir on plain Wine -> both warn cleanly
    caps_no_nt = SystemCapabilities(wine="/usr/bin/wine", ntsync_available=False, vkd3d_dir=None)
    e_warn = AppEntry(id="w2", name="W", source_path=str(exe), prefix_path=str(tmp_path / "p"), runner="wine", ntsync=True, vkd3d=True, sandbox_enabled=False)
    spec_warn = build_launch_spec(e_warn, exe, caps_no_nt)
    assert any("ntsync" in w.lower() for w in spec_warn.warnings)
    assert any("vkd3d" in w.lower() for w in spec_warn.warnings)


def test_discrete_gpu_nvidia_amd_and_user_override(tmp_path: Path):
    exe = tmp_path / "game.exe"
    exe.write_bytes(b"MZ")

    # NVIDIA PRIME Render Offload
    caps_nv = SystemCapabilities(
        wine="/usr/bin/wine",
        has_discrete_gpu=True,
        discrete_gpu_vendor="nvidia",
        discrete_gpu_pci_id="10de:28e0",
    )
    e_nv = AppEntry(id="nv", name="NV", source_path=str(exe), prefix_path=str(tmp_path / "p"), use_discrete_gpu=True, sandbox_enabled=False)
    spec_nv = build_launch_spec(e_nv, exe, caps_nv)
    assert spec_nv.env["__NV_PRIME_RENDER_OFFLOAD"] == "1"
    assert spec_nv.env["__GLX_VENDOR_LIBRARY_NAME"] == "nvidia"
    assert spec_nv.env["__VK_LAYER_NV_optimus"] == "NVIDIA_only"
    assert spec_nv.env["DRI_PRIME"] == "1"

    # AMD Hybrid Laptop + user env_vars override
    caps_amd = SystemCapabilities(
        wine="/usr/bin/wine",
        has_discrete_gpu=True,
        discrete_gpu_vendor="amd",
        discrete_gpu_pci_id="1002:7480",
    )
    e_amd = AppEntry(
        id="amd",
        name="AMD",
        source_path=str(exe),
        prefix_path=str(tmp_path / "p"),
        use_discrete_gpu=True,
        env_vars={"DRI_PRIME": "0"},
        sandbox_enabled=False,
    )
    spec_amd = build_launch_spec(e_amd, exe, caps_amd)
    assert spec_amd.env["MESA_VK_DEVICE_SELECT"] == "1002:7480!"
    assert spec_amd.env["DRI_PRIME"] == "0"  # user override wins


def test_hdr_native_wayland_vs_gamescope_no_wayland_conflict(tmp_path: Path):
    exe = tmp_path / "game.exe"
    exe.write_bytes(b"MZ")
    caps = SystemCapabilities(
        wine="/usr/bin/wine",
        umu_run="/usr/bin/umu-run",
        gamescope="/usr/bin/gamescope",
        proton_paths=["/opt/GE-Proton10"],
        wayland_session=True,
    )

    # Native Wayland HDR (no Gamescope) -> sets PROTON_ENABLE_WAYLAND=1 + PROTON_ENABLE_HDR=1
    e_wl = AppEntry(id="h1", name="H1", source_path=str(exe), prefix_path=str(tmp_path / "p"), runner="umu", hdr=True, gamescope=False, sandbox_enabled=False)
    spec_wl = build_launch_spec(e_wl, exe, caps)
    assert spec_wl.env["DXVK_HDR"] == "1"
    assert spec_wl.env["ENABLE_HDR_WSI"] == "1"
    assert spec_wl.env["PROTON_ENABLE_HDR"] == "1"
    assert spec_wl.env["PROTON_ENABLE_WAYLAND"] == "1"

    # Gamescope + HDR -> injects --hdr-enabled once and MUST NOT set PROTON_ENABLE_WAYLAND
    e_gs = AppEntry(
        id="h2",
        name="H2",
        source_path=str(exe),
        prefix_path=str(tmp_path / "p"),
        runner="umu",
        hdr=True,
        gamescope=True,
        gamescope_args=["-f", "-W", "2560", "-H", "1440"],
        sandbox_enabled=False,
    )
    spec_gs = build_launch_spec(e_gs, exe, caps)
    assert spec_gs.argv.count("--hdr-enabled") == 1
    assert spec_gs.env["PROTON_ENABLE_HDR"] == "1"
    assert "PROTON_ENABLE_WAYLAND" not in spec_gs.env

    # Already has --hdr-enabled -> do not duplicate
    e_gs_dup = AppEntry(
        id="h3",
        name="H3",
        source_path=str(exe),
        prefix_path=str(tmp_path / "p"),
        runner="umu",
        hdr=True,
        gamescope=True,
        gamescope_args=["-f", "--hdr-enabled"],
        sandbox_enabled=False,
    )
    spec_dup = build_launch_spec(e_gs_dup, exe, caps)
    assert spec_dup.argv.count("--hdr-enabled") == 1

    # Pure X11 without Gamescope -> warns
    caps_x11 = SystemCapabilities(wine="/usr/bin/wine", wayland_session=False)
    e_x11 = AppEntry(id="h4", name="H4", source_path=str(exe), prefix_path=str(tmp_path / "p"), runner="wine", hdr=True, sandbox_enabled=False)
    spec_x11 = build_launch_spec(e_x11, exe, caps_x11)
    assert any("hdr" in w.lower() for w in spec_x11.warnings)


def test_umu_network_isolation_and_bypass_pressure_vessel(tmp_path: Path):
    from exdex_runner.sandbox import apply_sandbox_profile

    proton_dir = tmp_path / "GE-Proton10"
    proton_dir.mkdir()
    proton_script = proton_dir / "proton"
    proton_script.write_text("#!/bin/sh\n", encoding="utf-8")

    pfx = tmp_path / "pfx"
    exe = pfx / "drive_c" / "Game" / "Game.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"MZ")

    caps = SystemCapabilities(
        wine="/usr/bin/wine",
        umu_run="/usr/bin/umu-run",
        bwrap="/usr/bin/bwrap",
        unshare="/usr/bin/unshare",
        proton_paths=[str(proton_dir)],
    )

    # Case 1: umu with allow_network=False (pressure-vessel kept) -> unshare --net + UMU_RUNTIME_UPDATE=0
    cfg_net_off = apply_sandbox_profile("standard")
    cfg_net_off.allow_network = False
    e_net_off = AppEntry(
        id="u1",
        name="U1",
        source_path=str(exe),
        prefix_path=str(pfx),
        runner="umu",
        sandbox_config=cfg_net_off.to_dict(),
    )
    spec_net = build_launch_spec(e_net_off, exe, caps)
    assert spec_net.argv[:5] == ["/usr/bin/unshare", "--user", "--map-current-user", "--net", "--"]
    assert "/usr/bin/umu-run" in spec_net.argv
    assert spec_net.env["UMU_RUNTIME_UPDATE"] == "0"
    assert spec_net.env["PRESSURE_VESSEL_SHARE_HOME"] == "0"

    # Case 2: umu Maximum profile (bypass_pressure_vessel=True) -> direct proton run inside bwrap
    e_max = AppEntry(
        id="u2",
        name="U2",
        source_path=str(exe),
        prefix_path=str(pfx),
        runner="umu",
        sandbox_config=apply_sandbox_profile("maximum").to_dict(),
    )
    spec_max = build_launch_spec(e_max, exe, caps)
    assert spec_max.argv[0] == "/usr/bin/bwrap"
    assert "--unshare-net" in spec_max.argv
    assert "--cap-drop" in spec_max.argv
    assert str(proton_script) in spec_max.argv
    assert "run" in spec_max.argv
    assert r"C:\Game\Game.exe" in spec_max.argv
    assert spec_max.env["STEAM_COMPAT_DATA_PATH"] == str(pfx)
    assert "/usr/bin/umu-run" not in spec_max.argv

    # Case 3: bypass_pressure_vessel=True without local Proton -> graceful fallback + warning
    caps_no_proton = SystemCapabilities(
        wine="/usr/bin/wine",
        umu_run="/usr/bin/umu-run",
        bwrap="/usr/bin/bwrap",
        unshare="/usr/bin/unshare",
        proton_paths=[],
    )
    spec_fb = build_launch_spec(e_max, exe, caps_no_proton)
    assert "/usr/bin/umu-run" in spec_fb.argv
    assert any("pressure-vessel" in w.lower() for w in spec_fb.warnings)
