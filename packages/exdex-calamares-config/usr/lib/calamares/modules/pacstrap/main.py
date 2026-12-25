#!/usr/bin/env python3
"""Custom Calamares job module for online Arch Linux installation via pacstrap.

Installs the ExdexOS base package set into the mounted target root using
``pacstrap -K -C /etc/calamares/pacman-online.conf`` and syncs the target
system's ``/etc/pacman.conf`` and ``/etc/pacman.d/mirrorlist`` so subsequent
Calamares modules (especially ``packages`` for ``netinstall`` selections)
resolve official Arch ([core], [extra], [multilib]) and [exdexos] packages.
"""

from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import time
from collections import deque
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Iterable

try:
    import libcalamares
except ImportError:  # pragma: no cover - allows standalone unit testing
    libcalamares = None  # type: ignore[assignment]

DEFAULT_PACMAN_CONF = "/etc/calamares/pacman-online.conf"
DEFAULT_MIRRORLIST = "/etc/pacman.d/mirrorlist"
DEFAULT_RESOLV_CONF = "/etc/resolv.conf"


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
    """Construct the isolated ``pacstrap -K -C`` command line for online base installation.

    Runs inside ``unshare --mount --propagation slave`` so ``pacstrap``'s internal
    ``chroot_setup``/``chroot_teardown`` cannot propagate ``umount`` events (such as
    ``/dev/pts`` and ``/dev/shm``) back to the Live ISO host or disturb Calamares mounts.
    """
    if not root_mount_point or not str(root_mount_point).strip():
        raise ValueError("rootMountPoint must be a non-empty path")
    if not pacman_conf or not str(pacman_conf).strip():
        raise ValueError("pacmanConf must be a non-empty path")

    deduped = deduplicate_packages(packages)
    if not deduped:
        raise ValueError("basePackages must contain at least one package")

    return [
        "unshare",
        "--mount",
        "--propagation",
        "slave",
        "pacstrap",
        "-K",
        "-C",
        str(pacman_conf),
        str(root_mount_point),
        *deduped,
    ]


def sync_target_pacman_config(
    root_mount_point: str,
    pacman_conf: str,
    mirrorlist_src: str = DEFAULT_MIRRORLIST,
    resolv_conf_src: str = DEFAULT_RESOLV_CONF,
) -> None:
    """Copy pacman-online.conf, mirrorlist, and resolv.conf into the installed target root."""
    root = Path(root_mount_point)
    etc_dir = root / "etc"
    etc_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(pacman_conf, etc_dir / "pacman.conf")

    mirror_path = Path(mirrorlist_src)
    if mirror_path.is_file():
        pacman_d = etc_dir / "pacman.d"
        pacman_d.mkdir(parents=True, exist_ok=True)
        shutil.copy2(mirror_path, pacman_d / "mirrorlist")

    resolv_path = Path(resolv_conf_src)
    if resolv_path.is_file():
        target_resolv = etc_dir / "resolv.conf"
        if target_resolv.is_symlink():
            target_resolv.unlink()
        shutil.copyfile(resolv_path, target_resolv)


def normalize_partition_filesystems(partitions: object) -> tuple[list[dict[str, object]], bool]:
    """Lowercase ``partition["fs"]`` entries (e.g. KPMCore 26 ``"Btrfs"`` -> ``"btrfs"``).

    Calamares 3.4.3's ``fstab``, ``initcpiocfg``, ``grubcfg``, and ``bootloader`` modules
    compare ``partition["fs"] == "btrfs"`` case-sensitively, so normalizing here before
    those modules run prevents missing Btrfs subvolumes in ``/etc/fstab``.
    """
    if not isinstance(partitions, list):
        return [], False

    normalized: list[dict[str, object]] = []
    changed = False
    for entry in partitions:
        if isinstance(entry, dict) and isinstance(entry.get("fs"), str):
            fs_val = entry["fs"]
            lowered = fs_val.lower()
            if lowered != fs_val:
                updated = dict(entry)
                updated["fs"] = lowered
                normalized.append(updated)
                changed = True
                continue
        normalized.append(entry)
    return normalized, changed


def _log_debug(message: str) -> None:
    if libcalamares is not None and hasattr(libcalamares, "utils"):
        libcalamares.utils.debug(message)


def _set_progress(value: float) -> None:
    if libcalamares is not None and hasattr(libcalamares, "job"):
        libcalamares.job.setprogress(value)


