"""System tool discovery, MIME integration, prefix hardening, and Wine DXVK/VKD3D helpers."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

from exdex_runner.models import (
    GpuDevice,
    RuntimeInstallation,
    SystemCapabilities,
    infer_proton_name,
    infer_wine_name,
)
from exdex_runner.paths import ExdexPaths

WINDOWS_MIME_TYPES: tuple[str, ...] = (
    "application/x-msdownload",
    "application/x-ms-dos-executable",
    "application/vnd.microsoft.portable-executable",
    "application/x-msdos-program",
    "application/x-msi",
)

_SANDBOX_USER_SUBDIRS: tuple[str, ...] = (
    "Desktop",
    "Documents",
    "Downloads",
    "Music",
    "Pictures",
    "Videos",
    "Templates",
)

_DXVK_DLLS: tuple[str, ...] = ("d3d9.dll", "d3d10core.dll", "d3d11.dll", "dxgi.dll")
_VKD3D_DLLS: tuple[str, ...] = ("d3d12.dll", "d3d12core.dll")


_STEAM_LIBRARY_PATH_RE = re.compile(r'"path"\s+"([^"]+)"', re.IGNORECASE)


def _discover_steam_library_common_dirs(steam_roots: list[tuple[Path, str]]) -> list[tuple[Path, str]]:
    """Parse Steam ``libraryfolders.vdf`` files to find ``steamapps/common`` on secondary drives."""
    extra: list[tuple[Path, str]] = []
    seen_vdfs: set[Path] = set()
    for steam_root, source in steam_roots:
        vdf = steam_root / "steamapps" / "libraryfolders.vdf"
        if not vdf.is_file():
            continue
        try:
            resolved_vdf = vdf.resolve()
        except OSError:
            resolved_vdf = vdf
        if resolved_vdf in seen_vdfs:
            continue
        seen_vdfs.add(resolved_vdf)
        try:
            content = vdf.read_text(encoding="utf-8", errors="ignore")[:262144]
        except OSError:
            continue
        for match in _STEAM_LIBRARY_PATH_RE.finditer(content):
            raw_path = match.group(1).replace("\\\\", "\\").strip()
            if raw_path:
                extra.append((Path(raw_path) / "steamapps" / "common", source))
    return extra


def _default_proton_roots_with_source() -> list[tuple[Path, str]]:
    home = Path.home()
    flatpak_steam = (
        home / ".var" / "app" / "com.valvesoftware.Steam" / ".local" / "share" / "Steam"
    )
    steam_roots = [
        (home / ".steam" / "steam", "Steam"),
        (home / ".local" / "share" / "Steam", "Steam"),
        (flatpak_steam, "Steam Flatpak"),
    ]
    roots: list[tuple[Path, str]] = [
        (home / ".steam" / "steam" / "compatibilitytools.d", "Steam"),
        (home / ".local" / "share" / "Steam" / "compatibilitytools.d", "Steam"),
        (home / ".steam" / "root" / "compatibilitytools.d", "Steam"),
        (Path("/usr/share/steam/compatibilitytools.d"), "System"),
        (home / ".steam" / "steam" / "steamapps" / "common", "Steam"),
        (home / ".local" / "share" / "Steam" / "steamapps" / "common", "Steam"),
        (flatpak_steam / "compatibilitytools.d", "Steam Flatpak"),
        (flatpak_steam / "steamapps" / "common", "Steam Flatpak"),
        *_discover_steam_library_common_dirs(steam_roots),
        (home / ".config" / "heroic" / "tools" / "proton", "Heroic"),
        (home / ".local" / "share" / "lutris" / "runners" / "proton", "Lutris"),
        (home / ".local" / "share" / "bottles" / "runners", "Bottles"),
        (home / ".local" / "share" / "exdex" / "runners" / "proton", "ExdexOS"),
    ]
    return roots


def _default_wine_roots_with_source() -> list[tuple[Path, str, bool]]:
    """Return ``(directory, source_label, wine_prefix_only)`` search roots for Wine builds."""
    home = Path.home()
    return [
        (home / ".local" / "share" / "lutris" / "runners" / "wine", "Lutris", False),
        (home / ".config" / "heroic" / "tools" / "wine", "Heroic", False),
        (home / ".local" / "share" / "bottles" / "runners", "Bottles", False),
        (home / ".local" / "share" / "exdex" / "runners" / "wine", "ExdexOS", False),
        (home / ".local" / "share" / "wine" / "runners", "Local", False),
        (Path("/opt"), "System", True),
    ]


def _format_wine_version(raw_output: str, fallback: str) -> str:
    first_line = next((line.strip() for line in raw_output.splitlines() if line.strip()), "")
    if not first_line:
        return fallback
    if first_line.lower().startswith("wine-"):
        return f"Wine {first_line[5:]}"
    return first_line


def _probe_wine_version_name(binary: Path, fallback: str) -> str:
    if not binary.is_file() or not os.access(binary, os.X_OK):
        return fallback
    try:
        proc = subprocess.run(
            [str(binary), "--version"],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return _format_wine_version(proc.stdout, fallback)
    except (OSError, subprocess.SubprocessError):
        pass
    return fallback


def discover_proton_runtimes(
    search_roots: list[Path] | None = None,
) -> list[RuntimeInstallation]:
    """Return discovered Proton installations with human-readable display names."""
    roots = (
        _default_proton_roots_with_source()
        if search_roots is None
        else [(r, "") for r in search_roots]
    )
    found: list[RuntimeInstallation] = []
    seen: set[Path] = set()
    for root, source in roots:
        if not root.is_dir():
            continue
        try:
            children = sorted(root.iterdir())
        except OSError:
            continue
        for child in children:
            if not child.is_dir():
                continue
            proton_bin = child / "proton"
            if proton_bin.is_file():
                try:
                    resolved = child.resolve()
                except OSError:
                    resolved = child
                if resolved not in seen:
                    seen.add(resolved)
                    found.append(
                        RuntimeInstallation(
                            name=infer_proton_name(child),
                            path=str(child),
                            kind="proton",
                            source=source,
                        )
                    )
    return found


def discover_proton_installations(search_roots: list[Path] | None = None) -> list[Path]:
    """Return sorted Proton directories containing a ``proton`` launcher script."""
    return [Path(rt.path) for rt in discover_proton_runtimes(search_roots)]


def discover_wine_runtimes(
    search_roots: list[Path] | None = None,
    probe_version: bool = True,
) -> list[RuntimeInstallation]:
    """Return discovered system and custom Wine installations with display names."""
    found: list[RuntimeInstallation] = []
    seen: set[Path] = set()

    if search_roots is None:
        for cmd in ("wine", "wine-staging", "wine-tkg", "wine-ge"):
            bin_str = shutil.which(cmd)
            if not bin_str:
                continue
            bin_path = Path(bin_str)
            try:
                resolved = bin_path.resolve()
            except OSError:
                resolved = bin_path
            if resolved in seen:
                continue
            seen.add(resolved)
            fallback = infer_wine_name(bin_path)
            name = _probe_wine_version_name(bin_path, fallback) if probe_version else fallback
            found.append(
                RuntimeInstallation(
                    name=name,
                    path=bin_str,
                    kind="wine",
                    source="System",
                )
            )

    roots = (
        _default_wine_roots_with_source()
        if search_roots is None
        else [(r, "", False) for r in search_roots]
    )
    for root, source, wine_prefix_only in roots:
        if not root.is_dir():
            continue
        try:
            children = sorted(root.iterdir())
        except OSError:
            continue
        for child in children:
            if not child.is_dir():
                continue
            if wine_prefix_only and not child.name.lower().startswith("wine"):
                continue
            # Proton directories belong under Proton (umu-run), not plain Wine
            if (child / "proton").is_file():
                continue
            candidate_bin: Path | None = None
            for rel in (("bin", "wine"), ("files", "bin", "wine"), ("bin", "wine64")):
                cand = child.joinpath(*rel)
                if cand.is_file():
                    candidate_bin = cand
                    break
            if candidate_bin is None:
                continue
            try:
                resolved = candidate_bin.resolve()
            except OSError:
                resolved = candidate_bin
            if resolved in seen:
                continue
            seen.add(resolved)
            found.append(
                RuntimeInstallation(
                    name=child.name,
                    path=str(candidate_bin),
                    kind="wine",
                    source=source,
                )
            )
    return found


_CARD_DIR_RE = re.compile(r"^card\d+$")
_GPU_VENDOR_NAMES: dict[str, str] = {
    "10de": "nvidia",
    "1002": "amd",
    "8086": "intel",
}
_GPU_VENDOR_LABELS: dict[str, str] = {
    "nvidia": "NVIDIA",
    "amd": "AMD",
    "intel": "Intel",
    "unknown": "GPU",
}


def _read_sysfs_hex(path: Path) -> str:
    try:
        raw = path.read_text(encoding="utf-8", errors="ignore").strip().lower()
    except OSError:
        return ""
    if raw.startswith("0x"):
        raw = raw[2:]
    return raw


def detect_gpus(drm_root: Path = Path("/sys/class/drm")) -> list[GpuDevice]:
    """Discover PCI GPUs from ``/sys/class/drm/card*`` and mark any hybrid discrete GPU."""
    if not drm_root.is_dir():
        return []

    raw_cards: list[tuple[str, str, str, str, bool]] = []
    try:
        entries = sorted(drm_root.iterdir(), key=lambda p: p.name)
    except OSError:
        return []

    for entry in entries:
        if not _CARD_DIR_RE.match(entry.name):
            continue
        dev_dir = entry / "device"
        if not dev_dir.is_dir():
            continue
        vendor_id = _read_sysfs_hex(dev_dir / "vendor")
        device_id = _read_sysfs_hex(dev_dir / "device")
        if not vendor_id:
            continue
        boot_vga = _read_sysfs_hex(dev_dir / "boot_vga") == "1"
        vendor = _GPU_VENDOR_NAMES.get(vendor_id, "unknown")
        raw_cards.append((entry.name, vendor, vendor_id, device_id, boot_vga))

    if not raw_cards:
        return []

    discrete_idx: int | None = None
    if len(raw_cards) >= 2:
        # Priority: non-boot NVIDIA -> any NVIDIA paired with Intel/AMD -> non-boot AMD -> any non-boot secondary
        for idx, (_c, vendor, _vid, _did, boot) in enumerate(raw_cards):
            if vendor == "nvidia" and not boot:
                discrete_idx = idx
                break
        if discrete_idx is None:
            has_igpu = any(v in ("intel", "amd") for _, v, _, _, _ in raw_cards)
            if has_igpu:
                for idx, (_c, vendor, _vid, _did, _boot) in enumerate(raw_cards):
                    if vendor == "nvidia":
                        discrete_idx = idx
                        break
        if discrete_idx is None:
            for idx, (_c, vendor, _vid, _did, boot) in enumerate(raw_cards):
                if vendor == "amd" and not boot:
                    discrete_idx = idx
                    break
        if discrete_idx is None:
            for idx, (_c, _vendor, _vid, _did, boot) in enumerate(raw_cards):
                if not boot:
                    discrete_idx = idx
                    break

    devices: list[GpuDevice] = []
    for idx, (card, vendor, vendor_id, device_id, boot_vga) in enumerate(raw_cards):
        is_discrete = idx == discrete_idx
        v_label = _GPU_VENDOR_LABELS.get(vendor, "GPU")
        role = "Discrete GPU" if is_discrete else "GPU"
        devices.append(
            GpuDevice(
                card=card,
                vendor=vendor,
                vendor_id=vendor_id,
                device_id=device_id,
                boot_vga=boot_vga,
                is_discrete=is_discrete,
                label=f"{v_label} {role}",
            )
        )
    return devices


def _find_first_existing_dir(candidates: tuple[str, ...]) -> str | None:
    for candidate in candidates:
        path = Path(candidate)
        if path.is_dir():
            return str(path)
    return None


def detect_capabilities(
    search_roots: list[Path] | None = None,
    wine_search_roots: list[Path] | None = None,
    drm_root: Path | None = None,
    env: Mapping[str, str] | None = None,
) -> SystemCapabilities:
    """Inspect the host environment for Wine, Proton/umu, gaming wrappers, GPUs, and HDR/DXVK/VKD3D."""
    source_env = os.environ if env is None else env
    proton_runtimes = discover_proton_runtimes(search_roots)
    wine_runtimes = discover_wine_runtimes(wine_search_roots)
    proton_dirs = [rt.path for rt in proton_runtimes]
    wine_bin = shutil.which("wine") or (wine_runtimes[0].path if wine_runtimes else None)
    gpus = detect_gpus(drm_root or Path("/sys/class/drm"))
    discrete = next((g for g in gpus if g.is_discrete), None)
    discrete_pci = (
        f"{discrete.vendor_id}:{discrete.device_id}"
        if discrete and discrete.vendor_id and discrete.device_id
        else None
    )
    wayland_session = (
        source_env.get("XDG_SESSION_TYPE", "").strip().lower() == "wayland"
        or bool(source_env.get("WAYLAND_DISPLAY", "").strip())
    )
    hdr_wsi_layer = any(
        Path(p).is_file()
        for p in (
            "/usr/share/vulkan/implicit_layer.d/VkLayer_hdr_wsi.json",
            "/usr/local/share/vulkan/implicit_layer.d/VkLayer_hdr_wsi.json",
        )
    )
    return SystemCapabilities(
        wine=wine_bin,
        umu_run=shutil.which("umu-run"),
        gamemode=shutil.which("gamemoderun"),
        gamescope=shutil.which("gamescope"),
        mangohud=shutil.which("mangohud"),
        bwrap=shutil.which("bwrap"),
        unshare=shutil.which("unshare"),
        winetricks=shutil.which("winetricks"),
        cabextract=shutil.which("cabextract"),
        proton_paths=proton_dirs,
        wine_runtimes=wine_runtimes,
        proton_runtimes=proton_runtimes,
        dxvk_dir=_find_first_existing_dir(
            (
                "/usr/share/dxvk",
                "/usr/lib/dxvk",
                str(Path.home() / ".local" / "share" / "exdex" / "dxvk"),
            )
        ),
        vkd3d_dir=_find_first_existing_dir(
            (
                "/usr/share/vkd3d-proton",
                "/usr/lib/vkd3d-proton",
                "/usr/share/vkd3d-proton-bin",
                "/usr/lib/vkd3d-proton-bin",
                str(Path.home() / ".local" / "share" / "exdex" / "vkd3d-proton"),
            )
        ),
        ntsync_available=Path("/dev/ntsync").exists(),
        gpus=gpus,
        has_discrete_gpu=discrete is not None,
        discrete_gpu_vendor=discrete.vendor if discrete else None,
        discrete_gpu_pci_id=discrete_pci,
        wayland_session=wayland_session,
        hdr_wsi_layer=hdr_wsi_layer,
    )


def harden_prefix_user_dirs(prefix_path: Path) -> None:
    """Replace Wine's default ``$HOME`` folder symlinks with prefix-local real directories."""
    users_root = prefix_path / "drive_c" / "users"
    if not users_root.is_dir():
        return
    for user_dir in users_root.iterdir():
        if not user_dir.is_dir() or user_dir.is_symlink():
            continue
        for sub in _SANDBOX_USER_SUBDIRS:
            target = user_dir / sub
            if target.is_symlink():
                target.unlink()
                target.mkdir(parents=True, exist_ok=True)


