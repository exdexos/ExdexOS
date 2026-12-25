"""Unit tests for exdex_runner.sandbox (presets, Z: drive, C:\\ translation, bwrap, pressure-vessel)."""

from __future__ import annotations

from pathlib import Path

from exdex_runner.models import AppEntry, GlobalSettings
from exdex_runner.sandbox import (
    SandboxConfig,
    SandboxPathShare,
    apply_pressure_vessel_sandbox,
    apply_sandbox_profile,
    build_bwrap_args,
    configure_z_drive,
    resolve_user_dir,
    resolve_wine_launch_target,
)


def test_sandbox_presets_and_roundtrip():
    off = apply_sandbox_profile("off")
    assert off.is_enabled is False
    assert off.isolate_home is False
    assert off.disable_z_drive is False

    low = apply_sandbox_profile("low")
    assert low.is_enabled is True
    assert low.isolate_home is True
    assert low.disable_z_drive is False
    assert low.allow_network is True
    assert low.minimal_dev is False
    assert low.private_tmp is False

    std = apply_sandbox_profile("standard")
    assert std.disable_z_drive is True
    assert std.allow_network is True
    assert std.allow_gpu is True
    assert std.allow_input_devices is True
    assert std.minimal_dev is True
    assert std.private_tmp is True
    assert std.isolate_namespaces is True
    assert std.isolate_ipc is False
    assert std.bypass_pressure_vessel is False

    mx = apply_sandbox_profile("maximum")
    assert mx.disable_z_drive is True
    assert mx.allow_network is False
    assert mx.allow_gpu is True
    assert mx.allow_input_devices is False
    assert mx.allow_webcam_usb is False
    assert mx.private_tmp is True
    assert mx.isolate_namespaces is True
    assert mx.isolate_ipc is True
    assert mx.minimal_dev is True
    assert mx.bypass_pressure_vessel is True

    # Serialization round-trip
    mx.shared_user_dirs = ["Downloads"]
    mx.shared_paths = [SandboxPathShare("/data/ro", "ro"), SandboxPathShare("/data/rw", "rw")]
    restored = SandboxConfig.from_dict(mx.to_dict())
    assert restored == mx


def test_legacy_entry_and_settings_sandbox_migration():
    legacy_on = AppEntry(
        id="a1",
        name="A",
        source_path="/tmp/a.exe",
        prefix_path="/tmp/p",
        sandbox_enabled=True,
        sandbox_extra_paths=["/home/u/Saves"],
    )
    cfg = legacy_on.resolved_sandbox_config()
    assert cfg.profile == "standard"
    assert cfg.shared_paths == [SandboxPathShare("/home/u/Saves", "rw")]

    legacy_off = AppEntry(id="a2", name="A2", source_path="/tmp/a.exe", prefix_path="/tmp/p", sandbox_enabled=False)
    assert legacy_off.resolved_sandbox_config().profile == "off"

    s_off = GlobalSettings(default_sandbox_enabled=False)
    assert s_off.default_sandbox_profile == "off"
    s_max = GlobalSettings(default_sandbox_profile="maximum")
    assert s_max.default_sandbox_enabled is True
    s_prof_off = GlobalSettings(default_sandbox_profile="off")
    assert s_prof_off.default_sandbox_enabled is False


def test_configure_z_drive_removes_and_restores_symlink(tmp_path: Path):
    pfx = tmp_path / "pfx"
    (pfx / "drive_c").mkdir(parents=True)
    dos = pfx / "dosdevices"
    dos.mkdir()
    (dos / "z:").symlink_to("/")

    configure_z_drive(pfx, disable_z_drive=True)
    assert not (dos / "z:").exists() and not (dos / "z:").is_symlink()
    assert (dos / "c:").is_symlink()

    configure_z_drive(pfx, disable_z_drive=False)
    assert (dos / "z:").is_symlink()
    assert str((dos / "z:").readlink()) == "/"


