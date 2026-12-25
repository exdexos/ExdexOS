"""Dual-runner (Wine + umu-run/Proton) command builder, sandboxing, and launcher."""

from __future__ import annotations

import os
import secrets
import shutil
import subprocess
from dataclasses import dataclass, field, replace
from pathlib import Path

from exdex_runner.integration import configure_wine_dxvk, harden_prefix_user_dirs
from exdex_runner.models import AppEntry, SystemCapabilities
from exdex_runner.paths import ExdexPaths
from exdex_runner.sandbox import (
    apply_pressure_vessel_sandbox,
    build_bwrap_args,
    configure_z_drive,
    is_subpath,
    is_unsafe_ro_dir,
    resolve_wine_launch_target,
)


@dataclass
class LaunchSpec:
    """Fully resolved command, environment, and metadata for a single Windows launch."""

    argv: list[str]
    env: dict[str, str]
    cwd: Path
    effective_runner: str
    warnings: list[str] = field(default_factory=list)
    needs_proton_download: bool = False


def _format_dll_overrides(overrides: dict[str, str]) -> str:
    merged = {"winemenubuilder.exe": "d", **overrides}
    return ";".join(f"{dll}={mode}" for dll, mode in merged.items() if dll and mode)


def _resolve_wine_sibling_tool(wine_binary: str | None, tool: str) -> str | None:
    """Prefer a Wine helper tool (wineboot/winecfg/wineserver) next to a custom wine binary."""
    if wine_binary:
        sibling = Path(wine_binary).expanduser().parent / tool
        if sibling.is_file():
            return str(sibling)
    return shutil.which(tool)


def _wine_runner_ro_bind_path(
    wine_binary: str | None,
    prefix_path: Path,
    runtime_dir: Path | None,
) -> Path | None:
    """Return a safe read-only root to bind into bwrap for non-system Wine builds."""
    if not wine_binary:
        return None
    bin_path = Path(wine_binary).expanduser()
    if not bin_path.exists():
        return None
    for sys_dir in ("/usr", "/lib", "/lib64", "/bin", "/sbin"):
        sys_path = Path(sys_dir)
        if sys_path.exists() and is_subpath(bin_path, sys_path):
            return None
    parent = bin_path.parent
    if parent.name == "bin":
        grandparent = parent.parent
        if grandparent.name == "files":
            candidate = grandparent.parent
        else:
            candidate = grandparent
    else:
        candidate = parent
    if not is_unsafe_ro_dir(candidate, prefix_path, runtime_dir):
        return candidate
    return bin_path


