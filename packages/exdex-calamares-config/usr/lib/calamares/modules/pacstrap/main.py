#!/usr/bin/env python3
"""Custom Calamares job module for online Arch Linux installation via pacstrap.

Installs the ExdexOS base package set into the mounted target root using
``pacstrap -K -C /etc/calamares/pacman-online.conf`` and syncs the target
system's ``/etc/pacman.conf`` and ``/etc/pacman.d/mirrorlist`` so subsequent
Calamares modules (especially ``packages`` for ``netinstall`` selections)
resolve official Arch ([core], [extra], [multilib]) and [exdexos] packages.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Iterable

try:
    import libcalamares
except ImportError:  # pragma: no cover - allows standalone unit testing
    libcalamares = None  # type: ignore[assignment]

DEFAULT_PACMAN_CONF = "/etc/calamares/pacman-online.conf"
DEFAULT_MIRRORLIST = "/etc/pacman.d/mirrorlist"


def pretty_name() -> str:
    return "Installing ExdexOS base system..."


def deduplicate_packages(packages: Iterable[str]) -> list[str]:
    """Return stripped, non-empty package names preserving order without duplicates."""
    seen: set[str] = set()
    result: list[str] = []
    for raw in packages:
        pkg = str(raw).split("#", 1)[0].strip()
        if not pkg or pkg in seen:
            continue
        seen.add(pkg)
        result.append(pkg)
    return result


def build_pacstrap_command(
    root_mount_point: str,
    pacman_conf: str,
    packages: Iterable[str],
) -> list[str]:
    """Construct the ``pacstrap -K -C`` command line for online base installation."""
    if not root_mount_point or not str(root_mount_point).strip():
        raise ValueError("rootMountPoint must be a non-empty path")
    if not pacman_conf or not str(pacman_conf).strip():
        raise ValueError("pacmanConf must be a non-empty path")

    deduped = deduplicate_packages(packages)
    if not deduped:
        raise ValueError("basePackages must contain at least one package")

    return ["pacstrap", "-K", "-C", str(pacman_conf), str(root_mount_point), *deduped]


def sync_target_pacman_config(
    root_mount_point: str,
    pacman_conf: str,
    mirrorlist_src: str = DEFAULT_MIRRORLIST,
) -> None:
    """Copy pacman-online.conf and mirrorlist into the installed target root."""
    root = Path(root_mount_point)
    etc_dir = root / "etc"
    etc_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(pacman_conf, etc_dir / "pacman.conf")

    mirror_path = Path(mirrorlist_src)
    if mirror_path.is_file():
        pacman_d = etc_dir / "pacman.d"
        pacman_d.mkdir(parents=True, exist_ok=True)
        shutil.copy2(mirror_path, pacman_d / "mirrorlist")


def _log_debug(message: str) -> None:
    if libcalamares is not None and hasattr(libcalamares, "utils"):
        libcalamares.utils.debug(message)


def _set_progress(value: float) -> None:
    if libcalamares is not None and hasattr(libcalamares, "job"):
        libcalamares.job.setprogress(value)


def run() -> tuple[str, str] | None:
    """Calamares entry point. Returns ``None`` on success or ``(title, detail)`` on error."""
    if libcalamares is None:
        return ("Installer error", "libcalamares runtime is unavailable.")

    root_mount_point = libcalamares.globalstorage.value("rootMountPoint")
    if not root_mount_point or not Path(root_mount_point).is_dir():
        return (
            "Base system installation failed",
            f"Invalid or missing target rootMountPoint: {root_mount_point!r}",
        )

    config = libcalamares.job.configuration or {}
    pacman_conf = str(config.get("pacmanConf", DEFAULT_PACMAN_CONF))
    mirrorlist_path = str(config.get("mirrorlistPath", DEFAULT_MIRRORLIST))
    raw_packages = config.get("basePackages", [])

    if not Path(pacman_conf).is_file():
        return (
            "Base system installation failed",
            f"Pacman configuration file not found: {pacman_conf}",
        )

    try:
        cmd = build_pacstrap_command(root_mount_point, pacman_conf, raw_packages)
    except ValueError as exc:
        return ("Base system installation failed", str(exc))

    _log_debug(f"exdexos/pacstrap: running {' '.join(cmd)}")
    _set_progress(0.1)

    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.stdout:
        _log_debug(res.stdout[-4000:])
    if res.returncode != 0:
        detail = (res.stderr or res.stdout or "Unknown pacstrap error").strip()
        if len(detail) > 2000:
            detail = detail[-2000:]
        return (
            "Base system installation failed",
            f"pacstrap exited with status {res.returncode}: {detail}",
        )

    _set_progress(0.9)
    try:
        sync_target_pacman_config(root_mount_point, pacman_conf, mirrorlist_path)
    except OSError as exc:
        return (
            "Base system installation failed",
            f"Failed copying pacman configuration into target root: {exc}",
        )

    _set_progress(1.0)
    return None