def test_resolve_wine_launch_target_drive_c_and_external_staging(tmp_path: Path):
    pfx = tmp_path / "pfx"
    inside = pfx / "drive_c" / "Program Files" / "Cool" / "Cool.exe"
    inside.parent.mkdir(parents=True)
    inside.write_bytes(b"MZ")

    res_in = resolve_wine_launch_target(inside, pfx, disable_z_drive=True, bwrap_mode=True)
    assert res_in.launch_arg == r"C:\Program Files\Cool\Cool.exe"
    assert res_in.stage_ro_bind is None

    # External exe in safe folder under bwrap -> RO bind parent dir into drive_c/ExdexStage
    ext_dir = tmp_path / "DownloadsApp"
    ext_dir.mkdir()
    ext_exe = ext_dir / "Game.exe"
    ext_exe.write_bytes(b"MZ")

    res_bwrap = resolve_wine_launch_target(ext_exe, pfx, disable_z_drive=True, bwrap_mode=True, create_stage_dirs=True)
    assert res_bwrap.launch_arg == r"C:\ExdexStage\Game.exe"
    assert res_bwrap.stage_ro_bind == (ext_dir, pfx / "drive_c" / "ExdexStage")
    assert (pfx / "drive_c" / "ExdexStage").is_dir()

    # External exe under non-bwrap (umu) -> staged copy inside drive_c/ExdexStage
    res_umu = resolve_wine_launch_target(ext_exe, pfx, disable_z_drive=True, bwrap_mode=False, create_stage_dirs=True)
    assert res_umu.launch_arg == r"C:\ExdexStage\Game.exe"
    assert res_umu.staged_copy == pfx / "drive_c" / "ExdexStage" / "Game.exe"
    assert res_umu.staged_copy.is_file()


def test_resolve_user_dir_respects_localized_xdg_user_dirs(tmp_path: Path):
    cfg = tmp_path / "cfg"
    cfg.mkdir()
    (cfg / "user-dirs.dirs").write_text('XDG_DOWNLOAD_DIR="$HOME/İndirilenler"\n', encoding="utf-8")
    resolved = resolve_user_dir("Downloads", env={"HOME": str(tmp_path), "XDG_CONFIG_HOME": str(cfg)})
    assert resolved == tmp_path / "İndirilenler"