def build_launch_spec(
    entry: AppEntry,
    target_path: Path,
    capabilities: SystemCapabilities,
    is_msi: bool = False,
    extra_dll_overrides: dict[str, str] | None = None,
    die_with_parent: bool = False,
) -> LaunchSpec:
    """Build exact argv and environment for launching *target_path* using *entry*."""
    prefix_path = Path(entry.prefix_path)
    sandbox_home = prefix_path / "sandbox_home"
    cwd = Path(entry.working_dir) if entry.working_dir else target_path.parent
    warnings: list[str] = []
    needs_proton_download = False

    requested_runner = entry.runner
    effective_runner = requested_runner
    if requested_runner == "umu" and not capabilities.umu_run:
        warnings.append("umu-run not found on PATH; falling back to wine.")
        effective_runner = "wine"

    env = dict(os.environ)
    host_home = Path(env.get("HOME") or Path.home())
    env["WINEPREFIX"] = str(prefix_path)
    env["WINEARCH"] = "win64" if effective_runner == "umu" else entry.wine_arch

    combined_overrides = dict(entry.dll_overrides)
    if extra_dll_overrides:
        combined_overrides.update(extra_dll_overrides)
    env["WINEDLLOVERRIDES"] = _format_dll_overrides(combined_overrides)

    env["WINEESYNC"] = "1" if entry.esync else "0"
    env["WINEFSYNC"] = "1" if entry.fsync else "0"
    if capabilities.ntsync_available:
        if entry.ntsync:
            env["WINENTSYNC"] = "1"
            env.pop("WINE_DISABLE_NTSYNC", None)
            if effective_runner == "umu":
                env["PROTON_USE_NTSYNC"] = "1"
                env.pop("PROTON_NO_NTSYNC", None)
        else:
            env["WINENTSYNC"] = "0"
            if effective_runner == "umu":
                env["PROTON_NO_NTSYNC"] = "1"
                env.pop("PROTON_USE_NTSYNC", None)
            else:
                env["WINE_DISABLE_NTSYNC"] = "1"
    else:
        env.pop("WINENTSYNC", None)
        env.pop("PROTON_USE_NTSYNC", None)
        env.pop("WINE_DISABLE_NTSYNC", None)
        env.pop("PROTON_NO_NTSYNC", None)
        if entry.ntsync:
            warnings.append(
                "NTSync enabled but /dev/ntsync is not available on this kernel; skipped."
            )

    if effective_runner == "wine" and entry.vkd3d and not capabilities.vkd3d_dir:
        warnings.append(
            "VKD3D-Proton enabled but no system vkd3d-proton installation was found; "
            "install vkd3d-proton-bin or switch runner to Proton."
        )

    sandbox_cfg = entry.resolved_sandbox_config()
    runtime_dir_str = env.get("XDG_RUNTIME_DIR")
    runtime_dir = Path(runtime_dir_str) if runtime_dir_str else None

    if effective_runner == "umu":
        umu_bin = capabilities.umu_run or "umu-run"
        discovered_protons = capabilities.resolved_proton_runtimes()
        proton_path = entry.proton_path or (
            discovered_protons[0].path if discovered_protons else None
        )
        if proton_path:
            env["PROTONPATH"] = proton_path
        else:
            needs_proton_download = True
        env.setdefault("GAMEID", "0")
        if not entry.dxvk:
            env["PROTON_USE_WINED3D"] = "1"
        else:
            env.pop("PROTON_USE_WINED3D", None)
        if not entry.vkd3d:
            env["PROTON_NO_D3D12"] = "1"
        else:
            env.pop("PROTON_NO_D3D12", None)

        proton_script = Path(proton_path) / "proton" if proton_path else None
        can_bypass_pv = (
            sandbox_cfg.is_enabled
            and sandbox_cfg.bypass_pressure_vessel
            and bool(capabilities.bwrap)
            and proton_script is not None
            and proton_script.is_file()
        )
        if sandbox_cfg.is_enabled and sandbox_cfg.bypass_pressure_vessel and not can_bypass_pv:
            warnings.append(
                "Bypass pressure-vessel requested, but local Proton or bwrap was not found; "
                "falling back to customized pressure-vessel."
            )

        if can_bypass_pv and proton_script is not None and proton_path is not None and capabilities.bwrap:
            resolved_target = resolve_wine_launch_target(
                target_path=target_path,
                prefix_path=prefix_path,
                disable_z_drive=sandbox_cfg.disable_z_drive,
                bwrap_mode=True,
                runtime_dir=runtime_dir,
            )
            env["STEAM_COMPAT_DATA_PATH"] = str(prefix_path)
            env["STEAM_COMPAT_CLIENT_INSTALL_PATH"] = str(sandbox_home / ".steam")
            if is_msi:
                inner_cmd = [str(proton_script), "run", "msiexec", "/i", resolved_target.launch_arg, *entry.extra_args]
            else:
                inner_cmd = [str(proton_script), "run", resolved_target.launch_arg, *entry.extra_args]
            bwrap_prefix = build_bwrap_args(
                bwrap_bin=capabilities.bwrap,
                config=sandbox_cfg,
                prefix_path=prefix_path,
                target_path=target_path,
                sandbox_home=sandbox_home,
                cwd=cwd,
                die_with_parent=die_with_parent,
                extra_ro_roots=(Path(proton_path),),
                stage_ro_bind=resolved_target.stage_ro_bind,
                runtime_dir=runtime_dir,
                env=env,
            )
            core_cmd = bwrap_prefix + inner_cmd
        else:
            resolved_target = resolve_wine_launch_target(
                target_path=target_path,
                prefix_path=prefix_path,
                disable_z_drive=sandbox_cfg.is_enabled and sandbox_cfg.disable_z_drive,
                bwrap_mode=False,
                runtime_dir=runtime_dir,
            )
            if sandbox_cfg.is_enabled:
                # Preserve host XDG_DATA_HOME / XDG_CACHE_HOME so umu-run shares its runtime/Proton cache
                env.setdefault("XDG_DATA_HOME", str(host_home / ".local" / "share"))
                env.setdefault("XDG_CACHE_HOME", str(host_home / ".cache"))
                apply_pressure_vessel_sandbox(env, sandbox_cfg, sandbox_home, env_source=env)

            if is_msi:
                core_cmd = [umu_bin, "msiexec", "/i", resolved_target.launch_arg, *entry.extra_args]
            else:
                core_cmd = [umu_bin, resolved_target.launch_arg, *entry.extra_args]

            if sandbox_cfg.is_enabled and not sandbox_cfg.allow_network:
                if capabilities.unshare:
                    env["UMU_RUNTIME_UPDATE"] = "0"
                    core_cmd = [
                        capabilities.unshare,
                        "--user",
                        "--map-current-user",
                        "--net",
                        "--",
                        *core_cmd,
                    ]
                else:
                    warnings.append(
                        "Network isolation requested on umu-run, but 'unshare' binary was not found."
                    )
    else:
        wine_bin = entry.wine_binary or capabilities.wine or "wine"
        use_bwrap = sandbox_cfg.is_enabled and bool(capabilities.bwrap)
        resolved_target = resolve_wine_launch_target(
            target_path=target_path,
            prefix_path=prefix_path,
            disable_z_drive=sandbox_cfg.is_enabled and sandbox_cfg.disable_z_drive,
            bwrap_mode=use_bwrap,
            runtime_dir=runtime_dir,
        )
        if is_msi:
            core_cmd = [wine_bin, "msiexec", "/i", resolved_target.launch_arg, *entry.extra_args]
        elif entry.virtual_desktop:
            core_cmd = [
                wine_bin,
                "explorer",
                f"/desktop=Exdex,{entry.virtual_desktop}",
                resolved_target.launch_arg,
                *entry.extra_args,
            ]
        else:
            core_cmd = [wine_bin, resolved_target.launch_arg, *entry.extra_args]

        if sandbox_cfg.is_enabled:
            if capabilities.bwrap:
                wine_ro = _wine_runner_ro_bind_path(wine_bin, prefix_path, runtime_dir)
                extra_ro = (wine_ro,) if wine_ro is not None else ()
                core_cmd = (
                    build_bwrap_args(
                        bwrap_bin=capabilities.bwrap,
                        config=sandbox_cfg,
                        prefix_path=prefix_path,
                        target_path=target_path,
                        sandbox_home=sandbox_home,
                        cwd=cwd,
                        die_with_parent=die_with_parent,
                        extra_ro_roots=extra_ro,
                        stage_ro_bind=resolved_target.stage_ro_bind,
                        runtime_dir=runtime_dir,
                        env=env,
                    )
                    + core_cmd
                )
            else:
                if sandbox_cfg.isolate_home:
                    env["HOME"] = str(sandbox_home)
                warnings.append(
                    "bubblewrap (bwrap) not found; running with isolated HOME only (no mount sandbox)."
                )

    # Discrete GPU offload (hybrid laptops)
    if entry.use_discrete_gpu:
        if capabilities.discrete_gpu_vendor == "nvidia":
            env["__NV_PRIME_RENDER_OFFLOAD"] = "1"
            env["__NV_PRIME_RENDER_OFFLOAD_PROVIDER"] = "NVIDIA-G0"
            env["__GLX_VENDOR_LIBRARY_NAME"] = "nvidia"
            env["__VK_LAYER_NV_optimus"] = "NVIDIA_only"
            env["DRI_PRIME"] = "1"
        elif capabilities.discrete_gpu_vendor == "amd":
            env["DRI_PRIME"] = "1"
            if capabilities.discrete_gpu_pci_id:
                env["MESA_VK_DEVICE_SELECT"] = f"{capabilities.discrete_gpu_pci_id}!"
        else:
            env["DRI_PRIME"] = "1"
            if not capabilities.has_discrete_gpu:
                warnings.append(
                    "Use discrete GPU enabled but no secondary/discrete GPU was detected; applying DRI_PRIME=1."
                )

    # HDR support (Gamescope --hdr-enabled vs native KDE Plasma Wayland HDR)
    gamescope_active = bool(entry.gamescope and capabilities.gamescope)
    effective_gamescope_args = list(entry.gamescope_args)
    if entry.hdr:
        env["DXVK_HDR"] = "1"
        env["ENABLE_HDR_WSI"] = "1"
        if gamescope_active:
            if "--hdr-enabled" not in effective_gamescope_args:
                effective_gamescope_args.append("--hdr-enabled")
            if effective_runner == "umu":
                env["PROTON_ENABLE_HDR"] = "1"
                env.pop("PROTON_ENABLE_WAYLAND", None)
        else:
            if effective_runner == "umu":
                env["PROTON_ENABLE_WAYLAND"] = "1"
                env["PROTON_ENABLE_HDR"] = "1"
            elif capabilities.wayland_session:
                warnings.append(
                    "HDR enabled on plain Wine without Gamescope; switch to Proton (umu-run) or enable Gamescope for best HDR support."
                )
            if not capabilities.wayland_session:
                warnings.append(
                    "HDR enabled without Wayland or Gamescope; HDR requires KDE Plasma Wayland or Gamescope."
                )

    # Apply custom user env vars last so user explicitly wins
    for key, value in entry.env_vars.items():
        if key:
            env[key] = value

    # Apply performance wrappers outer-to-inner: gamescope -> gamemoderun -> mangohud -> core_cmd
    argv = list(core_cmd)
    if entry.mangohud:
        if capabilities.mangohud:
            argv = [capabilities.mangohud, *argv]
        else:
            warnings.append("MangoHud enabled but mangohud binary not found; skipped.")
    if entry.gamemode:
        if capabilities.gamemode:
            argv = [capabilities.gamemode, *argv]
        else:
            warnings.append("GameMode enabled but gamemoderun binary not found; skipped.")
    if entry.gamescope:
        if capabilities.gamescope:
            argv = [capabilities.gamescope, *effective_gamescope_args, "--", *argv]
        else:
            warnings.append("Gamescope enabled but gamescope binary not found; skipped.")

    return LaunchSpec(
        argv=argv,
        env=env,
        cwd=cwd,
        effective_runner=effective_runner,
        warnings=warnings,
        needs_proton_download=needs_proton_download,
    )


