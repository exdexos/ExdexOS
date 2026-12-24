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


def _is_subpath(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def _build_bwrap_prefix(
    bwrap_bin: str,
    prefix_path: Path,
    target_path: Path,
    sandbox_home: Path,
    extra_paths: list[str],
) -> list[str]:
    args: list[str] = [bwrap_bin, "--die-with-parent", "--dev-bind", "/dev", "/dev", "--proc", "/proc"]
    for sys_dir in ("/usr", "/lib", "/lib64", "/bin", "/sbin", "/etc", "/sys"):
        if Path(sys_dir).exists():
            args.extend(["--ro-bind", sys_dir, sys_dir])

    args.extend(["--bind", "/tmp", "/tmp"])

    runtime_dir = os.environ.get("XDG_RUNTIME_DIR")
    if runtime_dir and Path(runtime_dir).exists():
        args.extend(["--bind", runtime_dir, runtime_dir])

    args.extend(["--bind", str(prefix_path), str(prefix_path)])
    args.extend(["--bind", str(sandbox_home), str(sandbox_home)])

    target_dir = target_path.parent
    if not _is_subpath(target_dir, prefix_path) and target_dir.exists():
        args.extend(["--ro-bind", str(target_dir), str(target_dir)])

    for extra in extra_paths:
        extra_path = Path(extra).expanduser()
        if extra_path.exists():
            args.extend(["--bind", str(extra_path), str(extra_path)])

    args.extend(["--setenv", "HOME", str(sandbox_home)])
    return args


def build_launch_spec(
    entry: AppEntry,
    target_path: Path,
    capabilities: SystemCapabilities,
    is_msi: bool = False,
    extra_dll_overrides: dict[str, str] | None = None,
) -> LaunchSpec:
    """Build exact argv and environment for launching *target_path* using *entry*."""
    prefix_path = Path(entry.prefix_path)
    sandbox_home = prefix_path / "sandbox_home"
    warnings: list[str] = []
    needs_proton_download = False

    requested_runner = entry.runner
    effective_runner = requested_runner
    if requested_runner == "umu" and not capabilities.umu_run:
        warnings.append("umu-run not found on PATH; falling back to wine.")
        effective_runner = "wine"

    env = dict(os.environ)
    env["WINEPREFIX"] = str(prefix_path)
    env["WINEARCH"] = "win64" if effective_runner == "umu" else entry.wine_arch

    combined_overrides = dict(entry.dll_overrides)
    if extra_dll_overrides:
        combined_overrides.update(extra_dll_overrides)
    env["WINEDLLOVERRIDES"] = _format_dll_overrides(combined_overrides)

    env["WINEESYNC"] = "1" if entry.esync else "0"
    env["WINEFSYNC"] = "1" if entry.fsync else "0"
    if entry.ntsync and capabilities.ntsync_available:
        env["WINENTSYNC"] = "1"
    else:
        env.pop("WINENTSYNC", None)

    if effective_runner == "umu":
        umu_bin = capabilities.umu_run or "umu-run"
        proton_path = entry.proton_path or (
            capabilities.proton_paths[0] if capabilities.proton_paths else None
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
        if entry.sandbox_enabled:
            env["HOME"] = str(sandbox_home)

        if is_msi:
            core_cmd = [umu_bin, "msiexec", "/i", str(target_path), *entry.extra_args]
        else:
            core_cmd = [umu_bin, str(target_path), *entry.extra_args]
    else:
        wine_bin = entry.wine_binary or capabilities.wine or "wine"
        if is_msi:
            core_cmd = [wine_bin, "msiexec", "/i", str(target_path), *entry.extra_args]
        elif entry.virtual_desktop:
            core_cmd = [
                wine_bin,
                "explorer",
                f"/desktop=Exdex,{entry.virtual_desktop}",
                str(target_path),
                *entry.extra_args,
            ]
        else:
            core_cmd = [wine_bin, str(target_path), *entry.extra_args]

        if entry.sandbox_enabled:
            if capabilities.bwrap:
                core_cmd = (
                    _build_bwrap_prefix(
                        capabilities.bwrap,
                        prefix_path=prefix_path,
                        target_path=target_path,
                        sandbox_home=sandbox_home,
                        extra_paths=entry.sandbox_extra_paths,
                    )
                    + core_cmd
                )
            else:
                warnings.append("bubblewrap (bwrap) not found; running without mount sandbox.")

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
            argv = [capabilities.gamescope, *entry.gamescope_args, "--", *argv]
        else:
            warnings.append("Gamescope enabled but gamescope binary not found; skipped.")

    cwd = Path(entry.working_dir) if entry.working_dir else target_path.parent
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


def _wait_for_wineserver(prefix_path: Path, env: dict[str, str]) -> None:
    wineserver = shutil.which("wineserver")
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
    _prepare_prefix_dirs(prefix_path, entry.sandbox_enabled)

    dxvk_overrides: dict[str, str] = {}
    if entry.runner == "wine" and (entry.dxvk or entry.vkd3d):
        dxvk_overrides = configure_wine_dxvk(prefix_path, entry.dxvk, entry.vkd3d, capabilities)

    spec = build_launch_spec(
        entry=entry,
        target_path=target_path,
        capabilities=capabilities,
        is_msi=is_msi,
        extra_dll_overrides=dxvk_overrides,
    )

    log_path = paths.logs_dir / f"{entry.id}.log"
    log_handle = log_path.open("w", encoding="utf-8", errors="replace")
    try:
        proc = subprocess.Popen(
            spec.argv,
            env=spec.env,
            cwd=str(spec.cwd) if spec.cwd.exists() else None,
            stdout=log_handle,
            stderr=subprocess.STDOUT,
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
            _wait_for_wineserver(prefix_path, spec.env)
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
    """Launch ``winecfg`` or ``winetricks`` targeting *entry*'s prefix."""
    env = dict(os.environ)
    env["WINEPREFIX"] = entry.prefix_path
    env["WINEARCH"] = entry.wine_arch
    if tool == "winecfg":
        cmd = [shutil.which("winecfg") or "winecfg"]
    elif tool == "winetricks":
        cmd = [capabilities.winetricks or shutil.which("winetricks") or "winetricks"]
    else:
        raise ValueError(f"Unsupported prefix tool: {tool!r}")
    return subprocess.Popen(cmd, env=env)