def test_build_bwrap_args_standard_maximum_and_low_profiles(tmp_path: Path):
    fake_dev = tmp_path / "dev"
    (fake_dev / "dri").mkdir(parents=True)
    (fake_dev / "input").mkdir(parents=True)
    (fake_dev / "bus" / "usb").mkdir(parents=True)
    (fake_dev / "ntsync").write_text("")
    (fake_dev / "nvidia0").write_text("")
    (fake_dev / "video0").write_text("")

    rt_dir = tmp_path / "run"
    rt_dir.mkdir()
    (rt_dir / "wayland-0").write_text("")
    (rt_dir / "pipewire-0").write_text("")
    (rt_dir / "bus").write_text("")

    pfx = tmp_path / "pfx"
    pfx.mkdir()
    exe = pfx / "drive_c" / "App.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"MZ")

    ro_dir = tmp_path / "ReadOnlyData"
    rw_dir = tmp_path / "Saves"
    ro_dir.mkdir()
    rw_dir.mkdir()

    # Maximum profile: no network, IPC isolated, minimal /dev with GPU only (no input/webcam), private /tmp, RO/RW shares
    mx = apply_sandbox_profile("maximum")
    mx.shared_paths = [SandboxPathShare(str(ro_dir), "ro"), SandboxPathShare(str(rw_dir), "rw")]
    argv_mx = build_bwrap_args(
        bwrap_bin="/usr/bin/bwrap",
        config=mx,
        prefix_path=pfx,
        target_path=exe,
        sandbox_home=pfx / "sandbox_home",
        cwd=exe.parent,
        dev_root=fake_dev,
        runtime_dir=rt_dir,
        env={"XDG_RUNTIME_DIR": str(rt_dir)},
    )
    assert "--unshare-net" in argv_mx
    assert "--unshare-pid" in argv_mx
    assert "--unshare-uts" in argv_mx
    assert "--unshare-ipc" in argv_mx
    assert "--cap-drop" in argv_mx and "ALL" in argv_mx
    assert "--new-session" in argv_mx
    assert "--tmpfs" in argv_mx
    assert "--dev" in argv_mx
    # GPU nodes bound, input/webcam NOT bound
    dev_binds = [(argv_mx[i + 1], argv_mx[i + 2]) for i, tok in enumerate(argv_mx) if tok == "--dev-bind"]
    assert (str(fake_dev / "dri"), str(fake_dev / "dri")) in dev_binds
    assert (str(fake_dev / "nvidia0"), str(fake_dev / "nvidia0")) in dev_binds
    assert (str(fake_dev / "ntsync"), str(fake_dev / "ntsync")) in dev_binds
    assert (str(fake_dev / "input"), str(fake_dev / "input")) not in dev_binds
    assert (str(fake_dev / "video0"), str(fake_dev / "video0")) not in dev_binds
    # Display & audio sockets bound, D-Bus NOT bound
    binds = [(argv_mx[i + 1], argv_mx[i + 2]) for i, tok in enumerate(argv_mx) if tok == "--bind"]
    ro_binds = [(argv_mx[i + 1], argv_mx[i + 2]) for i, tok in enumerate(argv_mx) if tok == "--ro-bind"]
    assert (str(rt_dir / "wayland-0"), str(rt_dir / "wayland-0")) in binds
    assert (str(rt_dir / "pipewire-0"), str(rt_dir / "pipewire-0")) in binds
    assert (str(rt_dir / "bus"), str(rt_dir / "bus")) not in binds
    assert (str(ro_dir), str(ro_dir)) in ro_binds
    assert (str(rw_dir), str(rw_dir)) in binds

    # Low profile: full /dev, host /tmp, no --unshare-net, no --unshare-pid
    low = apply_sandbox_profile("low")
    argv_low = build_bwrap_args(
        bwrap_bin="/usr/bin/bwrap",
        config=low,
        prefix_path=pfx,
        target_path=exe,
        sandbox_home=pfx / "sandbox_home",
        cwd=exe.parent,
        dev_root=fake_dev,
        runtime_dir=rt_dir,
        env={"XDG_RUNTIME_DIR": str(rt_dir)},
    )
    assert "--unshare-net" not in argv_low
    assert "--unshare-pid" not in argv_low
    assert "--tmpfs" not in argv_low
    assert ("/dev", "/dev") in [(argv_low[i + 1], argv_low[i + 2]) for i, tok in enumerate(argv_low) if tok == "--dev-bind"]


def test_apply_pressure_vessel_sandbox_sets_home_pid_and_ro_rw_shares(tmp_path: Path):
    ro = tmp_path / "ro"
    rw = tmp_path / "rw"
    ro.mkdir()
    rw.mkdir()
    cfg = apply_sandbox_profile("standard")
    cfg.shared_paths = [SandboxPathShare(str(ro), "ro"), SandboxPathShare(str(rw), "rw")]

    env: dict[str, str] = {}
    apply_pressure_vessel_sandbox(env, cfg, tmp_path / "sandbox_home")
    assert env["PRESSURE_VESSEL_SHARE_HOME"] == "0"
    assert env["PRESSURE_VESSEL_HOME"] == str(tmp_path / "sandbox_home")
    assert env["PRESSURE_VESSEL_SHARE_PID"] == "0"
    assert env["PRESSURE_VESSEL_FILESYSTEMS_RO"] == str(ro)
    assert env["PRESSURE_VESSEL_FILESYSTEMS_RW"] == str(rw)