def _install_dll_set(
    src_root: Path,
    prefix_path: Path,
    dlls: tuple[str, ...],
    wine_arch: str = "win64",
) -> dict[str, str]:
    sys32 = prefix_path / "drive_c" / "windows" / "system32"
    syswow64 = prefix_path / "drive_c" / "windows" / "syswow64"
    x64_dir = src_root / "x64"
    x32_dir = src_root / "x32" if (src_root / "x32").is_dir() else src_root / "x86"

    overrides: dict[str, str] = {}
    for dll in dlls:
        stem = Path(dll).stem
        installed_any = False
        if wine_arch == "win32":
            # In a 32-bit prefix, system32 holds 32-bit DLLs
            if x32_dir.is_dir() and (x32_dir / dll).is_file() and sys32.is_dir():
                dest = sys32 / dll
                if dest.exists() or dest.is_symlink():
                    dest.unlink()
                shutil.copy2(x32_dir / dll, dest)
                installed_any = True
        else:
            if x64_dir.is_dir() and (x64_dir / dll).is_file() and sys32.is_dir():
                dest = sys32 / dll
                if dest.exists() or dest.is_symlink():
                    dest.unlink()
                shutil.copy2(x64_dir / dll, dest)
                installed_any = True
            if x32_dir.is_dir() and (x32_dir / dll).is_file() and syswow64.is_dir():
                dest = syswow64 / dll
                if dest.exists() or dest.is_symlink():
                    dest.unlink()
                shutil.copy2(x32_dir / dll, dest)
                installed_any = True
        if installed_any:
            overrides[stem] = "n,b"
    return overrides