def _download_active(root: Path, seconds: float) -> bool:
    """A large package or database can keep downloading without printing a line."""
    cutoff = time.time() - seconds
    for directory in (root / "var/cache/pacman/pkg", root / "var/lib/pacman/sync"):
        for part in directory.glob("*.part"):
            try:
                if part.stat().st_mtime >= cutoff:
                    return True
            except FileNotFoundError:
                continue  # pacman just renamed a completed download
    return False


def _run_pacstrap(cmd: list[str], root: Path, idle_seconds: float = 600) -> str | None:
    """Monitor pacman output, returning a diagnostic on failure."""
    tail: deque[str] = deque(maxlen=40)
    total = downloaded = installed = 0
    progress = 0.0
    monitoring_downloads = True
    pending = ""
    last_activity = time.monotonic()
    # Follow a file with an independent read offset. A background service
    # inheriting stdout must not keep us waiting for pipe EOF after pacstrap exits.
    with (
        NamedTemporaryFile() as log,
        open(log.name, encoding="utf-8", errors="replace") as reader,
        subprocess.Popen(
            ["stdbuf", "-oL", *cmd],
            env={**os.environ, "LC_ALL": "C"},
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        ) as proc,
    ):
        while True:
            try:
                proc.wait(timeout=min(1.0, idle_seconds))
            except subprocess.TimeoutExpired:
                pass

            previous = progress
            for raw in reader:
                pending += raw
                if not raw.endswith("\n") and proc.returncode is None:
                    continue
                line = pending.strip()
                pending = ""
                if not line:
                    continue
                last_activity = time.monotonic()
                _log_debug(line)
                tail.append(line)
                if line.startswith(("checking keyring", "checking package integrity", "loading package files",
                                    ":: Processing package changes", ":: Running ", "installing ")):
                    monitoring_downloads = False
                # Count the resolved transaction including dependencies.
                if line.startswith("==> Installing packages"):
                    progress = 0.04
                elif line.startswith(":: Synchronizing"):
                    progress = 0.06
                elif match := re.match(r"Packages \((\d+)\)", line):
                    total = int(match[1])
                    progress = 0.10
                elif total and line.endswith(" downloading..."):
                    downloaded += 1
                    progress = 0.10 + 0.55 * min(downloaded / total, 1.0)
                elif line.startswith(("checking keyring", "checking package integrity")):
                    progress = 0.66
                elif line.startswith(":: Processing package changes"):
                    progress = 0.70
                elif total and line.startswith(("installing ", "reinstalling ", "upgrading ")):
                    installed += 1
                    progress = 0.70 + 0.20 * min(installed / total, 1.0)
                elif line.startswith(":: Running post-transaction hooks"):
                    progress = 0.92

            if progress > previous:
                _set_progress(progress)
            if proc.returncode is not None:
                if proc.returncode:
                    detail = "\n".join(tail)[-2000:]
                    return f"pacstrap exited with status {proc.returncode}: {detail}"
                return None

            # Only interrupt setup and downloads. Never kill a transaction
            # writing packages or running quiet hooks such as mkinitcpio.
            if monitoring_downloads and time.monotonic() - last_activity >= idle_seconds:
                if _download_active(root, idle_seconds):
                    last_activity = time.monotonic()
                    continue
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                return (
                    f"No pacstrap activity for {idle_seconds:g} seconds. "
                    "Check the network connection and package mirrors.\n"
                    + "\n".join(tail)[-2000:]
                )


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
    resolv_conf_path = str(config.get("resolvConfPath", DEFAULT_RESOLV_CONF))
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
    try:
        error = _run_pacstrap(cmd, Path(root_mount_point))
    except OSError as exc:
        return ("Base system installation failed", f"Could not run pacstrap: {exc}")
    if error:
        return ("Base system installation failed", error)

    _set_progress(0.95)
    try:
        sync_target_pacman_config(root_mount_point, pacman_conf, mirrorlist_path, resolv_conf_path)
    except OSError as exc:
        return (
            "Base system installation failed",
            f"Failed copying pacman configuration into target root: {exc}",
        )

    partitions = libcalamares.globalstorage.value("partitions")
    normalized_partitions, changed = normalize_partition_filesystems(partitions)
    if changed and hasattr(libcalamares.globalstorage, "insert"):
        libcalamares.globalstorage.insert("partitions", normalized_partitions)
        _log_debug("exdexos/pacstrap: normalized partition filesystem names to lowercase for downstream modules")

    _set_progress(1.0)
    return None