def _prepare_prefix_dirs(prefix_path: Path, sandbox_enabled: bool) -> None:
    prefix_path.mkdir(parents=True, exist_ok=True)
    if sandbox_enabled:
        (prefix_path / "sandbox_home").mkdir(parents=True, exist_ok=True)
        harden_prefix_user_dirs(prefix_path)


def _ensure_wine_prefix_initialized(
    prefix_path: Path,
    entry: AppEntry,
    capabilities: SystemCapabilities,
) -> None:
    """Initialize a fresh plain-Wine prefix and apply requested Windows version."""
    sys32 = prefix_path / "drive_c" / "windows" / "system32"
    base_env = dict(os.environ)
    base_env["WINEPREFIX"] = str(prefix_path)
    base_env["WINEARCH"] = entry.wine_arch
    base_env["WINEDLLOVERRIDES"] = "winemenubuilder.exe=d"
    if entry.sandbox_enabled:
        base_env["HOME"] = str(prefix_path / "sandbox_home")

    if not sys32.is_dir():
        wineboot = _resolve_wine_sibling_tool(entry.wine_binary, "wineboot")
        if wineboot:
            subprocess.run([wineboot, "-u"], env=base_env, check=False, capture_output=True)
            if entry.sandbox_enabled:
                harden_prefix_user_dirs(prefix_path)

    # Apply Windows version if changed since last tracked value
    ver_marker = prefix_path / ".exdex-winver"
    recorded = ver_marker.read_text(encoding="utf-8").strip() if ver_marker.exists() else ""
    if entry.windows_version and recorded != entry.windows_version and sys32.is_dir():
        winecfg = _resolve_wine_sibling_tool(entry.wine_binary, "winecfg")
        if winecfg:
            subprocess.run(
                [winecfg, "-v", entry.windows_version],
                env=base_env,
                check=False,
                capture_output=True,
            )
            ver_marker.write_text(entry.windows_version + "\n", encoding="utf-8")