def _remove_dll_set(prefix_path: Path, dlls: tuple[str, ...]) -> bool:
    removed = False
    for sub in ("system32", "syswow64"):
        folder = prefix_path / "drive_c" / "windows" / sub
        if not folder.is_dir():
            continue
        for dll in dlls:
            target = folder / dll
            if target.exists() or target.is_symlink():
                target.unlink()
                removed = True
    return removed


def configure_wine_dxvk(
    prefix_path: Path,
    enable_dxvk: bool,
    enable_vkd3d: bool,
    capabilities: SystemCapabilities,
    wine_arch: str = "win64",
) -> dict[str, str]:
    """Install or revert system DXVK/VKD3D DLLs in a plain Wine prefix."""
    overrides: dict[str, str] = {}
    dxvk_marker = prefix_path / ".exdex-dxvk"
    vkd3d_marker = prefix_path / ".exdex-vkd3d"
    needs_wineboot_restore = False

    if enable_dxvk and capabilities.dxvk_dir:
        installed = _install_dll_set(
            Path(capabilities.dxvk_dir), prefix_path, _DXVK_DLLS, wine_arch=wine_arch
        )
        overrides.update(installed)
        if installed:
            dxvk_marker.write_text("installed\n", encoding="utf-8")
    elif not enable_dxvk and dxvk_marker.exists():
        if _remove_dll_set(prefix_path, _DXVK_DLLS):
            needs_wineboot_restore = True
        dxvk_marker.unlink(missing_ok=True)

    if enable_vkd3d and capabilities.vkd3d_dir:
        installed = _install_dll_set(
            Path(capabilities.vkd3d_dir), prefix_path, _VKD3D_DLLS, wine_arch=wine_arch
        )
        overrides.update(installed)
        if installed:
            vkd3d_marker.write_text("installed\n", encoding="utf-8")
    elif not enable_vkd3d and vkd3d_marker.exists():
        if _remove_dll_set(prefix_path, _VKD3D_DLLS):
            needs_wineboot_restore = True
        vkd3d_marker.unlink(missing_ok=True)

    if needs_wineboot_restore:
        wineboot = shutil.which("wineboot")
        if wineboot and prefix_path.is_dir():
            env = {
                "WINEPREFIX": str(prefix_path),
                "WINEARCH": wine_arch,
                "WINEDLLOVERRIDES": "winemenubuilder.exe=d",
            }
            subprocess.run([wineboot, "-u"], env=env, check=False, capture_output=True)

    return overrides


def _quote_desktop_bin(binary: str) -> str:
    if any(ch in binary for ch in ' \t\n"\'\\><~|&;$*?#()`%'):
        escaped = (
            binary.replace("\\", "\\\\")
            .replace('"', '\\"')
            .replace("$", "\\$")
            .replace("`", "\\`")
            .replace("%", "%%")
        )
        escaped = escaped.replace("\\", "\\\\")
        return f'"{escaped}"'
    return binary


def _runner_desktop_content(exec_bin: str = "exdex-run") -> str:
    mime_str = ";".join(WINDOWS_MIME_TYPES) + ";"
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=ExdexOS Windows Runner\n"
        "Name[tr]=ExdexOS Windows Çalıştırıcısı\n"
        "Comment=Run or install Windows .exe and .msi files seamlessly\n"
        "Comment[tr]=Windows .exe ve .msi dosyalarını sorunsuz çalıştırın veya kurun\n"
        f"Exec={_quote_desktop_bin(exec_bin)} %f\n"
        "Icon=application-x-ms-dos-executable\n"
        f"MimeType={mime_str}\n"
        "NoDisplay=true\n"
        "Terminal=false\n"
        "Categories=Utility;\n"
    )


def _manager_desktop_content(exec_bin: str = "exdex-manager") -> str:
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=ExdexOS App Manager\n"
        "Name[tr]=ExdexOS Uygulama Yöneticisi\n"
        "Comment=Manage Windows apps, games, Wine settings, and performance profiles\n"
        "Comment[tr]=Windows uygulamalarını, oyunları, Wine ayarlarını ve performans profillerini yönetin\n"
        f"Exec={_quote_desktop_bin(exec_bin)}\n"
        "Icon=applications-games\n"
        "Terminal=false\n"
        "Categories=Utility;\n"
    )