def _wait_for_wineserver(
    prefix_path: Path,
    env: dict[str, str],
    wine_binary: str | None = None,
) -> None:
    wineserver = _resolve_wine_sibling_tool(wine_binary, "wineserver")
    if wineserver:
        subprocess.run([wineserver, "-w"], env=env, check=False, capture_output=True)


def launch_app(
    entry: AppEntry,
    target_path: Path,
    paths: ExdexPaths,
    capabilities: SystemCapabilities,
    wait: bool = False,
    is_msi: bool = False,
) -> subprocess.Popen | int:
    """Launch *target_path* inside *entry*'s prefix, logging output to ``paths.logs_dir``."""
    paths.ensure_dirs()
    prefix_path = Path(entry.prefix_path)
    sandbox_cfg = entry.resolved_sandbox_config()
    _prepare_prefix_dirs(prefix_path, sandbox_cfg.is_enabled and sandbox_cfg.isolate_home)

    # Resolve effective runner first so umu->wine fallback gets Wine DXVK/prefix init too
    effective_runner = "wine" if (entry.runner == "umu" and not capabilities.umu_run) else entry.runner
    dxvk_overrides: dict[str, str] = {}
    if effective_runner == "wine":
        if entry.dxvk or entry.vkd3d or entry.windows_version or (sandbox_cfg.is_enabled and sandbox_cfg.disable_z_drive):
            _ensure_wine_prefix_initialized(prefix_path, entry, capabilities)
        dxvk_overrides = configure_wine_dxvk(
            prefix_path,
            entry.dxvk,
            entry.vkd3d,
            capabilities,
            wine_arch=entry.wine_arch,
        )

    # Apply Z: drive policy and prepare any ExdexStage mountpoint / staged copy
    configure_z_drive(prefix_path, sandbox_cfg.is_enabled and sandbox_cfg.disable_z_drive)
    if sandbox_cfg.is_enabled and sandbox_cfg.disable_z_drive:
        use_bwrap = (effective_runner == "wine" and bool(capabilities.bwrap)) or (
            effective_runner == "umu" and sandbox_cfg.bypass_pressure_vessel and bool(capabilities.bwrap)
        )
        resolve_wine_launch_target(
            target_path=target_path,
            prefix_path=prefix_path,
            disable_z_drive=True,
            bwrap_mode=use_bwrap,
            create_stage_dirs=True,
        )

    spec = build_launch_spec(
        entry=entry,
        target_path=target_path,
        capabilities=capabilities,
        is_msi=is_msi,
        extra_dll_overrides=dxvk_overrides,
        die_with_parent=wait,
    )

    log_path = paths.logs_dir / f"{entry.id}.log"
    log_handle = log_path.open("w", encoding="utf-8", errors="replace")
    if spec.warnings:
        for warning in spec.warnings:
            log_handle.write(f"[ExdexOS warning] {warning}\n")
        log_handle.flush()

    try:
        proc = subprocess.Popen(
            spec.argv,
            env=spec.env,
            cwd=str(spec.cwd) if spec.cwd.exists() else None,
            stdout=log_handle,
            stderr=subprocess.STDOUT,
            start_new_session=not wait,
        )
    except Exception:
        log_handle.close()
        raise

    if not wait:
        log_handle.close()
        return proc

    try:
        rc = proc.wait()
        if spec.effective_runner == "wine":
            _wait_for_wineserver(prefix_path, spec.env, wine_binary=entry.wine_binary)
        if entry.sandbox_enabled:
            harden_prefix_user_dirs(prefix_path)
        return rc
    finally:
        log_handle.close()


def launch_ephemeral(
    target_path: Path,
    profile_entry: AppEntry,
    paths: ExdexPaths,
    capabilities: SystemCapabilities,
    is_msi: bool = False,
) -> int:
    """Launch *target_path* in an ephemeral temporary prefix and always delete it on exit."""
    paths.ensure_dirs()
    run_id = f"tmp-{secrets.token_hex(4)}"
    tmp_prefix = paths.tmp_prefixes_dir / run_id
    tmp_entry = replace(profile_entry, id=run_id, prefix_path=str(tmp_prefix))
    try:
        rc = launch_app(
            entry=tmp_entry,
            target_path=target_path,
            paths=paths,
            capabilities=capabilities,
            wait=True,
            is_msi=is_msi,
        )
        return int(rc)
    finally:
        if tmp_prefix.exists():
            shutil.rmtree(tmp_prefix, ignore_errors=True)
        (paths.logs_dir / f"{run_id}.log").unlink(missing_ok=True)


def run_prefix_tool(
    entry: AppEntry,
    tool: str,
    capabilities: SystemCapabilities,
) -> subprocess.Popen:
    """Launch ``winecfg`` or ``winetricks`` safely targeting *entry*'s prefix."""
    if not entry.prefix_path or not entry.prefix_path.strip():
        raise ValueError("Cannot run prefix tool without an initialized prefix_path.")

    env = dict(os.environ)
    env["WINEPREFIX"] = entry.prefix_path
    env["WINEARCH"] = "win64" if entry.runner == "umu" else entry.wine_arch
    env["WINEDLLOVERRIDES"] = _format_dll_overrides(entry.dll_overrides)

    if tool == "winecfg":
        if entry.runner == "umu" and capabilities.umu_run:
            discovered_protons = capabilities.resolved_proton_runtimes()
            if entry.proton_path:
                env["PROTONPATH"] = entry.proton_path
            elif discovered_protons:
                env["PROTONPATH"] = discovered_protons[0].path
            cmd = [capabilities.umu_run, "winecfg"]
        else:
            cmd = [_resolve_wine_sibling_tool(entry.wine_binary, "winecfg") or "winecfg"]
    elif tool == "winetricks":
        if entry.wine_binary:
            env["WINE"] = entry.wine_binary
        cmd = [capabilities.winetricks or shutil.which("winetricks") or "winetricks"]
    else:
        raise ValueError(f"Unsupported prefix tool: {tool!r}")
    return subprocess.Popen(cmd, env=env)