def resolve_exdex_binary(name: str) -> str:
    """Resolve an ExdexOS executable via ``PATH`` or next to ``sys.executable`` (e.g. ``.venv/bin``)."""
    found = shutil.which(name)
    if found:
        return found
    sibling = Path(sys.executable).parent / name
    if sibling.is_file():
        return str(sibling)
    return name


def register_user_mime(paths: ExdexPaths, run_xdg_mime: bool = True) -> list[Path]:
    """Install ExdexOS ``.desktop`` handlers into the user's XDG applications dir."""
    paths.applications_dir.mkdir(parents=True, exist_ok=True)
    run_bin = resolve_exdex_binary("exdex-run")
    mgr_bin = resolve_exdex_binary("exdex-manager")

    runner_desktop = paths.applications_dir / "exdex-runner.desktop"
    manager_desktop = paths.applications_dir / "exdex-manager.desktop"

    runner_desktop.write_text(_runner_desktop_content(run_bin), encoding="utf-8")
    manager_desktop.write_text(_manager_desktop_content(mgr_bin), encoding="utf-8")

    if run_xdg_mime:
        xdg_mime = shutil.which("xdg-mime")
        if xdg_mime:
            for mime in WINDOWS_MIME_TYPES:
                subprocess.run(
                    [xdg_mime, "default", "exdex-runner.desktop", mime],
                    check=False,
                    capture_output=True,
                )
        update_db = shutil.which("update-desktop-database")
        if update_db:
            subprocess.run(
                [update_db, str(paths.applications_dir)],
                check=False,
                capture_output=True,
            )

    return [runner_desktop, manager_desktop]
